"""Replay the released coffin block and block entity before the two-player claim."""

from io import BytesIO
import json
from math import dist
from zipfile import ZipFile

from deadline_loot_inputs import SHARED, SHARED_SHA, body_hash, checked, expect, inputs, members
from release_program import CompiledClass, Method, Object, read_decoder
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_roster_recovery import method_signature
from run_army_settlement import COMMANDER_ID
from run_chensha_claim_admission import DEFINITION, POS, ClaimAdmission
from run_chensha_claim_reload import ESCROW, INSTANCE, delivery_epochs
from run_chensha_claim_research import ALLY, ENCOUNTERS, RESULT, STATE, STORE
from run_fixture import (
    AUDIT, BLOCK_ENTITY, BLOCK_STATE, DUNGEON, KINDS, LEVEL, MC, MECHANISM, PARSER, PLAYER, SERVER_PLAYER,
    ROOM, pin, release_jar,
)
from run_mercury_reload import COMPOUND, RoomTags


HAND = MC + "world/InteractionHand"
USE_RESULT = MC + "world/InteractionResult"
HIT = MC + "world/phys/BlockHitResult"
VEC = MC + "world/phys/Vec3"
COMPONENT = MC + "network/chat/Component"
BLOCK_ENTITY_BASE = MC + "world/level/block/entity/BlockEntity"
PIECE = DUNGEON + "ChenshaPiece"
ROOM_PHASE = DUNGEON + "DungeonMechanism$Phase"
COFFIN_OFFSET = Method(PIECE, "coffinOffset", f"()L{POS};")
USE = Method(MECHANISM, "m_6227_",
             f"(L{BLOCK_STATE};L{LEVEL};L{POS};L{PLAYER};L{HAND};L{HIT};)L{USE_RESULT};")
FORGE_PLAYER = "net/minecraftforge/common/extensions/IForgePlayer"
FORGE_MOD = "net/minecraftforge/common/ForgeMod"
REGISTRY_OBJECT = "net/minecraftforge/registries/RegistryObject"
ATTRIBUTE = MC + "world/entity/ai/attributes/Attribute"
RANGED_ATTRIBUTE = MC + "world/entity/ai/attributes/RangedAttribute"
LISTENER = MC + "server/network/ServerGamePacketListenerImpl"
GAME_MODE = MC + "server/level/ServerPlayerGameMode"
NATIVE_REACH = {
    FORGE_PLAYER: "cc13589b5d011aa81bbd2f77474f8859f2a2f9576915aba8f65596cdf2f03ec1",
    FORGE_MOD: "c615a714302f95923e79b2412f89f111479abfcb31b0c2aac0b9c9fdacb9ca63",
    LISTENER: "8bcf74fa649eeec89b4f22726da82f64db2d7e6dbc05e96e300e349daca04649",
    GAME_MODE: "e62a8e45a46de327c337bdd7e33268bad4f6b76e61c09c0ae947921b0a8c9f18",
}
REACH = Method(FORGE_PLAYER, "canReach", f"(L{POS};D)Z")
RAW_REACH = Method(FORGE_PLAYER, "canReachRaw", REACH.descriptor)
REACH_FACTORY = Method(FORGE_MOD, "lambda$static$5", f"()L{ATTRIBUTE};")
PRIOR = "resume-20261203/cod2-chensha-two-player-claim-admission.json"
PRIOR_SHA = "2c936e78ec9fdc63420014fe3081a359b4e26601ad0023519126a6d9014ac24b"
MESSAGE = "message.dynasty.dungeon.coffin."


class CoffinUse(ClaimAdmission):
    def __init__(self, classes):
        super().__init__(classes)
        self.world.fields["f_46443_"] = False
        self.trace = []
        self.pos = self.vm.invoke(COFFIN_OFFSET, None, []).fields["position"]
        self.hands = {name: Object(HAND) for name in ("MAIN_HAND", "OFF_HAND")}
        self.kinds = {name: Object(KINDS) for name in ("COFFIN", "TRAP")}
        self.block = Object(MECHANISM, {"kind": self.kinds["COFFIN"]})
        self.block_state = Object(BLOCK_STATE, {"block": self.block})
        self.coffin = Object(BLOCK_ENTITY, {
            "f_58857_": self.world, "f_58858_": self.pos, "controller": self.pos,
            "roomId": "imperial_vault", "instance": INSTANCE, "encounterOrigin": (0, 0, 0),
        })

    @staticmethod
    def evaluate(method):
        key = method.owner, method.name
        return (key in {(MECHANISM, USE.name), (MECHANISM, "kind"), (BLOCK_ENTITY, "interact"),
                        (BLOCK_ENTITY, "room"), (BLOCK_ENTITY, "validBinding"), (BLOCK_ENTITY, "kind"),
                        (STORE, "room"), (ROOM, "<init>"), (ROOM, "save"), (ROOM, "load")}
                or method in (COFFIN_OFFSET, REACH_FACTORY, REACH, RAW_REACH)
                or key == (FORGE_PLAYER, "getBlockReach") or ClaimAdmission.evaluate(method))

    def static(self, owner, name, descriptor):
        if owner == HAND:
            return self.hands[name]
        if owner == KINDS:
            return self.kinds[name]
        if (owner, name) == (FORGE_MOD, "BLOCK_REACH"):
            return Object(REGISTRY_OBJECT)
        if owner == ROOM_PHASE or (owner, name) == ("java/util/Locale", "ROOT"):
            return name
        return super().static(owner, name, descriptor)

    def instance_of(self, value, owner):
        if isinstance(value, Object):
            if value.type_name == owner or (value.type_name, owner) == (RANGED_ATTRIBUTE, ATTRIBUTE):
                return True
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (LEVEL, "m_7702_"):
            return self.coffin if args == [self.pos] else None
        if key in {(BLOCK_ENTITY, "m_58900_"), (BLOCK_ENTITY_BASE, "m_58900_")}:
            return self.block_state
        if key == (BLOCK_STATE, "m_60734_"):
            return receiver.fields["block"]
        if key == (POS, "<init>"):
            receiver.fields["position"] = tuple(args)
            return None
        if key == (POS, "m_123314_"):
            return dist(receiver, args[0]) < args[1]
        if key == (VEC, "m_82512_"):
            return tuple(n + 0.5 for n in args[0])
        if key == (VEC, "m_82557_"):
            return sum((n - p) ** 2 for n, p in zip(receiver, args[0], strict=True))
        if key == (REGISTRY_OBJECT, "get"):
            return self.vm.invoke(REACH_FACTORY, None, [])
        if key == (RANGED_ATTRIBUTE, "m_22084_"):
            return receiver
        if key == (RANGED_ATTRIBUTE, "<init>"):
            expect(args[0] == "forge.block_reach", "Unexpected Forge reach attribute")
            receiver.fields["default"] = args[1]
            return None
        if key == (FORGE_PLAYER, "self"):
            return receiver
        if key == (PLAYER, "m_21133_"):
            return args[0].fields["default"]
        if key == (PLAYER, "m_146892_"):
            return receiver.fields["eye_pos"]
        if key == (PLAYER, "m_20238_"):
            return sum((p - a) ** 2 for p, a in zip(receiver.fields["claim_pos"], args[0], strict=True))
        if key in {(PLAYER, "m_6084_"), (PLAYER, "m_5833_"), (PLAYER, "m_7500_")}:
            return super().invoke(Method(SERVER_PLAYER, method.name, method.descriptor), receiver, args)
        if key == ("java/lang/String", "isBlank"):
            return not receiver.strip()
        if key == ("java/util/Map", "computeIfAbsent"):
            if args[0] not in receiver:
                receiver[args[0]] = args[1](args[0])
            return receiver[args[0]]
        if key in {("java/util/Map", "clear"), ("java/util/Set", "clear")}:
            receiver.clear()
            return None
        if method.owner == COMPOUND and method.name in (
            "m_128356_", "m_128359_", "m_128379_", "m_128441_", "m_128454_", "m_128437_", "m_128469_",
        ):
            return RoomTags.compound(method.name, receiver, args)
        if key == (ROOM_PHASE, "name"):
            return receiver
        if key == (ROOM_PHASE, "valueOf"):
            return args[0]
        if key == ("java/lang/Math", "min"):
            return min(args)
        if key == ("java/lang/Math", "max"):
            return max(args)
        if key == (RESULT, "name"):
            return receiver
        if key == ("java/lang/String", "toLowerCase"):
            return receiver.lower()
        if key == (COMPONENT, "m_237115_"):
            return args[0]
        if key == (PLAYER, "m_5661_"):
            expect(args[1], "Coffin message did not use the action bar")
            self.trace.append((str(receiver.fields["uuid"]), args[0]))
            return None
        if key == (USE_RESULT, "m_19078_"):
            return "SUCCESS" if args[0] else "CONSUME"
        return super().invoke(method, receiver, args)

    def use(self, player, position, *, hand="MAIN_HAND", client=False):
        self.world.fields["f_46443_"] = client
        player.fields["claim_pos"] = position
        count, visits = len(self.trace), self.storage_visits
        result = self.vm.invoke(USE, self.block, [self.block_state, self.world, self.pos, player,
                                                 self.hands[hand], Object(HIT)])
        return {"use": result, "new_messages": self.trace[count:], "store_reads": self.storage_visits - visits}


def read_offset():
    raw, _ = release_jar()
    decoder = read_decoder(PARSER)
    with ZipFile(BytesIO(raw)) as release, ZipFile(checked(SHARED, SHARED_SHA)) as install:
        inputs_by_role = {"release_carrier": members(release, {PIECE})[PIECE],
                          "project_install": members(install, {PIECE})[PIECE]}
    classes = {name: CompiledClass.read(decoder, data) for name, data in inputs_by_role.items()}
    methods = {}
    for name, cls in classes.items():
        method, = (row for row in cls.scope["methods"] if row["name"] == COFFIN_OFFSET.name)
        methods[name] = method_signature(method, cls)
    expect(methods["project_install"] == methods["release_carrier"], "Authored coffin position differs")
    return classes["release_carrier"], {name: body_hash(data) for name, data in inputs_by_role.items()}


def replay(classes):
    epoch = delivery_epochs(classes)["middle"]
    w = CoffinUse(classes)
    w.reload(epoch["dungeon"], epoch["players"])
    x, y, z = (n + 0.5 for n in w.pos)
    near, edge, far = (x - 4, y, z), (x - 6, y, z), (x - 6.125, y, z)
    untouched = w.snapshot()
    rejected = {
        "off_hand": w.use(w.ally, near, hand="OFF_HAND"),
        "logical_client": w.use(w.ally, near, client=True),
        "beyond_edge": w.use(w.ally, far),
    }
    expect(w.snapshot() == untouched and all(not row["store_reads"] and not row["new_messages"]
                                             for row in rejected.values()),
           "Incorrect hand, logical side or out-of-reach click touched the reward store")

    # Player two reaches the boundary first and has one matching stack slot.
    partial = w.use(w.ally, edge)
    expect(partial["new_messages"] == [(str(ALLY), MESSAGE + "inventory_full")] and partial["store_reads"] == 2
           and w.delivered_quantities() == {"first": [1, 0, 0], "second": [0, 0, 1]}
           and w.pending()["world"] == {"owner": COMMANDER_ID, "units": 1},
           "The six-block edge did not deliver only the requesting player's matching item")
    mid = w.snapshot()
    w.reload(mid["dungeon"], mid["players"])
    for owner, slot in ((COMMANDER_ID, 1), (COMMANDER_ID, 2), (ALLY, 1)):
        w.open_slot(owner, slot)
    delivered = [w.use(w.player, edge), w.use(w.ally, near)]
    quantities = w.delivered_quantities()
    expect(quantities == {"first": [2, 1, 0], "second": [0, 0, 3]}
           and all(row["units"] == 0 for row in w.pending().values()) and not w.generated and not w.transfers
           and [row["new_messages"][0][1] for row in delivered] == [MESSAGE + "claimed"] * 2,
           "Reloaded clicks lost, recreated or misassigned payment")
    completed = w.snapshot()
    w.reload(completed["dungeon"], completed["players"])
    repeats = [w.use(w.ally, edge), w.use(w.player, near)]
    expect([row["new_messages"][0][1] for row in repeats] == [MESSAGE + "already_claimed"] * 2
           and w.snapshot() == completed, "Repeated clicks after reload modified a completed claim")
    return {"authored_coffin_offset": w.pos, "rejected": rejected, "partial_at_six_blocks": partial,
            "after_reload": delivered, "repeated_after_reload": repeats, "final_inventory": quantities,
            "final_pending": w.pending(), "loot_regeneration": 0, "drop_attempts": 0}


def reach_comparison(classes):
    packet, = (m for m in classes[LISTENER].scope["methods"] if m["name"] == "m_6371_")
    game_mode, = (m for m in classes[GAME_MODE].scope["methods"] if m["name"] == "m_7179_")
    callsites = {}
    for method, names in ((packet, ("testPlayerCanReach", "canReach", "canReachRaw", "m_7179_")),
                          (game_mode, ("onRightClickBlock", "isCanceled", "m_60664_"))):
        calls = [(row["offset"], row["constant"].split(" / "))
                 for row in method["instructions"] if row["op"].startswith("invoke")
                 and isinstance(row.get("constant"), str) and " / " in row["constant"]]
        callsites[method["name"]] = [next(offset for offset, value in calls if value[1] == name) for name in names]
    expect(callsites == {"m_6371_": [91, 105, 126, 272], "m_7179_": [41, 48, 259]},
           "The pinned Forge packet or block admission path changed")
    w = CoffinUse(classes)
    x, y, z = (n + 0.5 for n in w.pos)
    figures = {
        "within_both": ((x - 4, y, z), (x - 4, y + 1.62, z), True, True),
        "feet_on_six_block_edge": ((x - 6, y, z), (x - 6, y + 1.62, z), False, True),
        "eyes_on_six_block_edge": ((x - 6, y - 1.62, z), (x - 6, y, z), True, False),
    }
    outcomes = {}
    for name, (feet, eyes, should_pass_reach, should_enter_block) in figures.items():
        w.player.fields["eye_pos"] = eyes
        regular = bool(w.vm.invoke(REACH, w.player, [w.pos, 1.5]))
        raw = bool(w.vm.invoke(RAW_REACH, w.player, [w.pos, 1.5]))
        block_result = w.use(w.player, feet)
        expect(regular is should_pass_reach and raw is should_pass_reach
               and bool(block_result["store_reads"]) is should_enter_block,
               f"Native reach and block-entity comparison drift for {name}")
        outcomes[name] = {"forge_reach": regular, "forge_raw_reach": raw,
                          "direct_block_entity_reached_store": bool(block_result["store_reads"])}
    return {"packet_and_game_mode_callsites": callsites, "cases": outcomes}


def main():
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    names = {DEFINITION, STATE, ENCOUNTERS, STORE, ESCROW, BLOCK_ENTITY, MECHANISM, ROOM}
    classes, binding = inputs(names, FORGE_INPUTS | NATIVE_REACH)
    offset_class, offset_pins = read_offset()
    bound = classes | {PIECE: offset_class}
    result = replay(bound)
    print(json.dumps({"scope": "COD2-DUN-01 two-player claim through the authored inner-coffin block",
                      "prior": prior, "binding": binding, "authored_offset_class_sha256": offset_pins, **result,
                      "forge_reach_comparison": reach_comparison(bound),
                      "native_game_status": "NOT_RUN", "formal_reference_credit": 0, "production_writes": 0,
                      "limits": ["Real release use, block-entity range, claim and release NBT methods; fixture inputs "
                                 "provide position, packet-side flag, loot and serialized storage.",
                                 "The isolated Forge reach methods were executed. Full packet dispatch, aiming, live "
                                 "boss loot and independent disk save ordering remain outside this test."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
