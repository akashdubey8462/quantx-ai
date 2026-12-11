"""Start the compiled QuantX frontend and FastAPI backend on this computer."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
BUILD = ROOT / "frontend" / "build"
HOST = "127.0.0.1"
URL = "http://127.0.0.1:3000"


def prepare_python():
    env = ROOT / ".venv"
    exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        print("Creating a Python environment for QuantX...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
    requirement = BACKEND / "requirements.txt"
    fingerprint = hashlib.sha256(requirement.read_bytes()).hexdigest()
    marker = env / ".quantx-installed"
    if not marker.exists() or marker.read_text().strip() != fingerprint:
        print("Installing QuantX dependencies. The first launch needs internet and may take several minutes.", flush=True)
        subprocess.run([str(exe), "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", str(requirement)], check=True)
        marker.write_text(fingerprint)
    return exe


def announce_when_ready(server, stop, open_browser):
    local = build_opener(ProxyHandler({}))
    health = "http://127.0.0.1:8000/api/v1/health/"
    deadline = time.monotonic() + 90
    while not stop.is_set() and time.monotonic() < deadline:
        try:
            with local.open(health, timeout=1) as r:
                status = json.load(r)
            with local.open(URL, timeout=1) as r:
                ready = r.status == 200 and b"QuantX" in r.read(16384)
            if ready and status.get("database") == "connected":
                print(f"QuantX is ready at {URL}. Keep this window open. Press Ctrl+C to stop.", flush=True)
                if open_browser:
                    webbrowser.open(URL)
                return
        except (OSError, ValueError):
            pass
        stop.wait(0.4)
    if not stop.is_set():
        print("QuantX did not finish starting within 90 seconds. Check the messages above.", flush=True)
        server.should_exit = True


def serve(open_browser):
    import uvicorn

    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    handler = partial(SimpleHTTPRequestHandler, directory=str(BUILD))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as api_socket:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            api_socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            api_socket.bind((HOST, 8000))
        except OSError as exc:
            raise RuntimeError(f"Could not open API port 8000. Check for an older running server. {exc}") from exc
        try:
            frontend = ThreadingHTTPServer((HOST, 3000), handler)
        except OSError as exc:
            raise RuntimeError(f"Could not open dashboard port 3000. Check for an older running server. {exc}") from exc
        with frontend:
            server = uvicorn.Server(uvicorn.Config("app.main:app", host=HOST, port=8000))
            stop = threading.Event()
            worker = threading.Thread(target=frontend.serve_forever, daemon=True)
            worker.start()
            checker = threading.Thread(target=announce_when_ready, args=(server, stop, open_browser), daemon=True)
            checker.start()
            try:
                server.run(sockets=[api_socket])
            finally:
                stop.set()
                frontend.shutdown()
                worker.join()
            return 0 if server.started else 1


def main():
    if sys.version_info < (3, 11):
        raise RuntimeError("QuantX needs Python 3.11 or newer.")
    if not (BUILD / "index.html").is_file() or not (BACKEND / "requirements.txt").is_file():
        raise RuntimeError("Extract the entire ZIP first, then run Start QuantX from the extracted QuantX folder.")
    if "--serve" in sys.argv:
        return serve("--no-browser" not in sys.argv)
    python = prepare_python()
    return subprocess.call([str(python), str(Path(__file__).resolve()), "--serve", *sys.argv[1:]])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"QuantX startup failed: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
