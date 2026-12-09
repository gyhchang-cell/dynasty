"""Replay the archived crab charge and hold across a scoreboard team change."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, release_jar


EXPANSION = "com/dynasty/expansion/"
MC = "net/minecraft/"
MOB = EXPANSION + "SecondaryMob"
ACTIONS = EXPANSION + "SecondaryCombatActions"
GUARD = EXPANSION + "SummonedGuard"
ENTITY = MC + "world/entity/Entity"
LIVING = MC + "world/entity/LivingEntity"
ENEMY = MC + "world/entity/monster/Enemy"
PLAYER = MC + "world/entity/player/Player"
ZOMBIE = MC + "world/entity/monster/Zombie"
LEVEL = MC + "server/level/ServerLevel"
VEC = MC + "world/phys/Vec3"
XYZ = ("f_82479_", "f_82480_", "f_82481_")
OWNER = "cod4Summoner"
GATE = "a775ed8326cc5140dde85ee79c7638ec3f20c694def1443d9c595fb48da595ba"
CORE = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
SOURCE = ROOT / "src/main/java/com/dynasty/expansion/SecondaryMob.java"
PINS = {
    MOB: "aa95e97d124170196d2ed6cf224eb470a3af7b4c0e832d555e9243182a9fea53",
    ACTIONS: "4ea1a363dc7b87026938643e55724e1d62d9b11851943518d1407ebb58ab0e30",
    GUARD: "df56ce51539fc838e36fb9276c4f5aabf1d48013c33ff86fc0de339e98f0c5ae",
}
RELEASE_MOB = "51cb3f649a3b248373f21b61ae43984a18487591066e60cf961e64eefcdc3260"
BASE_METHOD = """@Override public boolean isAlliedTo(Entity other) {
        if(getPersistentData().hasUUID("cod4Summoner")) {
            var owner=getPersistentData().getUUID("cod4Summoner");
            if(other.getUUID().equals(owner) || other.getPersistentData().hasUUID("cod4Summoner") && other.getPersistentData().getUUID("cod4Summoner").equals(owner))return true;
        }
        return super.isAlliedTo(other);
    }"""
ADDITION = """
            // A charge or hold keeps its own target after the AI target is cleared.
            var summoner=level().getPlayerByUUID(owner);
            if(summoner!=null && (summoner.isAlliedTo(other) || other.isAlliedTo(summoner)))return true;"""


def must(condition, message):
    if not condition:
        raise ValueError(message)


def load_class(archive, decoder, name, digest):
    payload = archive.read(name + ".class")
    must(sha256(payload).hexdigest() == digest, f"Changed class input: {name}")
    return CompiledClass.read(decoder, payload)


def vec(*coordinates):
    return Object(VEC, dict(zip(XYZ, coordinates, strict=True)))


def components(value):
    return tuple(value.fields[key] for key in XYZ)


class Fixture:
    def __init__(self, classes, action, source_overlay=False, leased=True):
        self.source_overlay = source_overlay
        self.vm = Evaluator(classes, self)
        self.owner = Object(PLAYER, {"uuid": "owner", "team": "palace", "data": {}})
        self.enemy = Object(ZOMBIE, {"uuid": "zombie", "team": None, "data": {}, "slow": action == "hold",
                                    "position": vec(0, 0, 0), "velocity": vec(1, .2, .5)})
        data = {OWNER: "owner", "cod4Expires": 600, "cod4GuardGeneration": 1, "cod4MinPieces": 4}
        self.mob = Object(MOB, {"uuid": "crab", "team": None, "data": data if leased else {},
                                "target": self.enemy, "velocity": vec(0, .3, 0),
                                "spec": "crab_soldier", "f_19797_": 1})
        self.same_owner = Object(MOB, {"uuid": "shrimp", "team": None, "data": {OWNER: "owner"}})
        self.players = {"owner": self.owner}
        self.world = Object(LEVEL)
        self.action = classes[ACTIONS].allocate(ACTIONS)
        self.action.fields.update(mob=self.mob, action="", launch=vec(0, 0, 0))
        if action == "charge":
            self.action.fields.update(action="side_charge", targetId="zombie", age=5, launch=vec(.28, 0, 0))
        elif action == "hold":
            self.action.fields.update(heldId="zombie", holdTicks=17, holdAnchor=vec(0, 0, 0))
        else:
            raise ValueError(action)
        self.motion = []
        self.animations = []

    def evaluate(self, method):
        return not (method.owner == MOB and (
            method.name == "m_7307_" and self.source_overlay
            or method.name not in {"m_7307_", "m_6779_"}
        ))

    @staticmethod
    def instance_of(value, name):
        return value is not None and (value.type_name == name or
                                      value.type_name == ZOMBIE and name in {ENEMY, LIVING})

    @staticmethod
    def allied(actor, other):
        return actor.fields["team"] is not None and actor.fields["team"] == other.fields["team"]

    @staticmethod
    def static(owner, name, descriptor):
        if (owner, name) == (VEC, "f_82478_"):
            return vec(0, 0, 0)
        if (owner, name) == (MC + "world/effect/MobEffects", "f_19597_"):
            return "slow"
        raise ValueError((owner, name, descriptor))

    def invoke(self, method, receiver, values):
        name = method.name
        if name == "m_7307_":
            other, = values
            if method.owner == MOB and self.source_overlay:
                locals_ = {0: receiver, 1: other}
                parent_fallback = 63
                if self.vm.execute(method, locals_, 0, stop_before=parent_fallback):
                    return True
                data = receiver.fields["data"]
                if OWNER in data:
                    summoner = self.players.get(data[OWNER])
                    if summoner is not None and (self.allied(summoner, other) or self.allied(other, summoner)):
                        return True
                return self.vm.execute(method, locals_, parent_fallback)
            return self.allied(receiver, other)
        if name in {"m_128403_", "m_128441_"}:
            return values[0] in receiver
        if name in {"m_128342_", "m_128451_", "m_128454_"}:
            return receiver[values[0]]
        if name == "m_20334_":
            self.motion.append(receiver.fields["uuid"])
            receiver.fields["velocity"] = vec(*values)
            return None
        if name == "skillAnimation":
            self.animations.extend(values)
            return None
        if name == "m_6710_":
            receiver.fields["target"], = values
            return None
        if name == "m_82546_":
            return vec(*(a - b for a, b in zip(components(receiver), components(values[0]), strict=True)))
        if name == "m_82542_":
            return vec(*(a * b for a, b in zip(components(receiver), values, strict=True)))
        if name == "m_82490_":
            return vec(*(a * values[0] for a in components(receiver)))
        if name == "m_82556_":
            return sum(a * a for a in components(receiver))
        calls = {
            "m_9236_": lambda: self.world,
            "getPersistentData": lambda: receiver.fields["data"],
            "m_46003_": lambda: self.players.get(values[0]),
            "m_8791_": lambda: self.enemy if values[0] == "zombie" else None,
            "m_20148_": lambda: receiver.fields["uuid"],
            "m_20182_": lambda: receiver.fields["position"],
            "m_20184_": lambda: receiver.fields["velocity"],
            "m_5448_": lambda: receiver.fields["target"],
            "m_46467_": lambda: 10,
            "pieces": lambda: 4,
            "saved": lambda: {"guardGeneration": 1},
            "m_6084_": lambda: True,
            "m_213877_": lambda: False,
            "m_20280_": lambda: 1.0,
            "m_142582_": lambda: True,
            "m_6779_": lambda: True,
            "boss": lambda: False,
            "m_21023_": lambda: receiver.fields[values[0]],
            "m_21573_": lambda: "navigation",
            "m_26573_": lambda: None,
            "m_21563_": lambda: "look",
            "m_24960_": lambda: None,
            "id": lambda: receiver,
            "equals": lambda: receiver == values[0],
            "isEmpty": lambda: not receiver,
            "of": lambda: set(values),
            "contains": lambda: values[0] in receiver,
        }
        if name not in calls:
            raise ValueError(f"Unmapped fixture call: {method}")
        return calls[name]()

    def can_attack(self):
        return bool(self.vm.invoke(Method(MOB, "m_6779_", f"(L{LIVING};)Z"), self.mob, [self.enemy]))

    def alliance(self, other):
        return bool(self.vm.invoke(Method(MOB, "m_7307_", f"(L{ENTITY};)Z"), self.mob, [other]))

    def advance(self):
        # These are the two methods from SecondaryMob.aiStep around the native AI.
        # The world, goals and scoreboard are inert, held constant across both runs.
        if self.mob.fields["data"]:
            self.vm.run(Method(GUARD, "tick", f"(L{MOB};)V"), None, [self.mob])
        self.vm.run(Method(ACTIONS, "tick", "()V"), self.action, [])
        return {
            "ai_target_retained": self.mob.fields["target"] is self.enemy,
            "charge_age": self.action.fields["age"],
            "hold_ticks": self.action.fields["holdTicks"],
            "animations": self.animations,
            "velocity_writes": self.motion,
            "target_slow_effect": self.enemy.fields["slow"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-only", action="store_true", help="Run the archived negative control")
    args = parser.parse_args()
    research = AUDIT / "guard-ownership-research"
    gate = json.loads((research / "gate-1000.json").read_text())
    must(gate["referencesSha256"] == GATE and gate["acceptedFullImplementations"] == 1000
         and gate["productionImplementationPermitted"]
         and "SecondaryMob.java guard-specific target/damage boundary" in gate["productionAuthorization"]
         and sha256((research / "references.json").read_bytes()).hexdigest() == GATE, "Guard gate changed")
    decoder = read_decoder(PARSER)
    release, release_pin = release_jar()
    with ZipFile(BytesIO(release)) as archive, ZipFile(CORE) as core:
        release_actions = load_class(archive, decoder, ACTIONS, PINS[ACTIONS])
        historical_mob = load_class(archive, decoder, MOB, RELEASE_MOB)
        classes = {name: load_class(core, decoder, name, digest) for name, digest in PINS.items()}
    ally = Method(MOB, "m_7307_", f"(L{ENTITY};)Z")
    must(historical_mob.method_body(ally) == classes[MOB].method_body(ally),
         "Release and historical guard should have the same alliance method")
    classes[ACTIONS] = release_actions
    if not args.before_only:
        # The consumer bytecode stays unchanged. Only the source alliance addition is replayed.
        source = SOURCE.read_text()
        must(BASE_METHOD.replace("\n        }", ADDITION + "\n        }", 1) in source,
             "Source does not match the alliance branch exercised by this fixture")
    results = {}
    for action, side_effects in {
        "charge": {"charge_age": 6, "hold_ticks": 0, "animations": ["side_charge"], "velocity_writes": ["crab"]},
        "hold": {"charge_age": 0, "hold_ticks": 16, "animations": [], "velocity_writes": ["zombie"]},
    }.items():
        before = Fixture(classes, action)
        must(before.can_attack() and not before.alliance(before.enemy), "Enemy must start eligible")
        before.enemy.fields["team"] = "palace"
        must(not before.can_attack() and not before.alliance(before.enemy), "Expected split alliance")
        old = before.advance()
        must(old == {"ai_target_retained": False, "target_slow_effect": action == "hold", **side_effects},
             f"Archived {action} bypass not reproduced")
        results[action] = {"before_team_change": old}
        if args.before_only:
            continue
        after = Fixture(classes, action, source_overlay=True)
        must(after.can_attack(), "A real enemy still starts eligible")
        after.enemy.fields["team"] = "palace"
        must(not after.can_attack() and after.alliance(after.enemy), "Lease and action must agree on allies")
        results[action]["after_team_change"] = after.advance()
        must(results[action]["after_team_change"] == {
            "ai_target_retained": False, "charge_age": 0, "hold_ticks": 0, "animations": [],
            "velocity_writes": [], "target_slow_effect": action == "hold",
        }, f"An in-flight {action} crossed the alliance change")
        after.enemy.fields["team"] = None
        must(after.can_attack(), "Leaving the team should restore eligibility")
        results[action]["after_leaving_team"] = after.advance()
        must(results[action]["after_leaving_team"] == results[action]["after_team_change"],
             f"Leaving the team resumed the cancelled {action}")
        stable = Fixture(classes, action, source_overlay=True)
        results[action]["leased_enemy_control"] = stable.advance()
        expected = {**old, "ai_target_retained": True}
        must(results[action]["leased_enemy_control"] == expected, "Normal guard action changed")
        wild = Fixture(classes, action, source_overlay=True, leased=False)
        wild.enemy.fields["team"] = "palace"
        results[action]["wild_crab_control"] = wild.advance()
        must(results[action]["wild_crab_control"] == expected, "Wild crab changed")
    if not args.before_only:
        stable = Fixture(classes, "charge", source_overlay=True)
        must(stable.alliance(stable.owner) and stable.alliance(stable.same_owner), "Existing allies changed")
        stable.players.clear()
        must(stable.alliance(stable.owner) and stable.alliance(stable.same_owner) and not stable.can_attack(),
             "Missing owner must preserve UUID protection and deny attacks")
        results["owner_and_same_owner_controls"] = "PASS"
        results["missing_owner_control"] = "PASS"
    print(json.dumps({"release": release_pin, "release_mob_sha256": RELEASE_MOB,
                      "historical_core": str(CORE.relative_to(ROOT)), "class_sha256": PINS,
                      "guard_research_sha256": GATE, "cases": results}, indent=2))


if __name__ == "__main__":
    main()
