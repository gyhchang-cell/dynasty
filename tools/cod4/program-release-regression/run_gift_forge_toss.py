"""Drive the released gift through the cached Forge toss bridge without Java."""

import json
from hashlib import sha256
from zipfile import ZipFile

from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, pin
from run_gift_once import GIFTS, LEVEL, STACK, TICK, GiftAdapter, release_inputs


PLAYER = "net/minecraft/world/entity/player/Player"
ITEM_ENTITY = "net/minecraft/world/entity/item/ItemEntity"
FORGE_HOOKS = "net/minecraftforge/common/ForgeHooks"
EVENT_BUS = "net/minecraftforge/eventbus/api/IEventBus"
TOSS_EVENT = "net/minecraftforge/event/entity/item/ItemTossEvent"
PLAYER_TOSS = Method(PLAYER, "drop", f"(L{STACK};Z)L{ITEM_ENTITY};")
FORGE_SOURCE = AUDIT / "resume-20261126/t35-t36-dash-wall-readback-receipt.json"
PINNED_NATIVE = {
    PLAYER: "44cfd5a38e8d337a66965c9ccfe1eb0d18bae0d0c2dc6dc1be054e3b5a82e157",
    FORGE_HOOKS: "6762e4a471be8f7a13446140fab81b223d5d13f723fb2176875e9d725848e90f",
}


class ForgeToss(GiftAdapter):
    def __init__(self, cancelled, add_result, reenter):
        super().__init__(12, 0, "full")
        self.cancelled = cancelled
        self.add_result = add_result
        self.reenter = reenter
        self.trace = []
        self.captured = None
        self.world = Object(LEVEL, {"isClientSide": False})
        self.created = None
        self.returned = None
        self.calls_during_event = 0

    @staticmethod
    def evaluate(method):
        return method == PLAYER_TOSS or method.owner in {FORGE_HOOKS, GIFTS}

    def player_call(self, name, args):
        if name == "m_36176_":
            self.drop_attempts.append(args[0].fields["id"])
            self.returned = self.vm.invoke(PLAYER_TOSS, self.player, args)
            return self.returned
        return super().player_call(name, args)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == PLAYER:
            if name == "captureDrops":
                previous, self.captured = self.captured, args[0]
                self.trace.append("capture_off" if self.captured is None else "capture_on")
                return previous
            if name == "drop" and method.descriptor.endswith(f";ZZ)L{ITEM_ENTITY};"):
                if self.captured is None:
                    raise ValueError("Native toss requested a drop outside capture")
                self.created = Object(ITEM_ENTITY, {"id": args[0].fields["id"]})
                self.captured.append(self.created)
                self.trace.append("create_captured_entity")
                return self.created
            if name in {"level", "getCommandSenderWorld"}:
                return self.world
        if (owner, name) == ("com/google/common/collect/Lists", "newArrayList"):
            return []
        if owner == TOSS_EVENT:
            if name == "<init>":
                receiver.fields["entity"] = args[0]
                return None
            if name == "getEntity":
                return receiver.fields["entity"]
        if (owner, name) == (EVENT_BUS, "post"):
            self.trace.append("toss_event")
            if self.captured is not None:
                raise ValueError("Toss event published while capture retained")
            if self.reenter:
                self.reenter = False
                self.calls_during_event += 1
                self.vm.invoke(TICK, None, [self.player])
            return self.cancelled
        if (owner, name) == (LEVEL, "addFreshEntity"):
            self.trace.append("world_add_accepted" if self.add_result else "world_add_rejected")
            if self.add_result:
                self.drops.append(args[0].fields["id"])
            return self.add_result
        return super().invoke(method, receiver, args)


def run(classes, name, cancelled, add_result, reenter):
    player = ForgeToss(cancelled, add_result, reenter)
    player.vm = Evaluator(classes, player)
    player.vm.invoke(TICK, None, [player.player])
    first = player.snapshot()
    player.vm.invoke(TICK, None, [player.player])
    repeat = player.snapshot()
    trace = ["capture_on", "create_captured_entity", "capture_off", "toss_event"]
    if not cancelled:
        trace.append("world_add_accepted" if add_result else "world_add_rejected")
    world_drops = ["dynasty:gilded_mace"] if add_result and not cancelled else []
    returned_expected = player.returned is None if cancelled else player.returned is player.created
    expected_baseline = {"inventory": [], "drop_attempts": ["dynasty:gilded_mace"],
                         "world_drops": world_drops, "sound_count": 1, "message_count": 1,
                         "flags": ["gilded_mace"]}
    bridge_verified = (player.trace == trace and returned_expected
                       and player.calls_during_event == int(reenter))
    status = "FAIL"
    if bridge_verified and first == repeat == expected_baseline:
        status = "PASS" if world_drops else "KNOWN_FAIL"
    return {
        "case": name, "bridge_status": "PASS" if bridge_verified else "FAIL",
        "gift_status": status,
        "bridge_trace": player.trace, "return_is_created_entity": player.returned is player.created,
        "first_check": first, "repeat_check": repeat, "calls_during_event": player.calls_during_event,
        "executed_methods": sorted(f"{a}.{b}" for a, b in player.vm.hits),
    }


def main():
    release_classes, _, release = release_inputs()
    archive = ROOT / json.loads(FORGE_SOURCE.read_text())["forge"]
    decoder = read_decoder(PARSER)
    classes = {GIFTS: release_classes[GIFTS]}
    with ZipFile(archive) as jar:
        for name, expected in PINNED_NATIVE.items():
            data = jar.read(name + ".class")
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Different cached Forge class: {name}")
            classes[name] = CompiledClass.read(decoder, data)
    cases = [
        run(classes, "accepted_with_reentrant_check", False, True, True),
        run(classes, "toss_event_cancellation", True, False, False),
        run(classes, "world_add_refuses_entity", False, False, False),
    ]
    print(json.dumps({
        "task": "COD4-7 original lines 79 and 80; full-inventory Forge toss and synchronous re-entry",
        "release": release, "forge_archive": str(archive.relative_to(ROOT)),
        "forge_input_receipt": pin(FORGE_SOURCE), "forge_class_sha256": PINNED_NATIVE,
        "cases": cases, "native_game_status": "NOT_RUN", "game_starts": 0,
        "scope": [
            "Released tick/grant and cached Forge Player.drop(two args)/ForgeHooks bytecode are executed.",
            "Three-argument entity creation, event-bus handler outcomes, and server world addition are fixture stubs.",
            "No loaded mod listener, real pickup, world, server or player file was used.",
        ],
    }, ensure_ascii=False, indent=2))
    return int(any(row["gift_status"] == "FAIL" for row in cases))


if __name__ == "__main__":
    raise SystemExit(main())
