# SentinelDesk learning guide

## Start with the system

1. Open `sentineldesk/app.py`. Find the API routes; run the local app and use `/docs` to inspect GET and POST schemas. A frontend action calls an API rather than directly editing the database.
2. Read `fixtures.py` and generate a controlled scenario. Look at the timestamp, asset, family, signal and source fields. They are all synthetic.
3. Read `rules.py`. Identify the grouping key (asset + family), the adjacent-event time window, severity thresholds, and how strongest weight plus bonuses produce a bounded score. Explain why a routine event or single low-weight failure need not make a case.
4. Read `store.py`: connection, schema, parameterized SQL, persisted incidents and status history. Inspect a temporary database with a SQLite viewer; keep the live database untouched.
5. Read `copilot.py`: lexical retrieval, term scoring, selected evidence, source IDs, offline summary, optional provider and citations. RAG means retrieval supplies relevant context to a generative model. In evidence-only mode this is retrieval, not generation. No embedding model or vector database is implemented.
6. Read `static/app.js`: render metrics from server data, form handlers, error messages and safe HTML escaping. Study responsive grid and focus rules in `styles.css`.
7. Use the Evaluation lab once its feature is included: fixed expected outcomes create repeatable regression tests. This evaluates known fixtures, not real-world detection accuracy.

## Practice interview explanations

- **Why FastAPI?** Clear Python API routes and request validation; convenient local Swagger docs.
- **Why SQLite?** Lightweight and keyless setup for a single-user local demo; not positioned as a production multi-tenant store.
- **Why deterministic detection?** Transparent reasons, reproducible cases and testability. The project does not train a threat classifier.
- **Why retrieve first?** A selected runbook excerpt and incident records give reviewers traceable sources rather than unsupported free-form output.
- **What happens when the model fails?** Citation checks and an evidence-only fallback keep the demo usable. External use requires explicit opt-in.
- **What makes human review essential?** Status transitions are only local demo labels, and suggested review is not execution.

## Independent learning exercises

On a new branch, extend a benign synthetic fixture and its expected result, add a chart that queries existing case data, improve keyboard labels, or compare lexical retrieval to a small embedding index on synthetic runbooks. Write a test before each change. Do not add live monitoring or real security data to the demo.

Be ready to explain these files and demonstrate the offline workflow before describing the project in interviews.

## Local authentication

Read auth.py and the request middleware in app.py. Explain how a salt and slow PBKDF2 password derivation differ from storing a password, why opaque sessions are hashed at rest, expiration and logout revocation, and how a custom request header and CSRF token protect mutations. The account setup is single-user and local-only; never claim this is production-grade identity management.
