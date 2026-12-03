"""Replay the public coffin claim route after restoring two participant saves."""

from copy import deepcopy
import json
from math import pow
from zipfile import ZipFile

from deadline_loot_inputs import SHARED, SHARED_SHA, body_hash, checked, expect, inputs
from release_program import Method, Object
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_relogin_research import LifecycleEvaluator, RESOURCE
from run_army_settlement import COMMANDER_ID, MC, SERVER, SERVER_LEVEL, SERVER_PLAYER
from run_chensha_claim_research import ALLY, BINDING, BOSS, DUNGEON, ENCOUNTERS, RESULT, STATE, STORE, VISITOR
from run_chensha_claim_reload import ESCROW, INSTANCE, ClaimReload, delivery_epochs
from run_fixture import AUDIT, pin


DEFINITION = "com/dynasty/dungeon/DungeonDefinition"
POS = MC + "core/BlockPos"
BOX = MC + "world/phys/AABB"
RKEY = MC + "resources/ResourceKey"
STORAGE = MC + "world/level/storage/DimensionDataStorage"
LOOT_DATA = MC + "world/level/storage/loot/LootDataManager"
TABLE = MC + "world/level/storage/loot/LootTable"
REGISTRIES = "net/minecraftforge/registries/ForgeRegistries"
REGISTRY = "net/minecraftforge/registries/IForgeRegistry"
CLAIM = Method(ENCOUNTERS, "claimChensha", f"(L{SERVER_LEVEL};Ljava/util/UUID;L{POS};L{SERVER_PLAYER};)L{RESULT};")
OVERWORLD = "minecraft:overworld"
CENTER = (31.5, 5.0, 15.5)
ORIGIN = (0, 0, 0)
PRIOR = "resume-20261203/cod2-chensha-two-player-claim-reload.json"
PRIOR_SHA = "8a7ab9b51eec57328a5ad7bcd14a57ed853683a8c239fe92a3669be73e431f25"


class ClaimAdmissionEvaluator(LifecycleEvaluator):
    def dynamic(self, cls, index, stack):
        entry, bootstrap, signature = cls.scope["cp"][index]
        if entry == 18 and len(cls.scope["boot"][bootstrap]["arguments"]) == 3:
            method = cls.scope["boot"][bootstrap]["arguments"][1]
            expected = f"handle 9 {REGISTRY} / containsKey / (L{RESOURCE};)Z"
            if method == expected:
                expect(cls.scope["sym"](signature) == f"test / (L{REGISTRY};)Ljava/util/function/Predicate;",
                       "Registry predicate binding drift")
                registry = stack.pop()
                return lambda value: self.invoke(Method.from_reference(method.removeprefix("handle 9 ")),
                                                 registry, [value])
        return super().dynamic(cls, index, stack)


class ClaimAdmission(ClaimReload):
    def __init__(self, classes):
        super().__init__(classes)
        self.vm = ClaimAdmissionEvaluator(classes, self)
        self.definition = Object(DEFINITION, {"id": DUNGEON, "dimension": OVERWORLD})
        self.bindings = {BOSS: self.binding}
        self.binding.fields["requiredItems"] = {"fixture:required_trophy"}
        self.missing_registry_names = set()
        self.empty_tables = set()
        self.empty_table, self.defined_table = Object(TABLE), Object(TABLE)
        self.current_dimension = OVERWORLD
        self.storage_visits = 0

    @staticmethod
    def evaluate(method):
        return (method.owner == ENCOUNTERS and method.name in {"claimChensha", "entrant", "arena", "ready"}
                or method.owner == DEFINITION and method.name in {"id", "dimension"}
                or ClaimReload.evaluate(method))

    def static(self, owner, name, descriptor):
        if (owner, name) == (DEFINITION, "CHENSHA"):
            return self.definition
        if (owner, name) == (ENCOUNTERS, "BINDINGS"):
            return self.bindings
        if owner == REGISTRIES and name in {"ITEMS", "ENTITY_TYPES"}:
            return Object(REGISTRY)
        if (owner, name) == (TABLE, "f_79105_"):
            return self.empty_table
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (SERVER_LEVEL, "m_46472_"):
            return Object(RKEY)
        if key == (RKEY, "m_135782_"):
            return self.current_dimension
        if key == (SERVER_LEVEL, "m_8895_"):
            return Object(STORAGE)
        if key == (STORAGE, "m_164861_"):
            expect(args[2] == "dynasty_dungeons_v1", "Storage route used a different key")
            self.storage_visits += 1
            return self.store
        if key == (SERVER_LEVEL, "m_7654_"):
            return Object(SERVER)
        if key == (SERVER, "m_278653_"):
            return Object(LOOT_DATA)
        if key == (LOOT_DATA, "m_278676_"):
            return self.empty_table if args[0] in self.empty_tables else self.defined_table
        if key == (BINDING, "requiredItems"):
            return receiver.fields["requiredItems"]
        if key == (REGISTRY, "containsKey"):
            return args[0] not in self.missing_registry_names
        if key == ("java/util/Objects", "requireNonNull"):
            expect(args[0] is not None, "Unexpected null registry")
            return args[0]
        if key == ("java/util/Set", "stream"):
            return list(receiver)
        if key == ("java/util/stream/Stream", "allMatch"):
            return all(args[0](entry) for entry in receiver)
        if key == (POS, "m_7918_"):
            return tuple(value + delta for value, delta in zip(receiver, args, strict=True))
        if key == (POS, "m_123341_"):
            return receiver[0]
        if key == (POS, "m_123343_"):
            return receiver[2]
        if key == (BOX, "<init>"):
            receiver.fields.update(low=args[0], high=args[1])
            return None
        if key == (BOX, "m_82390_"):
            return all(low <= n < high for low, n, high in zip(receiver.fields["low"], args[0],
                                                              receiver.fields["high"], strict=True))
        if key == ("java/lang/Math", "pow"):
            return pow(*args)
        if method.owner == SERVER_PLAYER:
            name = method.name
            if name == "m_6084_":
                return receiver.fields.get("loaded_health", 20) > 0
            if name == "m_7500_":
                return receiver.fields.get("creative", False)
            if name in {"m_20182_", "m_20185_", "m_20189_"}:
                pos = receiver.fields.get("claim_pos", CENTER)
                return {"m_20182_": pos, "m_20185_": pos[0], "m_20189_": pos[2]}[name]
        return super().invoke(method, receiver, args)

    def attempt(self, player, *, instance=INSTANCE):
        return self.vm.invoke(CLAIM, None, [self.world, instance, ORIGIN, player])


def replay(classes):
    epoch = delivery_epochs(classes)["middle"]
    donor = deepcopy(epoch)
    world = ClaimAdmission(classes)
    world.reload(epoch["dungeon"], epoch["players"])
    protected = world.snapshot()
    first, ally = world.player, world.ally
    missing = "MISSING_DEPENDENCY"
    ineligible = "INELIGIBLE"
    checks = {}

    def verify(label, result, visits, *, player=first, instance=INSTANCE, **fields):
        probe = Object(SERVER_PLAYER, player.fields | fields)
        current = world.storage_visits
        actual = world.attempt(probe, instance=instance)
        expect(actual == result and world.storage_visits == current + visits,
               f"Unexpected admission path for {label}: {actual}")
        expect(world.snapshot() == protected and not world.generated and not world.broadcasts and not world.dirty_calls,
               f"Failed admission changed custody for {label}")
        checks[label] = {"result": actual, "read_dimension_store": bool(visits), "custody_changed": False}

    verify("dead_owner_after_reload", ineligible, 0, loaded_health=0)
    verify("creative_owner_after_reload", ineligible, 0, creative=True)
    verify("spectator_owner_after_reload", ineligible, 0, spectator=True)
    verify("same_dimension_outside_box", ineligible, 0, claim_pos=(60, 5, 15.5))
    verify("inside_box_outside_ellipse", ineligible, 0, claim_pos=(9, 3, 3))
    world.current_dimension = "minecraft:the_nether"
    verify("valid_coordinates_wrong_dimension", ineligible, 0)
    world.current_dimension = OVERWORLD
    verify("same_position_wrong_instance", "SEALED", 1, instance=VISITOR)
    verify("late_nonparticipant_at_coffin", ineligible, 1, uuid=VISITOR)
    world.bindings.pop(BOSS)
    verify("existing_receipt_without_binding", missing, 1)
    world.bindings[BOSS] = world.binding
    for entry in (BOSS, "fixture:required_trophy"):
        world.missing_registry_names.add(entry)
        verify("missing_registry_" + entry, missing, 1)
        world.missing_registry_names.clear()
    for table in ("world", "personal"):
        world.empty_tables.add(table)
        verify("existing_balance_missing_" + table + "_table", missing, 1)
        world.empty_tables.clear()

    world.open_slot(COMMANDER_ID)
    expect(world.attempt(first) == "INVENTORY_FULL", "One new slot unexpectedly handled both different stacks")
    partial = world.delivered_quantities()
    expect(partial == {"first": [2, 0, 0], "second": [0, 0, 0]} and
           [row["units"] for row in world.pending().values()] == [0, 1, 3],
           "Public claim did not deliver the world remainder before the personal reward")
    held = world.snapshot()
    world.reload(held["dungeon"], held["players"])
    world.open_slot(COMMANDER_ID, 2)
    world.open_slot(ALLY)
    for player in (world.ally, world.player):
        expect(world.attempt(player) == "CLAIMED", "Reloaded remainder did not enter the new slots")
    expect(world.delivered_quantities() == {"first": [2, 1, 0], "second": [0, 0, 3]}
           and not world.generated and not world.transfers, "Readiness recovery lost or regenerated an item")
    completed = world.snapshot()
    world.reload(completed["dungeon"], completed["players"])
    expect([world.attempt(player) for player in (world.player, world.ally)] == ["ALREADY_CLAIMED"] * 2
           and world.snapshot() == completed and donor == epoch, "Reloaded successful claim changed custody")
    return {"blocked_checks": checks, "one_open_slot": {"result": "INVENTORY_FULL", "received": partial,
                                                        "pending_by_bundle": [0, 1, 3]},
            "after_dependencies_return": world.delivered_quantities(),
            "loot_regenerations": sum(world.generated.values()), "after_second_reload": "ALREADY_CLAIMED for both"}


def shipped_messages():
    prefix = "message.dynasty.dungeon.coffin."
    with ZipFile(checked(SHARED, SHARED_SHA)) as installed:
        name = "assets/dynasty/lang/zh_cn.json"
        raw = installed.read(name)
    messages = {key.removeprefix(prefix): value for key, value in json.loads(raw).items() if key.startswith(prefix)}
    return {"member": name, "sha256": body_hash(raw), "messages": messages}


def main():
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    classes, binding = inputs({DEFINITION, STATE, ENCOUNTERS, STORE, ESCROW}, FORGE_INPUTS)
    result = replay(classes)
    print(json.dumps({"scope": "COD2-DUN-01 public inner-coffin admission after a two-player reload",
                      "binding": binding, "prior": prior, **result, "installed_messages": shipped_messages(),
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Executes packaged claimChensha, entrant, arena, ready, store lookup and claim logic.",
                                 "The restored tags, registry responses, coordinates and loot table supply are fixtures.",
                                 "The actual block entity and its separate interaction range are outside this replay."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
