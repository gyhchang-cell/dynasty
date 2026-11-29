"""Hash the actual JAR entries in the retained release and private candidate."""
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MEMBER = "overrides/mods/dynasty-1.4.0.jar"
SOURCES = [
    "dist/dynasty-1.4.0-modrinth.mrpack",
    "build/cod6-t45-current-private-export-20261120/inputs/dist/dynasty-1.4.0-t45-v43-boss-candidate.mrpack",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    a = json.loads((HERE / "t36-visual-contact-controls-summary.json").read_bytes())
    b = json.loads((HERE / "t36-alchemist-socket-controls-summary.json").read_bytes())
    entries = set(a["bound_assets"]) | set(b["assets"])
    class_names = a["jar_code_classes"] | b["classes"]
    entries |= {f"com/dynasty/blueprint/elite/{k}" for k in class_names}
    assert len(entries) == 23 and a["jar"] == b["jar"]
    with ZipFile(ROOT / a["jar"]["path"]) as base:
        fixed = {entry: sha(base.read(entry)) for entry in sorted(entries)}
    parity = {}
    for p in SOURCES:
        file = ROOT / p
        with ZipFile(file) as wrapper:
            jar = wrapper.read(MEMBER)
        with ZipFile(io.BytesIO(jar)) as contents:
            differs = [entry for entry, h in fixed.items() if sha(contents.read(entry)) != h]
        parity[p] = {"archive_sha256": digest(file), "member": MEMBER, "member_sha256": sha(jar),
                     "differing_entries": differs, "matched_entries": len(entries) - len(differs)}
    result = {"status": "LOCAL_RELEASE_AND_PRIVATE_CANDIDATE_ENTRY_PARITY_ONLY",
              "baseline": a["jar"], "entry_sha256": fixed, "archive_comparisons": parity}
    print(json.dumps(result, indent=2))
    if any(p["differing_entries"] for p in parity.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
