"""Run the browser smoke test against a disposable local SentinelDesk server.

Never use the live demo database or port. No model provider calls or real records.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def isolated_port():
    for _ in range(8):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if port != 8100:
            return port
    raise RuntimeError("Could not obtain an isolated browser-test port")


def isolated_environment(database, port):
    # Do not inherit a user's configured LLM provider or live database.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("SENTINEL_") and k != "SENTINELDESK_DB"}
    env.update(
        SENTINELDESK_DB=str(database),
        SENTINEL_TEST_MODE="true",
        SENTINEL_AI_MODE="evidence",
        SENTINEL_TEST_URL=f"http://127.0.0.1:{port}",
    )
    return env


def wait_for_health(process, url, timeout=35):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Isolated API server exited before readiness")
        try:
            with urlopen(url + "/api/health", timeout=1) as response:
                status = json.load(response)
            if (status.get("app") == "SentinelDesk" and status.get("ok") is True
                    and status.get("test_mode") is True and status.get("synthetic") is True
                    and process.poll() is None):
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.15)
    raise RuntimeError("Isolated synthetic API did not become ready")


def reap(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Windows venv executables may spawn the real Python interpreter as a child.
        # Terminating only the wrapper can leave Uvicorn holding the test DB/log.
        # Target exactly the process tree we created, never an application port or
        # a generic Python process name.
        result = subprocess.run(
            ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=12,
        )
        if result.returncode != 0 and process.poll() is None:
            raise RuntimeError("Could not stop the owned Windows test process tree")
        process.wait(timeout=8)
        return
    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for the browser smoke test")
    with tempfile.TemporaryDirectory(prefix="sentineldesk-browser-") as temp:
        temp = Path(temp)
        port = isolated_port()
        env = isolated_environment(temp / "isolated.sqlite", port)
        log = temp / "server.log"
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "sentineldesk.app:create_app",
                 "--factory", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT,
            )
            try:
                wait_for_health(process, env["SENTINEL_TEST_URL"])
                subprocess.run(
                    [node, "tests/ui-smoke.mjs"], cwd=ROOT, env=env,
                    check=True, timeout=180,
                )

            except BaseException:
                output.flush()
                if log.exists():
                    print(log.read_text(encoding="utf-8", errors="replace")[-5000:],
                          file=sys.stderr)
                raise
            finally:
                reap(process)
        print("Disposable synthetic browser workspace passed; live demo untouched.")


if __name__ == "__main__":
    main()
