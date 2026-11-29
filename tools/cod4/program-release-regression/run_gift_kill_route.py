"""Check the released kill-driven gift path and its handoff to periodic gifts."""

import json
import struct

from release_program import Evaluator, Method, Object
from run_gift_once import (
    COMPOUND, GIFTS, LEVEL, LOCATION, MC, REGISTRY, SERVER_PLAYER, TICK,
    GiftAdapter, release_inputs,
)


ENTITY_TYPE = MC + "world/entity/EntityType"
KILL = Method(GIFTS, "onMobKill", f"(L{SERVER_PLAYER};L{ENTITY_TYPE};)V")
IS_BOSS = Method(GIFTS, "isBoss", "(Ljava/lang/String;)Z")
BOSS_CASE_OFFSETS = (69, 83, 97, 111, 125, 139)


def signed_int(data):
    return int.from_bytes(data, "big", signed=True)


def java_hash(value):
    result = 0
    for char in value:
        result = (31 * result + ord(char)) & 0xFFFFFFFF
    return signed_int(result.to_bytes(4, "big"))


def boss_categories(compiled):
    # The release's compiled String switch uses hash buckets then equality.
    body = {r["offset"]: r for r in compiled.method_body(IS_BOSS)}
    hashed_switch = body[8]
    index_switch = body[150]
    if hashed_switch["op"] != "op_ab" or index_switch["op"] != "op_aa":
        raise ValueError("Released switches do not match the expected shape")
    raw = bytes.fromhex(hashed_switch["operands_hex"])[3:]
    entries = list(struct.iter_unpack(">ii", raw[8:]))
    names = tuple(body[offset]["constant"] for offset in BOSS_CASE_OFFSETS)
    positions = {java_hash(name): pos - 1 for name, pos in zip(names, BOSS_CASE_OFFSETS)}
    if len(names) != signed_int(raw[4:8]) or dict((k, v + 8) for k, v in entries) != positions:
        raise ValueError("Released boss ID dispatch changed")
    indexed = bytes.fromhex(index_switch["operands_hex"])[1:]
    default, low, high, *offsets = [i for (i,) in struct.iter_unpack(">i", indexed)]
    if (low, high, default) != (0, len(names) - 1, 42) or offsets != [38] * len(names):
        raise ValueError("Released boss classification changed")
    if body[188]["op"] != "op_04" or body[192]["op"] != "op_03":
        raise ValueError("Unexpected true or false return in the boss classifier")
    return names


class KillWorld(GiftAdapter):
    def __init__(self, classes, names, day=True):
        super().__init__(0, 0, "inventory")
        self.names = names
        self.day = day
        self.vm = Evaluator(classes, self)

    @staticmethod
    def evaluate(method):
        return method.owner == GIFTS and method != IS_BOSS

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if method == IS_BOSS:
            return args[0] in self.names
        if (owner, name) == (REGISTRY, "getKey"):
            return args[0].fields["id"]
        if owner == LOCATION:
            if name == "m_135827_":
                return receiver.partition(":")[0]
            if name == "m_135815_":
                return receiver.partition(":")[2]
        if owner == "java/lang/String":
            if name == "equals":
                return receiver == args[0]
            if name == "isEmpty":
                return not receiver
            if name == "contains":
                return args[0] in receiver
        if owner == COMPOUND:
            if name == "m_128461_":
                return receiver.get(args[0], "")
            if name in {"m_128359_", "m_128405_"}:
                receiver[args[0]] = args[1]
                return None
        if (owner, name) == (LEVEL, "m_46461_"):
            return self.day
        return super().invoke(method, receiver, args)

    def kill(self, key):
        self.vm.invoke(KILL, None, [self.player, Object(ENTITY_TYPE, {"id": key})])

    def poll(self):
        self.vm.invoke(TICK, None, [self.player])

    def state(self):
        seen = self.tag.get("dynasty_boss_kinds_list", "")
        return {"boss_count": self.tag["dynasty_boss_kinds"],
                "boss_list": seen.split(",") if seen else [],
                "gifts": self.snapshot()}


def main():
    classes, _, release = release_inputs()
    names = boss_categories(classes[GIFTS])
    tracked = KillWorld(classes, names)
    other = KillWorld(classes, names, day=False)
    rows = []

    def check(label, world, seen, item=None):
        expected = {"boss_count": len(seen), "boss_list": list(seen),
                    "gifts": {"inventory": [f"dynasty:{item}"] if item else [], "drop_attempts": [],
                              "world_drops": [], "sound_count": int(item is not None),
                              "message_count": int(item is not None), "flags": [item] if item else []}}
        state = world.state()
        rows.append({"case": label, "status": "PASS" if state == expected else "FAIL",
                     "expected": expected, "observed": state})

    for key in (None, "minecraft:dragon_emperor", "dynasty:dragon_king_alias"):
        tracked.kill(key)
    check("missing or unrelated registry entries are ignored", tracked, ())

    tracked.kill("dynasty:" + names[0])
    tracked.kill("dynasty:" + names[0])
    check("repeated kills do not advance the distinct count", tracked, names[:1])

    for name in names[1:4]:
        tracked.kill("dynasty:" + name)
    tracked.poll()
    check("four qualifying families do not earn the saber", tracked, names[:4])
    tracked.kill("dynasty:" + names[4])
    check("fifth family records progress before any periodic poll", tracked, names[:5])
    tracked.poll()
    tracked.poll()
    check("subsequent repeated polls deliver one saber", tracked, names[:5], "seven_star_saber")
    check("second fixture player does not inherit the recorded kills", other, ())

    other.kill("dynasty:phoenix")
    check("night phoenix does not grant a bow or add a boss kind", other, ())
    other.day = True
    other.kill("dynasty:phoenix")
    other.kill("dynasty:phoenix")
    check("daytime phoenix grants one bow without a periodic poll", other, (), "sunbow")

    print(json.dumps({
        "task": "COD4-7 original lines 79 and 80; kill attribution after registry dispatch",
        "release": release, "boss_keys_from_compiled_switch": names, "cases": rows,
        "evaluated_methods": sorted(f"{owner}.{name}" for owner, name in tracked.vm.hits | other.vm.hits),
        "scope": [
            "Released onMobKill, tick and grant are executed with synthetic registered entity types and server owners.",
            "The isBoss predicate uses a model read from the compiled two-stage string switch.",
            "A death event, owner resolution, world daylight calculation and native pickup remain untested.",
        ],
        "native_game_status": "NOT_RUN", "game_starts": 0,
    }, indent=2, ensure_ascii=False))
    return int(any(row["status"] != "PASS" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
