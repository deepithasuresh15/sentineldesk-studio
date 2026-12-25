"""FastAPI entry point. Run locally with uvicorn's --factory option."""
import os
import hmac
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .copilot import build_brief, load_runbooks, public_config
from .fixtures import SCENARIOS
from .evaluation import run_evaluation
from .store import Store
from .auth import Auth, COOKIE, TTL

STATIC = Path(__file__).with_name("static")
Status = Literal["open", "investigating", "contained", "resolved"]
Severity = Literal["critical", "high", "medium", "low"]


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    display_name: str = Field(min_length=2,max_length=60)
    password: str = Field(min_length=1,max_length=128)


class StatusBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status
    note: str = Field(default="", max_length=400)


class BriefBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(default="", max_length=300)
    use_model: bool = False


def create_app(database_path=None, environ=None):
    env = os.environ if environ is None else environ
    store = Store(database_path or env.get("SENTINELDESK_DB", "data/sentineldesk.sqlite"))
    app = FastAPI(title="SentinelDesk", version="1.0.0", description="Defensive synthetic incident response portfolio demo")
    app.state.store = store
    auth = Auth(store)
    app.state.auth = auth
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost','127.0.0.1','testserver'])

    @app.middleware("http")
    async def security_headers(request, call_next):
        path = request.url.path
        token = request.cookies.get(COOKIE)
        public = path in ('/api/health','/api/auth/state','/api/auth/setup','/api/auth/login')
        mutation = request.method not in ('GET','HEAD','OPTIONS')
        failure = None
        if path.startswith('/api/') and mutation:
            origin = request.headers.get('origin')
            if (origin and origin != str(request.base_url).rstrip('/')) or request.headers.get('X-Sentinel-Request') != '1':
                failure = JSONResponse({'detail':'Same-origin request required.'}, status_code=403)
        if path.startswith('/api/') and not public and failure is None:
            state = auth.state(token)
            if not state['authenticated']:
                failure = JSONResponse({'detail':'Sign in to SentinelDesk.'}, status_code=401)
            elif mutation and not hmac.compare_digest(request.headers.get('X-CSRF-Token',''),state['csrf']):
                failure = JSONResponse({'detail':'Session verification failed. Refresh and retry.'}, status_code=403)
        response = failure if failure is not None else await call_next(request)
        if path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        if path == '/':
            response.headers['Cache-Control'] = 'no-cache'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        # API docs use Swagger's own scripts; protect application itself, not that separate local docs route.
        if request.url.path != "/docs" and request.url.path != "/redoc":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
        return response

    def existing(incident_id):
        result = store.incident(incident_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Synthetic incident not found")
        return result

    @app.get("/api/health")
    def health():
        return {"ok": True, "app": "SentinelDesk", "storage": "sqlite", "synthetic": True, "test_mode": env.get("SENTINEL_TEST_MODE") == "true"}

    @app.get("/api/auth/state")
    def auth_state(request: Request):
        return auth.state(request.cookies.get(COOKIE))

    def signed_in(token: str, request: Request, response: Response):
        auth.revoke(request.cookies.get(COOKIE))
        response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite='strict',
                            secure=request.url.scheme=='https', path='/')
        return auth.state(token)

    @app.post("/api/auth/setup",status_code=201)
    def setup_account(body: Credentials, request: Request, response: Response):
        return signed_in(auth.setup(body.display_name,body.password),request,response)

    @app.post("/api/auth/login")
    def login_account(body: Credentials, request: Request, response: Response):
        return signed_in(auth.login(body.display_name,body.password),request,response)

    @app.post("/api/auth/logout")
    def logout_account(request: Request,response: Response):
        auth.revoke(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE,path='/',httponly=True,samesite='strict',secure=request.url.scheme=='https')
        return {'ok':True}

    @app.get("/api/config")
    def config():
        return public_config(env)

    @app.get("/api/dashboard")
    def dashboard():
        return store.dashboard()

    @app.get("/api/incidents")
    def incidents(severity: Optional[Severity] = None, status: Optional[Status] = None,
                  q: str = Query(default="", max_length=100)):
        rows = store.incidents(severity or "", status or "", q)
        return {"items": rows, "count": len(rows)}

    @app.get("/api/incidents/{incident_id}")
    def incident(incident_id: str):
        return existing(incident_id)

    @app.post("/api/incidents/{incident_id}/status")
    def update_status(incident_id: str, body: StatusBody):
        try:
            return store.transition(incident_id, body.status, body.note)
        except KeyError:
            raise HTTPException(status_code=404, detail="Synthetic incident not found")
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error))

    @app.post("/api/incidents/{incident_id}/brief")
    def brief(incident_id: str, body: BriefBody):
        return build_brief(existing(incident_id), body.question, body.use_model, env)

    @app.get("/api/events")
    def events(family: str = Query(default="", max_length=30),
               source: str = Query(default="", max_length=60),
               q: str = Query(default="", max_length=100), limit: int = Query(default=200, ge=1, le=200)):
        rows = store.events(family, source, q, limit)
        return {"items": rows, "count": len(rows)}

    @app.get("/api/evaluation")
    def evaluation():
        return run_evaluation()

    @app.get("/api/runbooks")
    def runbooks():
        return {"items": load_runbooks(), "note": "Curated defensive review guidance; all actions require authorized human decisions."}

    @app.get("/api/scenarios")
    def scenarios():
        return {"items": [{"id": key, "label": value["label"], "events": len(value["events"])} for key, value in SCENARIOS.items()]}

    @app.post("/api/scenarios/{name}", status_code=201)
    def add_scenario(name: str):
        try:
            return store.add_scenario(name)
        except ValueError:
            raise HTTPException(status_code=400, detail="Choose an approved synthetic scenario")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
