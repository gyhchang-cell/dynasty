"""Cross-pair the released Mercury room tag and separately saved exit chunk."""

from copy import deepcopy
import json

from deadline_loot_inputs import checked, expect, inputs
from release_program import Evaluator, Method, Object
from run_fixture import AUDIT, BLOCK_ENTITY, BLOCK_STATE, DUNGEON, LEVEL, OLD_BASELINE, POSITION, pin
from run_mercury_gate_opening import COLLISION, COLLISION_CONTEXT, GateCollision
from run_mercury_occupancy_handoff import before_deadline
from run_mercury_old_arrow import LegacyFixture, NATIVE, old_save
from run_mercury_reload import SAVE


PRIOR = "resume-20261203/cod2-mercury-occupancy-handoff.json"
PRIOR_SHA = "45aae0174e164c90485c29ed67ffd05ea83cc556d54c00fa6ef9b11cce55a7e1"
TICK = Method(BLOCK_ENTITY, "tick", f"(L{LEVEL};L{POSITION};L{BLOCK_STATE};L{BLOCK_ENTITY};)V")


def capture(fixture, cells):
    # The real room encoder supplies the SavedData tag. The separate world
    # snapshot takes palette bits produced by the release's block updates.
    room = fixture.vm.invoke(SAVE, fixture.env.store, [{}])
    world_cells = {}
    for pos, (original, palette) in cells.items():
        fields = fixture.env.blocks[pos].fields
        props = fixture.env.states[pos].values
        tag = deepcopy(original)
        for key in ("DoorTicks", "VisualPhase", "VisualTime", "VisualTicks", "VisualDuration"):
            tag[key] = fields[key[0].lower() + key[1:]]
        world_cells[pos] = (tag, palette | {
            "open": str(bool(props["OPEN"])).lower(), "active": str(bool(props["ACTIVE"])).lower(),
            "stage": str(props["STAGE"]),
        })
    return room, world_cells


def exit_view(f):
    [room] = f.env.store.fields["rooms"].values()
    exit = f.markers["mercury_exit"]
    pos = exit.fields["f_58858_"]
    state = f.env.states[pos]
    shape = Evaluator(f.vm.classes, GateCollision(f)).invoke(
        COLLISION, state.block, [state, f.env.world, pos, Object(COLLISION_CONTEXT)],
    )
    return {"room_eyes": room.fields["progress"], "room_complete": bool(room.fields["completed"]),
            "opening_ticks": room.fields["openingTicks"], "exit_open": bool(state.values["OPEN"]), "shape": shape}


def tick_exit(f, tick):
    part = f.markers["mercury_exit"]
    pos = part.fields["f_58858_"]
    f.env.tick = tick
    f.vm.invoke(TICK, None, [f.env.world, pos, f.env.states[pos], part])


def pairings(classes, seed, cells):
    live, state = before_deadline(classes, seed, cells)
    before_room, closed_chunk = capture(live, cells)
    live.collision(live.arrow(), state["tick"] + 1)
    opening_room, _ = capture(live, cells)
    for tick in range(state["tick"] + 2, state["tick"] + 13, 2):
        live.core_tick(tick)
    after_room, open_chunk = capture(live, cells)
    expect(exit_view(live) == {"room_eyes": 56, "room_complete": True, "opening_ticks": 12,
                               "exit_open": True, "shape": "empty_shape"}, "A real completed exit snapshot is required")

    out = {}
    for case, room, chunk, after_open in (
        ("old_room_new_chunk", before_room, open_chunk, False),
        ("new_room_old_chunk", after_room, closed_chunk, True),
        ("opening_room_new_chunk", opening_room, open_chunk, False),
        ("both_new", after_room, open_chunk, True),
    ):
        f = LegacyFixture(classes, room, chunk, full=True)
        prior = exit_view(f)
        tick_exit(f, 2000)
        after = exit_view(f)
        expect(after["exit_open"] is after_open and after["shape"] == ("empty_shape" if after_open else "full_cube")
               and after["room_eyes"] == prior["room_eyes"] and after["opening_ticks"] == prior["opening_ticks"],
               f"Exit marker did not reconcile against restored room state for {case}")
        out[case] = {"before_any_tick": prior, "after_exit_first_tick": after}

    f = LegacyFixture(classes, before_room, open_chunk, full=True)
    pos = f.markers["mercury_exit"].fields["f_58858_"]
    f.player.fields["position"] = tuple(n + 0.5 for n in pos)
    tick_exit(f, 2000)
    protected = exit_view(f)
    f.leave()
    f.core_tick(2002)
    safe_closed = exit_view(f)
    expect(protected["exit_open"] and protected["room_eyes"] == 24 and not safe_closed["exit_open"],
           "The safety hold did not remain temporary after the occupant stepped out")
    out["occupied_stale_exit"] = {"at_first_tick_with_occupant": protected, "after_leaving_and_core_tick": safe_closed}

    f = LegacyFixture(classes, after_room, closed_chunk, full=True)
    pos = f.markers["mercury_exit"].fields["f_58858_"]
    detached = f.env.blocks.pop(pos)
    f.core_tick(2000)
    while_absent = exit_view(f)
    f.env.blocks[pos] = detached
    tick_exit(f, 2002)
    presented = exit_view(f)
    expect(not while_absent["exit_open"] and presented["exit_open"] and presented["room_complete"],
           "Late marker did not sync from the same restored finished room")
    out["old_chunk_marker_arrives_after_core"] = {
        "detached_palette_readback": while_absent, "first_present_exit_tick": presented,
    }
    return out


def main():
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    baseline = {name.removesuffix(".class"): sha for name, sha in json.loads(OLD_BASELINE.read_text())["members"].items()}
    names = set(baseline) | {DUNGEON + name for name in ("ChenshaMercuryMoat", "WangsiLoop", "WangsiSluice")}
    classes, binding = inputs(names, NATIVE)
    expect(all(binding["shared_executed_class_sha256"][n] == sha for n, sha in baseline.items()),
           "Released Mercury class drift")
    seed, cells, archive = old_save()
    receipt = {"scope": "COD2 late Mercury exit marker and separate room/Anvil snapshots",
               "archive": archive, "prior": prior, "binding": binding, "cases": pairings(classes, seed, cells),
               "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
               "limits": ["The archived idle room and marker geometry are read-only native inputs. The newer "
                          "snapshot pairs, later marker admission and occupant are constructed in memory.",
                          "The release executes the room codec, marker registration and collision-shape branch. "
                          "No Anvil write order, swept collision, chunk scheduler or client was exercised."]}
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
