"""Retrieve the exact PNGs and equipment bindings from two pinned source trees."""
import hashlib
import json
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
SOURCES = {
    "undergarden": (
        "quek04/The-Undergarden", "fe808e51c34278aeb65a18953b72edd02c750986",
        ("cloggrum", "froststeel", "utherium"), "textures/armor",
        ("registry/UGItems", "registry/UGArmorMaterials", "item/armor/UndergardenArmorItem"),
        "quek/undergarden",
    ),
    "divinerpg": (
        "DivineRPG/DivineRPG", "a16f6d7e4bb6c4f356e8b53881bf92e0bd9b3bf7",
        ("arlemite", "eden", "bedrock", "tormented", "blue_ender", "red_ender"),
        "textures/models/armor", ("registries/ItemRegistry", "items/base/ItemDivineArmor", "enums/ArmorStats"),
        "divinerpg",
    ),
}


def fetch(url, max_bytes):
    return subprocess.check_output([
        "curl", "-fsSL", "--max-time", "30", "--max-filesize", str(max_bytes), url,
    ])


def intake(entry):
    namespace, (repo, pin, designs, folder, java, package) = entry
    url = f"https://api.github.com/repos/{repo}/git/trees/{pin}?recursive=1"
    upstream = json.loads(fetch(url, 8_000_000))
    assert upstream["sha"] == pin and not upstream["truncated"]
    tree = {row["path"]: row for row in upstream["tree"] if row["type"] == "blob"}
    png_base = f"src/main/resources/assets/{namespace}/{folder}"
    candidates = [f"{png_base}/{name}_layer_{layer}.png" for name in designs for layer in (1, 2)]
    candidates.extend(f"src/main/java/{package}/{name}.java" for name in java)
    candidates.append("gradle.properties")
    root = HERE / "originals" / namespace
    root.mkdir(parents=True, exist_ok=True)

    def get(path):
        upstream_file = tree[path]
        source = f"https://raw.githubusercontent.com/{repo}/{pin}/{path}"
        data = fetch(source, 256_000)
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        assert blob == upstream_file["sha"] and len(data) == upstream_file["size"], path
        dest = root / Path(path).name
        if dest.exists():
            assert dest.read_bytes() == data, dest
        else:
            dest.write_bytes(data)
        return {"repo_path": path, "local_path": str(dest.relative_to(HERE)), "url": source,
                "git_blob": blob, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(get, candidates))
    return namespace, {"repo": repo, "commit": pin, "design_ids": designs, "files": files}


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        report = dict(pool.map(intake, SOURCES.items()))
    (HERE / "pinned-originals.json").write_text(json.dumps(report, indent=2) + "\n")
