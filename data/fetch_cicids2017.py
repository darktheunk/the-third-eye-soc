"""Fetch only the eight pinned benchmark CSVs. Never overwrite mismatched inputs."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def fetch(item, directory):
    path = directory / item["file"]
    digest = hashlib.sha256()
    if path.exists():
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1 << 20), b""):
                digest.update(chunk)
        if digest.hexdigest() != item["sha256"]:
            raise ValueError(f"Existing CSV differs from manifest: {path}")
    else:
        with NamedTemporaryFile(dir=directory, delete=False) as out:
            temp = Path(out.name)
            try:
                with urlopen(item["url"], timeout=90) as response:
                    for chunk in iter(lambda: response.read(1 << 20), b""):
                        digest.update(chunk)
                        out.write(chunk)
                if digest.hexdigest() != item["sha256"]:
                    raise ValueError(f"Checksum mismatch: {path.name}")
                out.close()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
    print("Verified", path.name)


if __name__ == "__main__":
    directory = ROOT / "raw" / "cicids2017"
    directory.mkdir(parents=True, exist_ok=True)
    for item in json.loads((ROOT / "cicids2017-sources.json").read_text()):
        fetch(item, directory)
