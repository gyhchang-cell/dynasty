"""Reproduce T36-393 footing and chunk admission with pinned instruction slices."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from math import floor
from zipfile import ZipFile

from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, MC, PARSER, ROOT, pin, release_jar


YASHA = "com/dynasty/blueprint/elite/TideYasha"
ATTACK = "com/dynasty/blueprint/combat/TimedAttack"
VISUAL = "com/dynasty/blueprint/BlueprintVisualEvent"
ENTITY = MC + "world/entity/Entity"
VEC = MC + "world/phys/Vec3"
LEVEL = MC + "world/level/Level"
# Offsets are validated against the pinned classes before a fixture can run.
DASH = Method(YASHA, "combat", "()V")
MOVE = Method(ENTITY, "move", f"(L{MC}world/entity/MoverType;L{VEC};)V")
DASH_ENTRY, DASH_EXIT = 398, 528
MOVE_FLAGS_ENTRY, MOVE_FLAGS_EXIT = 319, 417

YASHA_SHA = "efddb5d1ed4e2a71c3ed415e24e617a5809970653ed7a855ad559047c35dbc2e"
NATIVE_SHA = "99d48785d7988c978800bb1f547d326b343dda9184318054f71491ca7521d87f"
FOOTPRINT_SHA = "47dd331fd9461f29df5d257d3f190fb0dfd2592cbb5f8b51d497e714e84eda09"
FOOTPRINT = AUDIT / "resume-20261126/t36-program-yasha-footprint-and-unloaded-neighbor.json"
FORGE_INPUT = AUDIT / "resume-20261126/t35-t36-dash-wall-readback-receipt.json"
HALF_WIDTH = 1.4


def read_inputs():
    footprint = pin(FOOTPRINT)
    if footprint["sha256"] != FOOTPRINT_SHA:
        raise ValueError("Footprint reference did not match the accepted offline readback")
    data, binding = release_jar()
    with ZipFile(BytesIO(data)) as jar:
        yasha = jar.read(YASHA + ".class")
    forge = ROOT / json.loads(FORGE_INPUT.read_text())["forge"]
    with ZipFile(forge) as jar:
        native = jar.read(ENTITY + ".class")
    if sha256(yasha).hexdigest() != YASHA_SHA or sha256(native).hexdigest() != NATIVE_SHA:
        raise ValueError("Release caster or cached Forge Entity bytes changed")
    decoder = read_decoder(PARSER)
    classes = {
        YASHA: CompiledClass.read(decoder, yasha),
        ENTITY: CompiledClass.read(decoder, native),
    }
    require_sites(classes[YASHA], DASH, {
        DASH_ENTRY: "op_2a", 433: "m_46805_", 468: "m_6478_", 494: " / stun /",
        513: "m_20096_", 525: "m_20334_", DASH_EXIT: "op_2a",
    })
    require_sites(classes[ENTITY], MOVE, {
        MOVE_FLAGS_ENTRY: "op_2a", 356: "verticalCollision /", 381: "verticalCollisionBelow /",
        414: "setOnGroundWithKnownMovement", MOVE_FLAGS_EXIT: "op_2a",
    })
    return classes, binding | {
        "tide_yasha_class_sha256": YASHA_SHA, "forge_archive": str(forge.relative_to(ROOT)),
        "forge_entity_class_sha256": NATIVE_SHA, "footprint_reference": footprint,
    }


def require_sites(compiled, method, required):
    body = {r["offset"]: r for r in compiled.method_body(method)}
    for index, term in required.items():
        row = body[index]
        if term != row["op"] and term not in row.get("constant", ""):
            raise ValueError(f"Instruction shape differs at {method.name}/{index}")


def vector(x, y, z):
    return Object(VEC, dict(x=x, y=y, z=z))


def position(vector_obj):
    return tuple(vector_obj.fields[c] for c in "xyz")


@dataclass(frozen=True)
class Footing:
    label: str
    start: tuple
    applied_delta: tuple
    # Rectangles represent the available solid collision surface at the stated Y.
    surfaces: tuple
    chunks_ready: frozenset
    expected_supported: bool | None
    expected_positive_lift: bool | None
    expected_stun: bool
    expected_missing: tuple = ()
    known_difference: str | None = None


class TerrainAdapter:
    def __init__(self, terrain):
        self.terrain = terrain
        self.world = Object(LEVEL)
        self.actor = Object(YASHA, {"attack": Object(ATTACK), "onGround": True})
        self.coords = terrain.start
        self.velocity = (0, -0.0784, 0)
        self.checked_center = None
        self.windup_cancel = False
        self.stun_ticks = 0
        self.move_calls = 0
        self.request = None
        self.did_support_scan = False
        self.ground_after_dash = None
        self.vm = None

    @staticmethod
    def evaluate(method):
        return method.owner == ENTITY and method.name not in {"checkSupportingBlock", "isHorizontalCollisionMinor"}

    @staticmethod
    def static(owner, name, descriptor):
        if owner == MC + "world/entity/MoverType" and name == "SELF":
            return "SELF"
        raise ValueError(f"Unexpected static reference {owner}.{name}")

    def invoke(self, method, receiver, values):
        name = method.name
        if method.owner == VEC:
            a = position(receiver)
            if name == "m_82490_":
                return vector(*(n * values[0] for n in a))
            b = position(values[0])
            if name == "m_82549_":
                return vector(*(x + y for x, y in zip(a, b)))
            if name == "m_82557_":
                return sum((x - y) ** 2 for x, y in zip(a, b))
        if method.owner == MC + "core/BlockPos" and name == "m_274446_":
            return tuple(floor(n) for n in position(values[0]))
        if method.owner == LEVEL and name == "m_46805_":
            x, _, z = values[0]
            self.checked_center = (x // 16, z // 16)
            return self.checked_center in self.terrain.chunks_ready
        if method.owner == ATTACK:
            if name == "direction":
                return vector(0, 0, 1)
            if name == "stun":
                self.stun_ticks = values[1]
                return None
        if method.owner == VISUAL and name == "cancel":
            self.windup_cancel = True
            return None
        if method.owner == ENTITY:
            if name == "isHorizontalCollisionMinor":
                return False  # This flag does not enter the Yasha decision.
            if name == "checkSupportingBlock":
                self.did_support_scan = self.did_support_scan or bool(values[0])
                return None
        if method.owner == YASHA:
            if name == "m_20182_":
                return vector(*self.coords)
            if name == "m_9236_":
                return self.world
            if name == "m_20096_":
                return self.vm.invoke(Method(ENTITY, "onGround", "()Z"), receiver, [])
            if name == "m_20334_":
                self.velocity = tuple(values)
                return None
            if name == "m_6478_":
                move_type, request = values
                if move_type != "SELF":
                    raise ValueError(f"Unexpected move mode {move_type}")
                self.request = position(request)
                self.apply_collision_result(self.request, self.terrain.applied_delta)
                self.move_calls += 1
                return None
        raise ValueError(f"Unexpected footing adapter call {method}")

    def apply_collision_result(self, requested, displacement):
        """Feed the real flag assignments a candidate voxel solver result."""
        self.coords = tuple(a + b for a, b in zip(self.coords, displacement))
        self.vm.execute(MOVE, {
            0: self.actor, 2: vector(*requested), 3: vector(*displacement),
            6: requested[0] != displacement[0], 7: requested[2] != displacement[2],
        }, MOVE_FLAGS_ENTRY, MOVE_FLAGS_EXIT)

    def required_chunks(self):
        bx, _, bz = self.terrain.start
        ex, ez = bx, bz + 0.2
        return {(x, z)
                for x in range(floor(min(bx, ex) - HALF_WIDTH) // 16, floor(max(bx, ex) + HALF_WIDTH) // 16 + 1)
                for z in range(floor(min(bz, ez) - HALF_WIDTH) // 16, floor(max(bz, ez) + HALF_WIDTH) // 16 + 1)}

    def has_support(self):
        x, y, z = self.coords
        return any(y - 1e-6 <= top <= y and low_x < x + HALF_WIDTH and x - HALF_WIDTH < high_x
                   and low_z < z + HALF_WIDTH and z - HALF_WIDTH < high_z
                   for low_x, high_x, low_z, high_z, top in self.terrain.surfaces)


READY = frozenset({(0, 0)})
FOOTINGS = (
    Footing("standing_half_slab", (7.5, 1.5, 3), (0, 0, .2), ((0, 16, 0, 16, 1.5),),
            READY, True, True, False, known_difference="supported_horizontal_move_clears_ground_flag"),
    Footing("step_up_half_slab", (7.5, 1, 3), (0, .5, .2), ((0, 16, 4.5, 16, 1.5),),
            READY, True, True, False, known_difference="positive_clipped_y_is_not_a_negative_move_collision"),
    Footing("center_over_air_but_body_still_supported", (7.5, 1, 3.9), (0, 0, .2), ((0, 16, 0, 4, 1),),
            READY, True, True, False, known_difference="center_and_ground_flag_do_not_represent_footprint"),
    Footing("move_past_last_supported_footprint", (7.5, 1, 5.3), (0, 0, .2), ((0, 16, 0, 4, 1),),
            READY, False, False, False),
    Footing("wall_blocks_horizontal_step", (7.5, 1, 3), (0, 0, 0), ((0, 16, 0, 16, 1),),
            READY, True, False, True),
    Footing("center_chunk_unavailable", (7.5, 1, 15.9), (0, 0, 0), (),
            READY, None, None, True, ((0, 1),)),
    Footing("center_ready_but_side_neighbor_unavailable", (15.2, 1, 3), (0, 0, .2), ((0, 16, 0, 16, 1),),
            READY, None, None, False, ((1, 0),), "center_guard_allows_move_with_missing_neighbor"),
)


def run_footing(terrain, classes):
    env = TerrainAdapter(terrain)
    env.vm = Evaluator(classes, env)
    env.vm.execute(DASH, {0: env.actor, 1: 134, 3: 34}, DASH_ENTRY, DASH_EXIT)
    ground_after_move = env.actor.fields["onGround"]
    pending = sorted(env.required_chunks() - terrain.chunks_ready)
    supported = None if pending else env.has_support()
    positive = env.velocity[1] > 0
    matches = (tuple(pending) == terrain.expected_missing and bool(env.stun_ticks) == terrain.expected_stun
               and env.windup_cancel == terrain.expected_stun and supported == terrain.expected_supported)
    if not matches:
        status = "FAIL"
    elif terrain.known_difference == "center_guard_allows_move_with_missing_neighbor":
        status = "KNOWN_FAIL" if pending and env.move_calls == 1 else "FAIL"
    elif terrain.known_difference:
        status = "KNOWN_FAIL" if supported and not ground_after_move and not positive else "FAIL"
    else:
        status = "PASS" if terrain.expected_positive_lift is None or positive == terrain.expected_positive_lift else "FAIL"

    # Isolated positive control: a subsequent downward move also clips against
    # the same support, but is outside TideYasha's third-dash check.
    restored = None
    if supported and env.move_calls and not env.stun_ticks:
        env.apply_collision_result((0, -.0784, 0), (0, 0, 0))
        restored = bool(env.actor.fields["onGround"]) and env.did_support_scan
        if not restored:
            status = "FAIL"

    return {
        "case": terrain.label, "status": status, "known_difference": terrain.known_difference,
        "typed_center_check": env.checked_center, "missing_footprint_chunks": pending,
        "scripted_collision_displacement": terrain.applied_delta if env.move_calls else None,
        "move_calls": env.move_calls, "actual_requested_delta": env.request,
        "post_move_ground_flag": bool(ground_after_move) if env.move_calls else None,
        "geometry_support_at_new_feet": supported, "wrote_upward_impulse": positive,
        "cancelled_and_stunned_ticks": env.stun_ticks, "separate_downward_move_restores_flag": restored,
        "native_game_status": "NOT_RUN",
        "evaluated_methods": sorted(f"{owner}.{name}" for owner, name in env.vm.hits),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--strict", action="store_true", help="Exit 1 for known release defects")
    args = cli.parse_args()
    classes, binding = read_inputs()
    cases = [run_footing(terrain, classes) for terrain in FOOTINGS]
    totals = {status: sum(c["status"] == status for c in cases) for status in ("PASS", "KNOWN_FAIL", "FAIL")}
    print(json.dumps({
        "task": "T36 Tide Yasha skill 393, footing and neighboring chunk controls",
        "input": binding, "totals": totals, "cases": cases,
        "scope": [
            "Runs the exact released dash branch and cached native flag-assignment slice. Displacement is a supplied collision fixture input.",
            "Foot rectangles and chunk readiness are isolated equivalents; no actual voxel collision solving, chunk loading, or motion/callback scheduler executes.",
            "The support oracle uses the post-step collision footprint; a previous onGround flag alone does not prove support after leaving the lip.",
            "Actual half slab, swept collision, native entity ticks, strike damage and observed motion remain untested in-game.",
        ],
        "game_starts": 0, "production_writes": 0, "modeling_asset_writes": 0,
    }, indent=2))
    return int(totals["FAIL"] > 0 or (args.strict and totals["KNOWN_FAIL"] > 0))


if __name__ == "__main__":
    raise SystemExit(main())

