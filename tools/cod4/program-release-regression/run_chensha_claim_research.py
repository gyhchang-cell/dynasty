"""Exercise the packaged Chensha claim transaction without starting Forge."""

from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
from uuid import UUID
from zipfile import ZipFile

from deadline_loot_inputs import SHARED, expect, inputs
from release_program import Method, Object
from run_army_native_loot import INVENTORY, NATIVE, stack
from run_army_relogin_research import ESCROW, ESCROW_LOAD, ESCROW_SAVE, RESOURCE, Reconnect
from run_army_settlement import COMMANDER_ID, REWARD_STACK, SERVER_LEVEL, SERVER_PLAYER
from run_fixture import release_jar
from verify_sweep_guard_merge import parse


PACKAGE = "com/dynasty/dungeon/"
ENCOUNTERS = PACKAGE + "DungeonEncounters"
BINDING = ENCOUNTERS + "$Binding"
RESULT = ENCOUNTERS + "$Result"
STATE = PACKAGE + "DungeonEncounterState"
PHASE = STATE + "$Phase"
STORE = PACKAGE + "DungeonStateStore"
ACTOR, ATTEMPT, ALLY, VISITOR = (UUID(int=n) for n in (21, 22, 23, 24))
BOSS = "dynasty:zhaoming_di"
DUNGEON = "dynasty:chensha_xuangong"
WORLD_KEY = DUNGEON + "/first_kill/world"
PLAYER_KEY = DUNGEON + "/first_kill/player/"
JOIN = Method(STATE, "join", "(Ljava/util/UUID;)Z")
DEFEAT = Method(STATE, "defeat", f"(Ljava/util/UUID;L{RESOURCE};Ljava/util/UUID;)Z")
READINESS = Method(ENCOUNTERS, "chenshaReadiness", f"(L{SERVER_LEVEL};)L{RESULT};")
READY = Method(ENCOUNTERS, "ready", f"(L{SERVER_LEVEL};L{BINDING};)Z")
CLAIM = Method(ENCOUNTERS, "claim", f"(L{SERVER_LEVEL};L{STORE};L{STATE};L{RESOURCE};L{SERVER_PLAYER};"
                                   f"L{BINDING};)L{RESULT};")


class CoffinWorld(Reconnect):
    def __init__(self, classes):
        super().__init__(classes)
        self.phases = {name: Object(PHASE) for name in ("ACTIVE", "DEFEATED")}
        self.state = Object(STATE, {"phase": self.phases["ACTIVE"], "boss": ACTOR, "attempt": ATTEMPT, "bossType": BOSS,
                                    "participants": set()})
        self.ally = Object(SERVER_PLAYER, self.player.fields | {"uuid": ALLY})
        ally_slots = deepcopy(self.items)
        self.ally_inventory = Object(INVENTORY, self.inventory.fields | {
            "f_35974_": ally_slots, "f_35979_": [ally_slots, [self.empty] * 4, [self.empty]], "f_35978_": self.ally,
        })
        self.store = Object(STORE, {"rewards": {}})
        self.binding = Object(BINDING, {"bossType": BOSS, "worldLoot": "world", "playerLoot": "personal"})
        self.generated = Counter()
        self.bundle_counts = {"world": 2, "personal": 1}
        self.dirty_calls = 0

    @staticmethod
    def evaluate(method):
        return (method.owner == STATE or method in (CLAIM, READINESS)
                or method.owner == ENCOUNTERS and method.name in ("worldKey", "playerKey")
                or method.owner == STORE and method.name in ("reward", "reserveReward")
                or Reconnect.evaluate(method))

    def static(self, owner, name, descriptor):
        if owner == PHASE:
            return self.phases[name]
        if owner == RESULT:
            return name
        if owner == ENCOUNTERS:
            return {"CHENSHA_BOSS": BOSS, "BINDINGS": {}}[name]
        return super().static(owner, name, descriptor)

    def instance_of(self, value, owner):
        if owner == "java/lang/String":
            return isinstance(value, str)
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == ENCOUNTERS and name == "loot":
            _, table, player = args
            self.generated[f"{table}/{player.fields['uuid']}"] += 1
            return [stack(REWARD_STACK, self.bundle_counts[table])] if self.bundle_counts[table] else []
        if method == READY:
            return self.vm.run(method, None, args) if args[1] is None else True
        if owner == BINDING and name in ("bossType", "worldLoot", "playerLoot"):
            return receiver.fields[name]
        if owner == STORE and name == "m_77762_":
            self.dirty_calls += 1
            return None
        if (owner, name) == (SERVER_PLAYER, "m_150109_"):
            return self.ally_inventory if receiver is self.ally else self.inventory
        if (owner, name) == ("java/util/Map", "containsKey"):
            return args[0] in receiver
        if (owner, name) == ("java/util/Map", "get"):
            return receiver.get(args[0])
        if (owner, name) == ("java/util/Map", "put"):
            previous = receiver.get(args[0])
            receiver[args[0]] = args[1]
            return previous
        if (owner, name) == ("java/util/List", "of"):
            if not args:
                return []
        if (owner, name) == ("java/util/Set", "contains"):
            return args[0] in receiver
        if (owner, name) == ("java/util/Set", "size"):
            return len(receiver)
        if (owner, name) == ("java/util/Set", "add"):
            fresh = args[0] not in receiver
            receiver.add(args[0])
            return fresh
        if (owner, name) == (RESOURCE, "equals"):
            return receiver == args[0]
        if (owner, name) == ("java/lang/String", "valueOf"):
            return str(args[0])
        return super().invoke(method, receiver, args)

    def claim(self, uuid, *, result, state=...):
        player = {COMMANDER_ID: self.player, ALLY: self.ally}.get(uuid)
        if player is None:
            player = Object(SERVER_PLAYER, self.player.fields | {"uuid": uuid})
        state = self.state if state is ... else state
        seen = self.vm.invoke(CLAIM, None, [self.world, self.store, state, DUNGEON, player, self.binding])
        expect(seen == result, f"{uuid} expected {result}, got {seen}")
        return seen

    def snapshot(self):
        return {key: self.vm.invoke(ESCROW_SAVE, receipt, [])
                for key, receipt in self.store.fields["rewards"].items()}


def run(classes):
    w = CoffinWorld(classes)
    reads = {}
    expect(w.vm.invoke(READINESS, None, [w.world]) == "MISSING_DEPENDENCY", "Unbound readiness changed")
    reads["release_without_registered_binding"] = "MISSING_DEPENDENCY"
    reads["no_encounter_even_after_room_completion"] = w.claim(COMMANDER_ID, state=None, result="SEALED")
    for player in (COMMANDER_ID, ALLY):
        expect(w.vm.invoke(JOIN, w.state, [player]), "Eligible ACTIVE participant did not join")
    reads["participant_before_boss_defeat"] = w.claim(COMMANDER_ID, result="SEALED")
    for actor, boss, attempt in ((VISITOR, BOSS, ATTEMPT), (ACTOR, "dynasty:other", ATTEMPT),
                                 (ACTOR, BOSS, VISITOR)):
        expect(not w.vm.invoke(DEFEAT, w.state, [actor, boss, attempt]), "Invalid boss binding defeated")
    expect(w.vm.invoke(DEFEAT, w.state, [ACTOR, BOSS, ATTEMPT]), "Matching boss did not defeat")
    expect(not w.vm.invoke(JOIN, w.state, [VISITOR]), "Late participant joined after defeat")
    reads["visitor_after_defeat"] = w.claim(VISITOR, result="INELIGIBLE")
    expect(not w.generated and not w.snapshot(), "Unqualified click created loot or receipts")
    w.bundle_counts["personal"] = 0
    reads["empty_personal_table"] = w.claim(COMMANDER_ID, result="MISSING_DEPENDENCY")
    expect(not w.snapshot() and w.dirty_calls == 0, "Empty personal table reserved first kill")
    w.bundle_counts["personal"] = 1
    w.generated.clear()

    reads["first_participant_full"] = w.claim(COMMANDER_ID, result="INVENTORY_FULL")
    reads["second_participant_full"] = w.claim(ALLY, result="INVENTORY_FULL")
    after_full = w.snapshot()
    expect(after_full[WORLD_KEY]["Owner"] == COMMANDER_ID
           and after_full[WORLD_KEY]["Pending"][0]["count"] == 2
           and after_full[PLAYER_KEY + str(ALLY)]["Owner"] == ALLY
           and len(after_full) == 3 and w.dirty_calls == 3, "First and personal reservations mixed")
    w.ally_inventory.fields["f_35974_"][0].fields["count"] = 63
    reads["ally_makes_room_for_one_item"] = w.claim(ALLY, result="CLAIMED")
    expect(w.snapshot()[WORLD_KEY] == after_full[WORLD_KEY], "Second participant consumed the owner's world bundle")
    w.store.fields["rewards"] = {key: w.vm.invoke(ESCROW_LOAD, None, [saved])
                                  for key, saved in w.snapshot().items()}
    for i in range(3):
        w.items[0].fields["count"] = 63
        reads[f"first_owner_reopened_{i + 1}"] = w.claim(COMMANDER_ID,
                                                        result="INVENTORY_FULL" if i < 2 else "CLAIMED")
    reads["first_owner_repeat"] = w.claim(COMMANDER_ID, result="ALREADY_CLAIMED")
    reads["second_participant_repeat"] = w.claim(ALLY, result="ALREADY_CLAIMED")
    # A different defeated site supplies the same dungeon key. A repeat may
    # re-open the receipt, but it cannot regenerate it.
    other_site = Object(STATE, w.state.fields | {"boss": UUID(int=31), "attempt": UUID(int=32)})
    reads["same_owner_different_defeated_site"] = w.claim(COMMANDER_ID, state=other_site, result="ALREADY_CLAIMED")
    counts = w.generated
    expect(counts == {f"world/{COMMANDER_ID}": 1, f"personal/{COMMANDER_ID}": 1, f"personal/{ALLY}": 1}
           and all(not row["Pending"] for row in w.snapshot().values())
           and not w.transfers and w.broadcasts == 4, "Coffin did not conserve and deliver each stack once")
    return {"cases": reads, "full_inventory_receipts": after_full, "final_receipts": w.snapshot(),
            "loot_generation": dict(counts), "drop_attempts": len(w.transfers), "inventory_broadcasts": w.broadcasts}


def registration_refs(jar):
    classes = [name for name in jar.namelist() if name.endswith(".class")]
    expect(len(classes) == len(set(classes)), "Ambiguous class in Dynasty JAR")
    references = []
    for name in sorted(classes):
        body = jar.read(name)
        if ENCOUNTERS.encode() not in body or b"register" not in body:
            continue
        for ref in parse(body)["refs"]:
            if ref["owner"] == ENCOUNTERS and ref["name"] == "register":
                references.append({"class": name, "descriptor": ref["descriptor"]})
    expect(not references, f"Re-evaluate actual Chensha registration: {references}")
    return {"classes_checked": len(classes), "direct_register_references": references}


def main():
    classes, binding = inputs({STATE, ENCOUNTERS, STORE, ESCROW}, {INVENTORY: NATIVE[INVENTORY]})
    raw, _ = release_jar()
    with ZipFile(BytesIO(raw)) as packed, ZipFile(SHARED) as installed:
        registration = {"release_carriers": registration_refs(packed),
                        "project_modpack_install": registration_refs(installed)}
    print(json.dumps({
        "scope": "COD2 Chensha claim boundary and reusable owner escrow, offline class replay",
        "binding": binding, "packaged_registry_references": registration, **run(classes),
        "limits": [
            "Runs the packaged claim, participant/defeat, escrow and reward map methods; loot rolls, "
            "registry readiness argument, initial encounter records and inventories are fixtures.",
            "The null binding case injects the empty registration map and checks the packaged result. The scanned "
            "Dynasty JARs have no direct constant-pool reference to register; external or reflective registration "
            "is outside that scan. The successful routes use a fixture binding.",
            "Receipt serialization uses the packaged methods on in-memory tags. Native world writes, "
            "cross-file power loss, the coffin interaction geometry and real loot are outside this replay.",
        ],
        "java_starts": 0, "production_writes": 0, "native_game_status": "NOT_RUN",
    }, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
