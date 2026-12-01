"""Acquire or verify only the named wear atlas PNGs from two locally pinned trees."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
SETS = {
    "cyclic": ("Lothrazar/Cyclic",
               "tools/cod4/armor-acceptance/.work/research-sources/Lothrazar__Cyclic",
               ("copper", "crystal", "emerald"), ()),
    "werewolves": ("TeamLapen/Werewolves", "build/item-use-references/TeamLapen__Werewolves",
                   ("silver", "pelt", "dark_pelt", "white_pelt"), ("pelt", "dark_pelt", "white_pelt")),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def requested_files():
    for ns, (repo, directory, families, heads) in SETS.items():
        tree_path = ROOT / directory / "tree.json"
        raw_tree = tree_path.read_bytes()
        tree = json.loads(raw_tree)
        source = json.loads((tree_path.parent / "source.json").read_bytes())
        assert tree["sha"] == source["sha"]
        prefix = f"src/main/resources/assets/{ns}/textures/models/armor"
        filenames = [f"{family}_layer_{i}.png" for family in families for i in (1, 2)]
        filenames += [f"{family}_helmet.png" for family in heads]
        entries = {r["path"]: r for r in tree["tree"]}
        for name in filenames:
            entry = f"{prefix}/{name}"
            yield ns, repo, source["sha"], str(tree_path.relative_to(ROOT)), sha(raw_tree), entries[entry]


def acquire(spec):
    ns, repo, commit, tree_path, tree_sha, item = spec
    entry = item["path"]
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{entry}"
    target = OUT / "originals" / ns / Path(entry).name
    has_file = target.is_file()
    if has_file:
        data = target.read_bytes()
    else:
        assert item["size"] <= 8192
        data = subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "15", "--max-filesize", "8192", url]
        )
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) == item["size"], entry
    assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == item["sha"], entry
    if not has_file:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {
        "namespace": ns, "commit": commit, "entry": entry, "url": url,
        "tree": tree_path, "tree_sha256": tree_sha, "git_blob": item["sha"],
        "local": str(target.relative_to(ROOT)), "bytes": len(data), "sha256": sha(data)
    }


def main():
    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(acquire, requested_files()))
    assert len(files) == 17
    (OUT / "pinned-originals.json").write_text(json.dumps(files, indent=2) + "\n")
    print(f"{len(files)} PNGs, {sum(f['bytes'] for f in files)} bytes")


if __name__ == "__main__":
    main()
