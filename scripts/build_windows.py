"""Build the portable Windows folder and ZIP (run on Windows with PyInstaller)."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from gobang_studio import __version__


def main():
    if os.name != "nt":
        raise SystemExit("Build the Windows executable on Windows.")
    root = Path(__file__).resolve().parents[1]
    output = root / "dist"
    output.mkdir(exist_ok=True)
    name = f"Gobang-Studio-{__version__}-windows-x64"
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        stage = Path(temporary)
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "GobangStudio",
            "--paths", str(root), "--add-data", f"{root / 'gobang_studio' / 'web'}:gobang_studio/web",
            "--distpath", str(stage / "app"), "--workpath", str(stage / "work"),
            "--specpath", str(stage), str(root / "scripts" / "desktop.py"),
        ], cwd=root, check=True)
        app = stage / "app" / "GobangStudio"
        (app / "START-HERE.txt").write_text(
            "Gobang Studio\n\nDouble-click GobangStudio.exe to start. Your browser opens automatically.\n"
            "Keep the Gobang Studio console open while playing. Close it to stop the local server.\n"
            "Saved games: %LOCALAPPDATA%\\GobangStudio\\games.sqlite3\n"
            "The application runs offline and does not need a Python installation.\n",
            encoding="utf-8",
        )
        archive = Path(shutil.make_archive(str(stage / name), "zip", root_dir=app.parent, base_dir=app.name))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum = stage / (archive.name + ".sha256")
        checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
        archive.replace(output / archive.name)
        checksum.replace(output / checksum.name)
    print(output / (name + ".zip"))


if __name__ == "__main__":
    main()
