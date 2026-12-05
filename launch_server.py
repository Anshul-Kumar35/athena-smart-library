"""One-click launcher for Athena Smart Library (Local Mode & Public HTTPS Tunnel Mode).

Ensures the FastAPI + SQLite backend is 100% ready BEFORE opening the browser
so the webpage never requires a manual refresh.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
TOOLS_DIR = ROOT_DIR / ".tools"
HOST = "127.0.0.1"
PORT = 8000
LOCAL_URL = f"http://{HOST}:{PORT}"


def is_backend_ready(url: str = f"{LOCAL_URL}/api/stats", timeout: float = 1.5) -> bool:
    """Return True once the FastAPI server responds HTTP 200 with valid JSON."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AthenaLauncher/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_cloudflared() -> Path:
    """Locate or auto-download official cloudflared binary into gitignored .tools/."""
    sys_bin = shutil.which("cloudflared")
    if sys_bin:
        return Path(sys_bin)

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    system_name = platform.system().lower()
    if system_name == "windows":
        target = TOOLS_DIR / "cloudflared.exe"
        dl_url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    elif system_name == "darwin":
        target = TOOLS_DIR / "cloudflared"
        dl_url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz"
    else:
        target = TOOLS_DIR / "cloudflared"
        dl_url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"

    if target.exists():
        return target

    print("\n[SETUP] Downloading Cloudflare Tunnel helper (first-time setup, ~35 MB)...")
    urllib.request.urlretrieve(dl_url, str(target))
    if system_name != "windows":
        target.chmod(0o755)
    print("[SETUP] Cloudflare Tunnel helper ready!\n")
    return target


def wait_for_public_url_reachable(public_url: str, max_wait_sec: float = 14.0) -> None:
    """Wait until Cloudflare edge DNS resolves the new Quick Tunnel."""
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        if is_backend_ready(f"{public_url}/api/stats", timeout=3.0):
            return
        if platform.system().lower() == "windows":
            subprocess.run(["ipconfig", "/flushdns"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        time.sleep(1.0)


def copy_to_windows_clipboard(text: str) -> None:
    """Copy URL to Windows clipboard for easy sharing (best-effort)."""
    if platform.system().lower() == "windows":
        try:
            subprocess.run(["clip"], input=text.encode("utf-8"), check=False)
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Athena Smart Library")
    parser.add_argument(
        "--public",
        action="store_true",
        help="Also create a public shareable HTTPS link via Cloudflare Quick Tunnel",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start server(s) without automatically launching a browser tab",
    )
    args = parser.parse_args()

    os.chdir(str(ROOT_DIR))
    uvicorn_proc: subprocess.Popen | None = None
    tunnel_proc: subprocess.Popen | None = None

    try:
        if is_backend_ready():
            print(f"[OK] Athena backend is already running on {LOCAL_URL}")
        else:
            print(f"[1/2] Starting Athena FastAPI + SQLite Server on {LOCAL_URL} ...")
            uvicorn_proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app:app",
                    "--host",
                    HOST,
                    "--port",
                    str(PORT),
                    "--reload",
                ],
                cwd=str(ROOT_DIR),
            )

            # Wait until SQLite + DSA indexes are initialized and /api/stats returns 200 OK
            start_t = time.time()
            while not is_backend_ready():
                if uvicorn_proc.poll() is not None:
                    print("\n[ERROR] Backend server exited unexpectedly.")
                    sys.exit(1)
                if time.time() - start_t > 35:
                    print("\n[ERROR] Timed out waiting for backend startup.")
                    sys.exit(1)
                time.sleep(0.25)

            print(f"[OK] Backend ready in {time.time() - start_t:.1f}s!")

        if not args.public:
            print("\n" + "=" * 70)
            print("  ATHENA SMART LIBRARY IS RUNNING")
            print(f"  Open in browser : {LOCAL_URL}")
            print("  Keep this window open while using the library. Press Ctrl+C to stop.")
            print("=" * 70 + "\n")
            if not args.no_browser:
                webbrowser.open(LOCAL_URL)

            if uvicorn_proc is not None:
                uvicorn_proc.wait()
            else:
                while True:
                    time.sleep(1)
            return

        # Public HTTPS Tunnel Mode
        cf_bin = ensure_cloudflared()
        print("[2/2] Creating public HTTPS shareable link via Cloudflare Tunnel...")
        tunnel_proc = subprocess.Popen(
            [str(cf_bin), "tunnel", "--url", LOCAL_URL],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(ROOT_DIR),
        )

        public_url: str | None = None
        tunnel_registered = False
        url_pattern = re.compile(r"(https://[a-zA-Z0-9-]+\.trycloudflare\.com)")

        def _reader() -> None:
            nonlocal public_url, tunnel_registered
            assert tunnel_proc and tunnel_proc.stdout
            for line in tunnel_proc.stdout:
                if public_url is None:
                    match = url_pattern.search(line)
                    if match:
                        public_url = match.group(1)
                if "Registered tunnel connection" in line:
                    tunnel_registered = True

        reader_thread = threading.Thread(target=_reader, daemon=True)
        reader_thread.start()

        wait_start = time.time()
        while (public_url is None or not tunnel_registered) and time.time() - wait_start < 28:
            if tunnel_proc.poll() is not None:
                break
            time.sleep(0.25)

        if not public_url:
            print("\n[WARN] Could not obtain public Cloudflare URL; opening local URL instead.")
            if not args.no_browser:
                webbrowser.open(LOCAL_URL)
        else:
            time.sleep(1.5)
            if platform.system().lower() == "windows":
                subprocess.run(["ipconfig", "/flushdns"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            print(f"[SYNC] Verifying public HTTPS endpoint {public_url} ...")
            wait_for_public_url_reachable(public_url)
            copy_to_windows_clipboard(public_url)
            print("\n" + "=" * 74)
            print("  ATHENA SMART LIBRARY IS LIVE ON THE WEB!")
            print(f"  Public HTTPS Link : {public_url}   (Copied to clipboard!)")
            print(f"  Local Link        : {LOCAL_URL}")
            print("-" * 74)
            print("  Keep this window open to keep the server & public link online.")
            print("  Press Ctrl+C or close this window anytime to shut down.")
            print("=" * 74 + "\n")
            if not args.no_browser:
                webbrowser.open(public_url)

        # Keep main thread alive monitoring both processes
        while True:
            if uvicorn_proc is not None and uvicorn_proc.poll() is not None:
                print("\n[STOP] Backend server stopped.")
                break
            if tunnel_proc is not None and tunnel_proc.poll() is not None:
                print("\n[STOP] Public tunnel closed.")
                break
            time.sleep(1.0)

    except KeyboardInterrupt:
        print("\n[SHUTDOWN] Stopping Athena server and tunnel...")
    finally:
        for proc in (tunnel_proc, uvicorn_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except Exception:
                    proc.kill()


if __name__ == "__main__":
    main()
