"""Check the released Suanni effect's owner, age, and update routing."""

from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, MC, PARSER, pin, release_jar


ELITE = "com/dynasty/blueprint/elite/"
EFFECT = ELITE + "SuanniEffect"
CASTER = ELITE + "BronzeSuanni"
ATTACK = "com/dynasty/blueprint/combat/TimedAttack"
SERVER = MC + "server/level/ServerLevel"
LEVEL = MC + "world/level/Level"
ENTITY = MC + "world/entity/Entity"
ENTITY_TYPE = MC + "world/entity/EntityType"
TICK_EFFECT = Method(EFFECT, "m_8119_", "()V")
SOURCE_RECEIPT = AUDIT / "resume-20261126/t36-suanni-wall-effect-add-outcome-boundary.json"
EFFECT_SHA = "f8fd249878c3c420545534b4f4009ba6ffb937f5be394eb89b2db117ca64a4ec"


class EffectWorld:
    """Provide only the external inputs read by the released tick method."""

    def __init__(self, compiled, values):
        self.values = values
        self.world = Object(SERVER)
        self.flame_type = Object(ENTITY_TYPE)
        self.crack_type = Object(ENTITY_TYPE)
        self.caster = Object(CASTER)
        self.action = Object(ATTACK)
        self.bounds = object()
        self.registry = object()
        self.owner = object()
        self.trace = []
        self.vm = Evaluator({EFFECT: compiled}, self)
        self.effect = self.vm.new(EFFECT)
        self.effect.fields.update(owner=self.owner, born=values["born"], epoch=values["epoch"],
                                  lastTick=values["last_tick"])
        if values["owner"] == "absent":
            self.effect.fields["owner"] = None

    @staticmethod
    def evaluate(method):
        return method == TICK_EFFECT or (method.owner == EFFECT and method.name == "flame")

    def static(self, owner, name, descriptor):
        if (owner, name) == (ELITE + "EliteContent", "SUANNI_FLAME"):
            return self.registry
        raise ValueError(f"Unexpected effect static {owner}.{name}")

    @staticmethod
    def instance_of(value, owner):
        return isinstance(value, Object) and value.type_name == owner

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (ENTITY, "m_8119_"):
            return None
        if owner == EFFECT:
            return self.effect_call(name)
        if owner in {LEVEL, SERVER} and name == "m_46467_":
            return self.values["now"]
        if (owner, name) == (SERVER, "m_8791_"):
            if args[0] is not self.owner:
                raise ValueError("Effect queried the wrong owner key")
            self.trace.append("owner_lookup")
            binding = self.values["owner"]
            if binding == "caster":
                return self.caster
            return Object(ENTITY) if binding == "unrelated" else None
        if owner == CASTER:
            return self.caster_call(name, args)
        if (owner, name) == (ATTACK, "started"):
            return self.values["action_epoch"]
        if (owner, name) == (MC + "world/phys/AABB", "m_82400_"):
            if receiver is not self.bounds or args != [2.0]:
                raise ValueError("Effect radius did not match the released loaded check")
            return receiver
        if name == "get" and receiver is self.registry:
            return self.flame_type
        raise ValueError(f"Unhandled effect fixture invocation {method}")

    def effect_call(self, name):
        if name == "m_9236_":
            return self.world
        if name == "m_20280_":
            return self.values["distance_squared"]
        if name == "m_20191_":
            return self.bounds
        if name == "m_6095_":
            return self.flame_type if self.values["kind"] == "flame" else self.crack_type
        routes = {"m_146870_": "discard", "updateFlame": "update_flame", "pulse": "crack_pulse"}
        if name in routes:
            self.trace.append(routes[name])
            return None
        raise ValueError(f"Unhandled effect fixture method {name}")

    def caster_call(self, name, args):
        if name == "m_6084_":
            return self.values["alive"]
        if name == "skillId":
            return self.values["skill"]
        if name == "attack":
            return self.action
        if name == "loaded":
            if args != [self.bounds]:
                raise ValueError("Wrong bounding box passed to caster.loaded")
            self.trace.append("check_loaded")
            return self.values["loaded"]
        raise ValueError(f"Unhandled caster fixture method {name}")


DEFAULT = {"kind": "flame", "owner": "caster", "alive": True, "loaded": True, "skill": 451,
           "now": 124, "last_tick": 123, "born": 124, "epoch": 100, "action_epoch": 100,
           "distance_squared": 0}
LOOKUP = ("owner_lookup",)
LOADED = LOOKUP + ("check_loaded",)
UPDATE = LOADED + ("update_flame",)
DISCARD = LOOKUP + ("discard",)
DISCARD_LOADED = LOADED + ("discard",)


def run_cases(compiled):
    for name, inputs, trace, updates_clock in (
        ("first_authored_flame_frame", {}, UPDATE, True),
        ("last_authored_flame_frame", {"now": 183, "last_tick": 182}, UPDATE, True),
        ("expired_at_60_ticks_since_spawn", {"now": 184, "last_tick": 183}, DISCARD, False),
        ("epoch_expired_even_if_spawn_was_delayed", {"now": 184, "born": 126, "last_tick": 183}, DISCARD_LOADED, True),
        ("flame_appears_before_authored_start", {"now": 123, "born": 123, "last_tick": 122}, DISCARD_LOADED, True),
        ("stale_after_missing_server_tick", {"now": 126}, DISCARD, False),
        ("world_clock_before_last_tick", {"now": 125, "last_tick": 126}, DISCARD, False),
        ("no_owner_tag", {"owner": "absent"}, ("discard",), False),
        ("recorded_owner_is_unavailable", {"owner": "missing"}, DISCARD, False),
        ("resolved_owner_is_not_suanni", {"owner": "unrelated"}, DISCARD, False),
        ("resolved_owner_is_dead", {"alive": False}, DISCARD, False),
        ("loaded_check_rejects_effect_bounds", {"loaded": False}, DISCARD_LOADED, False),
        ("caster_distance_exceeds_sixteen_blocks", {"distance_squared": 257}, DISCARD, False),
        ("caster_ability_changed", {"skill": 452}, DISCARD_LOADED, True),
        ("same_ability_different_cast_epoch", {"action_epoch": 101}, DISCARD_LOADED, True),
        ("ground_crack_uses_its_own_pulse_path", {"kind": "crack"}, LOADED + ("crack_pulse",), True),
        ("ground_crack_between_pulses", {"kind": "crack", "now": 125, "last_tick": 124}, LOADED, True),
    ):
        config = DEFAULT | inputs
        fresh = EffectWorld(compiled, config)
        fresh.vm.invoke(TICK_EFFECT, fresh.effect, [])
        expected_tick = config["now"] if updates_clock else config["last_tick"]
        last_tick = fresh.effect.fields["lastTick"]
        passed = fresh.trace == list(trace) and expected_tick == last_tick
        yield {"case": name, "inputs": inputs, "status": "PASS" if passed else "FAIL",
               "trace": fresh.trace, "expected_trace": list(trace), "last_tick": last_tick,
               "expected_last_tick": expected_tick}


def main():
    raw, binding = release_jar()
    with ZipFile(BytesIO(raw)) as release:
        data = release.read(EFFECT + ".class")
    if sha256(data).hexdigest() != EFFECT_SHA:
        raise ValueError("Released Suanni effect member changed")
    compiled = CompiledClass.read(read_decoder(PARSER), data)
    results = list(run_cases(compiled))
    print(json.dumps({
        "task": "T36 Bronze Suanni skill 451 effect lifetime and epoch",
        "release": binding | {"class": EFFECT + ".class", "class_sha256": EFFECT_SHA},
        "previous_wall_boundary": pin(SOURCE_RECEIPT),
        "cases": results,
        "scope": [
            "Executes released SuanniEffect.tick and flame() with modeled world, cast, and entity lookups.",
            "The update and pulse stubs only record routing. Native collision, render, length, and damage remain untested here.",
        ],
        "native_game_status": "NOT_RUN", "game_starts": 0,
    }, ensure_ascii=False, indent=2))
    return int(any(row["status"] == "FAIL" for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
