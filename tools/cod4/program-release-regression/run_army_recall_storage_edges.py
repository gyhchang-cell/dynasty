"""Replay the normal paid-carrier path at unload, logout, death and End travel."""

from copy import deepcopy
from functools import cache
import json
from uuid import UUID

from audit_army_roster_archives import parser, uid
from deadline_loot_inputs import ROOT, checked, expect, inputs
from release_program import Method, Object
from run_army_lifecycle_order import ENTITY_READ, FORGE_INPUTS, LOGOUT
from run_army_roster_repair import (
    ARMY, ARMY_KEY, BLOCK, COMPOUND, ENTITY, ETYPE, KEY, LEVEL, MC, MENU, POS, ROSTER, SERVER, SERVER_LEVEL,
    SERVER_PLAYER, SOLDIER, TRINKETS, VALID, VEC, WORLD, RosterVM, tag_payload,
)
from run_army_roster_recovery import COMPLETE, DEATH, DEATH_EVENT, GOAL, RECALL, RecoveryWorld, deploy, goal_inputs
from run_fixture import AUDIT, pin


ARCHIVE = "resume-20261203/cod6-army-frozen-roster-and-entity-archives.json"
ARCHIVE_SHA = "4f8a192e2ebea0a232df8711be9da424af45e5fa6a7ee301ffdf6fddfe100dc7"
PORTAL = MC + "world/level/block/EndPortalBlock"
BOX = MC + "world/phys/AABB"
SHAPES = MC + "world/phys/shapes/Shapes"
BOOLEAN_OP = MC + "world/phys/shapes/BooleanOp"
INFO = MC + "world/level/portal/PortalInfo"
PROFILER = MC + "util/profiling/ProfilerFiller"
TELEPORTER = "net/minecraftforge/common/util/ITeleporter"
HOOKS = "net/minecraftforge/common/ForgeHooks"
EVENT = "net/minecraftforge/event/entity/EntityTravelToDimensionEvent"
EVENT_BUS = "net/minecraftforge/eventbus/api/IEventBus"
NETHER_LOCK = "com/dynasty/DynastyNetherLock"
RITUAL = "com/dynasty/ritual/ZhenyuanRitualService"
RITUAL_ARENA = "com/dynasty/ritual/ZhenyuanArena"
INSIDE = Method(PORTAL, "m_7892_", f"(L{BLOCK};L{LEVEL};L{POS};L{ENTITY};)V")
TRAVEL = Method(ENTITY, "m_5489_", f"(L{SERVER_LEVEL};)L{ENTITY};")
EQUIP = Method(ROSTER, "equip", f"(L{SOLDIER};I)V")
END = "minecraft:the_end"
NETHER = "minecraft:the_nether"
SYMBOLS = {PORTAL: "af199f7d4c8dc7d3c5cebf58d4efcb9508e91bd93115ad9e2c8b92dfde3065dd",
           TELEPORTER: "b8657b61d7d1b34bfb37e717591483ec4e730838830c398d9a3f879daa006ec5"}


class SourceVM(RosterVM):
    @cache
    def program(self, method):
        code = super().program(method)
        if method == INSIDE:
            code = {pc: (0xB8, raw, "fixture/Portal / negate / (I)I") if op == 0x74 else (op, raw, ref)
                    for pc, (op, raw, ref) in code.items()}
        return code


class OriginalRoster(RecoveryWorld):
    def __init__(self, classes, archived):
        super().__init__(classes)
        self.vm = SourceVM(classes, self)
        self.nether = Object(SERVER_LEVEL, {"f_46443_": False})
        self.end = self.external_world
        self.levels[self.nether] = []
        self.dims = {self.world: WORLD, self.nether: NETHER, self.end: END, self.return_world: "dynasty:jiuxiao"}
        self.recall_lookups = []
        self.travel_events = []
        self.removals = []
        self.overlap = True
        self.inbound = []
        self.player_list_releases = []
        self.carrier_uuid_start = 4700
        self.restore(archived)

    def restore(self, tag):
        original, items, inv = self.empty_player(tag.get("fixture_player_uuid", self.player.fields["uuid"]))
        self.bind_inventory_lists(inv)
        self.run_nbt_slices(ENTITY_READ, original, deepcopy(tag))
        original.fields["persisted"] = original.fields["persistentData"]
        self.player, self.items, self.inventory = original, items, inv
        self.roster = original.fields["persisted"][ARMY_KEY]
        self.room = self.roster.get("Encounter", {})
        for level in self.levels:
            self.levels[level].clear()
        if self.owner_online:
            self.levels[original.fields["level"]].append(original)
        self.menu = None

    @staticmethod
    def evaluate(method):
        if method.owner == ENTITY:
            return method.name in {"m_5489_", "changeDimension", "lambda$changeDimension$16", "m_20361_",
                                   "m_6089_", "m_6072_"}
        if method.owner == SOLDIER:
            return method.name in {"getOwner", "setOwner", "isRosterSoldier"}
        if method.owner in {TELEPORTER, HOOKS, NETHER_LOCK, RITUAL}:
            return method.name in {"onTravelToDimension", "placeEntity", "onTravel", "travel"}
        return RecoveryWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        if owner == LEVEL and name in ("f_46428_", "f_46429_", "f_46430_"):
            return {"f_46428_": WORLD, "f_46429_": NETHER, "f_46430_": END}[name]
        if owner == ENTITY + "$RemovalReason" or owner == BOOLEAN_OP:
            return name
        if (owner, name) == (RITUAL_ARENA, "DIMENSION"):
            return "dynasty:zhenyuan_arena"
        return super().static(owner, name, descriptor)

    def instance_of(self, value, owner):
        if owner == ENTITY and isinstance(value, Object) and value.type_name == SOLDIER:
            return True
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        token = owner, name
        if method == EQUIP:
            # Native recruit rows have no previous EntityData. Provide the
            # carrier state needed by later serialization as the equip seam.
            role = args[1]
            args[0].fields["loaded"] = {"Attributes": [{"Name": "minecraft:generic.max_health",
                                                       "Base": self.roster_statics["HEALTH"][role]}]}
            return None
        if owner in (LEVEL, SERVER_LEVEL) and name == "m_46472_":
            return self.dims[receiver]
        if owner in (LEVEL, SERVER_LEVEL) and name == "m_46003_":
            return next((p for p in self.levels[receiver] if p.fields["uuid"] == args[0]), None)
        if owner in (LEVEL, SERVER_LEVEL) and name == "m_7654_":
            return self.server
        if token == (SERVER, "m_129880_"):
            return next((level for level, dim in self.dims.items() if args == [dim]), None)
        if token == (SERVER_LEVEL, "m_8791_"):
            self.recall_lookups.append((self.dims[receiver], args[0]))
        if token == (SERVER_LEVEL, "m_8871_"):
            return Object(TELEPORTER)
        if token == (SERVER_LEVEL, "m_8886_") or token == (SERVER_LEVEL, "m_8617_"):
            return None
        if token == (SERVER_LEVEL, "m_143334_"):
            expect(args[0].fields["f_19853_"] is receiver, "Portal inserted a carrier into the wrong level")
            self.visible_carriers[(receiver, args[0].fields["uuid"])] = args[0]
            self.inbound.append(args[0])
            return None
        if token == ("net/minecraft/server/players/PlayerList", "m_11259_"):
            self.player_list_releases.append(args[0])
            return self.player if self.owner_online and args == [self.player.fields["uuid"]] else None
        if token == (LEVEL, "m_46473_"):
            return Object(PROFILER)
        if owner == PROFILER and name in ("m_6180_", "m_6182_", "m_7238_"):
            return None
        if token == (KEY, "equals"):
            return receiver == args[0]
        if owner == EVENT:
            if name == "<init>":
                receiver.fields.update(entity=args[0], destination=args[1], cancelled=False)
                return None
            if name == "setCanceled":
                receiver.fields["cancelled"] = bool(args[0])
                return None
            return receiver.fields[{"getEntity": "entity", "getDimension": "destination", "isCanceled": "cancelled"}[name]]
        if token == (EVENT_BUS, "post") and args[0].type_name == EVENT:
            event = args[0]
            for cls, callback in ((NETHER_LOCK, "onTravel"), (RITUAL, "travel")):
                if not event.fields["cancelled"]:
                    self.vm.invoke(Method(cls, callback, f"(L{EVENT};)V"), None, [event])
            self.travel_events.append({"destination": event.fields["destination"], "veto": event.fields["cancelled"]})
            return event.fields["cancelled"]
        if token == (ETYPE, "m_20615_"):
            carrier = super().invoke(method, receiver, args)
            carrier.fields.update(uuid=UUID(int=self.carrier_uuid_start + len(self.created) - 1),
                                  f_19853_=args[0], f_19857_=0.0, f_19839_=0, f_19819_=None)
            return carrier
        if token == (TELEPORTER, "getPortalInfo"):
            return Object(INFO, {"f_77676_": self.vector(100.0, 49.0, 0.0),
                                 "f_77677_": self.vector(0.0, 0.0, 0.0), "f_77678_": 0.0})
        if token == ("java/util/function/Function", "apply"):
            return receiver(*args)
        if owner == "java/lang/Boolean":
            return receiver if name == "booleanValue" else bool(args[0])
        if token in ((SOLDIER, "m_9236_"), (ENTITY, "m_9236_")):
            return receiver.fields["f_19853_"]
        if token == (SOLDIER, "m_20240_") or token == (ENTITY, "m_20240_") and receiver.type_name == SOLDIER:
            tag = args[0]
            tag.update(deepcopy(receiver.fields["loaded"]))
            tag.update(UUID=receiver.fields["uuid"], Dimension=self.dims[receiver.fields["f_19853_"]],
                       Health=receiver.fields["health"], ForgeData=deepcopy(receiver.fields["tag"]),
                       DynastyOwner=receiver.fields["ownerId"])
            return tag
        if token == (ENTITY, "m_20258_"):
            tag = args[0]
            expect("Dimension" not in tag, "Native restore must preserve the destination level")
            receiver.fields.update(loaded=deepcopy(tag), uuid=tag["UUID"], health=tag["Health"],
                                   tag=deepcopy(tag["ForgeData"]), ownerId=tag["DynastyOwner"])
            return None
        if owner == ENTITY:
            if name in ("m_20159_", "m_20160_"):
                return False
            if name == "m_213877_":
                return receiver.fields["discarded"]
            if name in ("m_19877_", "m_20256_"):
                return None
            if name == "m_20191_":
                return Object(BOX)
            if name == "m_6095_":
                return Object(ETYPE)
            if name == "m_146909_":
                return 0.0
            if name == "m_7678_":
                receiver.fields["pos"] = args[:3]
                return None
            if name == "m_142467_":
                receiver.fields["discarded"] = True
                self.visible_carriers.pop((receiver.fields["f_19853_"], receiver.fields["uuid"]), None)
                self.removals.append(args[0])
                return None
        if token == (SOLDIER, "m_146870_"):
            self.removals.append("DISCARDED")
            self.visible_carriers.pop((receiver.fields["f_19853_"], receiver.fields["uuid"]), None)
        if token == (SOLDIER, "m_21409_"):
            return None
        if token == (BOX, "m_82386_"):
            return receiver
        if token == (SHAPES, "m_83157_"):
            return self.overlap
        if token in ((BLOCK, "m_60808_"), (SHAPES, "m_83064_")):
            return Object(MC + "world/phys/shapes/VoxelShape")
        if token == ("fixture/Portal", "negate"):
            return -args[0]
        return super().invoke(method, receiver, args)

    def buy_record_to_active_carrier(self):
        self.open_desk()
        expect(self.command(40)[1] and self.roster["Soldiers"][0]["Slot"] == 0, "Archived reserve could not be assigned")
        expect(deploy(self) == 1, "Paid archived soldier could not be deployed")
        carrier, = self.admitted
        self.visible_carriers[(self.world, carrier.fields["uuid"])] = carrier
        return carrier


def load_purchase():
    table = json.loads(checked(AUDIT / ARCHIVE, ARCHIVE_SHA).read_text())
    observation = next(r["after"] for r in table["native_purchase_pairs"] if r["scope"] == "native_oct22" and r["role"] == 0)
    raw = parser().read(checked(ROOT / observation["path"], observation["sha256"]))
    saved = {key: deepcopy(raw[key]) for key in ("ForgeData", "Health", "SelectedItemSlot", "Inventory")}
    saved["fixture_player_uuid"] = UUID(uid(raw["UUID"]))
    for stack in saved["Inventory"]:
        stack["count"] = stack.pop("Count")
    [row] = saved["ForgeData"][ARMY_KEY]["Soldiers"]
    row["Id"] = UUID(uid(row["Id"]))
    return observation, saved


def recall_in_other_dimension(classes, archive, *, offline_loss=False):
    w = OriginalRoster(classes, archive)
    original = w.buy_record_to_active_carrier()
    w.visible_carriers.clear()
    paid, = w.roster["Soldiers"]
    if offline_loss:
        callback = Method(ROSTER, "logout", LOGOUT.descriptor)
        w.vm.invoke(callback, None, [Object(LOGOUT.descriptor[2:-3], {"player": w.player})])
        expect(paid["RecallForced"] and paid["RecallAt"] == w.world_tick, "Logout failed to queue forced recall")
        saved = tag_payload(w)
        w.owner_online = False
        w.levels[w.world].clear()
        w.visible_carriers[(w.world, original.fields["uuid"])] = original
        original.fields["health"] = 0.0
        w.vm.invoke(DEATH, None, [Object(DEATH_EVENT, {"victim": original})])
        expect(tag_payload(w) == saved, "Death without an online owner rewrote the roster")
        w.visible_carriers.clear()
        w.owner_online = True
        w.restore(saved)
        expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and deploy(w) == 0,
               "A dead carrier absent from the world was replaced on rejoin")
        return {"logout_queued_forced_recall": True, "paid_id": paid["Id"], "final_state": "DEPLOYED",
                "paid_row_unchanged_by_offline_death": True, "silver_balance": w.balance(), "new_carriers": 0}

    expect(w.vm.invoke(RECALL, None, [w.player]) == 1, "Could not request recall while chunk absent")
    mark = paid["RecallAt"]
    vals = tag_payload(w)
    w.world_tick = mark + 1
    w.restore(vals)
    expect(deploy(w) == 0 and not original.fields["discarded"], "Unloaded carrier was replaced or erased")
    # Only the owner moved. The carrier remains in the saved origin and finds
    # the online owner through the server player list.
    w.levels[w.world].clear()
    w.levels[w.end].append(w.player)
    w.player.fields["level"] = w.end
    w.visible_carriers[(w.world, original.fields["uuid"])] = original
    expect(w.vm.invoke(COMPLETE, None, [w.player, original]), "Recovered original could not recall across dimensions")
    expect(w.roster["Soldiers"][0]["State"] == "RESERVE" and w.balance() == 52,
           "Returned original did not preserve the buy record and silver")
    return {"deadline": mark, "state_after_return": "RESERVE", "carrier_remained_in": WORLD,
            "owner_returned_from": END, "server_owner_lookup_used": bool(w.player_list_releases),
            "silver_balance": w.balance(), "new_carriers": 0}


def portal_mismatch(classes, archive):
    w = OriginalRoster(classes, archive)
    actor = w.buy_record_to_active_carrier()
    original = tag_payload(w)
    # Valid Nether server exists in the fixture. The shipped lock refuses travel.
    expect(w.vm.invoke(TRAVEL, actor, [w.nether]) is None and not actor.fields["discarded"],
           "Nether lock failed to reject vanilla Nether travel")
    w.overlap = False
    args = [Object(BLOCK), w.world, (4, 65, 4), actor]
    w.vm.run(INSIDE, Object(PORTAL), args)
    expect(len(w.travel_events) == 1, "Noncontact entered the End portal")
    w.overlap = True
    w.vm.run(INSIDE, Object(PORTAL), args)
    moved, = w.inbound
    expect(w.travel_events == [{"destination": NETHER, "veto": True}, {"destination": END, "veto": False}]
           and w.removals == ["CHANGED_DIMENSION"] and moved.fields["uuid"] == actor.fields["uuid"]
           and moved.fields["tag"] == actor.fields["tag"] and tag_payload(w) == original,
           "End arrival did not preserve carrier identity with a separate, unchanged player roster")
    old, = w.roster["Soldiers"]
    expect(old["Dimension"] == WORLD and not w.vm.invoke(VALID, None, [moved, w.player]),
           "Mismatched carrier dimension still passed validation")
    w.formation_prefix(moved)
    expect(w.removals == ["CHANGED_DIMENSION", "DISCARDED"] and moved.fields["discarded"] and not w.visible_carriers,
           "Carrier was not discarded by the released formation gate")
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1, "Lost original had no recorded recall request")
    w.world_tick = w.roster["Soldiers"][0]["RecallAt"] + 1
    before_restart = tag_payload(w)
    w.restore(before_restart)
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and deploy(w) == 0 and w.balance() == 52
           and w.roster["Soldiers"][0]["State"] == "DEPLOYED", "Timed-out deployment was recovered or recharged")
    return {"portal_events": w.travel_events, "world_removals": w.removals, "identity_unchanged_in_transit": True,
            "paid_id": old["Id"], "carrier_id": old["Entity"], "old_row_dimension": old["Dimension"],
            "actual_arrival_dimension": END, "post_expiry_state": "DEPLOYED", "restored_silver": w.balance(),
            "additional_deployments": 0}


def main():
    src, seed = load_purchase()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS)
    goals = goal_inputs()
    portal = {label: portal_mismatch(classes | {GOAL: cls}, seed) for label, (cls, _) in goals.items()}
    expect(portal["project_install"] == portal["shared_release_carrier"], "Portal removal outcomes differ")
    print(json.dumps({"scope": "COD6 ordinary bought roster, offline carrier death, and cross-dimension recall",
                      "starting_player": src, "archive_receipt": pin(AUDIT / ARCHIVE), "binding": binding,
                      "portal": portal, "unload_then_original_returns": recall_in_other_dimension(classes, seed),
                      "logout_then_carrier_death": recall_in_other_dimension(classes, seed, offline_loss=True),
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Original GameTest paid Survival NBT, with inventory serialization projected to the "
                                 "Python evaluator and no row edits before assigning a slot.",
                                 "Actual Forge End-portal, travel, restoreFrom and discard instructions. Portal shape "
                                 "overlap, portal destination information, entity serialization and world admission "
                                 "are fixture inputs. Checked the two packaged dimension vetoes, not all extensions.",
                                 "Offline death is an injected death callback after a modeled chunk load. No damage "
                                 "simulation, real restart, owner migration or world admission was performed."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
