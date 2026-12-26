"""Runs the real backend from a private copy, so its database and storage never touch the real ones.

    python eval/serve.py --port 8972      (used by the live browser test; deletes everything on exit)
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "Backend"
CODE = ("main.py", "core", "db", "routes")


def copy_code(workdir: Path) -> Path:
    app = workdir / "app"
    app.mkdir(parents=True)
    for name in CODE:
        source = BACKEND / name
        if source.is_dir():
            shutil.copytree(source, app / name, ignore=shutil.ignore_patterns("__pycache__", "*.db*"))
        else:
            shutil.copy(source, app / name)
    (app / "storage").mkdir()
    return app


def environment(workdir: Path) -> dict:
    """The developer's own settings, except everything that could touch real data."""
    from dotenv import dotenv_values

    env = {**{k: v for k, v in dotenv_values(BACKEND / ".env").items() if v}, **os.environ}
    env.update(
        APP_ENV="development",
        DATABASE_URL=f"sqlite+aiosqlite:///{workdir}/library.db",
        VECTOR_BACKEND="local",
        PINECONE_API_KEY="",
        JWT_SECRET_KEY="evaluation-only-secret-key-0123456789-abcdef",
        STORAGE_DIR=str(workdir / "app" / "storage"),
        FIGURES_DIR=str(workdir / "app" / "storage" / "figures"),
        CORS_ORIGINS="http://localhost:3001",
        # Raised for these runs only; tests/test_api.py proves the default limits.
        RATE_LIMIT_ASK="10000/60",
        RATE_LIMIT_UPLOAD="10000/60",
        RATE_LIMIT_LOGIN="10000/60",
        RATE_LIMIT_REGISTER="10000/60",
        HF_HUB_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUNBUFFERED="1",
    )
    env.setdefault("GROQ_API_KEY", "")
    return env


def start(workdir: Path, port: int, log=None) -> subprocess.Popen:
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=workdir / "app", env=environment(workdir), stdout=log, stderr=subprocess.STDOUT if log else None)
    deadline = time.time() + 180
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"The backend stopped with exit code {process.returncode}.")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
            return process
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    process.kill()
    raise RuntimeError("The backend did not answer /health within 180 seconds.")


def stop(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(15)
    except subprocess.TimeoutExpired:
        process.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8972)
    port = parser.parse_args().port
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    workdir = Path(__file__).resolve().parent / ".live"
    shutil.rmtree(workdir, ignore_errors=True)  # Playwright may kill this script before it can tidy up
    copy_code(workdir)
    process = start(workdir, port)
    try:
        process.wait()
    finally:
        stop(process)
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
