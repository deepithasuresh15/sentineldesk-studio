# SentinelDesk — Incident Response Studio

A defensive, synthetic security-operations portfolio application using Python, FastAPI, SQLite and a local responsive dashboard.

**No live monitoring, network scanning, offensive functionality, or automated remediation.** This is a synthetic-data training and portfolio demonstration. All case status changes are local labels only.

## Run locally

Use Python 3.9+ (a supported 3.11+ release is recommended).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn sentineldesk.app:create_app --factory --host 127.0.0.1 --port 8100
```

On Linux/macOS use `.venv/bin/python` instead of the Windows virtual-environment executable. Open **http://localhost:8100**. On Windows, after installing dependencies, double-click `Open-SentinelDesk-in-Chrome.cmd` to start and open the local demo.

## Features

- Controlled synthetic event scenarios with explainable deterministic severity and asset/family/time-window correlation.
- SQLite-backed incident history, event search, case status filters, dashboard metrics and charts.
- Evidence-first runbook retrieval with cited summaries and manual human-review suggestions.
- Optional explicitly configured local or compatible model summary; no API key needed by default. The model cannot take action.
- Local-only demo; never enter real security records, credentials or confidential data.

The rule-based scoring is for illustration, not a validated threat-detection model. The default copilot is deterministic retrieval-only. Real-world incident response requires qualified, authorized security teams and production-grade controls.
