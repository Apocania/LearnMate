"""Run course-center and learning-progress browser checks with real HTTP and an isolated SQLite database.

Requires API requirements, Node, a built web app, and Playwright/Chromium.
No request is sent to the project's configured business database.
"""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def port():
  with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    return sock.getsockname()[1]


def wait_ready(url, process):
  deadline = time.monotonic() + 30
  while time.monotonic() < deadline:
    if process.poll() is not None:
      raise RuntimeError("Browser test server exited before becoming ready")
    try:
      with urlopen(url, timeout=1) as response:
        if response.status == 200:
          return
    except (URLError, TimeoutError):
      pass
    time.sleep(0.2)
  raise TimeoutError("Browser test server did not become ready")


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--web-root", type=Path, default=ROOT, help="Repository root containing the built web app and node_modules")
  args = parser.parse_args()
  with tempfile.TemporaryDirectory(prefix="learnmate-browser-") as directory:
    env = {**os.environ, "APP_ENV": "test", "DATABASE_URL": f"sqlite:///{directory}/fixture.sqlite",
      "PYTHONPATH": str(ROOT / "apps/api")}
    subprocess.run([sys.executable, str(ROOT / "apps/api/scripts/seed_browser_fixture.py")], env=env, check=True)
    api_port, web_port = port(), port()
    while web_port == api_port:
      web_port = port()
    processes = []
    try:
      processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
        "--port", str(api_port), "--log-level", "warning", "--no-access-log"], cwd=ROOT / "apps/api", env=env))
      processes.append(subprocess.Popen(["node", str(args.web_root / "node_modules/vite/bin/vite.js"), "preview",
        "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"], cwd=args.web_root / "apps/web", env=env))
      env["LEARNMATE_WEB_URL"] = f"http://127.0.0.1:{web_port}"
      env["LEARNMATE_API_URL"] = f"http://127.0.0.1:{api_port}"
      wait_ready(env["LEARNMATE_API_URL"] + "/api/ready", processes[0])
      wait_ready(env["LEARNMATE_WEB_URL"], processes[1])
      for scenario in ("course-center.mjs", "learning-progress.mjs"):
        subprocess.run(["node", str(ROOT / "apps/web/tests/browser" / scenario)], env=env, check=True)
    finally:
      for process in processes:
        process.terminate()
      for process in processes:
        try:
          process.wait(timeout=5)
        except subprocess.TimeoutExpired:
          process.kill()
          process.wait()


if __name__ == "__main__":
  main()
