"""Build a config-only update after checking the three Dynasty 1.4.0 carriers."""
from io import BytesIO
from pathlib import Path
import hashlib
import json
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from quest_snbt import list_compounds

ROOT = Path(__file__).resolve().parents[2]
CHAPTERS = Path("config/ftbquests/quests/chapters")
CARRIERS = ("dynasty-1.4.0-modrinth.mrpack", "dynasty-1.4.0.mrpack", "dynasty-modpack-1.4.0.zip")
OUTPUT = ROOT / "docs/quests-remaster/王朝任务书-1.4.0.zip"


def saved_objectives(raw):
    result = {}
    for quest in list_compounds(raw.decode("utf-8"), "quests"):
        quest_id, = re.findall(r'^\s*id: "([\da-fA-F]{16})"$', quest, re.M)
        tasks, = re.findall(r'^\s*tasks: (\[.*\])$', quest, re.M)
        rewards, = re.findall(r'^\s*rewards: (\[.*\])$', quest, re.M)
        if quest_id in result:
            raise ValueError(f"Duplicate quest ID {quest_id}")
        result[quest_id] = (tasks, rewards)
    if not result:
        raise ValueError("No quest objectives in chapter")
    return result


def build():
    payload = {str(CHAPTERS / p.name): p.read_bytes() for p in sorted((ROOT / "modpack" / CHAPTERS).glob("*.snbt"))}
    objectives = {path: saved_objectives(raw) for path, raw in payload.items()}
    metadata = json.loads((ROOT / "docs/quests-remaster/book.json").read_bytes())
    expected_paths = {str(CHAPTERS / (chapter["file"] + ".snbt")) for chapter in metadata}
    if payload.keys() != expected_paths:
        raise ValueError("Chapter files differ from the current quest book")
    required = set()
    for chapter in metadata:
        for quest in chapter["quests"]:
            for key in re.findall(r'advancement: "dynasty:([\w/]+)"', quest["tasks"]):
                required.add(f"data/dynasty/advancements/{key}.json")
            for line in quest["description"]:
                for key in re.findall(r'\{image:dynasty:([^\s}]+)', line):
                    required.add("assets/dynasty/" + key)

    with ZipFile(ROOT / "modpack/mods/dynasty-1.4.0.jar") as installed:
        installed_resources = {path: installed.read(path) for path in required}

    for name in CARRIERS:
        with ZipFile(ROOT / "dist" / name) as carrier:
            prefix = f"overrides/{CHAPTERS}/"
            original = [p for p in carrier.namelist() if p.startswith(prefix) and p.endswith(".snbt")]
            if sorted(original) != sorted("overrides/" + p for p in payload):
                raise ValueError(f"Chapter membership differs in {name}")
            for path in payload:
                if saved_objectives(carrier.read("overrides/" + path)) != objectives[path]:
                    raise ValueError(f"Saved objectives or rewards differ in {name} / {path}")
            with ZipFile(BytesIO(carrier.read("overrides/mods/dynasty-1.4.0.jar"))) as mod:
                for path, expected in installed_resources.items():
                    if mod.read(path) != expected:
                        raise ValueError(f"Quest resource differs in {name} / {path}")

    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for path, data in payload.items():
            entry = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(out) as archive:
        if archive.testzip() or {p: archive.read(p) for p in archive.namelist()} != payload:
            raise ValueError("Chapter update did not round-trip")
    data = out.getvalue()
    if not OUTPUT.exists() or OUTPUT.read_bytes() != data:
        with NamedTemporaryFile(dir=OUTPUT.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(data)
                handle.flush()
                temporary.chmod(0o644)
                temporary.replace(OUTPUT)
            finally:
                temporary.unlink(missing_ok=True)
    print(f"{len(payload)} chapters, {sum(map(len, objectives.values()))} quests, {len(required)} resources, {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    build()
