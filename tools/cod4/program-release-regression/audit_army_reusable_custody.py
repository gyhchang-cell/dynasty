"""Check stored army recovery precedents against exact serialized reward paths."""

from copy import deepcopy
import json
from uuid import UUID
from zipfile import ZipFile

from deadline_loot_inputs import ROOT, body_hash, checked, expect, inputs
from release_program import CompiledClass, Method, Object, read_decoder
from run_army_native_loot import INVENTORY, NATIVE
from run_army_relogin_research import DELIVER_EVENT, Reconnect
from run_army_settlement import COMMANDER_ID, COMPOUND, REWARD_STACK, SERVER_PLAYER, STACK
from run_fixture import AUDIT, PARSER, pin


EVENT = "com/dynasty/worldevent/WorldEventInstance"
MANAGER = "com/dynasty/worldevent/DynastyWorldEventManager"
SAVE = Method(EVENT, "save", f"()L{COMPOUND};")
LOAD = Method(EVENT, "load", f"(L{COMPOUND};)L{EVENT};")
CORPSE = "de/maxhenkel/corpse/"
PINS = {
    "resume-20261129/cod6-army-persistent-retry-and-escrow-readback.json":
        "1c844bcbab7ea6c15cf2a2f9c3112aa1224c475957248840109a2b528b9f7ce7",
    "resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json":
        "a7f79596a14a9ae68ef22947b5407518be0db03daabeb71e01c7857f0c7784c9",
    "resume-20261202/cod2-chensha-claim-escrow-readback.json":
        "e73a7fd52608877deea55fc61fb298793f523e2878eaf2da3a415287c5eea08b",
    "resume-20261202/cod6-army-recovery-zhenyuan-save-reference.json":
        "fb8eb7503c2855a7604b7c36dbe568dfd4cc1f05e298e78b632d86e3de6ac937",
    "resume-20261202/cod6-army-custody-sequence-readback.json":
        "57ad8c0cbef0b1d44a48bb1fad267978f5af348affbd505c865f88955b1440ba",
    "resume-20261202/cod6-army-death-callback-intake.json":
        "4b2905f83ad27151d4f12d7afaf68a93c7cd859d7823200e7a0a49087f591536",
}
TARGETS = ("world event", "dungeon receipts", "Zhenyuan", "Forestry", "Corpse")


class RewardTags(Reconnect):
    def __init__(self, classes, **options):
        super().__init__(classes, **options)
        self.inventory_receivers = []

    @staticmethod
    def evaluate(method):
        return method.owner == EVENT or Reconnect.evaluate(method)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (SERVER_PLAYER, "m_6084_"):
            return receiver.fields.get("alive", True)
        if (owner, name) == (SERVER_PLAYER, "m_150109_"):
            self.inventory_receivers.append(receiver)
            expect(receiver.fields["uuid"] == COMMANDER_ID, "Pending reward accessed a foreign inventory")
        if owner == "java/util/Map":
            if name == "forEach":
                for k, v in receiver.items():
                    args[0](k, v)
                return None
            if name == "size":
                return len(receiver)
            if name == "isEmpty":
                return not receiver
            if name == "put":
                key, value = args
                previous = receiver.get(key)
                receiver[key] = value
                return previous
        if (owner, name) == (STACK, "m_41712_"):
            return Object(STACK, deepcopy(args[0]))
        if (owner, name) == (STACK, "m_41739_"):
            args[0].update(deepcopy(receiver.fields))
            return args[0]
        if (owner, name) == (COMPOUND, "m_128379_"):
            receiver[args[0]] = bool(args[1])
            return None
        if (owner, name) == (COMPOUND, "m_128471_"):
            return receiver.get(args[0], False)
        return super().invoke(method, receiver, args)

    def save(self, balances, *, granted=False):
        original = Object(EVENT, {"pendingRewards": balances, "rewardGranted": granted})
        locals_ = {0: original, 1: {}}
        self.vm.execute(SAVE, locals_, 127, stop_before=137)
        return self.vm.execute(SAVE, locals_, 250)

    def load(self, raw):
        restored = Object(EVENT, {"pendingRewards": {}, "rewardGranted": False})
        locals_ = {0: raw, 2: restored}
        self.vm.execute(LOAD, locals_, 131, stop_before=141)
        return self.vm.execute(LOAD, locals_, 502).fields


def world_event_codec(classes):
    tags = RewardTags(classes)
    first, second = UUID(int=1), UUID(int=2)
    head = {"id": "dynasty:rebel_head", "count": 1, "tag": {"audit_origin": {"slot": 2}}}
    coin = {"id": "dynasty:copper_coin", "count": 2, "tag": {"audit_origin": {"slot": 3}}}
    raw = tags.save({first: [Object(STACK, head)], second: [Object(STACK, coin)]})
    restored = tags.load(raw)
    owned = restored["pendingRewards"]
    expect(restored["rewardGranted"] and [owned[key][0].fields for key in (first, second)] == [head, coin],
           "World event lost owner-specific NBT")
    expect(owned[first][0].fields["tag"] is not raw["PendingRewards"][0]["Items"][0]["tag"],
           "Snapshot shares an item object")
    too_many_stacks = tags.load({"PendingRewards": [{"Player": first, "Items": [head] * 129}]})
    too_many_owners = tags.load({"PendingRewards": [{"Player": UUID(int=i), "Items": [head]} for i in range(1, 66)]})
    expect(len(too_many_stacks["pendingRewards"][first]) == 128 and len(too_many_owners["pendingRewards"]) == 64,
           "World event read limit changed")
    duplicate = tags.load({"PendingRewards": [{"Player": first, "Items": [head]}, {"Player": first, "Items": [coin]}]})
    malformed = tags.load({"PendingRewards": [{"Player": "fake UUID", "Items": [head]}]})
    expect([s.fields for s in duplicate["pendingRewards"][first]] == [coin]
           and not malformed["pendingRewards"] and not malformed["rewardGranted"], "Malformed-state behavior changed")
    return {
        "round_trip": {"serialized": raw, "reward_granted_with_pending_owners": bool(restored["rewardGranted"]),
                       "restored_owner_count": len(owned)},
        "oversized_control": {"129_stacks_restored": 128, "65_owners_restored": 64},
        "duplicate_owner_in_input": "later row replaces earlier item list",
        "bad_owner_in_input": "row skipped without setting rewardGranted",
    }


def partial_delivery_then_readback(classes):
    world = RewardTags(classes, inventory=63)
    existing_tag = {"identity": "same original claim"}
    world.items[0].fields["tag"] = existing_tag
    original = Object(STACK, {"id": REWARD_STACK, "count": 2, "tag": existing_tag})

    def restore(tag):
        fields = world.load(tag)
        return Object(EVENT, fields | {"phase": world.success})

    pending = restore(world.save({COMMANDER_ID: [original]}))
    world.vm.invoke(DELIVER_EVENT, None, [world.world, pending])
    before = pending.fields["pendingRewards"][COMMANDER_ID][0].fields["count"]
    expect(before == 2, "Offline owner balance changed")
    unrelated = Object(SERVER_PLAYER, world.player.fields | {"uuid": UUID(int=70)})
    refused = []
    for label, player in (
        ("different_online_uuid", unrelated),
        ("matching_uuid_dead", Object(SERVER_PLAYER, world.player.fields | {"alive": False})),
        ("matching_uuid_spectator", Object(SERVER_PLAYER, world.player.fields | {"spectator": True})),
    ):
        world.visible_players = [player]
        world.vm.invoke(DELIVER_EVENT, None, [world.world, pending])
        unchanged = pending.fields["pendingRewards"][COMMANDER_ID][0].fields["count"]
        expect(unchanged == 2 and not world.inventory_receivers and not world.broadcasts,
               f"Ineligible player accessed reward: {label}")
        refused.append({"case": label, "pending_units": unchanged})
    world.visible_players = [world.player]
    world.vm.invoke(DELIVER_EVENT, None, [world.world, pending])
    held = world.save(pending.fields["pendingRewards"], granted=pending.fields["rewardGranted"])
    expect(world.items[0].fields["count"] == 64 and held["RewardGranted"]
           and held["PendingRewards"][0]["Items"][0]["count"] == 1,
           "Partial delivery did not serialize its original remainder")
    resumed = restore(held)
    replacement = Object(SERVER_PLAYER, world.player.fields.copy())
    world.visible_players = [unrelated, replacement]
    world.items[0].fields["count"] = 63
    world.vm.invoke(DELIVER_EVENT, None, [world.world, resumed])
    world.vm.invoke(DELIVER_EVENT, None, [world.world, resumed])
    expect(world.items[0].fields["count"] == 64, "Replacement did not receive one remaining unit")
    completed = world.save(resumed.fields["pendingRewards"], granted=resumed.fields["rewardGranted"])
    # Leave capacity and replay a SUCCESS restored from the empty final balance.
    world.items[0].fields["count"] = 63
    after_completion = restore(completed)
    world.vm.invoke(DELIVER_EVENT, None, [world.world, after_completion])
    expect(world.items[0].fields["count"] == 63 and not after_completion.fields["pendingRewards"]
           and after_completion.fields["rewardGranted"] and world.broadcasts == 2 and not world.transfers
           and world.inventory_receivers == [world.player, replacement],
           "Resumed delivery duplicated items or used a world toss")
    return {"offline_pending": before, "ineligible_controls": refused, "serialized_partial": held,
            "same_uuid_replacement_received_remainder": True, "serialized_complete": completed,
            "replayed_credits_after_completed_reload": 0, "final_pending": 0, "successful_credits": 2}


def filtered_method(program, name, fragments, *, descriptor_contains=None):
    [method] = [m for m in program.scope["methods"] if m["name"] == name
                and (descriptor_contains is None or descriptor_contains in m["descriptor"])]
    matches = [row for row in method["instructions"] if any(term in row.get("constant", "") for term in fragments)]
    expect(all(any(term in row["constant"] for row in matches) for term in fragments),
           f"Bytecode anchor drift for {name}: {fragments}")
    return {"name": name, "descriptor": method["descriptor"], "anchors": matches}


def corpse_evidence(prior):
    installed = "modpack/mods/corpse-forge-1.20.1-1.0.23.jar"
    digest = prior["project_install"]["top_level_sha256"][installed]
    path = checked(ROOT / installed, digest)
    decoder = read_decoder(PARSER)
    specs = (
        ("corelib/death/DeathEvents", "playerDeath", "LivingDeathEvent;", ("ServerPlayer", " / fromPlayer / ")),
        ("corelib/death/DeathEvents", "playerDeath", "LivingDropsEvent;",
         ("ServerPlayer", " / processDrops / ", " / addDeath / ", " / clear / ")),
        ("events/DeathEvents", "playerDeath", "PlayerDeathEvent;",
         (" / storeDeath / ", " / removeDrops / ", " / createFromDeath / ", " / m_7967_ / ")),
        ("entities/CorpseEntity", "m_6096_", None,
         (" / onlyOwnerAccess / ", " / getCorpseUUID / ", " / openCorpseGUI / ", " / skeletonAccess / ")),
        ("ServerConfig", "<init>", None, ("corpse.access.only_owner", " / onlyOwnerAccess / ")),
    )
    output = []
    with ZipFile(path) as jar:
        for short, name, descriptor, anchors in specs:
            member = CORPSE + short + ".class"
            raw = jar.read(member)
            program = CompiledClass.read(decoder, raw)
            row = filtered_method(program, name, anchors, descriptor_contains=descriptor)
            if short == "ServerConfig":
                constructor = program.method_body(Method(CORPSE + short, name, row["descriptor"]))
                position = next(i for i, instr in enumerate(constructor) if instr.get("constant") == "corpse.access.only_owner")
                expect(constructor[position + 1]["op"] == "op_03", "Corpse default-only-owner changed")
            if short == "events/DeathEvents":
                event_body = program.method_body(Method(CORPSE + short, name, row["descriptor"]))
                expect(any(instr["offset"] == 46 and instr["op"] == "op_57" for instr in event_body),
                       "Corpse caller no longer discards world admission result")
            output.append({"member": member, "sha256": body_hash(raw), **row})
    return {"jar": pin(path), "callbacks": output, "default_only_owner": False,
            "world_admission_result_discarded": True,
            "fixed_source": [
                pin(CORPSE_SOURCE / rel) for rel in ("events/DeathEvents.java", "entities/CorpseEntity.java", "ServerConfig.java")
            ]}


CORPSE_SOURCE = ROOT / (
    "tools/cod4/legacy-migration-acceptance/helpers/halley-migration/batch-002/sources/henkelmax__corpse/"
    "src/main/java/de/maxhenkel/corpse"
)


def main():
    prior = {key: json.loads(checked(AUDIT / key, value).read_text()) for key, value in PINS.items()}
    classes, binding = inputs({EVENT, MANAGER}, {INVENTORY: NATIVE[INVENTORY]})
    manager = classes[MANAGER]
    order = filtered_method(manager, "finish", (" / reserveRewards / ", " / cleanup / ", " / deliverPending / "))
    retry = filtered_method(manager, "tick", (" / deliverPending / ", " / m_77762_ / "))
    expect(order["anchors"][0]["offset"] < order["anchors"][1]["offset"], "Reward preparation no longer precedes cleanup")
    print(json.dumps({
        "scope": "COD6 6.14 reuse of retained rewards and death custody, fixed evidence join",
        "binding": binding, "prior_receipts": {key: value for key, value in PINS.items()},
        "world_event_pending_codec": world_event_codec(classes),
        "world_event_partial_then_roundtrip": partial_delivery_then_readback(classes),
        "world_event_context": {"finish": order, "retry_tick": retry},
        "corpse": corpse_evidence(prior["resume-20261202/cod6-army-death-callback-intake.json"]),
        "mechanisms_compared": TARGETS,
        "limits": [
            "Only the selected RewardGranted and PendingRewards save/load bytecode runs. Other event tags, disk and networking "
            "are excluded, and ItemStack tag primitives are modeled.",
            "Corpse callbacks concern the current project Jar. The source comparison is not a reproduction "
            "of a user's per-world config or a recovery of later Army rewards.",
            "Inputs and code give no authority to rebuild ambiguous Army balances from boolean tombstones.",
        ],
        "java_starts": 0, "worlds_opened": 0, "production_writes": 0, "formal_credit_added": 0,
    }, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
