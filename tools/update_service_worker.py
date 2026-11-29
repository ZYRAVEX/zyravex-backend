"""Rebuild the offline file list inside backend/webapp/sw.js.

Run this after adding, renaming or deleting any file in backend/webapp:

    python tools/update_service_worker.py

It rewrites the list between the ASSETS markers and bumps the cache version,
so installed apps pick up your changes.
"""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "backend" / "webapp"
SKIP = {"sw.js", "index.html"}
EXT = {".js", ".css", ".svg", ".woff2", ".png", ".webmanifest"}

files = sorted("./" + p.relative_to(WEB).as_posix() for p in WEB.rglob("*")
               if p.is_file() and p.suffix in EXT and p.name not in SKIP)
sw = (WEB / "sw.js").read_text(encoding="utf-8")
listing = "/* ASSETS:START */ [\n  " + ",\n  ".join(f'"{f}"' for f in files) + "\n] /* ASSETS:END */"
sw = re.sub(r"/\* ASSETS:START \*/.*?/\* ASSETS:END \*/", lambda _: listing, sw, flags=re.S)
sw = re.sub(r'zyravex-shell-v(\d+)', lambda m: f"zyravex-shell-v{int(m.group(1)) + 1}", sw, count=1)
(WEB / "sw.js").write_text(sw, encoding="utf-8")
print(f"Service worker updated: {len(files)} files cached.")
