"""Controlled synthetic security scenarios. No live logs or external targets."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

SCENARIOS = {
    "identity": {
        "label": "Identity warning cluster", "asset": "DEMO-IAM-01", "actor": "demo-account-a",
        "events": [
            (0, "auth_failure", "Identity provider", "Sign-in failure reported by synthetic identity service."),
            (3, "auth_failure", "Identity provider", "Second synthetic sign-in failure."),
            (7, "auth_failure", "Identity provider", "Additional synthetic sign-in failure."),
            (10, "auth_failure", "Identity provider", "Repeated synthetic identity warning."),
            (13, "mfa_denied", "Identity provider", "Account owner declined a simulated MFA prompt."),
            (19, "unusual_signin", "Identity provider", "Synthetic unusual sign-in flagged for review."),
        ],
    },
    "endpoint": {
        "label": "Endpoint alert cluster", "asset": "DEMO-WS-04", "actor": "demo-endpoint",
        "events": [
            (0, "endpoint_detection", "Endpoint protection", "Synthetic endpoint detection reported."),
            (8, "quarantine_report", "Endpoint protection", "Simulated quarantine result recorded by the endpoint service."),
            (16, "integrity_alert", "Endpoint protection", "Synthetic integrity warning was raised for manual review."),
        ],
    },
    "data": {
        "label": "Data access review", "asset": "DEMO-DATA-02", "actor": "demo-account-b",
        "events": [
            (0, "data_access_anomaly", "Data monitoring", "Unusual access pattern flagged in synthetic records."),
            (9, "dlp_alert", "Data protection", "Synthetic data-policy alert requires analyst verification."),
        ],
    },
    "cloud": {
        "label": "Cloud access review", "asset": "DEMO-CLOUD-03", "actor": "demo-service",
        "events": [
            (0, "privilege_scope_change", "Cloud audit", "Synthetic access scope changed; review authorization and context."),
            (15, "policy_alert", "Cloud audit", "Simulated policy deviation reported by the control monitor."),
        ],
    },
    "email": {
        "label": "Suspicious email report", "asset": "DEMO-MAIL-01", "actor": "demo-mailbox",
        "events": [
            (0, "phishing_report", "Mail reporting", "A suspicious synthetic message was reported; no message body retained."),
            (8, "mail_blocked", "Mail gateway", "Mail gateway recorded a simulated block."),
        ],
    },
    "routine": {
        "label": "Routine service activity", "asset": "DEMO-SVC-01", "actor": "demo-service",
        "events": [
            (0, "service_health", "Service monitoring", "Synthetic service status is normal."),
            (9, "backup_completed", "Backup monitor", "Simulated backup completed successfully."),
        ],
    },
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def create_scenario(name: str, base: datetime = None, token: str = None, unique_asset: bool = True):
    scenario = SCENARIOS[name]
    token = token or uuid4().hex[:8]
    if base is None:
        base = now_utc() - timedelta(minutes=max(x[0] for x in scenario["events"]) + 1)
    asset = scenario["asset"] + ("-" + token[:4].upper() if unique_asset else "")
    return [
        {"id": f"EVT-{token}-{i+1}", "timestamp": iso(base + timedelta(minutes=offset)),
         "asset": asset, "actor": scenario["actor"], "event_type": event_type,
         "source": source, "message": message}
        for i, (offset, event_type, source, message) in enumerate(scenario["events"])
    ]


def initial_events(now: datetime = None):
    now = now or now_utc()
    plan = [("identity", 1, 0), ("endpoint", 3, 0), ("data", 7, 0),
            ("cloud", 5, 1), ("email", 4, 2), ("routine", 2, 0),
            ("routine", 8, 1), ("routine", 3, 3), ("routine", 2, 4),
            ("routine", 2, 5), ("routine", 2, 6)]
    events = []
    for i, (name, hour, day) in enumerate(plan):
        events.extend(create_scenario(name, now - timedelta(hours=hour, days=day),
                                    f"seed{i:02d}", unique_asset=False))
    return events
