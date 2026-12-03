"""Measure the released Mercury clock after the last eligible entrant leaves."""

import json

from deadline_loot_inputs import checked, expect, inputs
from release_program import Method, Object
from run_fixture import AUDIT, DUNGEON, OLD_BASELINE, ROOM, SERVER_PLAYER, pin
from run_mercury_old_arrow import LegacyFixture, NATIVE, old_save
from run_mercury_reload import SAVE, stored_room


DEADLINE = 1302
ARTIFACT = "resume-20261126/cod2-mercury-native-fixture-tick-and-occupancy.json"
PARITY = "resume-20261129/cod2-mercury-third-eye-opening-parity.json"
RELOAD = "resume-20261126/cod2-mercury-room-save-reload-fixture-output.json"
TICK_ROOM = Method(ROOM, "tickRoom", "(JZ)Z")


def before_deadline(classes, seed, cells):
    f = LegacyFixture(classes, seed, cells, full=True)
    f.core_tick(100)
    f.move_inside()
    f.core_tick(102)
    f.collision(f.arrow(), 103, 0)
    f.core_tick(104)
    f.collision(f.arrow(), 105, 1)
    # Establish the known start with the real core and real dispatch. Advance
    # the earlier occupied time via the room method; the final clocks use the
    # shipped core and all archived marker positions.
    for tick in range(106, DEADLINE - 2, 2):
        f.vm.invoke(TICK_ROOM, stored_room(f), [tick, True])
    f.core_tick(DEADLINE - 2)
    state = f.snapshot()
    expect(state["running"] and state["trial_ticks"] == 1198 and state["eye_mask"] == 24
           and not state["entry_open"] and not state["exit_open"], "Did not reach the frame before the deadline")
    return f, state


def configure_player(fixture, mode):
    x, y, z = (a + 0.5 for a in fixture.core.fields["f_58858_"])
    inside = (93.5, -25.25, 126.5)
    positions = {
        "outside_bounds_inside_radius": (x + 95.5, y, z),
        "outside_at_radius": (x + 96, y, z),
        "creative_inside": inside,
        "spectator_inside": inside,
        "eligible_replacement_inside": inside,
    }
    player = Object(SERVER_PLAYER, {"position": positions[mode], "creative": mode == "creative_inside",
                                    "spectator": mode == "spectator_inside"})
    fixture.env.players[:] = [player]
    return player


def observe_deadline(classes, seed, cells, mode):
    f, before = before_deadline(classes, seed, cells)
    second = configure_player(f, mode)
    f.core_tick(DEADLINE)
    deadline = f.snapshot()
    advances = mode not in {"outside_at_radius", "spectator_inside"}
    remains_entered = mode == "eligible_replacement_inside"
    expect(deadline["trial_ticks"] == (1200 if advances else 1198)
           and deadline["running"] is not advances and deadline["failed"] is remains_entered
           and deadline["entry_open"] is advances and not deadline["exit_open"]
           and deadline["eye_mask"] == 24, f"Released deadline ordering changed for {mode}")
    # Return the original runner. Both players keep their independent identity.
    f.move_inside()
    f.env.players.append(f.player)
    f.core_tick(DEADLINE + 2)
    returned = f.snapshot()
    if remains_entered:
        expect(returned["failed"] and returned["trial_ticks"] == 1200 and returned["entry_open"],
               "A valid remaining entrant did not keep the failed round latched")
    elif advances:
        expect(returned["running"] and returned["trial_ticks"] == 0 and not returned["entry_open"],
               "An empty arena did not clear the failure before the runner returned")
    else:
        expect(returned["failed"] and returned["trial_ticks"] == 1200 and returned["entry_open"],
               "The paused attempt did not apply the remaining ticks on return")
    expect(returned["eye_mask"] == 24 and not returned["exit_open"], "Occupancy changed the earned eyes or exit")
    return {"replacement": second.fields, "before": before, "at_deadline": deadline, "runner_returns": returned}


def observe_opening(classes, seed, cells):
    f, before = before_deadline(classes, seed, cells)
    f.collision(f.arrow(), DEADLINE - 1)
    at_hit = f.snapshot()
    expect(at_hit["completed"] and at_hit["eye_mask"] == 56 and not at_hit["exit_open"], "Third eye did not complete")
    configure_player(f, "spectator_inside")
    for tick in range(DEADLINE, DEADLINE + 20, 2):
        f.core_tick(tick)
    paused = f.snapshot()
    expect(paused["opening_ticks"] == 0 and paused["completed"] and not paused["exit_open"],
           "Spectator-only presence advanced the opening clock")
    configure_player(f, "creative_inside")
    for tick in range(DEADLINE + 20, DEADLINE + 30, 2):
        f.core_tick(tick)
    early = f.snapshot()
    f.core_tick(DEADLINE + 30)
    opened = f.snapshot()
    expect(early["opening_ticks"] == 10 and not early["exit_open"]
           and opened["opening_ticks"] == 12 and opened["exit_open"], "Creative-only presence did not resume opening")
    return {"before": before, "third_eye": at_hit, "spectator_only": paused,
            "after_10_more_ticks": early, "after_12_more_ticks": opened}


def reloaded_clock_offsets(classes, seed, cells):
    live, before = before_deadline(classes, seed, cells)
    tag = live.vm.invoke(SAVE, live.env.store, [{}])
    saved_tick = before["tick"]
    [room] = tag["Rooms"].values()
    expect(room["TrialLastUpdate"] == saved_tick and room["TrialTicks"] == 1198,
           "Loaded-room experiment requires the actual encoded last clock tick")
    outcomes = {}
    for offset in (-2, 0, 2, 4, 6):
        f = LegacyFixture(classes, tag, cells, full=True)
        f.move_inside()
        f.core_tick(saved_tick + offset)
        first = f.snapshot()
        f.core_tick(saved_tick + offset + 2)
        second = f.snapshot()
        first_fails = offset in (2, 4)
        expect(first["failed"] is first_fails and first["running"] is not first_fails
               and first["trial_ticks"] == (1200 if first_fails else 1198)
               and first["entry_open"] is first_fails and not first["exit_open"]
               and first["eye_mask"] == 24, f"Unexpected first restored tick at saved offset {offset}")
        expect(second["failed"] and second["trial_ticks"] == 1200 and second["entry_open"]
               and not second["exit_open"] and second["eye_mask"] == 24,
               f"Unexpected second restored tick at saved offset {offset}")
        outcomes[str(offset)] = {"first_core": first, "second_core": second}
    return {"saved_tick": saved_tick, "saved_trial_ticks": room["TrialTicks"], "cases": outcomes}


def main():
    prior = {
        ARTIFACT: "bae2093c07ecd53343d5cd5c7cc28076ae410c191941b53ad71051c164577411",
        PARITY: "18c110bae5ced084352c17ebf560026452291310c5a94eeeeb147c984212ec11",
        RELOAD: "2c8e85f30da67224fd22bc904d94a709f7454d7e6ae9439fabe6a1f0502f5157",
    }
    history = [pin(checked(AUDIT / path, sha)) for path, sha in prior.items()]
    expected = {n.removesuffix(".class"): sha for n, sha in json.loads(OLD_BASELINE.read_text())["members"].items()}
    names = set(expected) | {DUNGEON + name for name in ("ChenshaMercuryMoat", "WangsiLoop", "WangsiSluice")}
    classes, binding = inputs(names, NATIVE)
    expect(all(binding["shared_executed_class_sha256"][n] == sha for n, sha in expected.items()),
           "Timed room class SHA changed")
    seed, cells, archive = old_save()
    cases = {mode: observe_deadline(classes, seed, cells, mode) for mode in (
        "outside_bounds_inside_radius", "outside_at_radius", "creative_inside", "spectator_inside",
        "eligible_replacement_inside",
    )}
    print(json.dumps({
        "scope": "COD2-DUN-01 occupancy handoff, gate opening and the saved trial clock discontinuity",
        "history": history, "binding": binding, "historic_save": archive,
        "deadline_cases": cases, "opening_case": observe_opening(classes, seed, cells),
        "reload_offsets": reloaded_clock_offsets(classes, seed, cells),
        "native_game_status": "NOT_RUN", "formal_reference_credit": 0, "production_writes": 0,
        "limits": ["The fixed classes execute Mercury room and door decisions. Positions, player membership, the block-hit "
                   "result and tick ordering are controlled fixture inputs. The earlier known clock span is advanced "
                   "without ticking the unrelated core branches.",
                   "The observed radius and arena distinctions do not settle which occupancy policy is intended."],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
