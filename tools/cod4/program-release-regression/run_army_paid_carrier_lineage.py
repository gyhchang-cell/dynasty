"""Join a native paid roster record to the shipped movement and recall rules."""

from copy import deepcopy
from functools import cache
import json

from deadline_loot_inputs import ROOT, checked, expect, inputs
from release_program import Object
from run_army_carrier_handoff_order import LOGOUT, LOGOUT_EVENT
from run_army_lifecycle_order import CHANGED_DIMENSION_EVENT, FORGE_INPUTS, ROSTER_DIMENSION
from run_army_recall_storage_edges import (
    ARCHIVE, ARCHIVE_SHA, ARMY, END, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRINKETS,
    OriginalRoster, SourceVM, load_purchase, parser, tag_payload, uid,
)
from run_army_roster_recovery import GOAL, GOAL_TICK, NAV, deploy, goal_inputs
from run_army_roster_repair import BLOCK, COIN, LEVEL, PLAYER, POS, VEC
from run_fixture import AUDIT, MC, SERVER_LEVEL, SERVER_PLAYER, pin


INSTRUCTIONS = "fixture/PaidFormationMovement"
SHAPE = MC + "world/phys/shapes/VoxelShape"
PRIOR = "resume-20261203/cod6-army-carrier-handoff-order.json"
PRIOR_SHA = "c57fc5cb6a1d2863c237dfd874530ea1849db128867161e0046e3d012cc73604"


class MovementVM(SourceVM):
    @cache
    def program(self, method):
        code = super().program(method)
        if method != GOAL_TICK:
            return code
        return {pc: (0xB8, raw, INSTRUCTIONS + " / remainder / (II)I") if opcode == 0x70 else (opcode, raw, reference)
                for pc, (opcode, raw, reference) in code.items()}


class PaidMovement(OriginalRoster):
    def __init__(self, classes, archive):
        super().__init__(classes, archive)
        for level in self.levels:
            level.fields["f_46443_"] = False
        self.vm = MovementVM(classes, self)
        self.movement = []
        self.owner_pos = (4.0, 65.0, 4.0)
        self.owner_yaw = 0.0

    @staticmethod
    def evaluate(method):
        return method in (ROSTER_DIMENSION, LOGOUT) or OriginalRoster.evaluate(method)

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token in ((SERVER_PLAYER, "m_9236_"), (SERVER_PLAYER, "m_284548_"), (PLAYER, "m_9236_")):
            return receiver.fields["level"]
        if token == (SERVER_PLAYER, "m_20182_"):
            return self.vector(*self.owner_pos)
        if method.owner in (PLAYER, SERVER_PLAYER) and method.name == "m_20275_":
            return self.owner_yaw
        if token == (SOLDIER, "m_20280_"):
            return sum((x - y) ** 2 for x, y in zip(receiver.fields["pos"], self.owner_pos, strict=True))
        if token == (SOLDIER, "m_20182_"):
            return self.vector(*receiver.fields["pos"])
        if token == (POS, "m_7918_"):
            return tuple(x + y for x, y in zip(receiver, args, strict=True))
        if token == (POS, "m_7494_"):
            x, y, z = receiver
            return x, y + 1, z
        if token == (LEVEL, "m_8055_"):
            return Object(BLOCK)
        if token == (BLOCK, "m_60783_"):
            return args[1][1] == 64
        if token == (BLOCK, "m_60812_"):
            return Object(SHAPE)
        if token == (SHAPE, "m_83281_"):
            return True
        if token == (VEC, "<init>"):
            receiver.fields.update(self.vector(*args).fields)
            return None
        if token == (VEC, "m_82557_"):
            return sum((x - y) ** 2 for x, y in zip(receiver.fields.values(), args[0].fields.values(), strict=True))
        if token == (NAV, "m_26519_"):
            self.movement.append(tuple(args))
            return True
        if token == (INSTRUCTIONS, "remainder"):
            return args[0] % args[1]
        result = super().invoke(method, receiver, args)
        if token == (SERVER_LEVEL, "m_7967_") and result and args[0].type_name == SOLDIER:
            self.visible_carriers[(receiver, args[0].fields["uuid"])] = args[0]
        return result

    def set_level(self, level):
        for members in self.levels.values():
            members.clear()
        self.player.fields["level"] = level
        if self.owner_online:
            self.levels[level].append(self.player)

    def tick_movement(self, carrier, stop):
        inputs = {0: Object(GOAL, {"this$0": carrier})}
        self.vm.execute(GOAL_TICK, inputs, 0, stop_before=stop)


def purchase_source():
    after, seed = load_purchase()
    ledger = json.loads(checked(AUDIT / ARCHIVE, ARCHIVE_SHA).read_text())
    pair, = (r for r in ledger["native_purchase_pairs"] if r["after"] == after)
    tags = []
    for frame in ("before", "after"):
        item = pair[frame]
        tag = parser().read(checked(ROOT / item["path"], item["sha256"]))
        silver = sum(slot["Count"] for slot in tag["Inventory"] if slot["id"] == COIN)
        expect(uid(tag["UUID"]) == item["player_uuid"] and silver == item["coins"], "Raw payment identity drift")
        tags.append(tag)
    before, final = tags
    purchased, = final["ForgeData"]["DynastyArmyV1"]["Soldiers"]
    expect(not before.get("ForgeData", {}).get("DynastyArmyV1", {}).get("Soldiers")
           and uid(purchased["Id"]) == after["paid_rows"][0]["Id"]
           and pair["before"]["coins"] - after["coins"] == pair["silver_paid"] == 12,
           "Native payment snapshots do not bind one original paid row")
    return pair, seed


def active_identity(world, row, carrier):
    tag = carrier.fields["tag"]
    expect(row["State"] == "DEPLOYED" and row["Entity"] == carrier.fields["uuid"]
           and row["Id"] == tag["ArmySoldier"] and row["Generation"] == tag["ArmyGeneration"]
           and row["Slot"] == tag["ArmySlot"] and row["Dimension"] == world.dims[carrier.fields["f_19853_"]]
           and carrier.fields["ownerId"] == world.player.fields["uuid"], "Active paid row does not match its carrier")
    return {"paid_id": row["Id"], "carrier_uuid": row["Entity"], "generation": row["Generation"],
            "owner": carrier.fields["ownerId"], "dimension": row["Dimension"], "slot": row["Slot"]}


def replay(classes, seed, stop):
    w = PaidMovement(classes, seed)
    source = w.buy_record_to_active_carrier()
    row, = w.roster["Soldiers"]
    identity = active_identity(w, row, source)
    source.fields["f_19797_"] = 5
    source.fields["health"] = 321.0
    source.fields["tag"]["ArmyAttackCooldown"] = 17
    source.fields["loaded"]["HandItems"] = [{"id": "minecraft:iron_sword", "Count": 1, "tag": {"Damage": 7}}, {}]
    row_before = deepcopy(row)
    for dx in (8, 12):
        w.owner_pos = (4.0 + dx, 65.0, 4.0)
        w.owner_yaw = 90.0  # Mouse yaw changes; the paid formation keeps its deployed angle.
        w.tick_movement(source, stop)
    expect(w.movement == [(9.5, 65, 6.5, 1.15), (13.5, 65, 6.5, 1.15)] and row == row_before
           and source.fields["tag"]["ArmyYaw"] == 0.0, "Paid slot did not follow the owner's translation")
    w.owner_pos = (104.0, 65.0, 4.0)
    source.fields["target"] = w.player
    w.tick_movement(source, stop)
    expect(w.nav_stops == 1 and source.fields["target"] is None and row == row_before,
           "An out-of-range formation did not stop with its existing paid record")
    w.owner_pos = (16.0, 65.0, 4.0)
    w.set_level(w.end)
    w.tick_movement(source, stop)
    expect(w.nav_stops == 2 and len(w.movement) == 2 and row == row_before and not source.fields["discarded"],
           "A valid old-dimension carrier tried to follow the owner across worlds")
    w.vm.invoke(ROSTER_DIMENSION, None, [Object(CHANGED_DIMENSION_EVENT, {"player": w.player})])
    saved_payload = deepcopy(row["EntityData"])
    expect(row["State"] == "RESERVE" and "Entity" not in row and source.fields["discarded"]
           and saved_payload["UUID"] == identity["carrier_uuid"] and not w.visible_carriers and w.balance() == 52,
           "Owner dimension event did not recall the exact origin carrier")

    first_owner = w.player
    w.restore(tag_payload(w))
    w.set_level(w.end)
    expect(w.player is not first_owner and w.player.fields["uuid"] == identity["owner"], "Reload lost owner identity")
    w.open_desk(None)
    expect(w.command(10)[1], "Returned paid unit could not deploy from the tiger tally")
    row, = w.roster["Soldiers"]
    target = w.admitted[-1]
    moved = active_identity(w, row, target)
    expect(moved["dimension"] == END and moved["paid_id"] == identity["paid_id"]
           and moved["generation"] == identity["generation"] + 1 and moved["carrier_uuid"] != identity["carrier_uuid"]
           and target.fields["loaded"]["HandItems"] == saved_payload["HandItems"]
           and target.fields["health"] == 321 and target.fields["tag"]["ArmyAttackCooldown"] == 17
           and w.balance() == 52, "New deployment lost the original paid asset, payload or currency")
    expect(not w.command(40)[1] and row["Slot"] == 0, "Deployed soldier was withdrawn from its assigned slot")
    w.vm.invoke(LOGOUT, None, [Object(LOGOUT_EVENT, {"player": w.player})])
    expect(row["State"] == "RESERVE" and target.fields["discarded"], "Logout did not return the new exact carrier")
    w.restore(tag_payload(w))
    w.set_level(w.end)
    w.open_desk(None)
    expect(w.command(40)[1], "Reserve unit could not be unassigned from its formation")
    row, = w.roster["Soldiers"]
    expect(row["Id"] == identity["paid_id"] and row["Slot"] == -1 and row["State"] == "RESERVE"
           and row["EntityData"]["UUID"] == moved["carrier_uuid"] and w.balance() == 52
           and deploy(w) == 0 and not w.visible_carriers, "Unassigning changed paid ownership or created a carrier")
    return {"original_deployment": identity, "same_level_follow_goals": w.movement,
            "world_change_recall": {"original_snapshot_uuid": saved_payload["UUID"], "navigation_stops": w.nav_stops},
            "first_redeploy_after_rejoin": moved,
            "unassigned_after_logout_and_reload": {"paid_id": row["Id"], "slot": row["Slot"],
                                                  "last_saved_carrier": row["EntityData"]["UUID"],
                                                  "retained_health": row["Health"], "silver": w.balance()}}


def main():
    pair, archive = purchase_source()
    prior = pin(checked(AUDIT / PRIOR, PRIOR_SHA))
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS)
    results = {}
    for origin, (goal, sha) in goal_inputs().items():
        ops = goal.method_body(GOAL_TICK)
        [target_call] = [i for i, row in enumerate(ops) if " / m_5448_ / " in str(row.get("constant", ""))]
        expect(ops[target_call - 2]["op"] == "op_2a", "The navigation slice no longer ends at a clean stack")
        stop = ops[target_call - 2]["offset"]
        results[origin] = {"formation_class_sha256": sha, "stop_before_combat_pc": stop,
                           "lineage": replay(classes | {GOAL: goal}, archive, stop)}
    expect(results["project_install"]["lineage"] == results["shared_release_carrier"]["lineage"],
           "Installed and released movement or roster decisions disagree for this input")
    print(json.dumps({"scope": "COD6 one paid soldier through formation, owner dimension change and roster return",
                      "native_purchase": pair, "prior": prior, "binding": binding, "results": results,
                      "native_game_status": "NOT_RUN", "formal_reference_credit": 0, "production_writes": 0,
                      "limits": ["The exact archived player purchase is native evidence. Spawned carrier UUIDs, "
                                 "support geometry, destination membership, logout ordering and equipment are fixture data.",
                                 "Shipped formation issues navigation and stop calls. Physical movement, packet ordering, "
                                 "logout disk I/O and automatic portal transfer of the carrier were not exercised."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
