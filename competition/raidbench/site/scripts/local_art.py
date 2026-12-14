"""Stage already-cached game illustrations for private local identification only."""

import json
import shutil
import sys
from pathlib import Path

source = Path(sys.argv[1])
dest = Path(__file__).resolve().parents[1] / "dist/art/game"
dest.mkdir(parents=True, exist_ok=True)
manifest = json.loads((source / "wiki-art.json").read_text())
credits = {}
for name, entry in manifest.items():
    assert name.replace("_", "").isalnum() and entry["page"].startswith(
        "https://clashofclans.fandom.com/wiki/"
    )
    file = source / "wiki-cache" / (name + ".webp")
    if file.is_file():
        shutil.copyfile(file, dest / file.name)
        credits[name] = entry["page"]
(dest / "catalog.js").write_text("window.localCatalog=" + json.dumps(credits) + ";\n")
print(len(credits), "local illustrations")
