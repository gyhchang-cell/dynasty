"""Round-trip released Mercury Gate room state across a synthetic restart."""

import json
from uuid import UUID

from release_program import Evaluator, Method
from run_fixture import (
    AUDIT, DUNGEON, MC, OLD_MARKERS, ROOM, STORE, Case, Cursor, Fixture,
    WorldAdapter, at_deadline, load_release, pin, start,
)


TAG = MC + "nbt/Tag"
COMPOUND = MC + "nbt/CompoundTag"
LIST = MC + "nbt/ListTag"
STRING = MC + "nbt/StringTag"
PHASE = DUNGEON + "DungeonMechanism$Phase"
SAVE = Method(STORE, "m_7176_", f"(L{COMPOUND};)L{COMPOUND};")
LOAD = Method(STORE, "load", f"(L{COMPOUND};)L{STORE};")


class RoomTags(WorldAdapter):
    """Native tag operations used by the released store and controller."""

    def new(self, owner):
        if owner == COMPOUND:
            return {}
        if owner == LIST:
            return []
        return super().new(owner)

    def instance_of(self, value, owner):
        if owner == "java/lang/String" or owner == TAG:
            return isinstance(value, str)
        if owner == "java/util/UUID":
            return isinstance(value, UUID)
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == COMPOUND:
            return self.compound(name, receiver, args)
        if owner == LIST:
            if name == "<init>":
                return None
            if name == "iterator":
                return Cursor(receiver)
            if name == "add":
                receiver.append(args[0])
                return True
        if (owner, name) in ((STRING, "m_129297_"), (TAG, "m_7916_")):
            return args[0] if args else receiver
        if (owner, name) == (PHASE, "name"):
            return receiver.fields["name"]
        if (owner, name) == (PHASE, "valueOf"):
            if args[0] not in {"IDLE", "WARNING", "ACTIVE", "RECOVERY"}:
                raise ValueError("Only valid phase tags are supported by this fixture")
            return self.static(PHASE, args[0], f"L{PHASE};")
        return super().invoke(method, receiver, args)

    @staticmethod
    def compound(name, tag, args):
        if name == "<init>":
            return None
        if name == "m_128431_":
            return tuple(tag)
        key = args[0]
        if name in {"m_128405_", "m_128379_", "m_128359_", "m_128356_", "m_128365_"}:
            old = tag.get(key)
            tag[key] = args[1]
            return old
        if name == "m_128441_":
            return key in tag
        defaults = {"m_128451_": 0, "m_128454_": 0, "m_128471_": False,
                    "m_128461_": "", "m_128437_": [], "m_128469_": {}}
        if name in defaults:
            return tag.get(key, defaults[name])
        raise ValueError(f"Unsupported fixture NBT call {name}")

    @staticmethod
    def java_method(owner, name, instance, values):
        if (owner, name) == ("java/lang/Math", "max"):
            return max(values)
        if (owner, name) == ("java/util/UUID", "fromString"):
            return UUID(values[0])
        if (owner, name) == ("java/util/UUID", "toString"):
            return str(instance)
        if (owner, name) == ("java/util/Map", "forEach"):
            for key, value in instance.items():
                values[0](key, value)
            return None
        if owner in {"java/util/Map", "java/util/Set"}:
            if name == "clear":
                instance.clear()
                return None
            if name == "iterator":
                return Cursor(instance)
            if name == "add":
                existed = values[0] in instance
                instance.add(values[0])
                return not existed
        return WorldAdapter.java_method(owner, name, instance, values)


def stored_room(fixture):
    [room] = fixture.env.store.fields["rooms"].values()
    return room


def replace_store(classes, nbt_vm, before):
    tag = nbt_vm.invoke(SAVE, before.env.store, [{}])
    resumed = Fixture(classes)
    resumed.env.store = nbt_vm.invoke(LOAD, None, [tag])
    resumed.move_inside()
    # Re-save the loaded native model before any tick and compare the entire payload.
    if nbt_vm.invoke(SAVE, resumed.env.store, [{}]) != tag:
        raise AssertionError("Round-trip changed the released room payload")
    [room] = tag["Rooms"].values()
    return resumed, room


def two_eyes(classes):
    before = start(classes)
    before.hit(0, 103)
    before.core_tick(104)
    before.hit(1, 105)
    before.core_tick(106)
    return before


def run_cases(classes, nbt_vm):
    active = Case("active_reload")
    before = two_eyes(classes)
    # Exercise the actual list write/read paths alongside the timed state.
    stored_room(before).fields["shortcuts"].add("fixture_route")
    stored_room(before).fields["rewardedPlayers"].add(UUID("d794eed7-0f66-4e6f-a93f-2da47e71d045"))
    started, restart_tag = replace_store(classes, nbt_vm, before)
    active.expect(started, "room clock and eyes restored before visual reconciliation",
                  {"eye_mask": 24, "running": True, "trial_ticks": 4, "entry_open": True,
                   "eye_active": [False] * 3})
    started.core_tick(2000)
    active.expect(started, "fresh core closes entrances and lights both eyes without elapsed catch-up",
                  {"eye_mask": 24, "running": True, "trial_ticks": 4, "entry_open": False,
                   "side_open": False, "eye_active": [True, True, False]})
    started.core_tick(2002)
    active.expect(started, "regular updates then continue the original attempt",
                  {"eye_mask": 24, "running": True, "trial_ticks": 6})

    failed = Case("failed_reload")
    before = at_deadline(classes)
    before.core_tick(1302)
    retake, timeout_tag = replace_store(classes, nbt_vm, before)
    retake.core_tick(1600)
    failed.expect(retake, "same occupied room stays failed after reload",
                  {"eye_mask": 24, "running": False, "failed": True, "trial_ticks": 1200,
                   "entry_open": True, "exit_open": False})
    retake.leave()
    retake.core_tick(1602)
    failed.expect(retake, "retreat unlocks retry and keeps the accepted eyes",
                  {"eye_mask": 24, "running": False, "failed": False, "entry_open": True})
    retake.move_inside()
    retake.core_tick(1604)
    failed.expect(retake, "next attempt starts with the restored eyes and a fresh clock",
                  {"eye_mask": 24, "running": True, "failed": False, "trial_ticks": 0})

    opening = Case("opening_reload")
    before = two_eyes(classes)
    before.hit(2, 107)
    before.core_tick(108)
    before.core_tick(110)
    reopened, opening_tag = replace_store(classes, nbt_vm, before)
    reopened.core_tick(3000)
    opening.expect(reopened, "four elapsed opening ticks restored, with no world-time jump",
                   {"eye_mask": 56, "completed": True, "opening_ticks": 4, "exit_open": False})
    for tick in (3002, 3004, 3006, 3008):
        reopened.core_tick(tick)
        opening.expect(reopened, f"continued opening at tick {tick}",
                       {"opening_ticks": tick - 2996, "exit_open": tick == 3008})
    return zip((active, failed, opening), (restart_tag, timeout_tag, opening_tag), strict=True)


def main():
    classes, release = load_release()
    nbt_vm = Evaluator({name: classes[name] for name in (ROOM, STORE)}, RoomTags())
    cases = list(run_cases(classes, nbt_vm))
    reports = [{
        "case": case.name, "persisted_room": tag, "offline_checks": case.checks,
        "evaluated_world_methods": sorted(f"{a}.{b}" for a, b in case.executed), "native_status": "NOT_RUN",
    } for case, tag in cases]
    totals = {status: sum(r["status"] == status for c, _ in cases for r in c.checks)
              for status in ("PASS", "FAIL")}
    output = {
        "task": "COD2-DUN-01 original lines 14 and 673; timed room saved-data handoff",
        "release": release, "historical_idle_geometry": pin(OLD_MARKERS),
        "historical_native_state_boundary": pin(AUDIT / "resume-20261126/cod2-mercury-historical-native-save-readback.json"),
        "codec_methods": sorted(f"{a}.{b}" for a, b in nbt_vm.hits),
        "scope": [
            "Released DungeonStateStore and DungeonRoomController save/load instructions run over an in-memory tag adapter.",
            "A fresh world with the historical idle marker geometry receives each decoded room. Old region files are never opened.",
            "No compressed Minecraft NBT I/O, exception path, real block-entity loading, or effective multiplayer reload was exercised.",
        ],
        "totals": totals, "cases": reports, "native_game_status": "NOT_RUN", "game_starts": 0,
    }
    print(json.dumps(output,ensure_ascii=False,indent=2))
    return int(totals["FAIL"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
