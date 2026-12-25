"""Local single-account authentication for the synthetic demo."""
import hashlib
import hmac
import secrets
import time
from fastapi import HTTPException

COOKIE = "sentineldesk_session"
TTL = 8 * 60 * 60
ITERATIONS = 600_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS local_account (
 id INTEGER PRIMARY KEY CHECK(id=1), display_name TEXT NOT NULL,
 salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at INTEGER NOT NULL,
 failed_attempts INTEGER NOT NULL DEFAULT 0, blocked_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS local_sessions (
 token_hash TEXT PRIMARY KEY, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL
);
"""


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS).hex()


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def csrf_token(token):
    return hashlib.sha256(("sentinel-csrf:"+token).encode("utf-8")).hexdigest()


class Auth:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.executescript(SCHEMA)

    def create_token(self, db):
        now = int(time.time())
        db.execute("DELETE FROM local_sessions WHERE expires_at<=?", (now,))
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO local_sessions VALUES(?,?,?)", (token_hash(token), now, now+TTL))
        return token

    def setup(self, name, password):
        name = name.strip()
        if len(name) < 2 or len(name) > 60 or any(not c.isprintable() for c in name):
            raise HTTPException(422, "Enter a display name of 2 to 60 printable characters.")
        if len(password) < 12 or len(password) > 128 or not password.strip():
            raise HTTPException(422, "Choose a password of 12 to 128 characters.")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM local_account").fetchone():
                raise HTTPException(409, "A local account already exists. Sign in instead.")
            salt = secrets.token_hex(16)
            db.execute("INSERT INTO local_account(id,display_name,salt,password_hash,created_at) VALUES(1,?,?,?,?)",
                       (name, salt, derive(password,salt), int(time.time())))
            return self.create_token(db)

    def login(self, name, password):
        now = int(time.time())
        error = None
        token = None
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT * FROM local_account WHERE id=1").fetchone()
            if not record:
                error = HTTPException(401, "Create a local account first.")
            elif record["blocked_until"] > now:
                error = HTTPException(429, "Too many attempts. Try again in one minute.")
            else:
                matches = hmac.compare_digest(derive(password,record["salt"]),record["password_hash"])
                if not matches or name.strip().casefold() != record["display_name"].casefold():
                    failures = record["failed_attempts"]+1 if not record["blocked_until"] else 1
                    db.execute("UPDATE local_account SET failed_attempts=?,blocked_until=? WHERE id=1",
                               (failures, now+60 if failures>=5 else 0))
                    error = HTTPException(401, "Name or password is incorrect.")
                else:
                    db.execute("UPDATE local_account SET failed_attempts=0,blocked_until=0 WHERE id=1")
                    token = self.create_token(db)
        if error:
            raise error
        return token

    def state(self, token=None):
        with self.store.connect() as db:
            account = db.execute("SELECT display_name,created_at FROM local_account WHERE id=1").fetchone()
            status = {"configured": bool(account), "authenticated": False}
            if not token or len(token)>128 or not account:
                return status
            session = db.execute("SELECT expires_at FROM local_sessions WHERE token_hash=? AND expires_at>?",
                                 (token_hash(token),int(time.time()))).fetchone()
            if session:
                status.update(authenticated=True, display_name=account["display_name"],
                              created_at=account["created_at"], expires_at=session["expires_at"],
                              csrf=csrf_token(token))
            return status

    def revoke(self, token):
        if token:
            with self.store.connect() as db:
                db.execute("DELETE FROM local_sessions WHERE token_hash=?", (token_hash(token),))
