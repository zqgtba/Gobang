"""Build a Python zip application and a SHA-256 sidecar."""
import hashlib
import shutil
import tempfile
import zipapp
from pathlib import Path

from gobang_studio import __version__


def main():
    root = Path(__file__).resolve().parents[1]
    output = root / "dist" / f"gobang-studio-{__version__}.pyz"
    output.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary)
        source = staging / "source"
        source.mkdir()
        shutil.copytree(root / "gobang_studio", source / "gobang_studio",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(root / "README.md", source)
        archive = staging / output.name
        zipapp.create_archive(source, archive, main="gobang_studio.server:main", compressed=True)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum = staging / (output.name + ".sha256")
        checksum.write_text(f"{digest}  {output.name}\n", encoding="utf-8")
        archive.replace(output)
        checksum.replace(output.with_suffix(".pyz.sha256"))
    print(output)


if __name__ == "__main__":
    main()
