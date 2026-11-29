"""Exercise released Suanni flame clipping and damage with a geometric world fixture."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from math import atan2, degrees, dist, isclose
from zipfile import ZipFile

from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator, float32
from run_fixture import AUDIT, MC, PARSER, Cursor, release_jar, pin
from run_suanni_effect_lifetime import EFFECT_SHA


ELITE = "com/dynasty/blueprint/elite/"
COMBAT = "com/dynasty/blueprint/combat/"
SUANNI = ELITE + "BronzeSuanni"
EFFECT = ELITE + "SuanniEffect"
LEVEL = MC + "world/level/Level"
SERVER = MC + "server/level/ServerLevel"
VEC = MC + "world/phys/Vec3"
AABB = MC + "world/phys/AABB"
HIT = MC + "world/phys/BlockHitResult"
HIT_TYPE = MC + "world/phys/HitResult$Type"
CLIP = MC + "world/level/ClipContext"
LIVING = MC + "world/entity/LivingEntity"
ENTITY_TYPE = MC + "world/entity/EntityType"
ATTRIBUTES = MC + "world/entity/ai/attributes/Attributes"
DAMAGE_SOURCES = MC + "world/damagesource/DamageSources"
REGISTRY = "net/minecraftforge/registries/RegistryObject"
SYNCED_DATA = MC + "network/syncher/SynchedEntityData"
UPDATE_EFFECT = Method(EFFECT, "updateFlame", f"(L{SUANNI};)V")
SOURCE = AUDIT / "resume-20261126/t36-suanni-wall-effect-add-outcome-boundary.json"
SUANNI_SHA = "89bf5e8ea7a746ea630bb56f06d64ad6a3f7eb0e4f76a7613f62436938c13cd9"
LENGTH = Method(SUANNI, "flameLength", "(J)D")
IMPACT = Method(SUANNI, "impact", "(I)V")
MUZZLE = (0.5, 1.5, 0.5)
FORWARD = (0.0, 0.0, 1.0)


@dataclass(frozen=True)
class Bounds:
    low: tuple
    high: tuple

    def intersection(self, origin, endpoint):
        enter, leave = 0.0, 1.0
        for a, b, lower, upper in zip(origin, endpoint, self.low, self.high, strict=True):
            if a == b:
                if not lower <= a <= upper:
                    return None
                continue
            near, far = sorted(((lower - a) / (b - a), (upper - a) / (b - a)))
            enter, leave = max(enter, near), min(leave, far)
            if enter > leave:
                return None
        return enter


class FlameWorld:
    def __init__(self, classes, obstacle, eyes, unavailable=None, spawn_allowed=True, damage_allowed=True):
        self.obstacle = obstacle
        self.unavailable = unavailable
        self.spawn_allowed = spawn_allowed
        self.damage_allowed = damage_allowed
        self.world = Object(SERVER)
        self.fire = object()
        self.types = {name: object() for name in ("COLLIDER", "NONE", "MISS", "BLOCK", "STRIP")}
        self.attack = Object(COMBAT + "TimedAttack")
        self.caster = Object(SUANNI, {"attack": self.attack})
        self.victims = {
            name: Object(LIVING, {"name": name, "eye": eye}) for name, eye in eyes.items()
        }
        self.effects = []
        self.clips = []
        self.selected = []
        self.hurts = []
        self.ignited = []
        self.spawn_attempts = 0
        self.readiness_checks = []
        self.vm = ScalarEvaluator(classes, self)

    @staticmethod
    def evaluate(method):
        return method in {LENGTH, IMPACT, UPDATE_EFFECT}

    @staticmethod
    def new(owner):
        if owner not in {CLIP, AABB}:
            raise ValueError(f"Unsupported flame fixture allocation: {owner}")
        return Object(owner)

    @staticmethod
    def instance_of(value, owner):
        return isinstance(value, Object) and value.type_name == owner

    def static(self, owner, name, descriptor):
        if name in self.types and owner in {CLIP + "$Block", CLIP + "$Fluid", HIT_TYPE, COMBAT + "CombatGeometry$Shape"}:
            return self.types[name]
        if (owner, name) == (SUANNI, "FIRE"):
            return self.fire
        if (owner, name) == (ELITE + "EliteContent", "SUANNI_FLAME"):
            return REGISTRY
        if (owner, name) == (EFFECT, "LENGTH"):
            return "length"
        if (owner, name) == (ATTRIBUTES, "f_22281_"):
            return "attack_damage"
        raise ValueError(f"Unsupported flame fixture static: {owner}.{name}")

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == SUANNI:
            return self.caster_call(name, args)
        if owner in {LEVEL, SERVER} and name == "m_45547_":
            return self.clip(args[0])
        if (owner, name) == (LEVEL, "m_46467_"):
            return 124
        if (owner, name) == (SERVER, "m_7967_"):
            self.spawn_attempts += 1
            if self.spawn_allowed:
                self.effects.append(args[0])
            return self.spawn_allowed
        if owner == VEC:
            if name == "m_82490_":
                vector = receiver.fields["xyz"] if isinstance(receiver, Object) else receiver
                return tuple(v * args[0] for v in vector)
            if name == "m_82549_":
                return tuple(a + b for a, b in zip(receiver, args[0], strict=True))
            if name == "m_82554_":
                return dist(receiver, args[0])
        if owner == CLIP and name == "<init>":
            start, end, block, fluid, caster = args
            assert (block, fluid, caster) == (self.types["COLLIDER"], self.types["NONE"], self.caster)
            receiver.fields.update(start=start, end=end)
            return None
        if owner == AABB and name == "<init>":
            receiver.fields["radius"] = None
            return None
        if owner == AABB and name == "m_82377_":
            receiver.fields["radius"] = tuple(args)
            return receiver
        if owner == HIT and name in {"m_6662_", "m_82450_"}:
            return receiver.fields["type" if name == "m_6662_" else "position"]
        if owner == COMBAT + "TimedAttack" and name in {"current", "started"}:
            return self.fire if name == "current" else 100
        if owner == COMBAT + "SkillDefinition" and name == "damageMultiplier":
            return float32(0.6)  # Damage routing is observed without modeling health.
        if (owner, name) == (COMBAT + "CombatGeometry", "query"):
            return self.query(args)
        if (owner, name) == (REGISTRY, "get"):
            return Object(ENTITY_TYPE)
        if (owner, name) == (ENTITY_TYPE, "m_20615_"):
            return Object(EFFECT, {"epoch": 100, "f_19804_": {}})
        if (owner, name) == (EFFECT, "launch"):
            assert args == [self.caster, MUZZLE, 100]
            return None
        if owner == EFFECT:
            return self.effect_call(name, receiver, args)
        if (owner, name) == (SYNCED_DATA, "m_135381_"):
            key, value = args
            assert key == "length"
            receiver[key] = value
            return None
        if owner == LIVING:
            return self.victim_call(name, receiver, args)
        if (owner, name) == (DAMAGE_SOURCES, "m_269333_"):
            assert args == [self.caster]
            return "mob_attack"
        if owner == "java/lang/Math":
            return {"max": max, "atan2": atan2, "toDegrees": degrees}[name](*args)
        if (owner, name) == ("java/lang/Float", "valueOf"):
            return args[0]
        if owner == "java/util/List":
            return {"size": len, "stream": list, "iterator": Cursor}[name](receiver)
        if (owner, name) == ("java/util/stream/Stream", "limit"):
            return receiver[:args[0]]
        if (owner, name) == ("java/util/stream/Stream", "toList"):
            return list(receiver)
        if owner == "java/util/Iterator":
            return {"hasNext": receiver.has_next, "next": receiver.take}[name]()
        raise ValueError(f"Unhandled flame fixture invocation: {method}")

    def caster_call(self, name, args):
        if name == "loaded":
            radius = args[0].fields["radius"]
            kind = {(2, 1, 2): "beam_bounds", (10, 1, 10): "damage_area"}[radius]
            self.readiness_checks.append(kind)
            return kind != self.unavailable
        if name == "headDirection":
            return Object(VEC, {"xyz": FORWARD, "f_82479_": FORWARD[0], "f_82481_": FORWARD[2]})
        values = {"m_9236_": self.world, "m_6084_": True, "fireMuzzle": MUZZLE,
                  "effects": self.effects,
                  "m_269291_": DAMAGE_SOURCES, "m_21133_": 12.0}
        return values[name]

    def effect_call(self, name, effect, args):
        if name == "m_9236_":
            return self.world
        if name in {"m_146884_", "m_146922_"}:
            effect.fields["position" if name == "m_146884_" else "yaw"] = args[0]
            return None
        raise ValueError(f"Unhandled flame effect fixture method: {name}")

    def clip(self, context):
        start, end = context.fields["start"], context.fields["end"]
        fraction = self.obstacle.intersection(start, end) if self.obstacle else None
        label = "MISS" if fraction is None else "BLOCK"
        point = end if fraction is None else tuple(a + (b - a) * fraction for a, b in zip(start, end, strict=True))
        self.clips.append({"from": start, "to": end, "result": label, "location": point})
        return Object(HIT, {"type": self.types[label], "position": point})

    def query(self, args):
        world, start, direction, shape, reach, width, angle, height, predicate = args
        assert (world, start, direction.fields["xyz"], shape, width, angle, height) == (
            self.world, MUZZLE, FORWARD, self.types["STRIP"], 4, 90, 1
        )
        assert callable(predicate)
        # Fixed 0.6-wide targets at the same height, using the STRIP admission
        # formula from CombatGeometry.contains. Native entity queries are external.
        victims = [
            victim for victim in self.victims.values()
            if abs(victim.fields["eye"][0] - start[0]) <= width / 2 + 0.3
            and -0.3 <= victim.fields["eye"][2] - start[2] <= reach + 0.3
        ]
        self.selected = [victim.fields["name"] for victim in victims]
        return victims

    def victim_call(self, name, victim, args):
        if name == "m_146892_":
            return victim.fields["eye"]
        if name == "m_6469_":
            assert args[0] == "mob_attack" and args[1] > 0
            self.hurts.append(victim.fields["name"])
            return self.damage_allowed
        if name == "m_20254_":
            assert args == [3]
            self.ignited.append(victim.fields["name"])
            return None
        raise ValueError(f"Unhandled victim method: {name}")


def run_cases(classes):
    full = Bounds((-3, 0, 2), (4, 4, 3))
    side = Bounds((1, 0, 2), (2, 4, 3))
    lower = Bounds((-3, 0, 2), (4, 1, 3))
    targets = {"center": (0.5, 1.5, 4.5), "side": (2, 1.5, 4.5)}
    both = ["center", "side"]
    miss_all = ["MISS"] * 3
    cases = (
        ("open", None, {}, 8, both, both, both, 1, miss_all),
        ("full_wall_clips_centerline", full, {}, 1.45, [], [], [], 1, ["BLOCK"]),
        ("off_axis_wall_only_blocks_side_victim", side, {}, 8, both, ["center"], ["center"], 1,
         ["MISS", "MISS", "BLOCK"]),
        ("lower_shape_below_muzzle", lower, {}, 8, both, both, both, 1, miss_all),
        ("beam_chunk_unavailable", None, {"unavailable": "beam_bounds"}, 0, [], [], [], 1, []),
        ("damage_area_unavailable", None, {"unavailable": "damage_area"}, 8, [], [], [], 1, ["MISS"]),
        ("effect_spawn_rejected", None, {"spawn_allowed": False}, 8, both, both, both, 0, miss_all),
        ("damage_rejected_does_not_ignite", None, {"damage_allowed": False}, 8, both, both, [], 1, miss_all),
    )
    for name, obstacle, inputs, reach, selected, hurts, ignited, effects, rays in cases:
        fixture = FlameWorld(classes, obstacle, targets, **inputs)
        length = fixture.vm.invoke(LENGTH, fixture.caster, [24])
        fixture.clips.clear()
        fixture.readiness_checks.clear()
        fixture.vm.invoke(IMPACT, fixture.caster, [24])
        impact_rays, impact_readiness = list(fixture.clips), list(fixture.readiness_checks)
        synced_length = None
        if fixture.effects:
            [effect] = fixture.effects
            fixture.vm.invoke(UPDATE_EFFECT, effect, [fixture.caster])
            assert effect.fields["position"] == MUZZLE and effect.fields["yaw"] == 0
            synced_length = effect.fields["f_19804_"]["length"]
        observed = dict(selected=fixture.selected, hurt_calls=fixture.hurts, ignited=fixture.ignited,
                        effects=len(fixture.effects), spawn_attempts=fixture.spawn_attempts,
                        ray_results=[clip["result"] for clip in impact_rays], synced_length=synced_length)
        expected = dict(selected=selected, hurt_calls=hurts, ignited=ignited, effects=effects, spawn_attempts=1,
                        ray_results=rays, synced_length=float32(reach) if effects else None)
        yield {
            "case": name, "status": "PASS" if observed == expected and isclose(length, reach) else "FAIL",
            "length": length, "expected_length": reach, "expected": expected, "observed": observed,
            "readiness_checks": impact_readiness, "rays": impact_rays,
        }


def main():
    raw, release = release_jar()
    pins = {SUANNI: SUANNI_SHA, EFFECT: EFFECT_SHA}
    decoder = read_decoder(PARSER)
    classes = {}
    with ZipFile(BytesIO(raw)) as jar:
        for owner, expected in pins.items():
            member = jar.read(owner + ".class")
            if sha256(member).hexdigest() != expected:
                raise ValueError(f"Released Suanni class changed: {owner}")
            classes[owner] = CompiledClass.read(decoder, member)
    cases = list(run_cases(classes))
    print(json.dumps({
        "task": "T36 Bronze Suanni skill 451 occlusion and damage separation",
        "release": release | {"class_sha256": pins}, "prior": pin(SOURCE), "cases": cases,
        "scope": "Released flameLength, impact and updateFlame run with synthetic axis-aligned collider and target geometry, "
                 "modeled chunk readiness, and modeled add/hurt results. The muzzle and facing are fixture inputs. "
                 "No Forge collision traversal, damage integration, entity tracking or client renderer is executed.",
        "native_game_status": "NOT_RUN",
    }, indent=2))
    return int(any(case["status"] == "FAIL" for case in cases))


if __name__ == "__main__":
    raise SystemExit(main())
