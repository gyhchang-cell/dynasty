"""Exercise Forge projectile dispatch and Mercury deadline from an actual idle save."""

import argparse
from collections import Counter
import json
import sys
from uuid import UUID
import zlib

from deadline_loot_inputs import body_hash, checked, expect, inputs
from release_program import Evaluator, Method, Object
from run_fixture import (
    BLOCK_ENTITY, BLOCK_STATE, DUNGEON, BlockState, Fixture, KINDS, LEVEL, LIVING, MARKERS, MC, MECHANISM,
    OLD_BASELINE, OLD_MARKERS, ROOT, SERVER_LEVEL, SERVER_PLAYER, pin,
)
from run_mercury_reload import LOAD, SAVE, RoomTags, stored_room


PROJECTILE = MC + "world/entity/projectile/Projectile"
ARROW = MC + "world/entity/projectile/AbstractArrow"
HIT = MC + "world/phys/BlockHitResult"
BLOCK = MC + "world/level/block/Block"
ENTITY = MC + "world/entity/Entity"
STATE_BASE = MC + "world/level/block/state/BlockBehaviour$BlockStateBase"
NATIVE = {
    PROJECTILE: "a27c76d52d5489c09e20a01f5ae03e3127d14222ae0414e47970ffbc494ce763",
    ARROW: "546cef69fd87b6c4cdba6d3b7d7b908f84f573ee4c019cfd95e7f7a512dabcca",
    STATE_BASE: "2d0e63e450caead1710a462bc66ce913083a8c22e25be23e4e1cdaddb5d73e12",
}
ARROW_BLOCK = Method(ARROW, "m_8060_", f"(L{HIT};)V")
OWNER = UUID(int=1)


def block_pos(packed):
    def signed(value, bits):
        value &= (1 << bits) - 1
        return (value ^ (1 << (bits - 1))) - (1 << (bits - 1))
    return signed(packed >> 38, 26), signed(packed, 12), signed(packed >> 12, 26)


def region_chunk(image, x, z, decode):
    expect(0 <= x < 32 and 0 <= z < 32, "Chunk outside this legacy region")
    slot = (z * 32 + x) * 4
    start = int.from_bytes(image[slot:slot + 3], "big") * 4096
    sectors = image[slot + 3]
    length = int.from_bytes(image[start:start + 4], "big")
    expect(start >= 8192 and 1 < length < sectors * 4096 - 3 and start + 4 + length <= len(image),
           "Invalid legacy chunk allocation")
    expect(image[start + 4] == 2, "Expected stored zlib Anvil chunk")
    record = decode(zlib.decompress(image[start + 5:start + 4 + length]))
    expect((record["xPos"], record["zPos"]) == (x, z), "Chunk header does not match target")
    return record


def block_palette(chunk, pos):
    x, y, z = pos
    [section] = [s for s in chunk["sections"] if s["Y"] == y // 16]
    state = section["block_states"]
    entries = state["palette"]
    if len(entries) == 1:
        return entries[0]
    width = max(4, (len(entries) - 1).bit_length())
    index = ((y % 16) * 16 + z % 16) * 16 + x % 16
    word, slot = divmod(index, 64 // width)
    return entries[(state["data"][word] >> (slot * width)) & ((1 << width) - 1)]


def old_save():
    decoder = checked(ROOT / "tools/architecture/nbt_read.py",
                      "a9249becfc68a3e8d9d21cd3560f0b895e355f4aeb410ba7c615b09da440161b")
    sys.path.insert(0, str(decoder.parent))
    from nbt_read import read

    snapshot = json.loads(OLD_MARKERS.read_text())["native_file_pair_snapshots"][0]
    data, region = (checked(ROOT / snapshot[key]["path"], snapshot[key]["sha256"])
                    for key in ("state_store", "anvil_file"))
    store = read(data.read_bytes())
    options = [(key, value) for key, value in store["data"]["Rooms"].items()
               if body_hash(key.encode()) == snapshot["instance_room_key_sha256"]]
    [(room_key, room)] = options
    expect(all(room[key] == value for key, value in snapshot["room_flags"].items()), "Room flags mismatch")
    picture = region.read_bytes()
    stamps = {tuple(cell["position"]): cell for cell in snapshot["cells"]}
    records = {}
    chunks = {coord: region_chunk(picture, *coord, read) for coord in {tuple(c["chunk"]) for c in stamps.values()}}
    for chunk in chunks.values():
        records.update({(b["x"], b["y"], b["z"]): b for b in chunk["block_entities"]})
    cells = {}
    for position, stamp in stamps.items():
        tag = records[position]
        raw_uuid = b"".join(word.to_bytes(4, "big", signed=True) for word in tag["DungeonInstance"])
        expect(f"{UUID(bytes=raw_uuid)}/{tag['Room']}" == room_key, "Different block entity instance")
        expect(tag["Mechanism"] == stamp["marker"] and tag["Symbol"] == stamp["symbol"]
               and tag["DoorTicks"] == stamp["door_ticks"], "Legacy marker drift")
        palette = block_palette(chunks[tuple(stamp["chunk"])], position)
        expect((palette["Name"], palette["Properties"]) == (stamp["block"], stamp["palette_properties"]),
               "Legacy block state differs from the Anvil receipt")
        cells[position] = (tag, palette["Properties"])
    [core_pos] = [position for position, (tag, _) in cells.items() if tag["Mechanism"] == "mercury_core"]
    expect({block_pos(tag["Controller"]) for tag, _ in cells.values()} == {core_pos},
           "Markers do not resolve to the same core")
    binding = {"state": pin(data), "region": pin(region), "geometry_receipt": pin(OLD_MARKERS),
               "nbt_decoder": pin(decoder), "room_key_sha256": body_hash(room_key.encode()),
               "data_version": store["DataVersion"], "saved_room_flags": snapshot["room_flags"],
               "legacy_markers": len(cells), "anvil_chunks": sorted(chunks)}
    return {"Version": store["data"]["Version"], "Rooms": {room_key: room}}, cells, binding


class ProjectileWorld(RoomTags):
    owner_loaded = True

    @staticmethod
    def evaluate(method):
        if method.name == "m_9236_" and method.owner in (PROJECTILE, ARROW):
            return False
        if (method.owner, method.name) == (STATE_BASE, "m_60734_"):
            return False
        return RoomTags.evaluate(method)

    def invoke(self, method, receiver, args):
        if method.name == "m_9236_" and method.owner in (PROJECTILE, ARROW):
            return self.world
        if (method.owner, method.name) == (ENTITY, "m_213877_"):
            return receiver.fields.get("removed", False)
        if method.owner == LIVING and method.name in ("m_6084_", "m_5833_"):
            return self.player_method(method.name, receiver, args)
        if (method.owner, method.name) == (SERVER_LEVEL, "m_8791_"):
            return self.players[0] if self.owner_loaded and args[0] == OWNER else None
        if (method.owner, method.name) == (LEVEL, "m_8055_"):
            return self.states[args[0]]
        if (method.owner, method.name) == (BLOCK_STATE, "m_60669_"):
            return self.vm.invoke(Method(STATE_BASE, method.name, method.descriptor), receiver, args)
        if (method.owner, method.name) == (STATE_BASE, "m_60734_"):
            return receiver.block
        if (method.owner, method.name) == (BLOCK, "m_5581_"):
            return self.vm.invoke(Method(MECHANISM, method.name, method.descriptor), receiver, args)
        return super().invoke(method, receiver, args)


class LegacyFixture(Fixture):
    def __init__(self, classes, seed, cells, full=False):
        super().__init__(classes)
        # Keep the parent fixture's block/level objects. Route calls through the
        # projectile-aware adapter and retain the real instance key from disk.
        world = ProjectileWorld()
        world.__dict__.update(vars(self.env))
        self.env = world
        self.vm = world.vm = Evaluator(classes, world)
        [key] = seed["Rooms"]
        instance = key.removesuffix("/mercury")
        active_positions = set(cells) if full else set(self.env.blocks)
        for position in sorted(active_positions):
            tag, properties = cells[position]
            part = self.env.blocks.get(position)
            if part is None:
                marker_type = self.env.static(KINDS, "DOOR", "L" + KINDS + ";")
                part = self.vm.new(BLOCK_ENTITY)
                self.env.states[position] = BlockState(Object(MECHANISM, {"kind": marker_type}), {})
                self.env.blocks[position] = part
            self.env.states[position].values = {
                "OPEN": properties["open"] == "true", "ACTIVE": properties["active"] == "true",
                "STAGE": int(properties["stage"]),
            }
            part.fields.update(instance=instance, roomId=tag["Room"], mechanismId=tag["Mechanism"],
                               controller=block_pos(tag["Controller"]), symbol=tag["Symbol"],
                               markers=[], timedTrial=bool(tag["TimedTrial"]), requiredTargets=tag["RequiredTargets"],
                               doorTicks=tag["DoorTicks"], visualDuration=tag["VisualDuration"],
                               visualPhase=tag["VisualPhase"], visualTicks=tag["VisualTicks"], visualTime=tag["VisualTime"],
                               f_58857_=self.env.world, f_58858_=position)
        self.env.marker_names = tuple({part.fields["mechanismId"] for part in self.env.blocks.values()})
        core, _ = cells[self.core.fields["f_58858_"]]
        self.core.fields.update(areaMin=block_pos(core["AreaMin"]), areaMax=block_pos(core["AreaMax"]),
                                markers=[p for n in core["Markers"] if (p := block_pos(n)) in self.env.blocks])
        self.env.store = self.vm.invoke(LOAD, None, [seed])
        expect(set(self.env.store.fields["rooms"]) == {key}, "Old-room key not loaded uniquely")

    def arrow(self):
        return Object(ARROW, {"f_37244_": OWNER, "f_150163_": None, "fixture_release_tick": self.env.tick})

    def collision(self, projectile, tick, eye=2):
        self.env.tick = tick
        marker = self.markers[f"eye_{eye}"]
        hit = Object(HIT, {"position": marker.fields["f_58858_"]})
        # Execute the native entry through Projectile/state/block dispatch. Stop
        # immediately before the subsequent embed/velocity/sound instructions.
        self.vm.execute(ARROW_BLOCK, {0: projectile, 1: hit}, 0, stop_before=20)


def active_snapshot(fixture):
    return fixture.snapshot() | {"trial_last_update": stored_room(fixture).fields["trialLastUpdate"]}


def verify_fields(fixture, condition):
    state = active_snapshot(fixture)
    expect(all(state[k] == value for k, value in condition.items()), f"Unexpected room fields: {state}")
    return state


def door_counts(fixture):
    return dict(Counter(part.fields["mechanismId"] for pos, part in fixture.env.blocks.items()
                        if fixture.env.states[pos].values["OPEN"]))


def cases(classes, seed, cells):
    fixture = LegacyFixture(classes, seed, cells, full=True)
    idle_doors = {"trial_entry": 20, "trial_entry_side_24": 8, "trial_entry_side_39": 8}
    before = verify_fields(fixture, {"trial_last_update": 332, "eye_mask": 0, "entry_open": True, "exit_open": False})
    expect(door_counts(fixture) == idle_doors, "Legacy door ensemble differs")
    fixture.env.players.clear()
    fixture.core_tick(20000)
    idle = verify_fields(fixture, {"trial_last_update": 20000, "eye_mask": 0, "entry_open": True, "exit_open": False,
                                   "running": False, "failed": False, "trial_ticks": 0})
    saved = fixture.vm.invoke(SAVE, fixture.env.store, [{}])
    resumed = LegacyFixture(classes, saved, cells, full=True)
    resumed.core_tick(42000)
    second_idle = verify_fields(resumed, {"trial_last_update": 42000, "eye_mask": 0, "trial_ticks": 0,
                                          "running": False, "side_open": True, "exit_open": False})
    expect(door_counts(resumed) == idle_doors, "Idle reload closed or opened the wrong markers")
    resumed.move_inside()
    resumed.core_tick(42002)
    start = verify_fields(resumed, {"trial_last_update": 42002, "trial_ticks": 0, "running": True,
                                   "entry_open": False, "side_open": False, "exit_open": False})
    expect(not door_counts(resumed), "A cell stayed open without an occupant")
    yield {"case": "byte_bound_idle_reload", "status": "PASS", "states": [before, idle, second_idle, start],
           "idle_open_cells": idle_doors, "active_open_cells": door_counts(resumed)}

    obstructed = LegacyFixture(classes, saved, cells, full=True)
    block = obstructed.markers["trial_entry_side_24"].fields["f_58858_"]
    bystander = Object(SERVER_PLAYER, {"position": tuple(n + 0.5 for n in block),
                                      "spectator": False, "creative": True})
    obstructed.env.players.append(bystander)
    obstructed.core_tick(42000)
    obstructed.move_inside()
    obstructed.core_tick(42002)
    expect(door_counts(obstructed) == {"trial_entry_side_24": 1}, "Door collision exception too broad")
    kept = active_snapshot(obstructed)
    obstructed.env.players.remove(bystander)
    obstructed.core_tick(42004)
    expect(not door_counts(obstructed), "Vacated door cell failed to close")
    yield {"case": "idle_reload_occupied_door_safety", "status": "PASS", "protected_cell": block,
           "when_occupied": kept, "after_exit": active_snapshot(obstructed)}

    outcomes = (
        ("fresh_before_deadline", 1201, "before_core", True, True),
        ("old_arrow_deadline_before_core", 1202, "before_core", True, False),
        ("old_arrow_deadline_after_core", 1202, "after_core", True, False),
        ("old_arrow_after_retreat_idle", 1206, "idle", True, False),
        ("old_arrow_after_next_attempt_starts", 1208, "retry", True, False),
        ("unresolved_owner_control", 1208, "retry", False, False),
        ("fresh_arrow_in_retry", 1209, "retry", True, True),
    )
    for name, at, order, owner_loaded, should_commit in outcomes:
        fixture = LegacyFixture(classes, seed, cells)
        offset = 30000
        fixture.core_tick(offset)
        fixture.move_inside()
        fixture.core_tick(offset + 2)
        fixture.collision(fixture.arrow(), offset + 3, 0)
        fixture.core_tick(offset + 4)
        fixture.collision(fixture.arrow(), offset + 5, 1)
        fixture.core_tick(offset + 6)
        old = fixture.arrow()
        for time in range(8, 1201, 2):
            fixture.core_tick(offset + time)
        expect(stored_room(fixture).fields["trialTicks"] == 1198, "Expected actual 1198-tick checkpoint")
        if order != "before_core":
            fixture.core_tick(offset + 1202)
        if order in ("idle", "retry"):
            fixture.leave()
            fixture.core_tick(offset + 1206)
        if order == "retry":
            fixture.move_inside()
            fixture.core_tick(offset + 1208)
        shot = fixture.arrow() if name.startswith("fresh_") else old
        fixture.env.owner_loaded = owner_loaded
        before = active_snapshot(fixture)
        expect(before["eye_mask"] == 24 and before["exit_open"] is False, f"Bad callback baseline: {name}")
        expect(before["failed"] == (order == "after_core") and before["running"] == (order in ("before_core", "retry")),
               f"Callback phase mismatch: {name}")
        fixture.collision(shot, offset + at)
        after = active_snapshot(fixture)
        expect(after["completed"] == (after["eye_mask"] == 56), f"Completion and eye mask disagree: {name}")
        expect(after["eye_active"] == [True, True, after["completed"]], f"Unexpected rendered marker bit: {name}")
        # The released callback accepts all timely and stale hits with a resolved owner.
        expect(after["completed"] == owner_loaded, f"Released baseline changed: {name}")
        if name.startswith("old_arrow"):
            expect(shot.fields["fixture_release_tick"] == offset + 6, "Old arrow lost its modeled provenance")
        if order == "before_core" and at == 1202:
            fixture.core_tick(offset + 1202)
            verify_fields(fixture, {"completed": True, "failed": False, "exit_open": False})
        yield {"case": name, "status": "PASS" if after["completed"] == should_commit else "KNOWN_FAIL",
               "expected_commit": should_commit, "launch_tick_fixture": shot.fields["fixture_release_tick"],
               "arrival_tick": offset + at, "before": before, "after_hit": after,
               "executed_methods": sorted(f"{a}.{b}" for a, b in fixture.vm.hits)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Fail when an expired arrow is accepted")
    args = parser.parse_args()
    old = json.loads(OLD_BASELINE.read_text())["members"]
    names = {n.removesuffix(".class") for n in old} | {
        DUNGEON + cls for cls in ("ChenshaMercuryMoat", "WangsiLoop", "WangsiSluice")
    }
    classes, bindings = inputs(names, NATIVE)
    expect(all(bindings["shared_executed_class_sha256"][n.removesuffix(".class")] == sha for n, sha in old.items()),
           "Released timed-room class drift")
    seed, cells, evidence = old_save()
    outcomes = list(cases(classes, seed, cells))
    print(json.dumps({
        "task": "COD2-DUN-01 cod2.txt lines 14, 673, 853-856, 889-891",
        "bindings": bindings, "historic_save": evidence, "cases": outcomes, "native_game_status": "NOT_RUN",
        "limits": [
            "Read all sixty matching Anvil block entities and their block-state palettes from the project QA copy. "
            "The idle reload exercises all sixty. The deadline cases use seven representative markers.",
            "Other rooms and the environment hazard are outside this isolated scenario.",
            "Arrows and BlockHitResults are modeled. Forge AbstractArrow, Projectile and BlockStateBase execute "
            "through the released Dynasty callback up to embedding. Projectile travel, launching, loader order "
            "and old projectile persistence across a server restart are outside this evidence.",
        ],
    }, indent=2))
    return int(args.strict and any(case["status"] == "KNOWN_FAIL" for case in outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
