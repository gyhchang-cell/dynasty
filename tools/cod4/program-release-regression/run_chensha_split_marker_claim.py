"""Read archived coffin marker tags and replay their claim against separate saves."""

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import json
from uuid import UUID

from deadline_loot_inputs import ROOT, checked, expect, inputs
from release_program import Method, Object
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import uid
from run_army_settlement import COMMANDER_ID
from run_chensha_claim_admission import DEFINITION
from run_chensha_claim_reload import ESCROW, INSTANCE, LOOKUP, delivery_epochs
from run_chensha_claim_research import ALLY, DUNGEON, ENCOUNTERS, STATE, STORE
from run_chensha_coffin_use import (
    BLOCK_ENTITY_BASE, COMPOUND, KINDS, MESSAGE, PIECE, POS, CoffinUse, read_offset,
)
from run_fixture import AUDIT, BLOCK_ENTITY, MECHANISM, OLD_MARKERS, OLD_MARKERS_SHA, ROOM, pin
from run_mercury_old_arrow import block_palette, block_pos, region_chunk


MARKER_LOAD = Method(BLOCK_ENTITY, "m_142466_", f"(L{COMPOUND};)V")
PRIOR = "resume-20261203/cod2-chensha-coffin-use-boundary.json"
PRIOR_SHA = "67d28ef79bd1a40d13b934140f8d82e0d3fea97f7b16a3835fc6c22c179e99a9"
COFFIN_POS = (95, -46, 81)
CORE_POS = (88, -56, 76)


def archive_inputs():
    nbt = checked(ROOT / "tools/architecture/nbt_read.py", "a9249becfc68a3e8d9d21cd3560f0b895e355f4aeb410ba7c615b09da440161b")
    spec = spec_from_file_location("archived_chensha_nbt", nbt)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    reader = module.read
    records = json.loads(checked(OLD_MARKERS, OLD_MARKERS_SHA).read_text())["native_file_pair_snapshots"]
    observations = []
    for entry in records:
        region_file = entry["anvil_file"]
        state_file = entry["state_store"]
        region = checked(ROOT / region_file["path"], region_file["sha256"]).read_bytes()
        root = reader(checked(ROOT / state_file["path"], state_file["sha256"]).read_bytes())
        reads = {}
        for pos, mechanism, name in (
            (COFFIN_POS, "imperial_coffin", "dynasty:dungeon_imperial_coffin"),
            (CORE_POS, "vault_core", "dynasty:dungeon_core"),
        ):
            chunk = region_chunk(region, pos[0] >> 4, pos[2] >> 4, reader)
            [tag] = [b for b in chunk["block_entities"] if (b["x"], b["y"], b["z"]) == pos]
            block = block_palette(chunk, pos)
            expect(block["Name"] == name and tag["Room"] == "imperial_vault" and tag["Mechanism"] == mechanism
                   and block_pos(tag["Controller"]) == CORE_POS, "Different archived inner-coffin binding")
            reads[mechanism] = (tag, block)
        coffin, block = reads["imperial_coffin"]
        core, _ = reads["vault_core"]
        expect(coffin["DungeonInstance"] == core["DungeonInstance"] and coffin["EncounterOrigin"] == core["EncounterOrigin"]
               and not root["data"]["Encounters"] and not root["data"]["Rewards"], "The archived vault is not the idle binding")
        observations.append({"region": region_file, "dungeon_data": state_file, "coffin": coffin, "palette": block,
                             "instance": UUID(uid(coffin["DungeonInstance"])),
                             "origin": block_pos(coffin["EncounterOrigin"]), "encounters": 0, "rewards": 0})
    return observations


def as_pos(value):
    return value.fields["position"] if isinstance(value, Object) else value


class ArchivedCoffin(CoffinUse):
    def __init__(self, classes, archive):
        super().__init__(classes)
        self.archive = archive
        self.pos = COFFIN_POS
        self.kinds["CORE"] = Object(KINDS)
        self.coffin.fields["f_58858_"] = COFFIN_POS

    @staticmethod
    def evaluate(method):
        return (method == MARKER_LOAD or (method.owner, method.name) == (ENCOUNTERS, "validChenshaBinding")
                or CoffinUse.evaluate(method))

    def static(self, owner, name, descriptor):
        if owner == KINDS:
            return self.kinds.setdefault(name, Object(KINDS))
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token == (BLOCK_ENTITY_BASE, MARKER_LOAD.name):
            return None
        if token == (POS, "m_122022_"):
            return block_pos(args[0])
        if token == (POS, "m_121955_"):
            return tuple(x + y for x, y in zip(as_pos(receiver), as_pos(args[0]), strict=True))
        if token == (POS, "equals"):
            return as_pos(receiver) == as_pos(args[0])
        if token == (PIECE, "core"):
            expect(args == ["imperial_vault"], "Unexpected marker family")
            return tuple(x - y for x, y in zip(CORE_POS, self.archive["origin"], strict=True))
        return super().invoke(method, receiver, args)

    def read_marker(self, tag, *, palette_open=False):
        self.block_state.fields["open"] = palette_open
        loc = {0: self.coffin, 1: tag}
        # The native identity prefix ends before the unrelated marker list.
        # The suffix loads the encounter origin, validates it, and restores visuals.
        self.vm.execute(MARKER_LOAD, loc, 0, stop_before=111)
        self.vm.execute(MARKER_LOAD, loc, 479)

    def click(self, player):
        return self.use(player, (91.5, -45.5, 81.5))


def synthetic_root_for(epoch, instance):
    world_tag = deepcopy(epoch["dungeon"])
    key = str(INSTANCE) + "/" + DUNGEON
    expect(set(world_tag["Encounters"]) == {key}, "The two-player fixture encounter is ambiguous")
    world_tag["Encounters"][str(instance) + "/" + DUNGEON] = world_tag["Encounters"].pop(key)
    return world_tag


def replay(classes, observation):
    epoch = delivery_epochs(classes)["middle"]
    archive_tag = deepcopy(observation["coffin"])
    archive_tag["DungeonInstance"] = observation["instance"]
    world = ArchivedCoffin(classes, observation)
    marker_reader = world.vm.classes[BLOCK_ENTITY].method_body(MARKER_LOAD)
    positions = {r["offset"]: r for r in marker_reader}
    expect(positions[111]["op"] == "op_2a" and positions[479]["op"] == "op_2a"
           and positions[481]["constant"] == "EncounterOrigin", "Pinned marker load slice moved")
    restored_root = synthetic_root_for(epoch, observation["instance"])
    empty_authority = restored_root | {"Encounters": {}, "Rewards": {}}

    world.reload(empty_authority, epoch["players"])
    world.read_marker(archive_tag, palette_open=True)
    expect(world.coffin.fields["encounterOrigin"] == observation["origin"]
           and world.coffin.fields["instance"] == observation["instance"], "Original marker failed real load validation")
    baseline = world.delivered_quantities()
    denied = world.click(world.player)
    expect(denied["new_messages"] == [(str(COMMANDER_ID), MESSAGE + "sealed")] and not world.pending()
           and world.delivered_quantities() == baseline and not world.generated,
           "An open historical palette bypassed the missing encounter record")

    world.reload(restored_root, epoch["players"])
    pending = world.pending()
    marker_failures = {}
    for name, altered in (
        ("missing_origin", {k: v for k, v in archive_tag.items() if k != "EncounterOrigin"}),
        ("wrong_controller", archive_tag | {"Controller": archive_tag["EncounterOrigin"]}),
    ):
        world.read_marker(altered, palette_open=True)
        expect(world.coffin.fields["encounterOrigin"] is None, "Invalid binding was unexpectedly accepted")
        response = world.click(world.ally)
        expect(not response["new_messages"] and response["store_reads"] == 1 and world.pending() == pending
               and world.delivered_quantities() == baseline and not world.generated,
               "Missing marker binding modified the persisted player or dungeon reward")
        marker_failures[name] = response

    world.read_marker(archive_tag, palette_open=False)
    expect(world.vm.invoke(LOOKUP, world.store, [observation["instance"], DUNGEON, False]) is not None,
           "No defeated encounter is present under the archived instance key")
    for owner, slot in ((COMMANDER_ID, 1), (COMMANDER_ID, 2), (ALLY, 1)):
        world.open_slot(owner, slot)
    replies = [world.click(world.ally), world.click(world.player)]
    expect([reply["new_messages"][0][1] for reply in replies] == [MESSAGE + "claimed"] * 2
           and world.delivered_quantities() == {"first": [2, 1, 0], "second": [0, 0, 3]}
           and not world.generated and not world.transfers and all(v["units"] == 0 for v in world.pending().values()),
           "Old closed marker with completed authority did not finish both original claims")
    return {"new_open_palette_with_old_empty_authority": denied, "new_authority_with_invalid_marker": marker_failures,
            "old_closed_marker_reloaded_with_new_authority": replies, "quantity_after_recovery": world.delivered_quantities(),
            "pending_after_recovery": world.pending(), "regenerated": sum(world.generated.values())}


def main():
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    observations = archive_inputs()
    names = {DEFINITION, STATE, ENCOUNTERS, STORE, ESCROW, BLOCK_ENTITY, MECHANISM, ROOM}
    classes, binding = inputs(names, FORGE_INPUTS)
    offset, offset_pins = read_offset()
    result = replay(classes | {PIECE: offset}, observations[0])
    print(json.dumps({"scope": "COD2 two-player claim across archived coffin binding and separate saved authority",
                      "prior": prior, "binding": binding, "coffin_offset_classes": offset_pins,
                      "native_marker_observations": observations, "case_results": result,
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Three fixed archived Anvil/SavedData pairs are idle and contain no encounter or reward.",
                                 "Executed the shipped marker identity and encounter-origin load slices. The vault core "
                                 "offset comes from its matching archived core marker. New encounters, player inventory "
                                 "tags, changed palette and missing-marker examples are synthetic.",
                                 "The archived reports cannot establish a live defeated encounter, real packet ordering "
                                 "or persistence of a player's last partial reward delivery."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
