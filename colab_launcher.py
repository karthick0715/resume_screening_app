"""Start / stop the app and a Cloudflare quick tunnel from Google Colab.

Usage inside Colab (see Run_in_Colab.ipynb):

    import colab_launcher as cl
    cl.start_app()          # starts the Flask app (waitress) on 127.0.0.1:5000
    cl.start_tunnel()       # prints a public https://<random>.trycloudflare.com URL
    cl.status()
    cl.stop_all()

The quick tunnel needs no Cloudflare account, token or credentials, so nothing
secret is stored in the notebook. The URL is random and changes every time.
Anyone who has the URL can reach the app, so set APP_PASSWORD first.
"""
from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", 5000))
CLOUDFLARED = Path("/usr/local/bin/cloudflared")
CLOUDFLARED_URL = ("https://github.com/cloudflare/cloudflared/releases/latest/download/"
                   "cloudflared-linux-amd64")
_procs: dict[str, subprocess.Popen] = {}
_log_dir = HERE / "data" / "logs"


def _healthy(timeout=1.5) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def start_app(wait_seconds: int = 90) -> None:
    """Start the web app in the background and wait until it answers."""
    if _healthy():
        print(f"App already running on port {PORT}.")
        return
    _log_dir.mkdir(parents=True, exist_ok=True)
    log = open(_log_dir / "server_stdout.log", "a", encoding="utf-8")
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": str(PORT)}
    _procs["app"] = subprocess.Popen([sys.executable, "app.py"], cwd=HERE, env=env,
                                     stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < wait_seconds:
        if _procs["app"].poll() is not None:
            raise RuntimeError("The app exited during start-up. See data/logs/server_stdout.log")
        if _healthy():
            print(f"App is running on http://127.0.0.1:{PORT}")
            return
        time.sleep(1)
    raise TimeoutError("The app did not start in time. See data/logs/server_stdout.log")


def _ensure_cloudflared() -> str:
    if CLOUDFLARED.exists():
        return str(CLOUDFLARED)
    if platform.machine() not in ("x86_64", "AMD64"):
        raise RuntimeError("Automatic cloudflared download supports x86_64 Linux (Colab) only.")
    print("Downloading cloudflared (official Cloudflare release)…")
    target = Path("/tmp/cloudflared")
    urllib.request.urlretrieve(CLOUDFLARED_URL, target)
    target.chmod(0o755)
    try:
        target.replace(CLOUDFLARED)
        return str(CLOUDFLARED)
    except OSError:
        return str(target)


def start_tunnel(wait_seconds: int = 60) -> str:
    """Open a Cloudflare quick tunnel to the app and return its public URL."""
    if not _healthy():
        raise RuntimeError("Start the app first with start_app().")
    if not os.environ.get("APP_PASSWORD"):
        print("WARNING: APP_PASSWORD is not set. Anyone with the URL can open the app "
              "and see uploaded resumes.")
    binary = _ensure_cloudflared()
    _log_dir.mkdir(parents=True, exist_ok=True)
    log_path = _log_dir / "cloudflared.log"
    log_path.write_text("")
    log = open(log_path, "a", encoding="utf-8")
    _procs["tunnel"] = subprocess.Popen(
        [binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
        stdout=log, stderr=subprocess.STDOUT)
    pattern = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
    t0 = time.time()
    while time.time() - t0 < wait_seconds:
        m = pattern.search(log_path.read_text(errors="ignore"))
        if m:
            url = m.group(0)
            print("\nPublic URL (share only with your recruiters):\n  " + url + "\n")
            print("It can take up to 30 seconds before the URL starts answering.")
            return url
        if _procs["tunnel"].poll() is not None:
            break
        time.sleep(1)
    raise RuntimeError("Could not open the tunnel. See data/logs/cloudflared.log")


def status() -> None:
    print("App:   ", "running" if _healthy() else "stopped")
    t = _procs.get("tunnel")
    print("Tunnel:", "running" if t and t.poll() is None else "stopped")


def stop_all() -> None:
    for name in ("tunnel", "app"):
        p = _procs.pop(name, None)
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
            print(f"Stopped {name}.")
    # also stop a server started by an earlier run of the notebook
    if _healthy():
        subprocess.run(["pkill", "-f", "python app.py"], check=False)
        subprocess.run(["pkill", "-f", "cloudflared tunnel"], check=False)
        print("Stopped leftover processes.")
