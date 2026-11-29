"""Measure the released exit clock from the third-eye projectile callback."""

import argparse
import json

from release_program import Evaluator, Method, Object
from run_fixture import AUDIT, BLOCK_STATE, DUNGEON, MC, MECHANISM, POSITION, load_release, pin
from run_mercury_reload import two_eyes


PRIOR = AUDIT / "resume-20261126"
SOURCE_ORDER = AUDIT / "resume-20261125/cod2-mercury-timed-input-source-applicability.json"
SHAPES = MC + "world/phys/shapes/"
COLLISION_CONTEXT = SHAPES + "CollisionContext"
COLLISION = Method(MECHANISM, "m_5939_", f"(L{BLOCK_STATE};L{MC}world/level/BlockGetter;"
                   f"L{POSITION};L{COLLISION_CONTEXT};)L{SHAPES}VoxelShape;")
REGISTRY = "net/minecraftforge/registries/RegistryObject"
LANTERN = MC + "world/level/block/Block"


class GateCollision:
    def __init__(self, fixture):
        self.world = fixture.env
        self.lantern = Object(LANTERN)

    @staticmethod
    def evaluate(method):
        return method == COLLISION

    def static(self, owner, name, descriptor):
        if (owner, name) == (DUNGEON + "DungeonContent", "SOUL_LANTERN_TARGET"):
            return REGISTRY
        return self.world.static(owner, name, descriptor)

    def instance_of(self, value, owner):
        return value is self.lantern and owner == LANTERN or self.world.instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == REGISTRY and name in {"isPresent", "get"}:
            return True if name == "isPresent" else self.lantern
        if (owner, name) == (BLOCK_STATE, "m_60713_"):
            return receiver.block is args[0]
        if owner == SHAPES + "Shapes":
            return {"m_83040_": "empty_shape", "m_83144_": "full_cube"}[name]
        return self.world.invoke(method, receiver, args)


def observe(classes, hit_tick, last_core_tick, core_first):
    fixture = two_eyes(classes)
    if last_core_tick != 106:
        for tick in range(108, last_core_tick + 1, 2):
            fixture.core_tick(tick)

    if core_first:
        fixture.core_tick(hit_tick)
    before = fixture.snapshot()
    fixture.hit(2, hit_tick)
    after = fixture.snapshot()
    if (before["eye_mask"], before["completed"], before["exit_open"]) != (24, False, False):
        raise AssertionError("The opening fixture did not start with two accepted eyes and a closed exit")
    if (after["eye_mask"], after["completed"], after["opening_ticks"], after["exit_open"]) != (
        56, True, 0, False
    ):
        raise AssertionError("The released projectile did not commit the third eye before opening")

    next_tick = hit_tick + (2 if core_first else hit_tick % 2)
    samples = []
    collision_vm = Evaluator(classes, GateCollision(fixture))
    exit_pos = fixture.markers["mercury_exit"].fields["f_58858_"]
    for tick in range(next_tick, hit_tick + 15, 2):
        fixture.core_tick(tick)
        state = fixture.snapshot()
        exit_state = fixture.env.states[exit_pos]
        shape = collision_vm.invoke(COLLISION, exit_state.block,
                                    [exit_state, fixture.env.world, exit_pos, Object(COLLISION_CONTEXT)])
        if shape != ("empty_shape" if state["exit_open"] else "full_cube"):
            raise AssertionError("Collision branch disagrees with the observed exit OPEN bit")
        samples.append({key: state[key] for key in ("tick", "opening_ticks", "exit_open")} | {"collision_shape": shape})
    first_open = next(sample["tick"] for sample in samples if sample["exit_open"])
    return {
        "before_hit": before, "after_hit": after, "core_samples": samples,
        "first_open_tick": first_open, "ticks_since_third_eye": first_open - hit_tick,
    }


def run_cases(classes):
    orders = (
        ("entity_before_core_even", 108, 106, False, 10),
        ("core_before_entity_even_control", 108, 106, True, 12),
        ("entity_on_odd_tick", 107, 106, False, 11),
        ("valid_third_eye_at_elapsed_1199", 1301, 1300, False, 11),
    )
    for name, hit_tick, last_core_tick, core_first, baseline_delay in orders:
        result = observe(classes, hit_tick, last_core_tick, core_first)
        first_core = hit_tick + (2 if core_first else hit_tick % 2)
        earliest = next(tick for tick in range(first_core, hit_tick + 15, 2) if tick - hit_tick >= 12)
        expected_delay = earliest - hit_tick
        actual = result["ticks_since_third_eye"]
        if actual == expected_delay:
            verdict = "PASS"
        elif actual == baseline_delay:
            verdict = "KNOWN_FAIL"
        else:
            verdict = "FAIL"
        yield {"case": name, "status": verdict, "hit_tick": hit_tick,
               "ticks_until_first_core_at_or_after_12": expected_delay, **result}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--strict", action="store_true", help="Also fail if the release opens before 12 elapsed ticks")
    args = cli.parse_args()
    classes, source = load_release()
    cases = list(run_cases(classes))
    print(json.dumps({
        "task": "COD2-DUN-01 third-eye exit opening and tick parity",
        "release": source,
        "prior": [pin(SOURCE_ORDER), pin(PRIOR / "cod2-mercury-five-orders-release-fixture-output.json"),
                  pin(PRIOR / "cod2-mercury-room-save-reload-fixture-output.json")],
        "oracle": "At the first even core tick at or after 12 actual ticks since the third accepted eye, "
                  "the recorded exit may switch OPEN. This is a clock-consistency check inferred from the "
                  "existing 12-tick threshold, not a separately authored pass/fail requirement.",
        "scope": "Released block callback, room clock, exit block state, and collision-shape branch with a modeled "
                 "level and projectile. Shape objects are represented by sentinels. No live actor collision, "
                 "rendered animation or native scheduling is executed.",
        "cases": cases, "native_game_status": "NOT_RUN",
    }, indent=2))
    return int(any(case["status"] == "FAIL" or (args.strict and case["status"] == "KNOWN_FAIL")
                   for case in cases))


if __name__ == "__main__":
    raise SystemExit(main())
