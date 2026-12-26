"""Install (first time only) and start StudyMate with one command. Standard library only.

python run.py          your own data (data/studymate.db)
python run.py --demo   a separate database with a made-up student and ready content
python run.py --setup  install only, start nothing
"""

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
FRONTEND = ROOT / "frontend"
API, WEB = "http://localhost:8000/api/v1/health", "http://localhost:5173"


def step(text: str) -> None:
    print(f"\n==> {text}", flush=True)


def setup() -> None:
    """Create the Python environment, .env and the frontend packages."""
    if sys.version_info < (3, 12):  # noqa: UP036 - run by any installed Python
        sys.exit(f"Python 3.12 or newer is needed; this is {sys.version.split()[0]}.")
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("Node.js 20 or newer is needed (https://nodejs.org). Then open a new terminal.")
    marker, wanted = VENV / "installed.txt", (ROOT / "requirements.txt").read_text("utf-8")
    if not PYTHON.exists():
        step("Creating the Python environment (.venv)")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    if not marker.exists() or marker.read_text("utf-8") != wanted:
        step("Installing the Python packages (a few minutes the first time)")
        pip = [str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
        subprocess.run([*pip, "-r", "requirements.txt"], cwd=ROOT, check=True)
        marker.write_text(wanted, "utf-8")
    if not (ROOT / ".env").exists():
        step("Creating .env from .env.example, with its own random SECRET_KEY")
        text = (ROOT / ".env.example").read_text("utf-8")
        text = text.replace("SECRET_KEY=change-me", f"SECRET_KEY={secrets.token_urlsafe(48)}", 1)
        (ROOT / ".env").write_text(text, "utf-8")
    if not (FRONTEND / "node_modules").exists():
        step("Installing the frontend packages")
        subprocess.run([npm, "ci", "--no-fund", "--no-audit"], cwd=FRONTEND, check=True)


def in_use(port: int) -> bool:
    """True when something on this computer already answers on `port` (IPv4 or IPv6)."""
    try:
        socket.create_connection(("localhost", port), timeout=1).close()
    except OSError:
        return False
    return True


def wait_for(url: str, process: subprocess.Popen, seconds: int = 60) -> None:
    """Return when `url` answers; stop with a clear message when it never does."""
    for _ in range(seconds * 2):
        if process.poll() is not None:
            sys.exit(f"{url} did not start. Read the message above.")
        try:
            urllib.request.urlopen(url, timeout=2).close()
            return
        except OSError:
            time.sleep(0.5)
    sys.exit(f"{url} did not answer within {seconds} seconds.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install and start StudyMate.")
    parser.add_argument("--demo", action="store_true", help="use the demo account and database")
    parser.add_argument("--setup", action="store_true", help="install only")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    options = parser.parse_args()
    setup()
    if options.setup:
        return step("Installed. Start the app with: python run.py")
    for port in (8000, 5173):
        if in_use(port):
            sys.exit(f"Port {port} is already in use. Close the other copy of StudyMate first.")
    env = dict(os.environ)
    if options.demo:
        env |= {"DATABASE_URL": "sqlite:///data/demo.db", "UPLOAD_DIR": "data/demo_uploads"}
        step("Preparing the demo account")
        subprocess.run([str(PYTHON), "-m", "demo.seed_demo"], cwd=ROOT, env=env, check=True)
    running: list[subprocess.Popen] = []
    try:
        step("Starting the backend (port 8000) and the web page (port 5173)")
        server = [str(PYTHON), "-m", "uvicorn", "src.main:app", "--log-level", "warning"]
        running.append(subprocess.Popen(server, cwd=ROOT, env=env))
        wait_for(API, running[-1])
        node = shutil.which("node") or "node"
        vite = [node, "node_modules/vite/bin/vite.js", "--strictPort", "--logLevel", "warn"]
        running.append(subprocess.Popen(vite, cwd=FRONTEND, env=env))
        wait_for(WEB, running[-1])
        step(f"StudyMate is ready: {WEB}   (press Ctrl+C here to stop)")
        if not options.no_browser:
            webbrowser.open(WEB)
        while all(process.poll() is None for process in running):
            time.sleep(1)
        print("One part stopped, so StudyMate is closing.")
    except KeyboardInterrupt:
        print("\nStopping StudyMate.")
    finally:
        for process in running:
            if process.poll() is None:
                process.terminate()
                process.wait(10)


if __name__ == "__main__":
    main()
