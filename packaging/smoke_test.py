"""Start the packaged app through its start.bat and check that it really works."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

PORT = 8790
BASE = f"http://127.0.0.1:{PORT}"
COMMAND = [str(Path(sys.argv[1]).resolve()), "--no-browser", "--port", str(PORT)]

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workdir:
    proc = subprocess.Popen(
        COMMAND, cwd=workdir, stdin=subprocess.DEVNULL
    )
    try:
        for _ in range(60):
            try:
                health = requests.get(f"{BASE}/api/health", timeout=2).json()
                break
            except requests.RequestException:
                if proc.poll() is not None:
                    raise SystemExit(f"app exited early with code {proc.returncode}")
                time.sleep(1)
        else:
            raise SystemExit("app did not answer within 60 seconds")
        assert health["app"] == "piano-midi-humanizer", health

        for path in ("/", "/app.js", "/styles.css"):
            resp = requests.get(BASE + path, timeout=10)
            assert resp.status_code == 200 and len(resp.content) > 1000, path

        sample = requests.get(f"{BASE}/api/sample", timeout=30).json()
        result = requests.post(
            f"{BASE}/api/humanize",
            json={
                "filename": "test.mid",
                "midi_base64": sample["original_midi_base64"],
                "options": {"preset_id": "pop_ballad"},
                "use_ai": False,
            },
            timeout=30,
        )
        assert result.status_code == 200, result.text
        velocities = {n["new_velocity"] for n in result.json()["notes"]}
        assert len(velocities) > 5, velocities

        second = subprocess.run(
            COMMAND, cwd=workdir, stdin=subprocess.DEVNULL, timeout=60
        )
        assert second.returncode == 0, "second launch should notice the running app"
        print("Packaged app works:", health)
    finally:
        if sys.platform == "win32":
            # start.bat runs Python as a child process; end both
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], check=False)
        else:
            proc.terminate()
