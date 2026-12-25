# SentinelDesk — Incident Response Studio

A defensive, AI-assisted security operations portfolio project. Investigate simulated incidents, understand rule-based severity, retrieve relevant evidence, and review recommendations without performing real-world actions.

![SentinelDesk dashboard showing demo incident metrics and severity charts](docs/preview/overview.png)

![Custom local sign-in screen with soft lavender, white and muted pink theme](docs/preview/login.png)

## What it does

- **SOC overview:** data-driven KPIs, severity distribution, seven-day event chart, source breakdown and incident queue.
- **Explainable correlation:** same asset and event family grouped in a 45-minute window; deterministic score with visible reasons.
- **Case workspace:** incident chronology, severity, manual status transitions and persisted synthetic analyst notes.
- **Cited copilot:** lexical retrieval over curated runbooks plus event evidence; offline brief works without a model or API key.
- **Optional AI:** explicitly enabled local Ollama or compatible chat API summary grounded in selected synthetic evidence. Model-generated citations are checked; failure falls back to evidence-only.
- **Evaluation lab:** predefined known synthetic positive/negative fixtures, expected vs actual severity and retrieval relevance (available with the evaluation feature).
- **Local account:** first-run display name and user-chosen password, salted PBKDF2-SHA256 hashing, expiring opaque sessions hashed at rest, HttpOnly/SameSite cookies, session revocation and authenticated API access.
- **Responsive interface:** keyboard navigation, visible focus, accessible labels, reduced-motion and high-contrast support.

![Incident detail with a rule-based score, activity timeline and cited brief](docs/preview/incident-detail.png)

## Architecture

```mermaid
flowchart LR
    A[Synthetic scenarios] --> B[Deterministic correlation]
    B --> C[(SQLite)]
    C --> D[FastAPI]
    E[Curated runbooks] --> F[Lexical retrieval]
    C --> F
    F --> G[Cited offline brief]
    F --> H[Optional configured LLM]
    H --> I[Citation checks]
    I --> G
    G --> D
    D --> J[Responsive browser workspace]
```

Python, FastAPI, Pydantic, SQL/SQLite, HTML, CSS and JavaScript. API docs at `/docs`; the web UI uses the same local REST API. No frontend build or API key required.

## Run locally

Use a supported Python 3.11+ installation; verified on the development laptop with Python 3.9.0. Clone or extract the project and run from its root.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn sentineldesk.app:create_app --factory --host 127.0.0.1 --port 8100
```

**macOS/Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn sentineldesk.app:create_app --factory --host 127.0.0.1 --port 8100
```

Open <http://localhost:8100>. On Windows, after setup, double-click `Open-SentinelDesk-in-Chrome.cmd` or choose the corresponding VS Code task to start and open Chrome directly. `Start-SentinelDesk.cmd` starts the server in a terminal. Local SQLite records are initialized from synthetic fixtures and persist in ignored `data/`.

### Try the demo

1. On first opening, choose a display name and a unique password (minimum 12 characters). Do not reuse another account password. No default password or email is required.
2. Review the dashboard's five initial cases and 27 synthetic events.
3. Open an incident. Review the risk score's reasons and chronology.
4. Ask for a cited brief and expand its source cards. This uses offline lexical retrieval by default.
5. Update the case to investigating; add a synthetic review note.
6. Load another controlled scenario, then search the event explorer.
7. Run the Evaluation lab (when evaluation feature is included) to see known-case regression results.

## Optional model configuration

The `.env.example` documents environment variables (the program reads process environment, not the example file). Leave `SENTINEL_AI_MODE=evidence` for the fully offline default. To use an existing local Ollama service, set `SENTINEL_AI_MODE=ollama`, `SENTINEL_MODEL` and `SENTINEL_MODEL_URL=http://127.0.0.1:11434` before starting the server. No model is downloaded automatically. For a remote OpenAI-compatible API, use HTTPS, the configured provider/model, private environment key and explicit `SENTINEL_ALLOW_REMOTE_AI=true`. Then opt into model synthesis in the case workspace. Selected synthetic event/runbook evidence is sent to that provider; free-text focus and notes are excluded. Never enter sensitive records or credentials. The remote/local provider integration is tested with mocks, not a live paid model.

## Verification

With the evaluation feature merged:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

Browser smoke tests require Node, Chrome and Playwright Core; run against a newly initialized *separate* temporary SQLite database, not the live demo. Set `SENTINEL_TEST_MODE=true`, `SENTINELDESK_DB` to a new temporary path, and launch the app on port 8111. In another terminal use `npm install`, set `SENTINEL_TEST_URL=http://127.0.0.1:8111`, set `CHROMIUM_PATH` to your installed Chrome executable, then `npm run test:ui`. The test refuses to mutate the live port. Desktop and mobile workflows cover setup, sign-in, dashboard, manual state, filters, scenarios, runbooks, evaluation, profile, sign-out and sign-in again. Seventeen automated Python tests cover normal workflows, invalid/expired sessions, password and token storage, invalid cross-origin/CSRF mutations, and lockout.

The Dockerfile is an optional starting point; Docker was unavailable on the development laptop, so the container was not verified. For local only, bind any published container port to loopback. SQLite is implemented; PostgreSQL is a potential extension, not part of this release.

## Scope and safety

All data is synthetic. This is not a SIEM, real threat detector, endpoint agent, production SOC, or automated response tool. There is no network scanner, attack functionality, live log ingestion, account integration, or real-world remediation. Scoring is deterministic and illustrative, **not** ML accuracy or threat probability. The evidence-only mode is retrieval, not LLM generation. The browser demo has one local account and must stay local. Access uses 600,000-round salted PBKDF2-SHA256, random 8-hour sessions stored as hashes, HttpOnly/SameSite=Strict cookies, same-origin custom request headers, CSRF tokens for authenticated mutations, and a temporary login cooldown after repeated failures. HTTP loopback is not HTTPS; the Secure cookie flag is used only on HTTPS. Setup creates the single account once. There is no self-service password reset, email verification, multi-user authorization or production identity provider; keep a private backup of your local database and do not expose the server. Production use would require authorized telemetry, authentication/roles, secure data handling, validated rules, monitoring and qualified human review.

See [LEARN.md](LEARN.md) for a guided project walkthrough.

## Project attribution

Portfolio project for Deepitha Suresh, created with AI-assisted software engineering. Designed to support hands-on learning, testing, review and extension; no claim of unsupported production or independent authorship.
