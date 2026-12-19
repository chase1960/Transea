"""Reproduce vendor checkouts at the recorded commits; never reset existing work."""
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def prepare():
    entries = json.loads((ROOT / "repositories.lock.json").read_text(encoding="utf-8"))
    for entry in entries:
        path = ROOT / entry["path"]
        if not path.exists():
            subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout", entry["url"], str(path)], check=True)
            subprocess.run(["git", "-C", str(path), "checkout", "--detach", entry["commit"]], check=True)
        actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        if actual != entry["commit"]:
            raise RuntimeError(f"{path} differs from the locked commit; inspect it before choosing another checkout")
    target = ROOT / "web/vendor"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "vendor/fabric.js/dist/index.min.js", target / "fabric.min.js")
    shutil.copyfile(ROOT / "vendor/fabric.js/LICENSE", target / "FABRIC-LICENSE")
    print("Pinned source checkouts and local Fabric bundle are ready.")


if __name__ == "__main__":
    prepare()
