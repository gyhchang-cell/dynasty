"""Run Forge's actual support lookup and cached-footing behavior for T36."""

from dataclasses import dataclass
from hashlib import sha256
import json
from zipfile import ZipFile

from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator
from run_fixture import MC, Cursor, PARSER, ROOT
from run_yasha_footing import ENTITY, HALF_WIDTH, LEVEL, VEC, read_inputs, vector


AABB = MC + "world/phys/AABB"
COLLISION = MC + "world/level/CollisionGetter"
BLOCK_COLLISIONS = MC + "world/level/BlockCollisions"
BLOCK_POS = MC + "core/BlockPos"
SET_GROUND = Method(ENTITY, "setOnGroundWithKnownMovement", f"(ZL{VEC};)V")
FIND_SUPPORT = Method(COLLISION, "findSupportingBlock", f"(L{ENTITY};L{AABB};)Ljava/util/Optional;")
COLLISION_SHA = "743abc28297d09ef7eefab312e613ea5e59ab83fd182479f19d01a4d4fc0aab4"


def coords(box):
    return tuple(box.fields[edge + axis] for edge in ("min", "max") for axis in "XYZ")


def box_at(*bounds):
    return Object(AABB, dict(zip((edge + axis for edge in ("min", "max") for axis in "XYZ"), bounds, strict=True)))


@dataclass(frozen=True)
class SupportBlock:
    pos: tuple
    top: float

    def intersects(self, bounds):
        x, y, z = self.pos
        lx, ly, lz, hx, hy, hz = bounds
        return lx < x + 1 and hx > x and ly < self.top and hy > y and lz < z + 1 and hz > z


class SupportWorld:
    """Provide the collision iterator for Forge to choose and cache a support."""

    def __init__(self, classes, feet, supports, ready):
        self.feet = feet
        self.supports = supports
        self.ready = ready
        self.world = Object(LEVEL)
        self.actor = Object(ENTITY, {
            "level": self.world, "onGround": True, "onGroundNoBlocks": False,
            "mainSupportingBlockPos": Object(BLOCK_POS, {"pos": (7, 1, 3)}),
        })
        self.queries = []
        self.vm = ScalarEvaluator(classes, self)

    @staticmethod
    def evaluate(method):
        return method.owner == COLLISION or (
            method.owner == ENTITY and method.name in {"setOnGroundWithKnownMovement", "checkSupportingBlock"}
        )

    @staticmethod
    def new(owner):
        if owner not in {AABB, BLOCK_COLLISIONS}:
            raise ValueError(f"Unsupported support fixture allocation: {owner}")
        return Object(owner)

    @staticmethod
    def instance_of(value, owner):
        return isinstance(value, Object) and value.type_name == owner

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (LEVEL, "findSupportingBlock"):
            return self.vm.invoke(FIND_SUPPORT, receiver, args)
        if (owner, name) == (ENTITY, "getBoundingBox"):
            x, y, z = self.feet
            return box_at(x - HALF_WIDTH, y, z - HALF_WIDTH, x + HALF_WIDTH, y + 1, z + HALF_WIDTH)
        if (owner, name) == (ENTITY, "position"):
            return vector(*self.feet)
        if owner == AABB and name == "<init>":
            receiver.fields = box_at(*args).fields
            return None
        if owner == AABB and name == "move":
            return box_at(*(v + offset for v, offset in zip(coords(receiver), args * 2, strict=True)))
        if owner == BLOCK_COLLISIONS:
            return self.collision_iterator(name, receiver, args)
        if owner == BLOCK_POS:
            left = receiver.fields["pos"]
            if name == "distToCenterSqr":
                return sum((grid + 0.5 - args[0].fields[axis]) ** 2 for axis, grid in zip("xyz", left, strict=True))
            if name == "compareTo":
                right = args[0].fields["pos"]
                left_key, right_key = (left[1], left[2], left[0]), (right[1], right[2], right[0])
                return (left_key > right_key) - (left_key < right_key)
            if name == "immutable":
                return receiver
        if owner == "java/util/Optional":
            if name == "isPresent":
                return receiver is not None
            if name == "isEmpty":
                return receiver is None
            if name == "empty":
                return None
            if name == "ofNullable":
                return args[0]
        raise ValueError(f"Unhandled support fixture invocation: {method}")

    def collision_iterator(self, name, receiver, args):
        if name == "<init>":
            getter, actor, box, only_suffocating, provider = args
            assert getter is self.world and actor is self.actor and not only_suffocating
            bounds = coords(box)
            candidates = [b.pos for b in self.supports if b.intersects(bounds)
                          and (b.pos[0] // 16, b.pos[2] // 16) in self.ready]
            self.queries.append({"bounds": bounds, "candidate_blocks": candidates})
            receiver.fields["cursor"] = Cursor(provider(Object(BLOCK_POS, {"pos": pos}), None)
                                               for pos in candidates)
            return None
        cursor = receiver.fields["cursor"]
        return {"hasNext": cursor.has_next, "next": cursor.take}[name]()

    def sample(self, on_ground, movement):
        self.queries.clear()
        self.vm.invoke(SET_GROUND, self.actor, [on_ground, vector(*movement)])
        fields = self.actor.fields
        support = fields["mainSupportingBlockPos"]
        return {
            "ground": bool(fields["onGround"]), "on_ground_no_blocks": bool(fields["onGroundNoBlocks"]),
            "cached_support": None if support is None else support.fields["pos"], "queries": list(self.queries),
        }


def run_cases(classes):
    slab = SupportBlock((7, 1, 3), 1.5)
    farther = SupportBlock((6, 1, 3), 1.5)
    edge = SupportBlock((16, 1, 3), 1.5)
    center_ready = frozenset({(0, 0)})
    horizontal = (0, 0, 0.2)
    downward = (0, -0.0784, 0)
    cases = (
        ("false_after_horizontal_move_clears_cached_support_without_lookup",
         (7.5, 1.5, 3.2), (slab,), center_ready, False, horizontal, None, 0, False),
        ("downward_collision_selects_nearest_slab",
         (7.5, 1.5, 3.5), (farther, slab), center_ready, True, downward, slab.pos, 1, False),
        ("center_over_lip_keeps_current_footprint_support",
         (7.5, 1.5, 4.1), (slab,), center_ready, True, downward, slab.pos, 1, False),
        ("current_footprint_empty_can_fall_back_to_previous_horizontal_footprint",
         (7.5, 1.5, 5.5), (slab,), center_ready, True, horizontal, slab.pos, 2, False),
        ("unavailable_neighbor_contributes_no_cached_support_in_fixture",
         (15.8, 1.5, 3.5), (edge,), center_ready, True, downward, None, 2, True),
        ("same_neighbor_ready_contributes_support",
         (15.8, 1.5, 3.5), (edge,), center_ready | {(1, 0)}, True, downward, edge.pos, 1, False),
    )
    for name, feet, blocks, ready, ground, motion, support, count, no_blocks in cases:
        env = SupportWorld(classes, feet, blocks, ready)
        result = env.sample(ground, motion)
        expected = (ground, support, count, no_blocks)
        actual = (result["ground"], result["cached_support"], len(result["queries"]), result["on_ground_no_blocks"])
        yield {"case": name, "status": "PASS" if actual == expected else "FAIL", "feet": feet,
               "movement": motion, "expected_support": support, "expected_query_count": count, **result}


def main():
    old, binding = read_inputs()
    forge = ROOT / binding["forge_archive"]
    with ZipFile(forge) as jar:
        entry = jar.read(COLLISION + ".class")
    if sha256(entry).hexdigest() != COLLISION_SHA:
        raise ValueError("Forge CollisionGetter differs from the pinned version")
    classes = {ENTITY: old[ENTITY], COLLISION: CompiledClass.read(read_decoder(PARSER), entry)}
    cases = list(run_cases(classes))
    print(json.dumps({
        "task": "T36 Tide Yasha native support cache and footprint",
        "input": binding | {"forge_collision_getter_sha256": COLLISION_SHA},
        "cases": cases,
        "scope": "Runs the cached Forge Entity support update and CollisionGetter nearest-result loop. "
                 "Voxel shape intersections, available chunks and the incoming ground flag are fixture inputs. "
                 "Native move integration, Radium, chunk tickets and the rendered actor are not executed.",
        "native_game_status": "NOT_RUN",
    }, indent=2))
    return int(any(row["status"] == "FAIL" for row in cases))


if __name__ == "__main__":
    raise SystemExit(main())
