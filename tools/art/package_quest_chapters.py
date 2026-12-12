"""Build a config-only update after checking the three Dynasty 1.4.0 carriers."""
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
import hashlib
import json
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from quest_journey_help import WILD_HELP, display_name, wild_drop_hint
from quest_snbt import list_compounds
from quest_story import encode, ingredient

ROOT = Path(__file__).resolve().parents[2]
CHAPTERS = Path("config/ftbquests/quests/chapters")
CARRIERS = ("dynasty-1.4.0-modrinth.mrpack", "dynasty-1.4.0.mrpack", "dynasty-modpack-1.4.0.zip")
ACQUISITION_PROGRESS = "com/dynasty/expansion/ContentProgress.class"
# Both reviewed versions register items from the main inventory. The older
# carrier also scans the hand slots, which does not affect workshop purchases.
REVIEWED_ACQUISITION_PROGRESS = {
    "ad1f97cba274da2357667e062a46be5ebcf30374e1cc668fcca8157f8518a96c",
    "f6a2c9aa3b80ae95c908c1e0e31a028645fcc1b15c41673180426dbf06438267",
}
FORMATION_GOAL = 'com/dynasty/entity/ImperialSoldier$FormationGoal.class'
# Both 1.4.0 implementations read ArmyBanner for path speed (1.28 / 1.15)
# and ArmyVolley for shot cooldown (34 / 40). Other movement code differs.
REVIEWED_FORMATION_GOALS = {
    '9a6211e54c6a79f6e6dd50eaa580d161a89d0e3d1542d7c36caa0dc997235d55',
    'f1836b13aab227823bf973cd2fcdfd28ca0022c4686a2c04a70322465c5f5503',
}
OUTPUT = ROOT / "docs/quests-remaster/王朝任务书-1.4.0.zip"
RECIPE_TYPES_BY_LABEL = {
    "工作台": {"minecraft:crafting_shaped", "minecraft:crafting_shapeless"},
    "合成": {"minecraft:crafting_shaped", "minecraft:crafting_shapeless"},
    "工作台无序合成": {"minecraft:crafting_shapeless"},
    "无序合成": {"minecraft:crafting_shapeless"},
    "烧炼": {"minecraft:smelting"},
}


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


def displayed_recipes(book, installed):
    """Bind explicit ingredient/output equations to recipes actually shipped in the JAR."""
    lang = json.loads(installed.read("assets/dynasty/lang/zh_cn.json"))
    index = defaultdict(list)
    smithing_slots = defaultdict(list)
    for path in installed.namelist():
        if not re.fullmatch(r"data/[^/]+/recipes/.+\.json", path):
            continue
        recipe = json.loads(installed.read(path))
        output = recipe.get("result")
        if not output:
            continue
        result = {"item": output} if isinstance(output, str) else output
        label = display_name(result["item"])
        custom = result.get("nbt", {}).get("display", {}).get("Name")
        if custom:
            component = json.loads(custom)
            label = lang[component["translate"]] if "translate" in component else component.get("text", label)
        ingredients = recipe.get("ingredients", [])
        if "pattern" in recipe:
            ingredients = [recipe["key"][cell] for row in recipe["pattern"] for cell in row if cell != " "]
        elif not ingredients:
            ingredients = [recipe[k] for k in ("ingredient", "template", "base", "addition") if k in recipe]
        if ingredients:
            names = tuple(display_name(ingredient(entry)) for entry in ingredients)
            count = result.get("count", 1)
            index[label, count].append((Counter(names), recipe["type"], path))
            if recipe["type"] == "minecraft:smithing_transform":
                smithing_slots[label, count, names].append(path)

    matched = set()
    equations = 0
    for chapter in book:
        for quest in chapter["quests"]:
            for line in quest["description"]:
                text = re.sub(r"&[0-9a-fk-or]", "", line)
                if text.startswith(("{", "本段 +")) or " → " not in text:
                    continue
                left, right = text.split(" → ", 1)
                label = left.removeprefix("或：").partition("：")[0]
                smithing = label in {"锻造台", "分支锻造", "锻造台（从左到右）"}
                output = re.fullmatch(r"([^×]+?)(?:×(\d+))?", right.split("。", 1)[0])
                if not output or (not smithing and not output[2]):
                    raise ValueError(f"Unrecognized recipe output on {quest['id']}: {line}")
                amounts = Counter()
                slots = []
                for token in re.split("[+＋、]", left.rsplit("：", 1)[-1]):
                    item = re.fullmatch(r"([^×]+?)(?:×(\d+))?", token.strip())
                    if not item or (not smithing and not item[2]):
                        raise ValueError(f"Unrecognized recipe quantity on {quest['id']}: {line}")
                    name = item[1].strip()
                    count = int(item[2] or 1)
                    if smithing and count != 1:
                        raise ValueError(f"Expected one item per smithing slot on {quest['id']}: {line}")
                    slots.append(name)
                    amounts["羽毛" if name == "普通羽毛" else name] += count
                result_key = output[1], int(output[2] or 1)
                if smithing:
                    paths = smithing_slots[(*result_key, tuple(slots))]
                else:
                    allowed = RECIPE_TYPES_BY_LABEL.get(label)
                    paths = [path for counts, kind, path in index[result_key]
                             if counts == amounts and (allowed is None or kind in allowed)]
                if not paths:
                    raise ValueError(f"No shipped recipe matches {quest['id']}: {line}")
                matched.update(paths)
                equations += 1
    return equations, matched


def build():
    payload = {str(CHAPTERS / p.name): p.read_bytes() for p in sorted((ROOT / "modpack" / CHAPTERS).glob("*.snbt"))}
    objectives = {path: saved_objectives(raw) for path, raw in payload.items()}
    metadata = json.loads((ROOT / "docs/quests-remaster/book.json").read_bytes())
    expected_paths = {str(CHAPTERS / (chapter["file"] + ".snbt")) for chapter in metadata}
    if payload.keys() != expected_paths:
        raise ValueError("Chapter files differ from the current quest book")
    required = set()
    for chapter in metadata:
        path = str(CHAPTERS / (chapter["file"] + ".snbt"))
        if encode(chapter).encode("utf-8") != payload[path]:
            raise ValueError(f"Generated chapter differs from the book being verified: {path}")
        for quest in chapter["quests"]:
            for key in re.findall(r'advancement: "dynasty:([\w/]+)"', quest["tasks"]):
                required.add(f"data/dynasty/advancements/{key}.json")
            for line in quest["description"]:
                for key in re.findall(r'\{image:dynasty:([^\s}]+)', line):
                    required.add("assets/dynasty/" + key)

    with ZipFile(ROOT / "modpack/mods/dynasty-1.4.0.jar") as installed:
        equations, recipes = displayed_recipes(metadata, installed)
        wild_pages = {q["cod4_item"]: q for chapter in metadata for q in chapter["quests"]
                      if q.get("cod4_item") in WILD_HELP}
        if wild_pages.keys() != WILD_HELP.keys():
            raise ValueError("Wild material guide is missing a quest")
        for item, (mob, _, _) in WILD_HELP.items():
            path = f"data/dynasty/loot_tables/entities/{mob}.json"
            hint = wild_drop_hint(item, json.loads(installed.read(path)))
            if not any(hint in re.sub(r"&[0-9a-fk-or]", "", line) for line in wild_pages[item]["description"]):
                raise ValueError(f"Quest drop hint differs from installed loot for {item}")
            required.add(path)
        required.update(recipes)
        for biome in ('celestial_plains', 'jade_forest', 'dragon_palace_hall', 'jiuxiao_skyland'):
            required.add(f'data/dynasty/worldgen/biome/{biome}.json')
        for dimension in ('celestial_dynasty', 'dragon_palace', 'jiuxiao'):
            required.add(f'data/dynasty/dimension/{dimension}.json')
        for name in ('ZhenyuanRitualCommand', 'ZhenyuanRitualService', 'ZhenyuanRitualSavedData',
                     'ZhenyuanPhaseOne', 'RitualQuestProgress'):
            required.add(f'com/dynasty/ritual/{name}.class')
        required.update({'com/dynasty/expansion/SmallInteractions.class',
                         'com/dynasty/expansion/SmallInteractions$Site.class', 'com/dynasty/cod3/NpcDialogue.class',
                         ACQUISITION_PROGRESS,
                         'com/dynasty/expansion/ProgressionMerchant.class'})
        required.update({'data/dynasty/recipes/recruitment_desk.json', 'data/dynasty/recipes/tiger_tally.json',
                         'data/dynasty/recipes/recover_tiger_tally.json', 'com/dynasty/army/ArmySupport.class',
                         'com/dynasty/army/ArmyMenu.class', 'com/dynasty/army/ArmyRoster.class',
                         'com/dynasty/army/ArmyEncounters.class', 'com/dynasty/army/ArmyRosterScreen.class', FORMATION_GOAL})
        installed_resources = {path: hashlib.sha256(installed.read(path)).hexdigest() for path in required}

    checked_cores = set()
    for name in CARRIERS:
        with ZipFile(ROOT / "dist" / name) as carrier:
            prefix = f"overrides/{CHAPTERS}/"
            original = [p for p in carrier.namelist() if p.startswith(prefix) and p.endswith(".snbt")]
            if sorted(original) != sorted("overrides/" + p for p in payload):
                raise ValueError(f"Chapter membership differs in {name}")
            for path in payload:
                if saved_objectives(carrier.read("overrides/" + path)) != objectives[path]:
                    raise ValueError(f"Saved objectives or rewards differ in {name} / {path}")
            with carrier.open("overrides/mods/dynasty-1.4.0.jar") as core:
                verify_core_resources(core, installed_resources, checked_cores, name)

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
    print(f"{len(payload)} chapters, {sum(map(len, objectives.values()))} quests, {len(required)} resources including {len(recipes)} recipes for {equations} equations, {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")


def verify_core_resources(core, expected, checked, name):
    checksum = hashlib.file_digest(core, "sha256").hexdigest()
    if checksum in checked:
        return
    core.seek(0)
    with ZipFile(core) as mod:
        # Sequential member access avoids repeatedly inflating the outer ZIP from the start.
        members = sorted((mod.getinfo(path) for path in expected), key=lambda entry: entry.header_offset)
        for entry in members:
            with mod.open(entry) as source:
                actual = hashlib.file_digest(source, "sha256").hexdigest()
            path = entry.filename
            if actual != expected[path]:
                if path == FORMATION_GOAL and {actual, expected[path]} == REVIEWED_FORMATION_GOALS:
                    continue
                if path == ACQUISITION_PROGRESS and {actual, expected[path]} == REVIEWED_ACQUISITION_PROGRESS:
                    continue
                raise ValueError(f"Quest resource differs in {name} / {path}")
    checked.add(checksum)


if __name__ == "__main__":
    build()
