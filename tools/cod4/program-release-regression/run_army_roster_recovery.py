"""Check separate player/carrier restoration, stale carriers and recall."""

from copy import deepcopy
import gzip
from io import BytesIO
import json
from zipfile import ZipFile

from audit_army_reusable_custody import filtered_method
from deadline_loot_inputs import ROOT, SHARED, SHARED_SHA, body_hash, checked, expect, inputs, members
from release_program import CompiledClass, Method, Object, read_decoder
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_relogin_research import CLONE
from run_army_roster_repair import (
    ARMY, ARMY_KEY, COIN, COMPOUND, DEPLOY, MC, MENU, REPAIR, ROSTER, SERVER, SERVER_LEVEL, SERVER_PLAYER, SOLDIER, TRINKETS,
    VALID, RosterWorld, tag_payload,
)
from run_army_native_loot import stack
from run_fixture import AUDIT, PARSER, release_jar


GOAL = SOLDIER + "$FormationGoal"
GOAL_TICK = Method(GOAL, "m_8037_", "()V")
DEATH_EVENT = "net/minecraftforge/event/entity/living/LivingDeathEvent"
DEATH = Method(ROSTER, "death", f"(L{DEATH_EVENT};)V")
RECALL = Method(ROSTER, "recall", f"(L{SERVER_PLAYER};)I")
COMPLETE = Method(ROSTER, "completeRecall", f"(L{SERVER_PLAYER};L{SOLDIER};)Z")
NAV = MC + "world/entity/ai/navigation/PathNavigation"
NATIVE_PRIOR = "resume-20261129/cod6-army-native-reward-evidence-readback.json"
NATIVE_SHA = "84569c578c056c98680e97c0d2380e4064f15aa19d2b230d7cfaaa644b09f132"


class RecoveryWorld(RosterWorld):
    def __init__(self, classes):
        super().__init__(classes)
        self.visible_carriers = {}
        self.owner_online = True
        self.world_tick = 2000
        self.nav_stops = 0

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token == (SERVER, "m_129783_"):
            return self.world
        if token == (SERVER_LEVEL, "m_46467_"):
            return self.world_tick
        if token == (SERVER_LEVEL, "m_8791_"):
            return self.visible_carriers.get((receiver, args[0]))
        if token == (SERVER_PLAYER, "m_6084_"):
            return True
        if token == (COMPOUND, "m_128379_"):
            receiver[args[0]] = bool(args[1])
            return None
        if token == (COMPOUND, "m_128441_"):
            return args[0] in receiver
        if token == (SOLDIER, "getOwner"):
            if receiver.fields["owner_id"] == self.player.fields["uuid"] and self.owner_online:
                return self.player
            return None
        if token == (SOLDIER, "setOwner"):
            receiver.fields["owner_id"] = args[0].fields["uuid"]
        if token == (SOLDIER, "m_146870_"):
            receiver.fields["discarded"] = True
            return None
        if token == (SOLDIER, "m_21223_"):
            return receiver.fields["health"]
        if token == (SOLDIER, "m_6084_"):
            return receiver.fields["health"] > 0
        if token == (SOLDIER, "m_20240_"):
            data = deepcopy(receiver.fields["loaded"])
            data.update(UUID=receiver.fields["uuid"], Health=receiver.fields["health"],
                        ForgeData=deepcopy(receiver.fields["tag"]), DynastyOwner=receiver.fields["owner_id"])
            args[0].update(data)
            return args[0]
        if token == (SOLDIER, "m_21573_"):
            return Object(NAV)
        if token == (NAV, "m_26573_"):
            self.nav_stops += 1
            return None
        if token == (SOLDIER, "m_6710_"):
            receiver.fields["target"] = args[0]
            return None
        return super().invoke(method, receiver, args)

    def formation_prefix(self, carrier):
        goal = Object(GOAL, {"this$0": carrier})
        self.vm.execute(GOAL_TICK, {0: goal}, 0, stop_before=67)


def deploy(world):
    return world.vm.invoke(DEPLOY, None, [world.player, 0, 2])


def stale_generation(classes):
    w = RecoveryWorld(classes)
    old_player = tag_payload(w)
    expect(deploy(w) == 1, "One reserve soldier should deploy")
    original, = w.admitted
    living_row = deepcopy(w.roster["Soldiers"][0])
    w.load_tags(old_player)
    expect(not w.vm.invoke(VALID, None, [original, w.player]), "A rolled-back reserve admitted a future carrier")
    expect(deploy(w) == 1, "Rolled-back reserve was unable to deploy")
    _, current = w.admitted
    expect(original.fields["uuid"] != current.fields["uuid"]
           and original.fields["tag"]["ArmyGeneration"] == current.fields["tag"]["ArmyGeneration"]
           and w.vm.invoke(VALID, None, [current, w.player]), "Expected same generation and distinct carrier IDs")
    expected = tag_payload(w)
    w.owner_online = False
    w.formation_prefix(original)
    expect(not original.fields["discarded"] and w.nav_stops == 1 and original.fields["target"] is None,
           "Offline original did not stop its formation work")
    w.owner_online = True
    w.formation_prefix(original)
    expect(original.fields["discarded"] and tag_payload(w) == expected, "Stale carrier changed the paid record")
    ghost_death = Object(DEATH_EVENT, {"victim": original})
    for _ in range(2):
        w.vm.invoke(DEATH, None, [ghost_death])
    expect(tag_payload(w) == expected, "Duplicate stale death wounded or removed the new carrier")
    return {"same_generation": living_row["Generation"], "paid_id": living_row["Id"],
            "orphan_uuid": original.fields["uuid"], "current_uuid": current.fields["uuid"],
            "absent_owner_stopped_navigation": True, "discarded_after_owner_visible": True,
            "stale_death_callbacks_preserved_new_record": 2}


def pending_recall(classes):
    w = RecoveryWorld(classes)
    expect(deploy(w) == 1, "Recall case could not deploy predecessor")
    carrier, = w.admitted
    initial = tag_payload(w)
    expected_id = w.roster["Soldiers"][0]["Id"]
    # The player save has the deployed record, but there is no currently
    # loaded entity with its active carrier UUID.
    w.load_tags(initial)
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1, "Did not mark an unresolved carrier for recall")
    marked = tag_payload(w)
    deadline = w.roster["Soldiers"][0]["RecallAt"]
    expect(deadline == 2040, "Incorrect first recall deadline")
    w.world_tick += 15
    w.load_tags(marked)
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and w.roster["Soldiers"][0]["RecallAt"] == deadline,
           "Replayed recall restarted the restored channel")
    w.world_tick = deadline + 1
    expect(deploy(w) == 0 and len(w.admitted) == 1 and w.roster["Soldiers"][0]["State"] == "DEPLOYED",
           "A missing carrier was silently replaced")
    expect(not w.vm.invoke(REPAIR, None, [w.player, 0]), "Missing live carrier was treated as a casualty")

    # Provide the restored original on a level scanned by recallNow.
    carrier.fields["health"] = 311.0
    carrier.fields["tag"]["ArmyAttackCooldown"] = 14
    w.visible_carriers[(w.external_world, carrier.fields["uuid"])] = carrier
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and carrier.fields["discarded"],
           "Reloaded original failed to complete recall")
    row = w.roster["Soldiers"][0]
    expect(row["Id"] == expected_id and row["Health"] == 311.0 and row["State"] == "RESERVE"
           and not ({"RecallAt", "RecallRequested", "RecallForced", "Entity"} & row.keys())
           and row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == 14, "Recall lost the original carrier payload")
    saved = tag_payload(w)
    expect(not w.vm.invoke(COMPLETE, None, [w.player, carrier]) and tag_payload(w) == saved,
           "Second recall rewrote a returned unit")
    w.load_tags(saved)
    expect(deploy(w) == 1 and w.admitted[-1].fields["health"] == 311.0
           and w.admitted[-1].fields["tag"]["ArmyAttackCooldown"] == 14,
           "First redeployment after recall healed injury or reset cooldown")
    return {"recall_deadline": deadline, "missing_after_deadline_state": "DEPLOYED",
            "first_redeploy_when_missing": 0, "recovered_id": expected_id, "health": row["Health"],
            "cooldown": 14, "recalled_carrier": carrier.fields["uuid"],
            "new_carrier": w.admitted[-1].fields["uuid"], "generation": row["Generation"] + 1}


def partial_admission_and_clone(classes):
    w = RecoveryWorld(classes)
    w.roster["Soldiers"][1].update(State="RESERVE", Health=900.0)
    before = tag_payload(w)
    w.admission_limit = 1
    expect(not deploy(w) and len(w.admitted) == 1 and len(w.created) == 2
           and all(c.fields["discarded"] for c in w.created) and tag_payload(w) == before,
           "Failed second world admission partially committed the roster")
    original = w.player
    replacement, _, _ = w.empty_player(original.fields["uuid"])
    event = Object(CLONE.descriptor[2:-3], {"original": original, "player": replacement})
    w.vm.invoke(CLONE, None, [event])
    cloned = replacement.fields["persisted"][ARMY_KEY]
    expect(cloned == w.roster and cloned is not w.roster, "Clone dropped or aliased the roster root")
    cloned["Soldiers"][1]["EntityData"]["HandItems"][0]["tag"]["Damage"] += 1
    expect(tag_payload(w) == before, "Nested cloned equipment aliased the original paid record")
    return {"first_spawn_admitted": 1, "spawn_candidates_discarded": 2, "formation_state_unchanged": True,
            "clone_roster_copied_with_nested_data": True}


def malformed_roster(classes):
    results = {}
    for defect in ("missing_id", "duplicate_id", "duplicate_slot"):
        w = RecoveryWorld(classes)
        first, second = w.roster["Soldiers"]
        if defect == "missing_id":
            second.pop("Id")
        elif defect == "duplicate_id":
            second["Id"] = first["Id"]
        else:
            second["Slot"] = first["Slot"]
        w.items[5] = stack(COIN, 4)
        w.load_tags(tag_payload(w))
        w.open_desk()
        expect(w.command(41)[1] and w.balance() == 0, "Malformed-ID treatment unexpectedly gained a validation guard")
        after_pay = tag_payload(w)
        expect(not deploy(w) and not w.created and tag_payload(w) == after_pay,
               "Malformed roster entered the world or mutated on deployment failure")
        w.load_tags(after_pay)
        expect(not deploy(w) and w.balance() == 0 and w.roster["Soldiers"][1]["State"] == "RESERVE",
               "Malformed formation commitment changed after rereading the player file")
        results[defect] = {"repair_succeeded_charged_silver": 4, "post_repair_state": "RESERVE",
                           "deploy_after_treatment_and_reload": [0, 0], "spawn_attempts": 0}
    return results


def method_signature(method, cls):
    rows = []
    for ins in method["instructions"]:
        operand = ins.get("constant", ins["operands_hex"])
        if ins["op"] == "invokedynamic":
            entry = int(ins["operands_hex"][:4], 16)
            _, bootstrap, name = cls.scope["cp"][entry]
            recipe = cls.scope["boot"][bootstrap]
            operand = cls.scope["sym"](name), recipe["handle"], recipe["arguments"]
        rows.append((ins["offset"], ins["op"], operand))
    return rows


def native_readback():
    prior = json.loads(checked(AUDIT / NATIVE_PRIOR, NATIVE_SHA).read_text())["historic_690"]
    jar, log = prior["tested_jar"], prior["compressed_log"]
    with gzip.open(checked(ROOT / log["path"], log["sha256"]), "rb") as file:
        raw = file.read()
    expect(body_hash(raw) == prior["decompressed_log_sha256"], "Wrong archived log")
    markers = {514: "cod6_recall_damage:1", 611: "army_purchase_native_disk:1",
               800: "cod6_paid_roster:1", 1606: "All 690 required tests passed"}
    lines = raw.decode().splitlines()
    expect(all(fragment in lines[n - 1] for n, fragment in markers.items()), "Missing archived native batch")
    tests = "com/dynasty/army/ArmyRosterGameTests"
    purchase = "com/dynasty/army/ArmyPurchaseNativeGameTests"
    names = {ROSTER, MENU, SOLDIER, GOAL, TRINKETS, tests, purchase}
    with ZipFile(checked(ROOT / jar["path"], jar["sha256"])) as history:
        archived = members(history, names)
    with ZipFile(checked(SHARED, SHARED_SHA)) as current:
        shipped = members(current, names)
    decoder = read_decoder(PARSER)
    pinned = {name: {"historic": body_hash(data), "installed": body_hash(shipped[name]),
                     "same": data == shipped[name]} for name, data in archived.items()}
    expect(all(pinned[owner]["same"] for owner in (tests, purchase, SOLDIER, GOAL, TRINKETS)),
           "Archived authored tests or carrier classes drift")
    compared = {}
    for owner, wanted in ((ROSTER, ("repair", "coins", "pay", "deploy", "valid", "recallNow", "completeRecall", "clone")),
                          (MENU, ("m_6366_", "nextRevision", "<init>"))):
        a, b = (CompiledClass.read(decoder, source[owner]) for source in (archived, shipped))
        old = {(m["name"], m["descriptor"]): method_signature(m, a) for m in a.scope["methods"]}
        compared[owner] = {m["name"]: old.get((m["name"], m["descriptor"])) == method_signature(m, b)
                           for m in b.scope["methods"] if m["name"] in wanted}
    treatment = filtered_method(CompiledClass.read(decoder, archived[tests]),
                                "treatmentKeepsEquipmentCooldownAndRejectsStaleCarrier", (
                                    "ArmyRoster / repair", "ArmyRoster / deploy", "ArmyAttackCooldown",
                                    "Treatment erased equipment/cooldown", "Stale generation accepted",
                                ))
    purchase_method = filtered_method(CompiledClass.read(decoder, archived[purchase]),
                                       "actualDeskUseAndNativeButtonPacketsKeepThreeRolesAtomicAcrossPreAndPostConfirmPlayerDataRestart", (
                                           "PlayerDataStorage", "native button code replayed", "foreign inventory NBT",
                                       ))
    return {"historical_jar": jar, "log": log, "rows": [{"line": n, "text": lines[n - 1]} for n in markers],
            "class_comparison": pinned, "selected_method_instruction_signatures_equal": compared,
            "authored_receipts": [treatment, purchase_method],
            "limits": "Historical native batch plus aggregate pass. Purchase file checks concern recruitment. "
                      "Treatment uses one soldier and no separate player/carrier save interruption."}


def goal_inputs():
    released, _ = release_jar()
    decoder = read_decoder(PARSER)
    results = {}
    wrappers = (("shared_release_carrier", BytesIO(released)), ("project_install", checked(SHARED, SHARED_SHA)))
    for name, source in wrappers:
        with ZipFile(source) as archive:
            raw = members(archive, {GOAL})[GOAL]
        cls = CompiledClass.read(decoder, raw)
        results[name] = cls, body_hash(raw)
    sections = []
    for cls, _ in results.values():
        method, = (m for m in cls.scope["methods"] if m["name"] == GOAL_TICK.name)
        sections.append([row for row in method_signature(method, cls) if row[0] < 67])
    expect(sections[0] == sections[1], "The installed and exported discard prefixes differ")
    return results


def main():
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS}, FORGE_INPUTS)
    goal_classes = goal_inputs()
    checks = {name: stale_generation(classes | {GOAL: cls}) for name, (cls, _) in goal_classes.items()}
    expect(checks["shared_release_carrier"] == checks["project_install"], "Discard behavior differs")
    print(json.dumps({"scope": "COD6 roster/carrying entity save divergence and retained native evidence",
                      "binding": binding, "goal_class_sha256": {name: sha for name, (_, sha) in goal_classes.items()},
                      "old_carrier": checks,
                      "pending_recall": pending_recall(classes), "partial_admission": partial_admission_and_clone(classes),
                      "malformed_roster": malformed_roster(classes),
                      "historical": native_readback(), "native_game_status": "NOT_RUN", "production_writes": 0,
                      "formal_reference_credit": 0, "limits": [
                          "Player tags and world visibility are independent fixture inputs.",
                          "The offline carrier uses controlled owner lookup and entity serialization. FormationGoal "
                          "is evaluated from entry through the discard gate.",
                          "No real disk interruption, owner migration, entity tick or other listeners were run."
                      ]}, default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
