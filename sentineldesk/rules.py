"""Deterministic defensive alert scoring and correlation for synthetic events."""
from datetime import datetime, timezone
from hashlib import sha256
from typing import Dict, List

WINDOW_MINUTES = 45
RULES = {
    "auth_failure": ("identity", 12, "Failed sign-in"),
    "mfa_denied": ("identity", 38, "MFA prompt denied"),
    "unusual_signin": ("identity", 58, "Unusual sign-in reported"),
    "endpoint_detection": ("endpoint", 72, "Endpoint protection alert"),
    "quarantine_report": ("endpoint", 46, "Quarantine reported"),
    "integrity_alert": ("endpoint", 78, "Endpoint integrity alert"),
    "data_access_anomaly": ("data", 45, "Unusual data access"),
    "dlp_alert": ("data", 67, "DLP policy alert"),
    "privilege_scope_change": ("cloud", 62, "Access policy change"),
    "policy_alert": ("cloud", 41, "Cloud policy alert"),
    "phishing_report": ("email", 31, "Suspicious message reported"),
    "mail_blocked": ("email", 24, "Mail gateway blocked message"),
    "service_health": ("benign", 0, "Normal service health"),
    "backup_completed": ("benign", 0, "Backup completed"),
}
FAMILIES = {
    "identity": "Identity anomaly",
    "endpoint": "Endpoint security alert",
    "data": "Data access anomaly",
    "cloud": "Cloud access review",
    "email": "Suspicious email report",
    "benign": "Routine activity",
}


def utc_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def severity(score: int) -> str:
    if score >= 85:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 35:
        return "medium"
    if score >= 20:
        return "low"
    return "info"


def explain_event(event: Dict) -> Dict:
    family, score, label = RULES[event["event_type"]]
    return {**event, "family": family, "signal": label, "weight": score, "severity": severity(score)}


def score_cluster(events: List[Dict]) -> Dict:
    if not events:
        raise ValueError("Cannot score an empty event cluster")
    kinds = {e["event_type"] for e in events}
    strongest = max(RULES[e["event_type"]][1] for e in events)
    bonuses = []
    distinct_bonus = min(18, max(0, len(kinds) - 1) * 6)
    if distinct_bonus:
        bonuses.append((distinct_bonus, f"{len(kinds)} distinct related signal types"))
    failures = sum(e["event_type"] == "auth_failure" for e in events)
    if failures >= 4:
        bonuses.append((18, f"{failures} sign-in failures in one correlated window"))
    ordered = sorted(events, key=lambda e: utc_datetime(e["timestamp"]))
    signin_after_warning = any(
        e["event_type"] == "unusual_signin" and
        any(prior["event_type"] in ("auth_failure", "mfa_denied") for prior in ordered[:i])
        for i, e in enumerate(ordered)
    )
    if signin_after_warning:
        bonuses.append((14, "Unusual sign-in followed earlier identity warnings"))
    raw = strongest + sum(points for points, _ in bonuses)
    reasons = [{"points": strongest, "reason": "Highest predefined signal weight"}]
    reasons.extend({"points": points, "reason": why} for points, why in bonuses)
    if raw > 100:
        reasons.append({"points": 100 - raw, "reason": "Score capped at 100"})
    return {"score": min(100, raw), "severity": severity(min(100, raw)), "reasons": reasons}


def correlate(events: List[Dict]) -> List[Dict]:
    """Group known synthetic signals by asset, family, and <=45-minute adjacent gap."""
    groups = {}
    for event in sorted(events, key=lambda e: (utc_datetime(e["timestamp"]), e["id"])):
        if event["event_type"] not in RULES:
            continue
        family = RULES[event["event_type"]][0]
        if family == "benign":
            continue
        key = (event["asset"], family)
        clusters = groups.setdefault(key, [])
        if clusters:
            gap = (utc_datetime(event["timestamp"]) -
                   utc_datetime(clusters[-1][-1]["timestamp"])).total_seconds() / 60
        else:
            gap = WINDOW_MINUTES + 1
        if gap > WINDOW_MINUTES:
            clusters.append([])
        clusters[-1].append(event)
    incidents = []
    for (asset, family), clusters in groups.items():
        for group in clusters:
            scored = score_cluster(group)
            if scored["score"] < 20:
                continue
            identity = sha256((asset + "|" + family + "|" + group[0]["id"]).encode()).hexdigest()[:10].upper()
            incidents.append({
                "id": "INC-" + identity, "asset": asset, "family": family,
                "title": FAMILIES[family], "first_seen": group[0]["timestamp"],
                "last_seen": group[-1]["timestamp"], **scored,
                "event_ids": [e["id"] for e in group],
                "correlation": f"Same synthetic asset and event family; adjacent signals within {WINDOW_MINUTES} minutes.",
            })
    return sorted(incidents, key=lambda item: (item["last_seen"], item["score"]), reverse=True)
