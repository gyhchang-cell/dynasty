"""Read army trophy and Chensha quest routes across the project book and exports."""

from collections import Counter
from io import BytesIO
import json
import re
from struct import unpack_from
import sys
from zipfile import ZipFile

from deadline_loot_inputs import ROOT, body_hash, checked, expect, pin
from release_program import CompiledClass, Method, read_decoder
from run_fixture import AUDIT, PARSER

sys.path.insert(0, str(ROOT / "tools/art"))
from quest_snbt import inline_fields, list_compounds, object_id


STAGE = AUDIT / "resume-20261129"
PREVIOUS = STAGE / "cod6-army-persistent-retry-and-escrow-readback.json"
CHAPTERS = tuple(f"config/ftbquests/quests/chapters/dynasty_story_{index:02}.snbt" for index in range(3, 9))
ARMS = ("rebel_general", "eunuch_mastermind", "undead_first_emperor", "nine_heaven_general", "dragon_king",
        "dragon_emperor")
TROPHIES = ("rebel_head", "eunuch_token", "emperor_bone", "sky_token", "sea_token", "dragon_emperor_seal")
ADV = "data/dynasty/advancements/"
MILESTONES = "data/dynasty/curios_progression.json"
BOOK_CONFIG = "config/ftbquests/quests/data.snbt"
CHENSHA_CHAPTER = "config/ftbquests/quests/chapters/dynasty_c9.snbt"
CHENSHA_PAGES = ("10d3a2b6e9c8ae82", "10d3bea09c60109f", "10d3f974c5604dee", "10d36bfb54d7f641")
ZH_CN = "assets/dynasty/lang/zh_cn.json"
FTB_CLAIM_EVIDENCE = STAGE / "program-army-custody-and-mercury-admission-mechanisms.json"
ITEM_TASK = "dev/ftb/mods/ftbquests/quest/task/ItemTask"
BOSS_DROPS = "com/dynasty/DynastyBossDrops"


def field(block, name):
    row = re.search(rf"^\t\t\t{re.escape(name)}:\s*(.+)$", block, re.M)
    return row[1] if row else None


def book_nodes(raw, path):
    chapter = raw.decode()
    for block in list_compounds(chapter, "quests"):
        quest_id = object_id(block)
        expect(quest_id is not None, f"Missing quest ID in {path}")
        start = chapter.index(block)
        records = {}
        for name in ("tasks", "rewards"):
            normalized = block.replace("\t\t\t", "\t")
            records[name] = [inline_fields(record) for record in list_compounds(normalized, name)]
        yield {
            "id": quest_id, "title": json.loads(field(block, "title")), "source": path,
            "line": chapter.count("\n", 0, start) + 1,
            "parents": re.findall(r'"([0-9a-fA-F]{16})"', field(block, "dependencies") or ""),
            "node_options": {name: value for name in ("autoclaim_rewards", "team_reward")
                             if (value := field(block, name)) is not None},
            **records,
        }


def item_id(task):
    item = task.get("item", "")
    if item.startswith("{"):
        item = inline_fields(item).get("id", '""')
    return json.loads(item) if item else None


def chensha_book(raw, jar):
    paragraphs = ("60秒", "水银兽眼", "三眼全亮", "帝王内棺", "不发放通关奖励")
    chapter = raw.decode()
    nodes = {node["id"]: node for node in book_nodes(raw, CHENSHA_CHAPTER) if node["id"] in CHENSHA_PAGES}
    for block in list_compounds(chapter, "quests"):
        if (quest_id := object_id(block)) in nodes:
            nodes[quest_id]["claim_and_gate_text"] = [
                line for line in json.loads(field(block, "description")) if any(key in line for key in paragraphs)]
    lines = json.loads(jar.read(ZH_CN))
    coffin = {key.rsplit(".", 1)[-1]: value for key, value in lines.items()
              if key.startswith("message.dynasty.dungeon.coffin.")}
    expect({"sealed", "ineligible", "inventory_full", "already_claimed", "missing_dependency", "claimed"} <= coffin.keys(),
           "Incomplete Chinese coffin messages")
    expect(set(nodes) == set(CHENSHA_PAGES), "Missing Chensha task pages")
    return {"chapter_sha256": body_hash(raw), "pages": [nodes[quest_id] for quest_id in CHENSHA_PAGES],
            "coffin_messages": coffin}


def item_task_binding():
    source = json.loads(FTB_CLAIM_EVIDENCE.read_text())["ftb_reward_negative_reference"]
    entry = next(row for row in source["inputs"] if row["jar"].rsplit("/", 1)[-1].startswith("ftb-quests-"))
    path = checked(ROOT / entry["jar"], entry["sha256"])
    with ZipFile(path) as jar:
        bytecode = jar.read(ITEM_TASK + ".class")
    program = CompiledClass.read(read_decoder(PARSER), bytecode)
    methods = {}
    anchors = {
        "submitTask": (" / getStacksForPlayerOfType / ", " / countMatchingItems / ", " / setProgress / "),
        "readData": ("consume_items",),
        "consumesResources": (" / consumeItems / ()Z",),
    }
    for name, wanted in anchors.items():
        [body] = [row for row in program.scope["methods"] if row["name"] == name]
        matches = [row for row in body["instructions"]
                   if any(fragment in str(row.get("constant", "")) for fragment in wanted)]
        expect(all(any(fragment in row["constant"] for row in matches) for fragment in wanted),
               f"FTB ItemTask method changed: {name}")
        methods[name] = {"descriptor": body["descriptor"], "anchors": matches}
    return {"jar": pin(path), "class": ITEM_TASK, "class_sha256": body_hash(bytecode),
            "methods": methods, "dependency_binding": pin(FTB_CLAIM_EVIDENCE)}


def ordinary_trophy_routes(jar):
    raw = jar.read(BOSS_DROPS + ".class")
    compiled = CompiledClass.read(read_decoder(PARSER), raw)
    [callback] = [row for row in compiled.scope["methods"] if row["name"] == "onDrops"]
    instructions = callback["instructions"]
    [switch] = [row for row in instructions if row["op"] == "op_aa"]
    offset = switch["offset"]
    payload = bytes.fromhex(switch["operands_hex"])
    padding = (-offset - 1) % 4
    default, low, high = unpack_from(">iii", payload, padding)
    entries = [offset + unpack_from(">i", payload, padding + 12 + i * 4)[0] for i in range(high - low + 1)]
    ends = sorted(set(entries) | {offset + default})
    result = {}
    for boss, trophy in zip(ARMS, TROPHIES, strict=True):
        [label] = [i for i, row in enumerate(instructions) if row.get("constant") == boss]
        comparison, branch, case_number, store = instructions[label + 1:label + 5]
        expect(comparison["constant"].startswith("java/lang/String / equals / ") and branch["op"] == "op_99"
               and store["op"] == "op_36", f"Boss drop switch changed: {boss}")
        if case_number["op"] == "op_10":
            idx = int(case_number["operands_hex"], 16)
        else:
            idx = int(case_number["op"].removeprefix("op_"), 16) - 3
        expect(low <= idx <= high, f"Boss drop case index outside switch: {boss}")
        start = entries[idx - low]
        end = next(value for value in ends if value > start)
        case = [row for row in instructions if start <= row["offset"] < end]
        [slot] = [i for i, row in enumerate(case) if f" / {trophy.upper()} / " in row.get("constant", "")]
        count, _, probability, call = case[slot + 1:slot + 5]
        expect(count["op"] == "op_04" and probability["op"] == "op_0c"
               and call["constant"].startswith(f"{BOSS_DROPS} / drop / "), f"Boss trophy changed: {boss}")
        result[boss] = {"item": "dynasty:" + trophy, "case_offset": start, "drop_call_offset": call["offset"],
                        "count_argument": 1, "chance_argument": 1.0}
    return {"class": BOSS_DROPS, "class_sha256": body_hash(raw), "cases": result}


def linked_nodes(chapters, jar, book_config):
    nodes = [node for path, raw in chapters.items() for node in book_nodes(raw, path)]
    defaults = {key: match[1] for key in ("default_autoclaim_rewards", "default_reward_team", "default_consume_items")
                if (match := re.search(rf"(?m)^\s*{key}:\s*(.+)$", book_config.decode()))}
    slots = json.loads(jar.read(MILESTONES))
    output = []
    for boss, trophy, chapter in zip(ARMS, TROPHIES, chapters, strict=True):
        clear = f"dynasty:army_clear_{boss}"
        [army_node] = [node for node in nodes if any(t.get("advancement") == json.dumps(clear) for t in node["tasks"])]
        trophy_nodes = [node for node in nodes if node["source"] == chapter and any(
            t.get("type") == '"item"' and item_id(t) == "dynasty:" + trophy for t in node["tasks"])]
        expect(trophy_nodes, f"No {trophy} item task in its own chapter")
        for block in list_compounds(chapters[chapter].decode(), "quests"):
            for node in trophy_nodes:
                if object_id(block) == node["id"]:
                    node["delivery_instructions"] = [
                        line for line in json.loads(field(block, "description")) if "军阵" in line or "结算" in line]
        clear_record = json.loads(jar.read(f"{ADV}army_clear_{boss}.json"))
        expect(clear_record == {"criteria": {"code": {"trigger": "minecraft:impossible"}}}, f"Army criterion drift: {boss}")
        possible_advancements = {f"slay_{boss}"}
        if boss == "undead_first_emperor":
            possible_advancements.add("slay_emperor")
        kill_nearby = [node for node in nodes if node["source"] == chapter and any(
            t.get("type") == '"advancement"' and t.get("advancement", "").startswith('"dynasty:slay_')
            and item_id(t | {"item": t.get("icon", "")}) == "dynasty:" + trophy for t in node["tasks"])]
        kill_ids = {node["id"] for node in kill_nearby}
        for node in kill_nearby:
            for task in node["tasks"]:
                if "advancement" in task:
                    short = json.loads(task["advancement"]).removeprefix("dynasty:")
                    entry = f"{ADV}{short}.json"
                    task["army_finish_names_this_advancement"] = short in possible_advancements
                    if entry in jar.NameToInfo:
                        task["registered_criteria"] = [
                            item["trigger"] for item in json.loads(jar.read(entry))["criteria"].values()]
        output.append({
            "boss": boss, "trophy": "dynasty:" + trophy, "army_advancement": clear, "army_node": army_node,
            "explicit_finish_advancement_resources": {
                name: f"{ADV}{name}.json" in jar.NameToInfo for name in sorted(possible_advancements)},
            "milestones_reconciling_from_army_node": [
                key for key, rule in slots.items() if rule["quest_id"] == army_node["id"]
                and rule.get("unlock_source") != "content"],
            "trophy_nodes": trophy_nodes, "vanilla_kill_nodes": kill_nearby,
            "trophy_nodes_directly_gated_by_ordinary_kill": [n["id"] for n in trophy_nodes
                                                           if kill_ids.intersection(n["parents"])],
            "victory_book_reward_types": Counter(json.loads(r["type"]) for r in army_node["rewards"]),
            "chapter_consume_items_override": next(
                (line.split(":", 1)[1].strip() for line in chapters[chapter].decode().splitlines()
                 if re.match(r"^\tdefault_consume_items:", line)), None),
        })
    return {"defaults": defaults, "rows": output, "ordinary_trophy_routes": ordinary_trophy_routes(jar)}


def main():
    bound = json.loads(PREVIOUS.read_text())["binding"]["carriers"]
    reports = []
    for info in bound:
        path = ROOT / info["path"]
        checked(path, info["sha256"])
        with ZipFile(path) as outer:
            if info["role"] == "project_modpack_install":
                chapters = {path: (ROOT / "modpack" / path).read_bytes() for path in CHAPTERS}
                config = (ROOT / "modpack" / BOOK_CONFIG).read_bytes()
                result = linked_nodes(chapters, outer, config)
                mercury = chensha_book((ROOT / "modpack" / CHENSHA_CHAPTER).read_bytes(), outer)
            else:
                chapters = {name: outer.read("overrides/" + name) for name in CHAPTERS}
                config = outer.read("overrides/" + BOOK_CONFIG)
                raw = outer.read(info["nested_entry"])
                expect(body_hash(raw) == info["dynasty_jar_sha256"], "Different nested Dynasty")
                with ZipFile(BytesIO(raw)) as inner:
                    result = linked_nodes(chapters, inner, config)
                    mercury = chensha_book(outer.read("overrides/" + CHENSHA_CHAPTER), inner)
        reports.append({"carrier": pin(path), "role": info["role"], "chapters": {
            path: body_hash(raw) for path, raw in chapters.items()}, "defaults_data_sha256": body_hash(config),
                        **result, "chensha": mercury})
    expect(len(reports) == 4, "Missing current project or exported carrier")
    print(json.dumps({
        "scope": "COD6 6.14 victory and trophy nodes, COD2-DUN-01 Chensha taskbook and coffin text",
        "ftb_item_task": item_task_binding(),
        "reports": reports,
        "limits": [
            "Checks installed versus bundled configuration and registered criteria. Does not call FTB Quests, "
            "claim rewards, infer online team member data, or inspect a player save.",
            "An icon is not an inventory detector. Reported ordinary kill rows have the matching trophy icon. "
            "An explicit name mismatch does not exclude other advancement hooks.",
            "The ordinary drop callback declares each trophy. The check does not exercise actual spawn, "
            "loot-event veto, ordinary death-sequence chest placement or player pickup.",
        ],
        "java_starts": 0, "production_writes": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
