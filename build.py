"""Validate WorkBuddy metadata and produce a reproducible, allowlisted ZIP."""
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import yaml  # Build only. The installed skill uses only the standard library.

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "crypto-brief"
FILES = ["SKILL.md", "scripts/brief.py"]


def build():
    # The update form checks for SKILL.md at the upload root.
    payload = {f: (FOLDER / f).read_bytes().replace(b"\r\n", b"\n") for f in FILES}
    start, header, body = payload["SKILL.md"].decode("utf-8").split("---\n", 2)
    meta = yaml.safe_load(header)
    required = ("name", "display_name", "display_name_en", "description",
                "description_zh", "description_en", "author", "version")
    if start or meta["name"] != FOLDER.name or "scripts/brief.py" not in body:
        raise ValueError("Check skill name, frontmatter and script reference")
    for key in required:
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise ValueError(key)
    if not re.fullmatch(r"\d+\.\d+\.\d+", meta["version"]):
        raise ValueError("Expected x.y.z version")
    for key in ("examples_zh", "examples_en"):
        examples = meta.get(key)
        if not isinstance(examples, list) or not examples or not all(isinstance(e, str) and e.strip() for e in examples):
            raise ValueError(key)
    archive = ROOT / "dist" / f"{FOLDER.name}-{meta['version']}.zip"
    archive.parent.mkdir(exist_ok=True)
    with ZipFile(archive, "w") as z:
        for path, data in payload.items():
            info = ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as z:
        if z.testzip() or z.namelist() != FILES or any(z.read(k) != v for k, v in payload.items()):
            raise ValueError("ZIP verification failed")
    print(archive)


if __name__ == "__main__":
    build()
