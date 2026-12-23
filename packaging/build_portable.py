"""Build a Windows folder that runs with the official, signed Python from python.org.

There is no home-made exe in it: antivirus programs often block those by mistake.
Run on Windows with the same Python version that should be shipped.
"""

import io
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "PianoMidiHumanizer"


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    app_dir, python_dir = OUT / "app", OUT / "python"
    app_dir.mkdir(parents=True)

    version = platform.python_version()
    url = f"https://www.python.org/ftp/python/{version}/python-{version}-embed-amd64.zip"
    with urllib.request.urlopen(url, timeout=60) as resp:
        zipfile.ZipFile(io.BytesIO(resp.read())).extractall(python_dir)

    # The ._pth file is the complete module search path of the embedded Python
    pth = next(python_dir.glob("python*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\n..\\app\n..\\app\\lib\n", encoding="utf-8")

    shutil.copy(ROOT / "app.py", app_dir)
    ignore = shutil.ignore_patterns("__pycache__")
    for name in ("humanizer", "static"):
        shutil.copytree(ROOT / name, app_dir / name, ignore=ignore)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-compile", "--only-binary=:all:",
         "-r", str(ROOT / "requirements.txt"), "-t", str(app_dir / "lib")],
        check=True,
    )
    shutil.rmtree(app_dir / "lib" / "bin", ignore_errors=True)
    shutil.copy(ROOT / "packaging" / "start.bat", OUT)
    shutil.copy(ROOT / "LICENSE", OUT / "LICENSE.txt")
    print("Built", OUT)


if __name__ == "__main__":
    main()
