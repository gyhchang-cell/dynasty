"""Prove what cached Forge carrier removal and portal return values mean."""

from copy import deepcopy
from functools import cache
import json

from deadline_loot_inputs import expect, inputs
from release_program import Evaluator, Method, Object, OPCODES
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import (
    ARMY, ENTITY, EVENT_BUS, MC, MENU, NETHER_LOCK, RITUAL, ROSTER, SERVER_LEVEL, SOLDIER, SYMBOLS,
    TRAVEL, TRINKETS, OriginalRoster, load_purchase,
)
from run_fixture import AUDIT, pin


REASON = ENTITY + "$RemovalReason"
ACCESS = MC + "world/level/entity/EntityAccess"
MANAGER = MC + "world/level/entity/PersistentEntitySectionManager"
CALLBACK = MANAGER + "$Callback"
ENTITY_CALLBACK = MC + "world/level/entity/EntityInLevelCallback"
LEVEL_CALLBACK = MC + "world/level/entity/LevelCallback"
SECTION = MC + "world/level/entity/EntitySection"
SECTION_STORAGE = SECTION + "Storage"
VISIBILITY = MC + "world/level/entity/Visibility"
ENTITY_STORAGE = MC + "world/level/chunk/storage/EntityStorage"
NATIVE = {
    REASON: "7e4047b9ecd3366d3b60649af65229973eb54ece52c8611128d50baef50f72d8",
    CALLBACK: "780c2228858c95520fdc4338ab966450a5cd4d03da91c4ed3176f4dd20f350bf",
    ENTITY_STORAGE: "3b38b50f5274e682597e230194a04cc3b444b73aa23414eebdd6c7fa0daa5f82",
}
REMOVE = Method(ENTITY, "m_142467_", f"(L{REASON};)V")
ON_REMOVE = Method(CALLBACK, "m_142472_", REMOVE.descriptor)
SHOULD_SAVE = Method(ENTITY, "m_142391_", "()Z")
JOIN = "net/minecraftforge/event/entity/EntityJoinLevelEvent"
PRIOR = "resume-20261203/cod6-army-recall-storage-edges.json"


def reason_values(classes):
    body = classes[REASON].method_body(Method(REASON, "<clinit>", "()V"))
    values = {}
    for index, row in enumerate(body):
        if row.get("constant", "").endswith("/ <init> / (Ljava/lang/String;IZZ)V"):
            name = body[index - 4]["constant"]
            destroy, save = (i["op"] == "op_04" for i in body[index - 2:index])
            expect({i["op"] for i in body[index - 2:index]} <= {"op_03", "op_04"}, "Non-boolean reason")
            values[name] = Object(REASON, {"f_146956_": destroy, "f_146957_": save, "name": name})
    expect(len(values) == 5, "RemovalReason membership changed")
    return values


class RemovalEvaluator(Evaluator):
    @cache
    def program(self, method):
        if method != ON_REMOVE:
            return super().program(method)
        names = OPCODES | {"anewarray": 0xBD}
        return {i["offset"]: (names[i["op"]] if i["op"] in names else int(i["op"][3:], 16),
                              bytes.fromhex(i["operands_hex"]), i.get("constant"))
                for i in self.classes[CALLBACK].method_body(method)}


class NativeRemoval:
    def __init__(self, classes):
        self.vm = RemovalEvaluator(classes, self)
        self.known = {"controlled-carrier"}
        self.callbacks = []
        self.null_callback = Object(ENTITY_CALLBACK)
        manager = Object(MANAGER, {"f_157492_": Object(LEVEL_CALLBACK), "f_157491_": self.known})
        self.entity = Object(ENTITY, {"f_146795_": None, "uuid": "controlled-carrier"})
        self.entity.fields["f_146801_"] = Object(CALLBACK, {
            "f_157608_": manager, "f_157609_": self.entity, "f_157610_": 5, "f_157611_": Object(SECTION)})

    @staticmethod
    def evaluate(method):
        return method.owner == REASON

    def static(self, owner, name, descriptor):
        expect((owner, name) == (CALLBACK, "f_156799_"), "Unknown removal constant")
        return self.null_callback

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (ENTITY_CALLBACK, "m_142472_"):
            if receiver is not self.null_callback:
                self.callbacks.append("on_remove:" + args[0].fields["name"])
                self.vm.run(ON_REMOVE, receiver, args)
            return None
        if owner == ENTITY and name in ("m_20159_", "m_20160_"):
            return False
        if (owner, name) == (ENTITY, "m_8127_"):
            self.callbacks.append("stop_riding")
            return None
        if (owner, name) == (ENTITY, "m_20197_"):
            return []
        if (owner, name) == ("java/util/List", "forEach"):
            expect(not receiver, "This fixture has no passengers")
            return None
        if (owner, name) == (ACCESS, "m_20148_"):
            return receiver.fields["uuid"]
        if (owner, name) == (ACCESS, "m_141960_"):
            receiver.fields["f_146801_"] = args[0]
            return None
        if (owner, name) == ("java/util/Set", "remove"):
            receiver.remove(args[0])
            return True
        if (owner, name) == (SECTION, "m_188355_"):
            return True
        if (owner, name) == (SECTION, "m_156848_"):
            return Object(VISIBILITY)
        if (owner, name) == (MANAGER, "m_157535_"):
            return args[1]
        if owner == VISIBILITY and name in ("m_157691_", "m_157694_"):
            return True
        if owner == MANAGER and name in ("m_157570_", "m_157580_", "m_157509_"):
            self.callbacks.append({"m_157570_": "stop_ticking", "m_157580_": "stop_tracking",
                                   "m_157509_": "empty_section_check"}[name])
            return None
        if (owner, name) == (LEVEL_CALLBACK, "m_141986_"):
            self.callbacks.append("on_destroyed")
            return None
        raise ValueError(method)


def removal_signals(classes):
    reasons = reason_values(classes)
    results = {}
    for name, cause in reasons.items():
        world = NativeRemoval(classes)
        world.vm.run(REMOVE, world.entity, [cause])
        save = bool(world.vm.run(SHOULD_SAVE, world.entity, []))
        destroyed = "on_destroyed" in world.callbacks
        expect(not world.known and "stop_tracking" in world.callbacks and
               destroyed == (name in ("KILLED", "DISCARDED")) and save == (name == "UNLOADED_TO_CHUNK"),
               f"Wrong removal evidence for {name}")
        results[name] = {"tracking_ended": True, "native_destroy_callback": destroyed,
                         "source_still_save_eligible": save, "callbacks": world.callbacks}
    world = NativeRemoval(classes)
    world.vm.run(REMOVE, world.entity, [reasons["UNLOADED_TO_CHUNK"]])
    first = world.callbacks[:]
    world.vm.run(REMOVE, world.entity, [reasons["DISCARDED"]])
    expect(world.callbacks == first and world.entity.fields["f_146795_"] is reasons["UNLOADED_TO_CHUNK"]
           and world.vm.run(SHOULD_SAVE, world.entity, []), "A second discard was treated as terminal after unload")
    return {"by_reason": results, "discard_after_unload": {"effective": "UNLOADED_TO_CHUNK",
                                                           "new_callback": False, "source_still_save_eligible": True}}


class DestinationAdmission(OriginalRoster):
    def __init__(self, classes, archived, policy):
        super().__init__(classes, archived)
        self.policy = policy
        self.target_known = set()
        self.attempts = []
        self.target_members = {}
        self.end.fields["f_143244_"] = Object(MANAGER, {"f_157491_": self.target_known,
                                                        "f_157492_": Object(LEVEL_CALLBACK),
                                                        "f_157495_": Object(SECTION_STORAGE)})

    @staticmethod
    def evaluate(method):
        if (method.owner, method.name) == (SERVER_LEVEL, "m_143334_"):
            return True
        if method.owner == CALLBACK:
            return False  # Section membership is modeled after the real UUID guard.
        return OriginalRoster.evaluate(method)

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token == (JOIN, "<init>"):
            receiver.fields.update(actor=args[0], level=args[1], loaded=bool(args[2]))
            return None
        if token == (EVENT_BUS, "post") and args[0].type_name == JOIN:
            self.attempts.append({"target": self.dims[args[0].fields["level"]], "loaded_from_disk": args[0].fields["loaded"]})
            return self.policy == "join_veto"
        if token == (ACCESS, "m_20183_"):
            return tuple(map(int, receiver.fields["pos"]))
        if token == (SECTION, "m_188346_"):
            self.target_members[args[0].fields["uuid"]] = args[0]
            return None
        if token == (CALLBACK, "<init>"):
            return None
        if token == (ENTITY, "onAddedToWorld"):
            receiver.fields["admitted"] = True
            return None
        return super().invoke(method, receiver, args)


def destination_signals(classes, archived):
    result = {}
    for policy in ("accepted", "join_veto", "same_uuid_other_generation"):
        world = DestinationAdmission(classes, archived, policy)
        source = world.buy_record_to_active_carrier()
        if policy == "same_uuid_other_generation":
            stale = Object(SOLDIER, {"uuid": source.fields["uuid"], "health": 200,
                                     "tag": deepcopy(source.fields["tag"])})
            stale.fields["tag"]["ArmyGeneration"] -= 1
            world.target_known.add(source.fields["uuid"])
            world.target_members[source.fields["uuid"]] = stale
        returned = world.vm.invoke(TRAVEL, source, [world.end])
        found = world.target_members.get(source.fields["uuid"])
        expect(returned is not None and source.fields["discarded"] and world.removals == ["CHANGED_DIMENSION"]
               and returned.fields["tag"] == source.fields["tag"], "Native travel no longer returns the new object")
        accepted = found is returned and returned.fields.get("admitted", False)
        expect(accepted == (policy == "accepted") and (found is not None) == (policy != "join_veto"),
               "Native destination admission changed")
        result[policy] = {"source_runtime_reason": "CHANGED_DIMENSION", "returned_nonnull": True,
                          "destination_join_attempt": world.attempts,
                          "uuid_present_in_destination": found is not None,
                          "matching_object_actually_admitted": accepted,
                          "source_generation": source.fields["tag"]["ArmyGeneration"],
                          "destination_generation": found.fields["tag"]["ArmyGeneration"] if found else None}
    return result


def store_anchors(classes):
    names = {MANAGER: ("m_157513_", "m_157569_", "m_157551_"),
             ENTITY_STORAGE: ("m_141971_",)}
    selected = {}
    keywords = ("UNLOADED_TO_CHUNK", "shouldBeSaved", "m_142391_", "m_141971_", "m_63538_", "knownUuids",
                "f_157491_", "exceptionally", "java/util/List / forEach", "m_156763_")
    for owner in names:
        rows = [m for m in classes[owner].scope["methods"]
                if m["name"] in names[owner] or any("UNLOADED_TO_CHUNK" in i.get("constant", "") for i in m["instructions"])]
        selected[owner] = {m["name"]: [i for i in m["instructions"] if
                                      any(key in i.get("constant", "") for key in keywords)] for m in rows}
    return selected


def main():
    src, archived = load_purchase()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL},
                              FORGE_INPUTS | SYMBOLS | NATIVE)
    print(json.dumps({"scope": "COD6 native removal and portal destination acknowledgment",
                      "prior_result": pin(AUDIT / PRIOR), "archive_start": src, "binding": binding,
                      "removal": removal_signals(classes), "destination": destination_signals(classes, archived),
                      "store_anchors": store_anchors(classes), "native_game_status": "NOT_RUN",
                      "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Section membership, listeners' join veto, teleport exit and disk completion are "
                                 "fixture inputs. Native methods execute the actual source-removal, destination "
                                 "admission and section callback decisions. A runtime callback is not a durable receipt."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
