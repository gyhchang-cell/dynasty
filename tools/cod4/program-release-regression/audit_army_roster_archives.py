"""Read existing isolated QA player and entity archives without opening a world."""

from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
import json
import sys
from uuid import UUID

from deadline_loot_inputs import ROOT, checked, expect
from run_fixture import AUDIT, pin


ECOLOGY_AUDIT = AUDIT / "ecology-availability-research"
sys.path.insert(0, str(ECOLOGY_AUDIT))
from general_ecology_saved_origin_join_20261202 import NBT_READER, base_actors, region_records, uid


WORLDS = {
    "native_oct22": "build/pr-repair-tests/cod6-native-speed-20261022/world",
    "native_oct10": "build/maintenance-gametest/night-b33-full-army-controlled-roof-references/world",
    "historical_two_player_oct05": (
        "build/blueprint-client/host/saves/blueprint-army-network-20261005-lifecycle-final-1791145938266"),
    "historical_two_player_oct10": (
        "build/blueprint-client/host/saves/blueprint-local-20261010-army-network-1791626944760"),
    "detached_natural_history": "build/cod4-ecology-native-20261028/inputs-01/host/saves/ecology-checkpoint",
}
ARMY_KEY = "DynastyArmyV1"
PRIOR = "resume-20261203/cod6-army-roster-carrier-recovery-readback.json"
PRIOR_SHA = "609cd0bed4547ec3cb93b665001d20af18f3d9ba3cba7b7d8100d07ab6c5a3e4"


def parser():
    spec = spec_from_file_location("archived_army_nbt", NBT_READER)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def player_rows(raw):
    root = raw.get("ForgeData", {}).get(ARMY_KEY, {})
    rows = root.get("Soldiers", [])
    expect(isinstance(rows, list) and all(isinstance(x, dict) for x in rows), "Unsupported roster format")
    selected = ({key: row[key] for key in ("Role", "State", "Slot", "Health", "Generation", "Dimension",
                                          "RecallRequested", "RecallAt", "RecallForced") if key in row} |
                {key: uid(row[key]) for key in ("Id", "Entity") if key in row} for row in rows)
    return list(selected)


def read_player(path, reader):
    original = reader.read(path)
    embedded = path.name in ("level.dat", "level.dat_old")
    raw = original.get("Data", {}).get("Player") if embedded else original
    if raw is None:
        return pin(path) | {"embedded": True, "present": False}
    owner = uid(raw["UUID"])
    if not embedded:
        expect(str(UUID(path.name.partition(".")[0])) == owner, "Saved player UUID differs from file name")
    rows = player_rows(raw)
    assigned = [entry["Slot"] for entry in rows if entry.get("Slot", -1) >= 0]
    identities = [entry["Id"] for entry in rows if "Id" in entry]
    army = raw.get("ForgeData", {}).get(ARMY_KEY, {})
    coins = sum(row["Count"] for row in raw.get("Inventory", [])
                if row["id"] == "dynasty:silver_coin" and 0 <= row["Slot"] < 36)
    return pin(path) | {
        "player_uuid": owner, "game_type": raw.get("playerGameType"), "embedded": embedded, "present": True,
        "paid_rows": rows, "coins": coins, "menu_revision": army.get("MenuRevision"),
        "missing_paid_id": len(identities) != len(rows),
        "duplicate_paid_id": len(identities) != len(set(identities)),
        "duplicate_assigned_slot": len(assigned) != len(set(assigned)),
    }


def read_world(world, reader):
    expect(world.is_dir() and world.resolve() == world, "Missing frozen QA world")
    files = [*world.glob("playerdata/*.dat"), *world.glob("playerdata/*.dat_old"),
             *world.glob("native-purchase-qa/*/playerdata/*.dat"),
             *(p for p in (world / "level.dat", world / "level.dat_old") if p.is_file())]
    players = [read_player(path, reader) for path in sorted(files)]
    worlds = []
    count = Counter()
    paid = []
    for path in sorted(world.glob("**/entities/r.*.*.mca")):
        expect(path.resolve() == path, "Unexpected linked entity archive")
        meta, chunks = region_records(path, world, reader.Nbt)
        worlds.append(meta)
        count["chunks"] += len(chunks)
        for locator, roots in chunks:
            for index, actor in base_actors(roots):
                count["entities"] += 1
                if actor.get("forge:spawn_type") == "NATURAL":
                    count["native_natural_entities"] += 1
                actor_data = actor.get("ForgeData", {})
                if actor["id"] == "dynasty:imperial_soldier":
                    count["imperial_soldier"] += 1
                if "ArmySoldier" in actor_data:
                    paid.append(locator | {"path_in_entity_tree": index,
                                           "carrier": uid(actor["UUID"]), "army_id": uid(actor_data["ArmySoldier"]),
                                           "owner": uid(actor["DynastyOwner"]) if "DynastyOwner" in actor else None,
                                           "generation": actor_data.get("ArmyGeneration"),
                                           "slot": actor_data.get("ArmySlot"), "health": actor.get("Health"),
                                           "death_time": actor.get("DeathTime"),
                                           "forge_spawn_reason": actor.get("forge:spawn_type"), "id": actor["id"]})
    groups = defaultdict(list)
    for actor in paid:
        groups[(actor["owner"], actor["army_id"])].append(actor)
    matching = {player["player_uuid"] for player in players if player["present"]}
    multiple = [{"owner": key[0], "army_id": key[1], "generations": [c["generation"] for c in actors],
                 "living": sum(c["health"] > 0 for c in actors)} for key, actors in groups.items() if len(actors) > 1]
    return {"root": str(world.relative_to(ROOT)), "players": players, "entity_regions": worlds,
            "counts": dict(count), "saved_carriers": paid, "same_paid_id_across_carriers": multiple,
            "carrier_owner_tags_without_same_world_player_tag": sorted({c["owner"] for c in paid} - matching)}


def native_purchase_controls(snapshots):
    result = []
    for label in ("native_oct10", "native_oct22"):
        world = snapshots[label]
        for role, cost in enumerate((12, 16, 20)):
            before, = (x for x in world["players"] if f"/before-{role}/" in x["path"])
            after, = (x for x in world["players"] if f"/after-{role}/" in x["path"])
            expect(before["game_type"] == after["game_type"] == 0
                   and before["player_uuid"] == after["player_uuid"] and before["paid_rows"] == []
                   and before["coins"] - after["coins"] == cost, "Native purchase pair changed")
            row, = after["paid_rows"]
            expect(row["Role"] == role and row["State"] == "RESERVE" and row["Slot"] == -1 and "Id" in row,
                   "Native bought soldier lacks original identity or initial state")
            result.append({"scope": label, "role": role, "silver_paid": cost, "before": before, "after": after})
    return result


def main():
    reader = parser()
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    result = {name: read_world(ROOT / relative, reader) for name, relative in WORLDS.items()}
    purchases = native_purchase_controls(result)
    known = [p for group in result.values() for p in group["players"] if p["present"]]
    counts = {key: sum(p[key] for p in known) for key in
              ("missing_paid_id", "duplicate_paid_id", "duplicate_assigned_slot")}
    print(json.dumps({"prior": prior, "reader": pin(NBT_READER), "region_reader": pin(
        ECOLOGY_AUDIT / "general_ecology_saved_origin_join_20261202.py"), "worlds": result,
        "readable_player_records": len(known), "paid_player_rows": sum(len(p["paid_rows"]) for p in known),
        "malformed_player_records": counts, "native_purchase_pairs": purchases,
        "limits": ["Archived private QA captures, including a detached world with natural entities. No inspection "
                   "of current user saves. Same-UUID observations across two save images are not independent players.",
                   "Saved paid carriers without an owner file are not counted as corrupt player records. "
                   "This sample does not rule out loss between separate save images."],
        "save_writes": 0, "native_game_status": "NOT_RUN", "formal_reference_credit": 0}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
