"""Read fixed Dynasty and pack inputs for Bixi world generation and item supply."""

from gzip import decompress, open as open_gzip
from io import BytesIO
import json
import subprocess
from zipfile import ZipFile

from audit_army_death_callbacks import check_archive_paths
from audit_army_quest_claims import book_nodes, item_id
from deadline_loot_inputs import RELEASES, RELEASE_SHA, ROOT, SHARED, SHARED_SHA, body_hash, checked, expect, inputs
from run_fixture import AUDIT, file_hash, pin, release_jar
from verify_sweep_guard_merge import parse


DATA = "data/dynasty/"
BIXI = "dynasty:juli_bixi_kuilei"
MATERIALS = ("dynasty:bixi_bronze_shell", "dynasty:ancient_stele_rubbing", "dynasty:sturdy_bronze_rivet")
ITEMS = (*MATERIALS, BIXI + "_spawn_egg")
WORDS = (BIXI, *ITEMS, "dynasty:bixi_stele", "dynasty:blueprint/bixi_sites",
         "dynasty:imperial_tomb", "dynasty:legacy_imperial_tomb")
CELESTIAL_BIOMES = ("dynasty:celestial_plains", "dynasty:jade_forest", "dynasty:dragon_ridge", "dynasty:celestial_sea")
CODE_TERMS = ("JULI_BIXI_KUILEI", "BIXI_BRONZE_SHELL", "ANCIENT_STELE_RUBBING",
              "juli_bixi_kuilei", "bixi_bronze_shell", "ancient_stele_rubbing", "spawnBixi",
              "bixiPosition", "BIXI_STELE")
COMPONENTS = (
    "worldgen/structure/imperial_tomb.json", "worldgen/structure_set/imperial_tomb.json",
    "worldgen/structure/legacy_imperial_tomb.json", "worldgen/structure_set/legacy_imperial_tomb.json",
    "worldgen/configured_feature/imperial_tomb.json", "worldgen/placed_feature/imperial_tomb.json",
    "forge/biome_modifier/imperial_tomb.json", "tags/worldgen/structure/blueprint/bixi_sites.json",
    "tags/worldgen/structure/ecology/tombs.json", "tags/worldgen/biome/celestial.json",
    "loot_tables/entities/juli_bixi_kuilei.json", "loot_tables/chests/imperial_tomb.json",
    "loot_tables/chests/imperial_mausoleum.json", "advancements/story_slay_juli_bixi_kuilei.json",
    "recipes/recover_bixi_bronze_shell.json", "recipes/recover_ancient_stele_rubbing.json",
    "recipes/bronze_ingot_alloy.json", "recipes/talisman_paper.json",
)
RESOURCE_PATHS = {DATA + path for path in COMPONENTS}
CLASSES = tuple("com/dynasty/blueprint/" + name for name in (
    "BlueprintSpawns", "BlueprintSpawnState", "BlueprintEntities", "TemplateMob", "BixiBehavior",
    "EcologyRules", "EcologyBiomeModifier", "EcologyManager", "BixiGameTests", "CorpseGameTests",
    "TombEncounterGameTests",
)) + tuple("com/dynasty/" + name for name in (
    "DynastyBlocks", "structure/TombPiece", "structure/TombStructure", "structure/LegacyBuildingPiece",
    "structure/LegacyBuildingStructure", "worldgen/ImperialTombFeature",
))
QUEST_PREFIX = "config/ftbquests/quests/chapters/"
PLACE = "net/minecraft/server/commands/PlaceCommand"
CHUNK_GENERATOR = "net/minecraft/world/level/chunk/ChunkGenerator"
NATIVE = {
    PLACE: "d4e22a81cfaf437d49957adc22dfc25e4c3977b4a77391415561af86d21d84cb",
    CHUNK_GENERATOR: "1031f8d8b2894285d918b39f78099c8d013cd4e29b4fc5ed25bdabe0386dd56d",
}
HISTORY = {
    "tomb_record_baseline": ("964570154", "worldgen/structure/imperial_tomb.json"),
    "bixi_admission_introduced": ("0e0d3073a", "tags/worldgen/structure/blueprint/bixi_sites.json"),
}


def hits(raw, terms=WORDS):
    return [s for s in terms if s.encode() in raw]


def json_entry(jar, name):
    raw = jar.read(name)
    return {"sha256": body_hash(raw), "value": json.loads(raw)}


def data_mentions(jar, terms=WORDS):
    entries = sorted(name for name in jar.namelist()
                     if (name.startswith("data/") or "/data/" in name)
                     and name.endswith((".json", ".nbt", ".mcfunction", ".zs", ".js", ".snbt")))
    result = {}
    for name in entries:
        raw = jar.read(name)
        contents = decompress(raw) if name.endswith(".nbt") and raw[:2] == b"\x1f\x8b" else raw
        markers = hits(contents, terms)
        if markers or name in RESOURCE_PATHS or any(name.endswith("/" + path) for path in RESOURCE_PATHS):
            result[name] = {"sha256": body_hash(raw), "mentions": markers}
            if name.endswith(".json") and any(s in name for s in ("/loot_tables/", "/recipes/", "/trade", "/advancements/")):
                result[name]["value"] = json.loads(raw)
    return {"entries_scanned": len(entries), "mentions": result}


def code_mentions(jar):
    names = sorted(name for name in jar.namelist() if name.endswith(".class"))
    result = {}
    for name in names:
        raw = jar.read(name)
        if markers := hits(raw, CODE_TERMS):
            refs = [row for row in parse(raw)["refs"] if row["name"] in CODE_TERMS]
            result[name] = {"sha256": body_hash(raw), "mentions": markers, "member_references": refs}
    return {"classes_scanned": len(names), "mentions": result}


def selected_anchors(classes):
    def anchors(name, method, *terms):
        owner = next(o for o in classes if o.rsplit("/", 1)[-1] == name)
        [row] = [r for r in classes[owner].scope["methods"]
                 if r["name"] == method and "instructions" in r]
        lines = [i for i in row["instructions"] if any(term in i.get("constant", "") for term in terms)]
        expect(all(any(term in r["constant"] for r in lines) for term in terms),
               f"Release anchor drift for {name}.{method}: {terms}")
        return {"method": name + "." + method, "instructions": lines}

    return [
        anchors("BlueprintSpawns", "tick", " / f_46428_ / ", " / underworld / ", " / BIXI / ", " / PALANQUINS / ",
                " / m_220494_ / ", "TombPiece", " / spawnBixi / "),
        anchors("BlueprintSpawns", "spawnAuthoredGroup", " / f_46428_ / ", " / underworld / ",
                " / YINYANG_ZHIJIAO_YOUHUN / ", " / markers / ", " / nextSpawn / ", " / cleared / ",
                " / members / ", " / authoredSpace / ", " / m_7967_ / "),
        anchors("BlueprintSpawns", "spawnBixi", " / JULI_BIXI_KUILEI / ", " / spawnAuthoredGroup / "),
        anchors("EcologyBiomeModifier", "modify", " / naturalSpawning / ", " / biomeTag / ", " / m_48376_ / "),
        anchors("ImperialTombFeature", "m_142674_", "chests/imperial_tomb", " / TERRACOTTA_WARRIOR / "),
        anchors("LegacyBuildingPiece", "m_213694_", " / feature / ", " / m_225028_ / "),
        anchors("LegacyBuildingStructure", "lambda$findGenerationPoint$2", "LegacyBuildingPiece"),
        anchors("TombStructure", "lambda$findGenerationPoint$0", "TombPiece"),
        anchors("TombPiece", "bixiPosition", " / remastered / "),
        anchors("BlueprintSpawnState", "memberDied", " / members / ", " / nextSpawn / "),
        anchors("TemplateMob", "m_7378_", "BlueprintEncounterSite", "BlueprintLootDropped", " / members / ",
                " / bindEncounter / "),
        anchors("TemplateMob", "m_6668_", " / lootDropped / ", " / m_6668_ / "),
        anchors("BixiBehavior", "placeRemnant", "dynasty:imperial_tomb@", " / BIXI_STELE / "),
    ]


def native_placement_anchors(classes):
    methods = {m["name"]: m for m in classes[PLACE].scope["methods"]}
    structure = methods["m_214587_"]["instructions"]
    feature = methods["m_214575_"]["instructions"]
    pc = next(row for row in structure if row["offset"] == 163)
    _, bootstrap, _ = classes[PLACE].scope["cp"][int(pc["operands_hex"][:4], 16)]
    handle = classes[PLACE].scope["boot"][bootstrap]["arguments"][1]
    _, method_name, _ = handle.split(" / ")
    place_loop = methods[method_name]["instructions"]
    natural = next(m["instructions"] for m in classes[CHUNK_GENERATOR].scope["methods"] if m["name"] == "m_223104_")
    expect(any("StructureStart / " in r.get("constant", "") for r in place_loop), "Structure place loop changed")
    expect(not any("m_220516_" in r.get("constant", "") for r in structure + place_loop + feature)
           and any("m_220516_" in r.get("constant", "") for r in natural), "Structure start write changed")
    return {
        "configured_feature_command": [r for r in feature if "ConfiguredFeature / " in r.get("constant", "")],
        "structure_command_generation_and_validation": [r for r in structure if
                                                         "StructureStart" in r.get("constant", "")],
        "structure_command_placement_loop": place_loop,
        "natural_structure_start_write": [r for r in natural if "m_220516_" in r.get("constant", "")],
    }


def book_claims(files):
    nodes = []
    chapter_hashes = {}
    for name, raw in files:
        chapter_hashes[name] = body_hash(raw)
        nodes.extend(book_nodes(raw, name))
    bookmarks = []
    for node in nodes:
        matching = [t for t in node["tasks"] if item_id(t) in ITEMS]
        rewards = [r for r in node["rewards"] if hits(json.dumps(r).encode(), (BIXI, *ITEMS))]
        if matching or rewards:
            children = [{"id": child["id"], "title": child["title"], "source": child["source"]}
                        for child in nodes if node["id"] in child["parents"]]
            bookmarks.append({"chapter_sha256": chapter_hashes[node["source"]], **node,
                              "matching_rewards": rewards, "direct_dependents": children})
    return bookmarks


def archive_dependencies(paths, memo):
    result = {}
    for label, source in paths:
        if label.endswith("/dynasty-1.4.0.jar"):
            continue
        digest = body_hash(source.getbuffer()) if isinstance(source, BytesIO) else file_hash(source)
        with ZipFile(source) as jar:
            def search(zipped, prefix=""):
                terms = (*WORDS, *CELESTIAL_BIOMES)
                record = data_mentions(zipped, terms)
                for path, signal in record["mentions"].items():
                    yield prefix + path, signal
                for entry in sorted(n for n in zipped.namelist() if n.endswith(".class")):
                    raw = zipped.read(entry)
                    labels = hits(raw, (*terms, *CODE_TERMS))
                    if labels:
                        yield prefix + entry, {"sha256": body_hash(raw), "mentions": labels}
                nested = "META-INF/jarjar/metadata.json"
                if nested in zipped.NameToInfo:
                    for row in json.loads(zipped.read(nested))["jars"]:
                        entry = row["path"]
                        with ZipFile(BytesIO(zipped.read(entry))) as child:
                            yield from search(child, prefix + entry + "!/")
            if digest not in memo:
                memo[digest] = dict(search(jar))
            result[label] = {"sha256": digest, "data": memo[digest]}
    return {"top_level_checked": len(result), "top_level_sha256": {k: v["sha256"] for k, v in result.items()},
            "mentions": {k: v["data"] for k, v in result.items() if v["data"]}}


def curse_dependencies(outer, local, memo):
    lock_path = ROOT / "tools/art/curseforge.lock.json"
    lock = json.loads(lock_path.read_text())
    index = {(row["projectID"], row["fileID"]): row for row in lock["files"] if row["kind"] == "curseforge"}
    manifest = json.loads(outer.read("manifest.json"))["files"]
    expected = {(row["projectID"], row["fileID"]) for row in manifest}
    expect(expected == index.keys(), "CurseForge manifest and source lock differ")
    paths = [(entry, BytesIO(outer.read(entry))) for entry in sorted(outer.namelist())
             if entry.startswith("overrides/mods/") and entry.endswith(".jar")]
    unavailable = []
    for key in sorted(expected):
        row = index[key]
        digest = row["hashes"]["sha256"]
        candidates = [local / name for name in sorted({row["filename"], row["source_filename"]})]
        same = next((path for path in candidates if path.is_file() and file_hash(path) == digest), None)
        if same is None:
            unavailable.append({"projectID": key[0], "fileID": key[1], "filename": row["filename"], "sha256": digest})
        else:
            paths.append((f"curseforge/{key[0]}/{key[1]}/{same.name}", same))
    return {"lock": pin(lock_path), "manifest_entries": len(manifest),
            "exact_manifest_dependencies_checked": len(manifest) - len(unavailable),
            "manifest_dependencies_with_no_exact_local_bytes": unavailable,
            **archive_dependencies(paths, memo)}


def package_rows():
    rows = []
    memo = {}
    root_mods = ROOT / "modpack/mods"
    for info in json.loads(RELEASES.read_text())["current_local_release_files"]:
        path = checked(ROOT / info["path"], info["sha256"])
        with ZipFile(path) as outer:
            inner = outer.read(info["nested_jar"]["path"])
            expect(body_hash(inner) == RELEASE_SHA, "Unexpected release Dynasty jar")
            if "modrinth.index.json" in outer.NameToInfo:
                scan = archive_dependencies(check_archive_paths(outer, True, root_mods), memo)
            else:
                scan = curse_dependencies(outer, root_mods, memo)
            with ZipFile(BytesIO(inner)) as jar:
                data = data_mentions(jar)
                resources = {p: json_entry(jar, DATA + p) for p in COMPONENTS}
                dimensions = {n: json_entry(jar, n) for n in sorted(jar.namelist()) if
                              n.startswith(DATA + "dimension/") and n.endswith(".json")}
            book = book_claims((n.removeprefix("overrides/"), outer.read(n)) for n in sorted(outer.namelist())
                               if n.startswith("overrides/" + QUEST_PREFIX) and n.endswith(".snbt"))
            loose_names = [n for n in sorted(outer.namelist()) if n.startswith("overrides/")
                           and any(root in n for root in ("/datapacks/", "/kubejs/", "/scripts/", "/global_packs/"))
                           and not n.endswith("/")]
            rows.append({"archive": pin(path), "data": data, "resources": resources, "dimensions": dimensions,
                         "loose_script_or_data_members": loose_names,
                         "declared_dependencies": scan, "quest_item_tasks_or_rewards": book})
    with ZipFile(checked(SHARED, SHARED_SHA)) as jar:
        installed = data_mentions(jar)
        resources = {p: json_entry(jar, DATA + p) for p in COMPONENTS}
        code = code_mentions(jar)
    expect(len(rows) == 3 and all(row["resources"] == resources for row in rows), "Selected content differs")
    expect(set(resources["tags/worldgen/biome/celestial.json"]["value"]["values"]) == set(CELESTIAL_BIOMES),
           "Update cross-pack biome checks for changed placement tag")
    local_config = ROOT / "modpack" / QUEST_PREFIX
    rows.append({"archive": pin(SHARED), "data": installed, "resources": resources,
                 "declared_dependencies": archive_dependencies(check_archive_paths(None, False, root_mods), memo),
                 "quest_item_tasks_or_rewards": book_claims(
                     (QUEST_PREFIX + p.name, p.read_bytes()) for p in sorted(local_config.glob("*.snbt")))})
    return rows, code


def historical_bindings():
    output = {}
    for name, (rev, path) in HISTORY.items():
        relative = "src/main/resources/" + DATA + path
        raw = subprocess.check_output(["git", "show", f"{rev}:{relative}"], cwd=ROOT)
        output[name] = {"revision": subprocess.check_output(["git", "rev-parse", rev], cwd=ROOT).decode().strip(),
                        "source": relative, "sha256": body_hash(raw), "value": json.loads(raw)}
    return output


def historical_game_test():
    source = AUDIT / "resume-20261129/cod6-army-native-reward-evidence-readback.json"
    fixed = json.loads(source.read_text())["historic_690"]
    jar_row, log_row = fixed["tested_jar"], fixed["compressed_log"]
    old_jar = checked(ROOT / jar_row["path"], jar_row["sha256"])
    log = checked(ROOT / log_row["path"], log_row["sha256"])
    with open_gzip(log, "rt", errors="replace") as stream:
        selected = [{"line": i, "text": line.strip()} for i, line in enumerate(stream, 1)
                    if "Running test batch 'bixi:1' (5 tests)" in line or "All 690 required tests passed" in line]
    expect(len(selected) == 2, "Archived Bixi batch did not match the completion receipt")
    new_jar, _ = release_jar()
    with ZipFile(old_jar) as old, ZipFile(BytesIO(new_jar)) as latest:
        names = [f"com/dynasty/blueprint/{n}.class" for n in
                 ("BixiGameTests", "BlueprintSpawns", "TemplateMob", "BixiBehavior")]
        names += [DATA + p for p in COMPONENTS]
        match = [{"name": name, "historical_sha256": body_hash(old.read(name)) if name in old.NameToInfo else None,
                  "release_sha256": body_hash(latest.read(name))} for name in names]
    matches = {row["name"]: row["release_sha256"] == row["historical_sha256"] for row in match}
    expect(matches[names[0]] and matches[names[3]], "Archived Bixi test or remnant class changed")
    return {"binding": pin(source), "qa_archive": jar_row, "packed_log": log_row,
            "log_anchors": selected, "rows": match, "matching_release": matches}


def research_gate():
    path = AUDIT / "ecology-availability-research/master-acceptance-ledger.json"
    current = json.loads(path.read_text())
    return {"record": pin(path), **{name: current[name] for name in
            ("target", "independently_accepted", "shortfall", "gate_met", "production_authorized")}}


def main():
    classes, binding = inputs(set(CLASSES), NATIVE)
    release_anchors = selected_anchors(classes)
    place_anchors = native_placement_anchors(classes)
    rows, code = package_rows()
    print(json.dumps({
        "scope": "COD1 #27 Bixi spawn prerequisites, package registrations and exact item routes",
        "binding": binding, "archives": rows, "installed_code_references": code,
        "release_method_anchors": release_anchors, "native_manual_placement": place_anchors,
        "historical_data": historical_bindings(),
        "historical_native_game_test": historical_game_test(),
        "ecology_reference_ledger": research_gate(),
        "limits": [
            "The class/data checks follow fixed shipped inputs and literal references. Runtime data packs, "
            "external launch overrides, preexisting user entities and saves were not inspected.",
            "Both Modrinth dependencies and project jars were checked for literal data and class references. For the "
            "CurseForge wrapper, dependency checks use the published identifier and source hash in the "
            "project's lock, with unavailable local bytes explicitly listed.",
        ],
        "java_starts": 0, "worlds_opened": 0, "production_writes": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
