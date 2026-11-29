"""Exercise the Mercury Gate's cross-chunk projectile and core binding."""

import argparse
from hashlib import sha256
import json

from release_program import Object
from run_fixture import (
    AUDIT, BLOCK_ENTITY, OLD_MARKERS, SERVER_PLAYER, Case, load_release, pin,
    saved_markers, start,
)


HISTORICAL = AUDIT / "resume-20261126/cod2-mercury-historical-native-save-readback.json"
HISTORICAL_SHA = "f62a86ff1e31f592ae152b7f6510c00dbf81ac93310acb3bf27af31d47252edb"
TWO_EYES = {"eye_mask": 24, "running": True, "completed": False,
            "exit_open": False, "eye_active": [True, True, False]}
THIRD_EYE = {"eye_mask": 56, "running": False, "completed": True,
             "exit_open": False, "eye_active": [True, True, True]}


def coordinates():
    parts = saved_markers()
    previous = HISTORICAL.read_bytes()
    if sha256(previous).hexdigest() != HISTORICAL_SHA:
        raise ValueError("Historical marker receipt changed")
    old_regions = json.loads(previous)["physical_marker_samples"]
    chosen = old_regions[0]["markers"]
    controller_id = chosen["mercury_core"]["controller_blockpos_nbt_long"]
    result = {}
    for part in ("mercury_core", "eye_0", "eye_1", "eye_2"):
        pos = parts[part]["position"]
        legacy = chosen[part]
        if (pos != legacy["block_entity_pos"] or parts[part]["symbol"] != legacy["symbol"]
                or legacy["controller_blockpos_nbt_long"] != controller_id
                or any(sample["markers"][part] != legacy for sample in old_regions)):
            raise ValueError(f"Historical marker readbacks disagree for {part}")
        result[part] = {"position": pos, "chunk": [pos[0] >> 4, pos[2] >> 4],
                        "symbol": legacy["symbol"], "marker_timed_trial": bool(legacy["timed_trial"])}
    if result["mercury_core"]["chunk"] == result["eye_2"]["chunk"]:
        raise ValueError("Historical core and third eye no longer exercise opposite sides of a chunk boundary")
    return result


def players_accept_two(classes):
    fixture = start(classes)
    other = Object(SERVER_PLAYER, dict(fixture.player.fields, position=(98.5, -25.25, 126.5)))
    fixture.env.players.append(other)
    fixture.hit(0, 103)
    fixture.core_tick(104)
    fixture.hit(1, 105, other)
    fixture.core_tick(106)
    return fixture, other


def run_checks(classes, positions):
    checks = Case("cross_chunk_core_binding")
    core_pos = tuple(positions["mercury_core"]["position"])
    eye_pos = tuple(positions["eye_2"]["position"])

    ready, other = players_accept_two(classes)
    checks.expect(ready, "different owners contribute two eyes to the same active instance", TWO_EYES)
    ready.hit(2, 107, other)
    checks.expect(ready, "third eye reaches the matched core across the boundary", THIRD_EYE)

    inactive, other = players_accept_two(classes)
    core = inactive.env.blocks.pop(core_pos)
    inactive.hit(2, 107, other)
    checks.expect(inactive, "third eye cannot finish while the core is unavailable", TWO_EYES, THIRD_EYE)
    inactive.env.blocks[core_pos] = core
    inactive.core_tick(110)
    checks.expect(inactive, "restore core within four ticks does not retroactively admit the arrow", TWO_EYES, THIRD_EYE)

    delayed, _ = players_accept_two(classes)
    core = delayed.env.blocks.pop(core_pos)
    delayed.env.tick = 1504
    checks.expect(delayed, "missing core receives no update while both owners remain nearby",
                  TWO_EYES | {"trial_ticks": 4})
    delayed.env.blocks[core_pos] = core
    delayed.core_tick(1506)
    checks.expect(delayed, "core resumes its existing trial without catching up 1400 absent ticks",
                  TWO_EYES | {"trial_ticks": 4})
    delayed.core_tick(1508)
    checks.expect(delayed, "the next regular core update adds only its two ticks",
                  TWO_EYES | {"trial_ticks": 6})

    wrong_instance, other = players_accept_two(classes)
    original = wrong_instance.core
    wrong_instance.env.blocks[core_pos] = Object(
        BLOCK_ENTITY, dict(original.fields, instance="isolation-other-instance"),
    )
    wrong_instance.hit(2, 107, other)
    checks.expect(wrong_instance, "different instance at the same controller position grants no third eye",
                  TWO_EYES, THIRD_EYE)

    wrong_room, other = players_accept_two(classes)
    original = wrong_room.core
    wrong_room.env.blocks[core_pos] = Object(BLOCK_ENTITY, dict(original.fields, roomId="other-room"))
    wrong_room.hit(2, 107, other)
    checks.expect(wrong_room, "different room key at the same controller position grants no third eye",
                  TWO_EYES, THIRD_EYE)

    missing_eye, other = players_accept_two(classes)
    eye = missing_eye.env.blocks.pop(eye_pos)
    missing_eye.hit(2, 107, other)
    checks.expect(missing_eye, "loaded core alone cannot commit contact without an eye block entity", TWO_EYES)
    missing_eye.env.blocks[eye_pos] = eye
    missing_eye.hit(2, 108, other)
    checks.expect(missing_eye, "the admitted hit after the eye returns completes the room", THIRD_EYE)
    return checks


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--strict", action="store_true", help="Exit 1 for known release defects too")
    args = cli.parse_args()
    positions = coordinates()
    classes, release = load_release()
    checks = run_checks(classes, positions)
    totals = {status: sum(check["status"] == status for check in checks.checks)
              for status in ("PASS", "KNOWN_FAIL", "FAIL")}
    print(json.dumps({
        "task": "COD2-DUN-01, cod2 original lines 14 and 673, core binding across chunks",
        "release": release,
        "historical_idle_marker_inputs": [pin(OLD_MARKERS), pin(HISTORICAL)],
        "historical_positions": positions,
        "scope": [
            "Two distinct synthetic server-player owners, real released callbacks and independent fixture states.",
            "The world adapter models readiness by supplying or withholding the controller or target block entity.",
            "These cases exercise matching instance and room keys at one position and share the historical room geometry.",
            "No chunk tickets, actual chunk unloads, saved-data codec, game JVM, or multiplayer session were exercised.",
        ],
        "totals": totals,
        "offline_checks": checks.checks,
        "evaluated_methods": sorted(f"{owner}.{name}" for owner, name in checks.executed),
        "native_game_status": "NOT_RUN",
        "game_starts": 0,
        "production_writes": 0,
    }, ensure_ascii=False, indent=2))
    return int(totals["FAIL"] > 0 or (args.strict and totals["KNOWN_FAIL"] > 0))


if __name__ == "__main__":
    raise SystemExit(main())
