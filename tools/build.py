"""Build a standalone zipapp without fetching dependencies."""

import shutil
import tempfile
import zipapp
from pathlib import Path

root = Path(__file__).resolve().parent.parent
dest = root / "dist" / "the-watcher.pyz"
dest.parent.mkdir(exist_ok=True)

with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    (stage / "watcher").mkdir()
    for module in (root / "watcher").glob("*.py"):
        shutil.copyfile(module, stage / "watcher" / module.name)
    shutil.copyfile(root / "LICENSE", stage / "LICENSE")
    (stage / "__main__.py").write_text("from watcher.__main__ import main\nraise SystemExit(main())\n")
    zipapp.create_archive(stage, dest, interpreter="/usr/bin/env python3", compressed=True)
print(dest.name)
