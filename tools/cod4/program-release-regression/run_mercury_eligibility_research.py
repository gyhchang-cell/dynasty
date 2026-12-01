"""Separate room participation, saved progress and arrow provenance."""

from copy import deepcopy
import json
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object
from run_fixture import (
    BLOCK_ENTITY, DUNGEON, KINDS, MC, MECHANISM, OLD_BASELINE, PLAYER, SERVER_LEVEL, SERVER_PLAYER, BlockState,
)
from run_mercury_old_arrow import NATIVE, OWNER, PROJECTILE, LegacyFixture, active_snapshot, old_save
from run_mercury_reload import SAVE, stored_room


COMPOUND = MC + "nbt/CompoundTag"
PROJECTILE_SAVE = Method(PROJECTILE, "m_7380_", f"(L{COMPOUND};)V")
PROJECTILE_LOAD = Method(PROJECTILE, "m_7378_", f"(L{COMPOUND};)V")
INTERACT = Method(BLOCK_ENTITY, "interact", f"(L{PLAYER};)V")


class ArrowCustody:
    """Handle the UUID primitives used by the native projectile serializer."""

    def __init__(self, adapter, owners):
        self.adapter = adapter
        self.owners = owners

    def __getattr__(self, name):
        return getattr(self.adapter, name)

    def invoke(self, method, receiver, args):
        if method.owner == COMPOUND:
            if method.name == "m_128362_":
                receiver[args[0]] = args[1]
                return None
            if method.name == "m_128403_":
                return isinstance(receiver.get(args[0]), UUID)
            if method.name == "m_128342_":
                return receiver[args[0]]
        if (method.owner, method.name) == (SERVER_LEVEL, "m_8791_"):
            return self.owners.get(args[0])
        return self.adapter.invoke(method, receiver, args)


def seed_room(seed, **values):
    patched = deepcopy(seed)
    [room] = patched["Rooms"].values()
    room.update(values)
    return patched, room


def migration_controls(classes, seed, cells):
    for complete in (False, True):
        # Archived early schema has no per-eye timestamps. Remove timed fields
        # in this synthetic compatibility control, leaving the real layout.
        variant, room = seed_room(seed, Progress=56 if complete else 24, Completed=complete, WorldReward=1,
                                  Players=[str(OWNER)], Shortcuts=["fixture_existing_shortcut"])
        for field in ("RequiredTargets", "TimedTrial", "TrialRunning", "TrialFailed", "TrialTicks",
                      "TrialLastUpdate", "OpeningTicks"):
            room.pop(field)
        fixture = LegacyFixture(classes, variant, cells)
        before = active_snapshot(fixture)
        fixture.core_tick(25000)
        after = active_snapshot(fixture)
        rebased = fixture.vm.invoke(SAVE, fixture.env.store, [{}])
        [row] = rebased["Rooms"].values()
        expect(row["Progress"] == room["Progress"] and row["Completed"] == complete and row["WorldReward"]
               and row["Players"] == room["Players"] and row["Shortcuts"] == room["Shortcuts"],
               "Legacy eye bits or one-time reward eligibility were discarded")
        expect(row["RequiredTargets"] == 56 and row["TimedTrial"] and not row["TrialRunning"],
               "Rebind failed to recover current core configuration")
        expect(after["exit_open"] == complete and row["OpeningTicks"] == (12 if complete else 0),
               "Completed old room was relocked or partial room opened")
        yield {"case": "legacy_completed_retains_exit_and_claims" if complete
                       else "legacy_two_eyes_retained_without_auto_completion",
               "status": "PASS", "fixture_kind": "synthetic_older_shape_on_pinned_real_layout",
               "before_core_tick": before, "after_core_tick": after, "legacy_fields": room, "resaved_fields": row}


def qualifying_path(classes, seed, cells, mode):
    [room] = seed["Rooms"].values()
    expect(room["Progress"] == 0 and not room["TrialRunning"], "Expected legacy idle seed")
    variant, _ = seed_room(seed, Progress=24)
    fixture = LegacyFixture(classes, variant, cells)
    second_id = UUID(int=22)
    second = Object(SERVER_PLAYER, {"position": (93.5, -25.25, 126.5), "spectator": False, "creative": False})
    fixture.env.players.append(second)
    fixture.core_tick(30000)
    fixture.move_inside()
    fixture.core_tick(30002)
    if mode == "outside":
        fixture.leave()
    elif mode == "creative":
        fixture.player.fields["creative"] = True
    elif mode == "spectator":
        fixture.player.fields["spectator"] = True
    elif mode == "very_far":
        fixture.player.fields["position"] = (900.0, -25.25, 126.5)
    adapter = ArrowCustody(fixture.env, {OWNER: fixture.player, second_id: second})
    fixture.vm.adapter = adapter
    fresh = fixture.arrow()
    fresh.fields.update(f_37246_=True, f_150164_=True)
    old = fixture.arrow()
    old.fields.update(f_37246_=True, f_150164_=True, fixture_release_tick=29900)
    before = active_snapshot(fixture)
    expect(before["running"] and before["eye_mask"] == 24, "Other player did not sustain the trial baseline")
    tags = []
    for shot in (fresh, old):
        tag = {}
        fixture.vm.invoke(PROJECTILE_SAVE, shot, [tag])
        tags.append(tag)
    expect(tags[0] == tags[1] == {"Owner": OWNER, "LeftOwner": True, "HasBeenShot": True},
           "Projectile owner NBT gained an attempt dimension or clock")
    restored = fixture.arrow()
    fixture.vm.invoke(PROJECTILE_LOAD, restored, [tags[1]])
    fixture.collision(restored, 30003)
    accepted = active_snapshot(fixture)
    expect(bool(accepted["completed"]) == (mode in ("outside", "creative", "inside")),
           f"Unexpected projectile participant baseline: {mode}")
    return {"case": f"reloaded_projectile_of_{mode}_shooter", "shooter": mode,
            "status": "BASELINE_ADMITS" if accepted["completed"] else "BASELINE_REJECTS",
            "before_hit": before, "after_hit": accepted, "same_owner_tag": tags[1],
            "modeled_launch_ticks": [fresh.fields["fixture_release_tick"], old.fields["fixture_release_tick"]]}


def ordinary_seal(classes, seed, cells):
    fixture = LegacyFixture(classes, seed, cells)
    fixture.move_inside()
    position = (93, -26, 126)
    kind = fixture.env.static(KINDS, "SEAL", f"L{KINDS};")
    room_instance = fixture.core.fields["instance"]
    part = fixture.vm.new(BLOCK_ENTITY)
    part.fields.update(instance=room_instance, roomId="entrance", mechanismId="fixture_entrance_seal",
                       controller=fixture.core.fields["controller"], symbol=0, markers=[],
                       f_58857_=fixture.env.world, f_58858_=position)
    block = Object(MECHANISM, {"kind": kind})
    fixture.env.states[position] = BlockState(block, {"OPEN": False, "ACTIVE": False, "STAGE": 0})
    fixture.env.blocks[position] = part
    fixture.vm.invoke(INTERACT, part, [fixture.player])
    common = fixture.env.store.fields["rooms"]
    expect(set(common) == {f"{room_instance}/mercury", f"{room_instance}/entrance"}, "Seal targeted a different room")
    entrance = common[f"{room_instance}/entrance"].fields
    mercury = common[f"{room_instance}/mercury"].fields
    expect(entrance["progress"] == 1 and not entrance["trialRunning"] and not entrance["timedTrial"]
           and not mercury["progress"] and fixture.env.states[position].values["ACTIVE"],
           "Ordinary untimed seal was changed or crossed into Mercury")
    return {"case": "ordinary_seal_uses_shared_record_target_without_trial", "status": "PASS",
            "entrance_mask": entrance["progress"], "mercury_mask": mercury["progress"]}


def main():
    fixed = json.loads(OLD_BASELINE.read_text())["members"]
    classes, binding = inputs({n.removesuffix(".class") for n in fixed} | {
        DUNGEON + cls for cls in ("ChenshaMercuryMoat", "WangsiLoop", "WangsiSluice")
    }, NATIVE)
    expect(all(binding["shared_executed_class_sha256"][k.removesuffix(".class")] == v for k, v in fixed.items()),
           "Mercury release drift")
    seed, cells, save = old_save()
    print(json.dumps({
        "task": "COD2-DUN-01 original lines 14, 673, 853-856, 889-891",
        "binding": binding, "historical_idle_save": save, "legacy_compatibility": list(migration_controls(classes, seed, cells)),
        "shared_other_caller_control": ordinary_seal(classes, seed, cells),
        "eligibility": [qualifying_path(classes, seed, cells, mode)
                        for mode in ("inside", "outside", "creative", "spectator", "very_far")],
        "limits": [
            "Legacy progressed and completed cases are constructed controls. The bound old save is idle with zero eyes.",
            "Compare the base Projectile owner tag plus actual hit methods. Whole arrow entity serialization, "
            "authoritative launch capture, chunk scheduler and genuine multiplayer remain untested.",
            "The comparison exposes the current owner filter. New restrictions on creative or teammates need an explicit gameplay decision.",
        ],
        "formal_reference_credit_added": 0, "native_game_status": "NOT_RUN", "production_writes": 0,
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
