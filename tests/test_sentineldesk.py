import json
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from sentineldesk.app import create_app
from sentineldesk.copilot import build_brief, provider_config, retrieve, safe_generated_summary
from sentineldesk.evaluation import run_evaluation
from sentineldesk.fixtures import create_scenario
from sentineldesk.rules import correlate


BASE = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)


class RulesTest(unittest.TestCase):
    def test_identity_score_and_reason(self):
        result = correlate(create_scenario("identity", BASE, "fixed", False))
        self.assertEqual(len(result), 1)
        case = result[0]
        self.assertEqual(case["score"], 100)
        self.assertEqual(case["severity"], "critical")
        self.assertEqual(len(case["event_ids"]), 6)
        self.assertTrue(any("sign-in failures" in r["reason"] for r in case["reasons"]))
        self.assertEqual(sum(r["points"] for r in case["reasons"]), 100)

    def test_benign_and_single_failure_do_not_create_cases(self):
        self.assertEqual(correlate(create_scenario("routine", BASE, "routine", False)), [])
        self.assertEqual(correlate(create_scenario("identity", BASE, "single", False)[:1]), [])

    def test_asset_and_time_window_separate_clusters(self):
        first = create_scenario("endpoint", BASE, "first", False)[:1]
        later = create_scenario("endpoint", BASE + timedelta(minutes=46), "later", False)[:1]
        other = create_scenario("endpoint", BASE + timedelta(minutes=2), "other", True)[:1]
        self.assertEqual(len(correlate(first + later + other)), 3)

    def test_known_evaluation_fixtures(self):
        report = run_evaluation()
        self.assertEqual(report["total"], 6)
        self.assertEqual(report["passed"], report["total"])


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / "case.sqlite"
        self.client = TestClient(create_app(self.path, {"SENTINEL_AI_MODE": "evidence"}))
        self.password = secrets.token_urlsafe(24)
        self.client.headers.update({"X-Sentinel-Request":"1"})
        result = self.client.post("/api/auth/setup",json={"display_name":"Demo Analyst","password":self.password})
        self.assertEqual(result.status_code,201)
        self.client.headers.update({"X-CSRF-Token":result.json()["csrf"]})

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def case(self):
        return next(i for i in self.client.get("/api/incidents").json()["items"] if i["family"] == "identity")

    def detail(self):
        return self.client.get("/api/incidents/" + self.case()["id"]).json()

    def test_seed_dashboard_and_read_only_queries(self):
        health = self.client.get("/api/health").json()
        self.assertTrue(health["synthetic"])
        d = self.client.get("/api/dashboard").json()
        self.assertEqual(d["total_events"], 27)
        self.assertEqual(d["total_incidents"], 5)
        self.assertEqual(d["critical_incidents"], 2)
        self.assertEqual(d["resolved"], 1)
        self.assertEqual(sum(x["count"] for x in d["severity"]), 5)
        self.assertGreater(sum(x["count"] for x in d["trend"]), 0)
        self.assertLessEqual(sum(x["count"] for x in d["trend"]), d["total_events"])
        self.assertTrue(all(e["asset"].startswith("DEMO-") for e in self.client.get("/api/events").json()["items"]))

    def test_filters_and_validation(self):
        rows = self.client.get("/api/incidents", params={"severity":"critical","status":"open"}).json()["items"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(self.client.get("/api/incidents", params={"q":"DOES-NOT-EXIST"}).json()["count"], 0)
        self.assertEqual(self.client.get("/api/incidents", params={"severity":"bad"}).status_code, 422)
        events = self.client.get("/api/events", params={"family":"identity"}).json()["items"]
        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.get("/api/incidents/INVALID").status_code, 404)

    def test_manual_workflow_and_persistence(self):
        case_id = self.case()["id"]
        path = "/api/incidents/" + case_id + "/status"
        self.assertEqual(self.client.post(path, json={"status":"contained","note":"skip"}).status_code, 409)
        self.assertEqual(self.client.post(path, json={"status":"open","note":""}).status_code, 409)
        result = self.client.post(path, json={"status":"investigating","note":"Synthetic review"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "investigating")
        with TestClient(create_app(self.path, {})) as same:
            same.headers.update({"X-Sentinel-Request":"1"})
            self.assertEqual(same.post("/api/auth/login",json={"display_name":"Demo Analyst","password":self.password}).status_code,200)
            detail = same.get("/api/incidents/" + case_id).json()
            self.assertEqual(detail["status"], "investigating")
            self.assertEqual(detail["history"][0]["note"], "Synthetic review")
            self.assertEqual(same.get("/api/dashboard").json()["total_events"], 27)

    def test_controlled_scenarios_and_no_real_actions(self):
        result = self.client.post("/api/scenarios/identity")
        self.assertEqual(result.status_code, 201)
        self.assertTrue(result.json()["synthetic"])
        self.assertEqual(result.json()["added"], 6)
        self.assertEqual(self.client.get("/api/dashboard").json()["total_events"], 33)
        self.assertEqual(self.client.get("/api/dashboard").json()["total_incidents"], 6)
        self.assertEqual(self.client.post("/api/scenarios/unknown").status_code, 400)
        self.assertEqual(self.client.post("/api/scenarios/routine").status_code, 201)
        self.assertEqual(self.client.get("/api/dashboard").json()["total_incidents"], 6)

    def test_body_validation(self):
        path = "/api/incidents/" + self.case()["id"] + "/status"
        self.assertEqual(self.client.post(path, json={"status":"investigating","note":"x"*401}).status_code, 422)
        self.assertEqual(self.client.post(path, json={"status":"investigating","execute":True}).status_code, 422)

    def test_offline_brief_and_retrieval(self):
        case = self.detail()
        result = self.client.post("/api/incidents/"+case["id"]+"/brief",json={"question":"preserve evidence","use_model":False}).json()
        self.assertEqual(result["mode"],"evidence-only")
        self.assertTrue(result["no_automatic_actions"])
        refs={s["id"] for s in result["sources"]}
        self.assertTrue(all(a["reference"] in refs and a["reference"].startswith("R") for a in result["actions"]))
        self.assertIn("[E1]",result["summary"])
        self.assertEqual(retrieve("identity","preserve identity evidence")[0]["family"],"identity")

    def test_optional_provider_with_mock_no_user_note_or_question(self):
        incident=self.detail()
        incident["history"].insert(0,{"note":"private-example-note"})
        env={"SENTINEL_AI_MODE":"ollama","SENTINEL_MODEL":"mock-model"}
        called=[]
        def mock(config,messages):
            called.append(config["mode"])
            self.assertNotIn("private-example-note",json.dumps(messages))
            self.assertNotIn("do not send this question",json.dumps(messages))
            self.assertIn("untrusted",messages[0]["content"])
            return "Synthetic observation requires review [E1]."
        result=build_brief(incident,"do not send this question",True,env,mock)
        self.assertEqual(called,["ollama"])
        self.assertEqual(result["mode"],"model-summary")
        self.assertTrue(result["no_automatic_actions"])
        fallback=build_brief(incident,"review",True,env,lambda c,m:"Unsupported claim [E99].")
        self.assertEqual(fallback["mode"],"evidence-only")
        not_called=[]
        default=build_brief(incident,"review",False,env,lambda c,m:not_called.append(True))
        self.assertFalse(not_called)
        self.assertEqual(default["mode"],"evidence-only")

    def test_provider_restrictions(self):
        self.assertIsNone(provider_config({"SENTINEL_AI_MODE":"ollama","SENTINEL_MODEL":"test","SENTINEL_MODEL_URL":"https://example.invalid"}))
        self.assertIsNone(provider_config({"SENTINEL_AI_MODE":"ollama","SENTINEL_MODEL":"test","SENTINEL_MODEL_URL":"http://["}))
        remote={"SENTINEL_AI_MODE":"openai-compatible","SENTINEL_MODEL":"test","SENTINEL_MODEL_URL":"https://example.invalid/v1"}
        self.assertIsNone(provider_config(remote))
        self.assertIsNotNone(provider_config({**remote,"SENTINEL_ALLOW_REMOTE_AI":"true","SENTINEL_API_KEY":"test-placeholder"}))
        self.assertIsNone(provider_config({**remote,"SENTINEL_MODEL_URL":"http://example.invalid/v1","SENTINEL_ALLOW_REMOTE_AI":"true","SENTINEL_API_KEY":"test-placeholder"}))
        self.assertIsNone(safe_generated_summary("No source supplied",{"E1"}))
        self.assertIsNone(safe_generated_summary("Unknown citation [R9]",{"E1","R1"}))

    def test_evaluation_endpoint_no_db_change(self):
        before=self.client.get("/api/dashboard").json()["total_events"]
        result=self.client.get("/api/evaluation").json()
        self.assertEqual(result["passed"], 6)
        self.assertEqual(self.client.get("/api/dashboard").json()["total_events"],before)

class AuthTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.path=Path(self.temp.name)/"auth.sqlite"
        self.client=TestClient(create_app(self.path,{}))
        self.client.headers.update({"X-Sentinel-Request":"1"})
        self.password=secrets.token_urlsafe(24)
        self.credentials={"display_name":"Demo Analyst","password":self.password}

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def setup_account(self):
        r=self.client.post("/api/auth/setup",json=self.credentials)
        self.assertEqual(r.status_code,201)
        return r

    def test_protected_reads_and_setup_once(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code,401)
        self.assertEqual(self.client.get("/api/auth/state").json(),{"configured":False,"authenticated":False})
        self.assertEqual(self.client.post("/api/auth/setup",json={**self.credentials,"password":"short"}).status_code,422)
        r=self.setup_account()
        cookie=r.headers["set-cookie"].lower()
        self.assertIn("httponly",cookie)
        self.assertIn("samesite=strict",cookie)
        self.assertEqual(self.client.get("/api/dashboard").status_code,200)
        self.assertEqual(self.client.post("/api/auth/setup",json=self.credentials).status_code,409)

    def test_csrf_and_cross_origin_denied(self):
        r=self.setup_account()
        self.assertEqual(self.client.post("/api/scenarios/identity").status_code,403)
        h={"X-CSRF-Token":r.json()["csrf"]}
        self.assertEqual(self.client.post("/api/scenarios/identity",headers={**h,"Origin":"http://unrelated.invalid"}).status_code,403)
        self.assertEqual(self.client.post("/api/scenarios/identity",headers=h).status_code,201)

    def test_hashed_storage_logout_and_login(self):
        r=self.setup_account()
        token=self.client.cookies.get("sentineldesk_session")
        with closing(sqlite3.connect(self.path)) as db, db:
            salt,digest=db.execute("SELECT salt,password_hash FROM local_account").fetchone()
            stored=db.execute("SELECT token_hash FROM local_sessions").fetchone()[0]
        self.assertEqual(len(salt),32)
        self.assertEqual(len(digest),64)
        self.assertNotEqual(digest,self.password)
        self.assertNotEqual(stored,token)
        self.assertEqual(self.client.post("/api/auth/logout",headers={"X-CSRF-Token":r.json()["csrf"]}).status_code,200)
        self.assertEqual(self.client.get("/api/dashboard").status_code,401)
        self.client.cookies.set("sentineldesk_session",token)
        self.assertEqual(self.client.get("/api/dashboard").status_code,401)
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/auth/login",json={**self.credentials,"password":"wrong"}).status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json=self.credentials).status_code,200)

    def test_expired_session_and_failed_attempts(self):
        self.setup_account()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE local_sessions SET expires_at=?",(int(time.time())-1,))
        self.assertEqual(self.client.get("/api/dashboard").status_code,401)
        for _ in range(5):
            self.assertEqual(self.client.post("/api/auth/login",json={**self.credentials,"password":"wrong"}).status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json=self.credentials).status_code,429)
