"""Isolate same-tick army rejection from first-kill credit and physical custody."""

from copy import deepcopy
from io import BytesIO
import json
from zipfile import ZipFile

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object
from run_army_native_loot import NATIVE, stack
from run_army_relogin_research import LOGIN, LOGOUT, RESOURCE, Reconnect
from run_army_settlement import (
    ARMY, ARMY_SHA, COMMANDER_ID, DROPS, ENCOUNTER_ID, FORGE_HOOKS, ITEM_ENTITY, LIVING, LOOT, MC,
    REGISTRY, REWARD_STACK, ROSTER, SERVER_LEVEL, SERVER_PLAYER, SETTLE, STACK, VICTIM_ID,
)
from run_fixture import release_jar
from run_gift_forge_toss import EVENT_BUS
from verify_sweep_guard_merge import annotations, parse


BOSS = "com/dynasty/DynastyBossCombat"
FIRST = BOSS + "$FirstKill"
STATS = "com/dynasty/DynastyStats"
MEMORIAL = "com/dynasty/cod3/BossDeathState"
WORLD_EVENTS = "com/dynasty/DynastyWorldEvents"
ADVANCEMENT_BRIDGE = "com/dynasty/DynastyAdvancements"
SKY_GENERAL = "com/dynasty/entity/DynastyBosses$NineHeavenGeneral"
HUMANOID = "com/dynasty/entity/DynastyHumanoidMob"
SOLDIER = "com/dynasty/entity/ImperialSoldier"
DEATH = "net/minecraftforge/event/entity/living/LivingDeathEvent"
DAMAGE = MC + "world/damagesource/DamageSource"
ITEM = MC + "world/item/Item"
COMPONENT = MC + "network/chat/Component"
FLAG = "dynasty_firstkill_rebel_general"
SUBSCRIBE = "Lnet/minecraftforge/eventbus/api/SubscribeEvent;"
ON_DEATH = Method(ARMY, "death", f"(L{DEATH};)V")
POST_DEATH = Method(FORGE_HOOKS, "onLivingDeath", f"(L{LIVING};L{DAMAGE};)Z")
POST_DROPS = Method(FORGE_HOOKS, "onLivingDrops", f"(L{LIVING};L{DAMAGE};Ljava/util/Collection;IZ)Z")
FIRST_KILL = Method(BOSS, "grantFirstKill", f"(L{SERVER_PLAYER};Ljava/lang/String;)V")
MEMORIAL_LOGIN = Method(MEMORIAL, "login", LOGIN.descriptor)
SKY_DEATH = Method(SKY_GENERAL, "m_6667_", f"(L{DAMAGE};)V")


class FirstKillWorld(Reconnect):
    def __init__(self, classes, *, first_records, modes=(), veto=None, inventory=64):
        super().__init__(classes, modes=modes, inventory=inventory)
        self.room.update(Boss=VICTIM_ID, BossDefeated=False)
        self.veto = veto
        self.merit = 0
        self.death_trace = []
        self.notice_count = 0
        self.first_rewards = first_records
        self.world_receipts = Object(MEMORIAL, {"entries": {}})
        self.victim = Object(LIVING, {"uuid": VICTIM_ID, "nbt": {
            "ArmyCommander": COMMANDER_ID, "ArmyEncounter": ENCOUNTER_ID
        }})

    @staticmethod
    def evaluate(method):
        return method in (ON_DEATH, FIRST_KILL, MEMORIAL_LOGIN) or Reconnect.evaluate(method)

    def static(self, owner, name, descriptor):
        if (owner, name) == (BOSS, "FIRST_KILL"):
            return self.first_rewards
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (SERVER_PLAYER, "getPersistentData"):
            return receiver.fields["persisted"]
        if owner == SERVER_LEVEL and name in ("m_46467_", "m_8791_"):
            return 1400 if name == "m_46467_" else None
        if (owner, name) == ("java/util/Map", "get"):
            return receiver.get(args[0])
        if (owner, name) == ("java/util/Map", "values"):
            return list(receiver.values())
        if owner == FIRST and name in ("merit", "item", "count", "note"):
            return receiver.fields[name]
        if (owner, name) == (STATS, "addMerit"):
            self.merit += args[1]
            return None
        if owner == RESOURCE and name == "m_214293_":
            return Object(RESOURCE, {"path": ":".join(args)})
        if owner == RESOURCE and name == "m_135815_":
            return receiver.fields["path"].split(":")[-1]
        if (owner, name) == (REGISTRY, "getValue") and receiver == "ITEMS":
            return Object(ITEM, {"id": args[0].fields["path"]})
        if owner == STACK and name == "<init>":
            receiver.fields.update(id=args[0].fields["id"], count=args[1])
            return None
        if (owner, name) == (COMPONENT, "m_237113_"):
            return args[0]
        if owner == SERVER_PLAYER and name in ("m_5661_", "m_6330_"):
            self.notice_count += name == "m_5661_"
            return None
        if owner == MEMORIAL and name in ("get", "m_77762_"):
            return self.world_receipts if name == "get" else None
        if owner in (DEATH, DROPS):
            if name == "<init>":
                receiver.fields["victim"] = args[0]
                if owner == DROPS:
                    receiver.fields["drops"] = args[2]
                return None
            if name == "getEntity":
                return receiver.fields["victim"]
        if (owner, name) == (EVENT_BUS, "post") and args[0].type_name in (DEATH, DROPS):
            event = args[0]
            if event.type_name == DEATH:
                # The packaged Army subscriber defaults to skipping an already
                # cancelled event. A later listener is an injected order.
                ran = self.veto != "death_before_army"
                if ran:
                    self.vm.invoke(ON_DEATH, None, [event])
                cancelled = self.veto in ("death_before_army", "death_after_army")
                self.death_trace.append({"event": "death", "army_listener_ran": ran, "refused": cancelled})
                return cancelled
            ran = self.veto != "drops_before_army"
            if ran:
                self.vm.invoke(LOOT, None, [event])
            cancelled = self.veto == "drops_before_army"
            self.death_trace.append({"event": "drops", "army_listener_ran": ran, "refused": cancelled,
                                     "source_collection_size_after": len(event.fields["drops"])})
            return cancelled
        return super().invoke(method, receiver, args)

    def outcome(self):
        return {
            "phase": self.room["Phase"], "boss_defeated": self.room["BossDefeated"],
            "has_first_kill": bool(self.player.fields["persisted"].get("PlayerPersisted", {}).get(FLAG)),
            "book_criterion_called": "award:army_clear_rebel_general" in self.army_calls,
            "progress_channels_called": self.army_calls[:], "first_kill_merit": self.merit,
            "trophy_inventory": self.custody()["inventory"][REWARD_STACK],
            "trophy_admitted_to_world": sum(t["count"] for t in self.transfers if t["in_world"]),
            "drop_attempts": deepcopy(self.transfers), "trace": self.death_trace[:],
        }


def first_kill_table(classes):
    cls = classes[BOSS]
    body = cls.method_body(Method(BOSS, "<clinit>", "()V"))
    [idx] = [i for i, row in enumerate(body) if row.get("constant") == "rebel_general"]
    section = body[idx:idx + 7]
    expect(section[1].get("constant") == FIRST and section[3]["op"] == "op_11"
           and section[4].get("constant") == "rebel_head" and section[5]["op"] == "op_04",
           "First-kill release row changed")
    merit = int.from_bytes(bytes.fromhex(section[3]["operands_hex"]), "big", signed=True)
    count = int(section[5]["op"].removeprefix("op_"), 16) - 3
    expect(merit == 240 and count == 1, "First-kill numeric reward changed")
    return Object(FIRST, {"merit": merit, "item": section[4]["constant"], "count": count,
                          "note": section[6]["constant"]})


def event_cases(classes, first_records):
    for name, veto, modes, initial_inventory, wanted in (
        ("early_death_veto_then_exit", "death_before_army", (), 64, ("LOST", False, False, 0, 0)),
        ("late_death_veto_then_exit", "death_after_army", ("toss_veto",), 64, ("WON", True, True, 0, 0)),
        ("drops_veto_then_exit", "drops_before_army", ("toss_veto",), 64, ("WON", True, True, 0, 0)),
        ("both_first_kill_and_banked_stack_rejected_then_exit", None, ("join_veto", "duplicate_uuid"), 64,
         ("WON", True, True, 0, 0)),
        ("accepted_both_in_arena_at_same_exit", None, ("allow", "allow"), 64, ("WON", True, True, 3, 0)),
        ("inventory_space_commits_both_before_exit", None, (), 61, ("WON", True, True, 0, 3)),
    ):
        world = FirstKillWorld(classes, first_records=first_records, modes=modes, veto=veto,
                               inventory=initial_inventory)
        damage = Object(DAMAGE)
        refused = world.vm.invoke(POST_DEATH, None, [world.victim, damage])
        if not refused:
            world.vm.invoke(POST_DROPS, None, [world.victim, damage,
                            [Object(ITEM_ENTITY, {"stack": stack(REWARD_STACK, 2)})], 0, True])
        # Reuse the exit handler so acceptance is measured against the
        # precise life-cycle entry that triggers settlement and then saving.
        world.event(LOGOUT)
        state = world.outcome()
        world.event(LOGIN)
        world.vm.invoke(SETTLE, None, [world.player])
        if state["has_first_kill"]:
            world.vm.invoke(FIRST_KILL, None, [world.player, "rebel_general"])
        expect(world.outcome() == state, f"Attempt repeated first-kill activity: {name}")
        found = tuple(state[k] for k in ("phase", "has_first_kill", "book_criterion_called", "trophy_admitted_to_world"))
        found += (state["trophy_inventory"] - initial_inventory,)
        expect(found == wanted and state["first_kill_merit"] == (240 if wanted[1] else 0),
               f"Unexpected one-tick state in {name}: {found}")
        yield {"case": name, **state}


def memorial_reference(classes, first_records):
    world = FirstKillWorld(classes, first_records=first_records, modes=("toss_veto",))
    row = {"RewardGranted": True, "FirstKillGranted": False, "Killer": COMMANDER_ID, "Type": "dynasty:rebel_general"}
    world.world_receipts.fields["entries"][VICTIM_ID] = row
    world.event(MEMORIAL_LOGIN)
    first = world.outcome()
    world.event(MEMORIAL_LOGIN)
    expect(world.outcome() == first and bool(row["FirstKillGranted"])
           and first["has_first_kill"] and first["trophy_admitted_to_world"] == 0,
           "Memorial first-kill recovery unexpectedly retained a physical item")
    return {"reference": "ordinary boss memorial, separate from ArmyEncounter",
            "reconnect_stores_first_kill_granted_after_rejected_toss": True, "outcome": first}


class SkyCreditWorld(FirstKillWorld):
    @staticmethod
    def evaluate(method):
        return method == SKY_DEATH or FirstKillWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        if (owner, name) == (ARMY, "BOSSES"):
            init = self.vm.classes[ARMY].method_body(Method(ARMY, "<clinit>", "()V"))
            end = next(i for i, row in enumerate(init) if " / BOSSES / " in row.get("constant", ""))
            return [row["constant"] for row in init[:end] if row["op"] in ("ldc", "ldc_w")]
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        if (method.owner, method.name) == (DAMAGE, "m_7639_"):
            return receiver.fields["attacker"]
        if (method.owner, method.name) == (ADVANCEMENT_BRIDGE, "award"):
            expect(args[0] is self.player, "Sky advancement targeted another player")
            self.army_calls.append("direct_award:" + args[1])
            return None
        if (method.owner, method.name) == (HUMANOID, SKY_DEATH.name):
            self.vm.invoke(POST_DEATH, None, [self.victim, args[0]])
            return None
        return super().invoke(method, receiver, args)


def sky_credit_cases(classes, first_records):
    world_events = classes[WORLD_EVENTS]
    [credit_kill] = [row for row in world_events.scope["methods"] if row["name"] == "creditKill"]
    expect(not any("slay_sky_general" == row.get("constant") for row in credit_kill["instructions"]),
           "Recheck the commander kill relay for the Sky General")
    expected_route = "direct_award:slay_sky_general"
    result = []
    for case, attacker_class, veto in (
        ("player_final_hit", SERVER_PLAYER, None),
        ("soldier_final_hit", SOLDIER, None),
        ("player_hit_then_early_death_veto", SERVER_PLAYER, "death_before_army"),
    ):
        # This control addresses advancement routing. First-kill loot and
        # vanilla death admissions are covered by the Rebel General cases.
        world = SkyCreditWorld(classes, first_records=first_records, veto=veto)
        world.room["Stage"] = world.static(ARMY, "BOSSES", "[Ljava/lang/String;").index("nine_heaven_general")
        attacker = world.player if attacker_class == SERVER_PLAYER else Object(SOLDIER)
        world.vm.invoke(SKY_DEATH, Object(SKY_GENERAL), [Object(DAMAGE, {"attacker": attacker})])
        world.event(LOGOUT)
        direct_player = attacker_class == SERVER_PLAYER
        expect(world.room["Phase"] == ("LOST" if veto else "WON")
               and ("award:army_clear_nine_heaven_general" in world.army_calls) == (veto is None),
               f"Sky General army credit changed: {case}")
        found_route = world.army_calls[0] == expected_route
        expect(found_route == direct_player, f"Sky General direct credit changed: {case}")
        result.append({"case": case, "damage_source_entity": attacker_class, "army_state": world.room["Phase"],
                       "advancement_calls": world.army_calls[:]})
    return result


def callback_annotations(classes):
    raw, _ = release_jar()
    with ZipFile(BytesIO(raw)) as jar:
        decoded = parse(jar.read(ARMY + ".class"))
    symbols = classes[ARMY].scope["sym"]
    output = {}
    for method in (ON_DEATH, LOOT):
        row = annotations(decoded["methods"][(method.name, method.descriptor)], symbols)[SUBSCRIBE]
        expect("receiveCanceled" not in row and row["priority"][1] == "LOWEST", "Army subscriber flags drifted")
        output[method.name] = {"priority": row["priority"][1], "receive_canceled": False}
    return output


def main():
    classes, binding = inputs({ARMY, ROSTER, BOSS, FIRST, MEMORIAL, SKY_GENERAL, WORLD_EVENTS}, NATIVE)
    expect(binding["shared_executed_class_sha256"][ARMY] == ARMY_SHA, "Different army class")
    record = first_kill_table(classes)
    first_records = {"rebel_general": record}
    print(json.dumps({
        "scope": "COD6 §6.14 same-tick death, drop veto, exit and first-kill custody",
        "binding": binding, "army_subscribers": callback_annotations(classes),
        "release_first_kill_reward": record.fields, "cases": list(event_cases(classes, first_records)),
        "ordinary_boss_reference": memorial_reference(classes, first_records),
        "sky_general_advancement_controls": sky_credit_cases(classes, first_records),
        "limits": [
            "Forge hook posting and package handlers execute offline. The listener veto and relative ordering, "
            "living entity lifetime, bookkeeping effects after creditKill, and FTB consumers are fixture boundaries.",
            "The late veto is an injected order. The replay does not identify such a listener in the installed pack.",
            "The memorial recovers a candidate for first-kill credit under a known owner. Its tombstone alone "
            "cannot rescue the missing physical item of either reward path.",
            "Sky General controls replay the subclass and army settlement. The damage source, base death dispatch "
            "and advancement API are fixture inputs; the first-kill reward map is omitted for the Sky General control.",
        ],
        "native_game_status": "NOT_RUN", "production_writes": 0, "java_starts": 0,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
