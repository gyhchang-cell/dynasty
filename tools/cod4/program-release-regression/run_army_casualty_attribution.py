"""Compare released casualty writes with identity evidence from frozen two-player runs."""

from copy import deepcopy
import json

from audit_army_roster_archives import base_actors, parser, region_records, uid
from deadline_loot_inputs import ROOT, checked, expect, inputs
from release_program import Method, Object
from run_army_encounter_unloaded_carrier import (
    ARMY, BEFORE_VICTORY, BOX, FINISH, FORGE_INPUTS, MENU, NETHER_LOCK, RITUAL, ROSTER,
    SOLDIER, SYMBOLS, TRINKETS, Evacuation, active_identity, purchase_source, tag_payload,
)
from run_army_roster_recovery import DEATH, DEATH_EVENT, GOAL, GOAL_TICK, goal_inputs
from run_fixture import AUDIT, MC, SERVER_LEVEL, SERVER_PLAYER, pin


RESUME = AUDIT / "resume-20261203"
ARCHIVE = "cod6-army-frozen-roster-and-entity-archives.json"
ARCHIVE_SHA = "4f8a192e2ebea0a232df8711be9da424af45e5fa6a7ee301ffdf6fddfe100dc7"
PRIOR = "cod6-army-encounter-unloaded-carrier.json"
PRIOR_SHA = "141f2be264ed68faa3f3b5383ed3b5df62872bc7127ae05c85d5b2a8762e2510"
RUNS = {
    "historical_two_player_oct05": ("army-network-20261005-lifecycle",
        "30be49c5698a49b5e75268c62889b9f60e0f9556bbedfec323444766c3842893",
        "fe0c9a8901c6f79cbb5c5f715b21f2805b6fdd48d5f8df7082ac53b0fe526d4e",
        "a9802dcf44bea462128c56896b6ea219d0c339d864e330f73d1364a473653026",
        "ca84e31afc12345316fe33418a1928c11889fd4b5aa2734cd5c81955d814179d"),
    "historical_two_player_oct10": ("local-20261010-army-network",
        "3e08e020a7743e0bbf6da61128fe28ec7e550704d27f73f9fa78422f9b80d9e3",
        "408baf014fad513134d9e1dba5bfc3d94ba9c5c369a9a034ba79cfb9917965e4",
        "2aba575b9dd4076aa0b3683b2a3bb8db751af0ce5b23693c6168c3366845047b",
        "6eb5c5fd0523fb40d90c6faa5fd6bfed4b7ddbf62c8174bf35fd1a0ba06d7689"),
}
QA = ROOT / "tools/blueprint/qa-src/com/dynasty/client/BlueprintClientQa.java"
FORCED_RECALL = Method(ROSTER, "recallNow", f"(L{SERVER_PLAYER};Z)I")
SETTLE = Method(ARMY, "settleOutcome", f"(L{SERVER_PLAYER};)V")
LIVING = MC + "world/entity/LivingEntity"
DAMAGE = MC + "world/damagesource/DamageSource"
HOOKS = "net/minecraftforge/common/ForgeHooks"
FORGE = {
    LIVING: "c94e3d005eda50b88fa4263659b047990fb951d2feb243b31230eb8a7db436b4",
    HOOKS: "067e9d380975dd18f66c418885e112b37a2db22e3037221ac00ab368b9467af8",
}
DIE = Method(LIVING, "m_6667_", f"(L{DAMAGE};)V")
DEATH_HOOK = Method(HOOKS, "onLivingDeath", f"(L{LIVING};L{DAMAGE};)Z")
RECRUIT_INDEX = AUDIT / "guard-ownership-research/helpers/halley-recruits/source-verification-001.json"
RECRUIT_ROOT = ROOT / "tools/cod4/guard-ownership-research/helpers/halley-recruits/sources/talhanation__recruits"
RECRUIT_ENTRY = "src/main/java/com/talhanation/recruits/entities/AbstractRecruitEntity.java"


def frozen_history():
    source = checked(RESUME / ARCHIVE, ARCHIVE_SHA)
    prior = json.loads(source.read_text())
    read_nbt = parser()
    out = {}
    for case, (run, manifest_sha, *receipt_hashes) in RUNS.items():
        saved = prior["worlds"][case]
        world = ROOT / saved["root"]
        expect(world.resolve() == world, "Unexpected linked QA archive")
        review = ROOT / "docs/blueprint-cod1/ingame" / run
        manifest_path = checked(review / "artifact-manifest.json", manifest_sha)
        artifacts = json.loads(manifest_path.read_text())
        expect(artifacts["run"] == run, "Archive has a different run ID")
        statements = {}
        relatives = ("coord/stage.json", "peer/rejoin-before.json", "peer/rejoin.json")
        for relative, sha in zip(relatives, receipt_hashes, strict=True):
            file = checked(review / relative, sha)
            statements[relative] = json.loads(file.read_text())
        joined = statements["peer/rejoin.json"]
        stage = statements["coord/stage.json"]
        before = statements["peer/rejoin-before.json"]
        expect(joined["status"] == "PASS_REAL_TCP_DISCONNECT_RECONNECT" and joined["run"] == stage["run"] == run
               and joined["players"] == 2 and joined["mobs"] == before, "Same-fixture rejoin evidence drifted")
        tracked = {mob["uuid"]: mob["id"] for mob in joined["mobs"]}
        relevant = tracked.keys() | {mob["uuid"] for mob in stage["mobs"]}
        expect(len(tracked) == 5, "Unexpected tracked fixture count")
        players = [p for p in saved["players"] if p["present"] and not p["embedded"] and p["path"].endswith(".dat")]
        owners = {p["player_uuid"] for p in players}
        expect(len(players) == len(owners) == 2 and all(not p["paid_rows"] and p["game_type"] == 1 for p in players),
               "Archive no longer matches the two creative fixture players")
        for p in players:
            checked(ROOT / p["path"], p["sha256"])
        actors = []
        protected_region_files = []
        for region in saved["entity_regions"]:
            file = checked(ROOT / region["file"], region["sha256"])
            expect(file.resolve() == file and file.is_relative_to(world), "Entity region is outside the historical world")
            protected_region_files.append(pin(file))
            _, chunks = region_records(file, world, read_nbt.Nbt)
            for locator, roots in chunks:
                for _, actor in base_actors(roots):
                    if "UUID" not in actor:
                        continue
                    actor_id = uid(actor["UUID"])
                    if actor_id not in relevant:
                        continue
                    data = actor.get("ForgeData", {})
                    actors.append({"uuid": actor_id, "id": actor["id"], "dimension": locator["dimension"],
                                   "health": actor.get("Health"), "death_time": actor.get("DeathTime"),
                                   "army_paid_id": uid(data["ArmySoldier"]) if "ArmySoldier" in data else None,
                                   "army_generation": data.get("ArmyGeneration"),
                                   "owner_uuid": uid(actor["DynastyOwner"]) if "DynastyOwner" in actor else None})
        expect(not any(c["army_paid_id"] for c in actors), "Tracked fixture unexpectedly has a paid identity")
        out[case] = {"world": saved["root"], "manifest": pin(manifest_path), "native_inputs": [
            pin(review / name) for name in statements], "players": players,
            "entity_region_inputs": protected_region_files,
            "rejoin_tracking": tracked, "last_stage_tracking": stage["mobs"],
            "exact_uuid_matches_in_world": sorted(actors, key=lambda c: (c["uuid"], c["dimension"])),
            "same_world_paid_id_owner_carrier_generation_dimension_joins": 0}
    payment_keys = {(pair["after"]["player_uuid"], pair["after"]["paid_rows"][0]["Id"])
                    for pair in prior["native_purchase_pairs"]}
    archive_carriers = [c for w in prior["worlds"].values() for c in w["saved_carriers"]]
    archived_keys = {(c["owner"], c["army_id"]) for c in archive_carriers}
    expect(len(payment_keys) == 6 and len(archive_carriers) == 6 and not (payment_keys & archived_keys),
           "Native purchase and loose carrier observations now intersect")
    return {"prior_archive": pin(source), "qa_driver_source": pin(QA), "runs": out,
            "other_native_archive_controls": {"payment_keys": sorted(payment_keys),
                                              "loose_carrier_keys": sorted(archived_keys),
                                              "carrier_death_fields": [{k: c[k] for k in ("carrier", "owner", "army_id",
                                                                         "generation", "dimension", "health", "death_time")}
                                                                       for c in archive_carriers]}}


def casualty(classes, seed, *, ordered_death, redeployed):
    w = Evacuation(classes, seed)
    if redeployed:
        previous = w.buy_record_to_active_carrier()
        previous.fields["health"] = 305.0
        previous.fields["tag"]["ArmyAttackCooldown"] = 11
        expect(w.vm.invoke(FORCED_RECALL, None, [w.player, True]) == 1 and previous.fields["discarded"],
               "Earlier deployment did not produce a real stored snapshot")
    w.set_level(w.return_world)
    w.room = w.roster.setdefault("Encounter", {"Phase": "PREPARE"})
    w.open_desk(None)
    if not redeployed:
        expect(w.command(40)[1], "Could not assign the archived paid row")
    expect(w.command(10)[1], "Could not deploy the archived paid row")
    actor = w.admitted[-1]
    [row] = w.roster["Soldiers"]
    identity = active_identity(w, row, actor)
    balance = w.balance()
    actor.fields["health"] = 321.0
    actor.fields["tag"]["ArmyAttackCooldown"] = 23
    actor.fields["loaded"]["HandItems"] = [{"id": "minecraft:iron_sword", "Count": 1, "tag": {"Damage": 9}}, {}]
    before = deepcopy(row)
    if redeployed:
        payload = before["EntityData"]
        expect(payload["ForgeData"]["ArmySoldier"] == identity["paid_id"]
               and payload["UUID"] == previous.fields["uuid"] != identity["carrier_uuid"]
               and payload["ForgeData"]["ArmyGeneration"] == identity["generation"] - 1,
               "Expected a retained snapshot from the earlier generation of the same paid soldier")
    else:
        expect("EntityData" not in before, "First native purchase should deploy without a prior saved carrier snapshot")
    w.room["Phase"] = "ACTIVE"
    callback = Object(DEATH_EVENT, {"victim": actor})
    if ordered_death == "before_finish":
        actor.fields["health"] = 0.0
        w.vm.invoke(DEATH, None, [callback])
        expect(row["EntityData"]["UUID"] == identity["carrier_uuid"], "Valid death lost its exact carrier snapshot")
    else:
        expect(w.visible_carriers.pop((w.return_world, identity["carrier_uuid"])) is actor,
               "Failed to hide the exact current carrier")
    w.vm.execute(FINISH, {0: w.player, 1: False, 2: "offline custody comparison"}, 0, stop_before=BEFORE_VICTORY)
    after = deepcopy(row)
    after_session = deepcopy(w.room)
    if ordered_death == "after_finish":
        actor.fields["health"] = 0.0
        w.vm.invoke(DEATH, None, [callback])
        expect(row == after and w.room == after_session, "A late invalidated death unexpectedly rewrote settled custody")
    w.restore(tag_payload(w))
    [retained] = w.roster["Soldiers"]
    expect(retained == after and len(w.admitted) == 1 + redeployed and w.balance() == balance,
           "Reload changed the original paid asset")
    expect(retained["State"] == "WOUNDED" and retained["Health"] == 0 and "Entity" not in retained,
           "Released paths did not converge on the wounded summary")
    if ordered_death == "before_finish":
        expect(retained["EntityData"]["UUID"] == identity["carrier_uuid"] and retained["EntityData"]["Health"] == 0
               and retained["EntityData"]["ForgeData"]["ArmyGeneration"] == identity["generation"]
               and retained["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == 23
               and retained["EntityData"]["HandItems"] == actor.fields["loaded"]["HandItems"],
               "Valid early death's payload did not preserve this carrier identity and equipment")
    elif redeployed:
        expect(retained["EntityData"] == before["EntityData"] and retained["EntityData"]["Health"] == 305,
               "Unconfirmed casualty changed the retained payload from the earlier generation")
    return {"prior_active_identity": identity, "order": ordered_death, "paid_record_after_reload": retained,
            "encounter_outcome": after_session["Phase"], "original_actor_fixture_health": actor.fields["health"],
            "silver_balance_before_and_after": balance}


class Settlement(Evacuation):
    def __init__(self, classes, seed):
        super().__init__(classes, seed)
        self.finish_reasons = []
        self.troop_queries = []

    @staticmethod
    def evaluate(method):
        if method.owner == ARMY and method.name in ("troops", "lambda$troops$0", "finish"):
            return method != FINISH
        return Evacuation.evaluate(method)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if method == FINISH:
            player, win, reason = args
            expect(not win, "Casualty fixture never awards victory")
            self.finish_reasons.append(reason)
            return self.vm.execute(FINISH, {0: player, 1: win, 2: reason}, 0, stop_before=BEFORE_VICTORY)
        if key == (SERVER_PLAYER, "m_20191_"):
            return Object(BOX)
        if key == (SERVER_LEVEL, "m_6443_") and args[0] == SOLDIER:
            matches = [a for (level, _), a in self.visible_carriers.items() if level is receiver and args[2](a)]
            self.troop_queries.append(len(matches))
            return matches
        if key == ("java/util/List", "isEmpty"):
            return not receiver
        return super().invoke(method, receiver, args)


def automatic_settlement(classes, seed, visibility):
    w = Settlement(classes, seed)
    w.set_level(w.return_world)
    w.room = w.roster.setdefault("Encounter", {"Phase": "PREPARE"})
    w.open_desk(None)
    expect(w.command(40)[1] and w.command(10)[1], "Could not deploy the archived paid row")
    [actor], [row] = w.admitted, w.roster["Soldiers"]
    identity = active_identity(w, row, actor)
    w.room["Phase"] = "ACTIVE"
    actor.fields["health"] = 321.0
    if visibility == "unloaded":
        w.visible_carriers.clear()
    elif visibility == "loaded_zero_health_without_death_callback":
        actor.fields["health"] = 0.0
    w.vm.run(SETTLE, None, [w.player])
    if visibility == "loaded_alive":
        expect(w.troop_queries == [1] and w.finish_reasons == [] and w.room["Phase"] == "ACTIVE"
               and row["State"] == "DEPLOYED" and row["Entity"] == identity["carrier_uuid"],
               "Visible live soldier must keep the battle active")
    else:
        expect(w.troop_queries == [0] and w.finish_reasons == ["全军覆没"] and w.room["Phase"] == "LOST"
               and row["State"] == "WOUNDED" and "Entity" not in row, "Expected released wipe result")
        if visibility == "loaded_zero_health_without_death_callback":
            expect(row["EntityData"]["UUID"] == identity["carrier_uuid"] and row["EntityData"]["Health"] == 0,
                   "A loaded zero-health snapshot can also be written by forced recall")
        else:
            expect("EntityData" not in row and not actor.fields["discarded"] and actor.fields["health"] == 321,
                   "Unloaded control did not retain the unobserved healthy actor")
    return {"prior_active_identity": identity, "troop_query_matches": w.troop_queries,
            "finish_reasons": w.finish_reasons, "phase": w.room["Phase"], "paid_state": row["State"],
            "actor_fixture_health": actor.fields["health"], "observed_payload": row.get("EntityData")}


class DeathPost(Evacuation):
    def __init__(self, classes, seed, veto):
        super().__init__(classes, seed)
        self.veto = veto
        self.posts = 0

    @staticmethod
    def evaluate(method):
        return method == DEATH_HOOK or Evacuation.evaluate(method)

    def static(self, owner, name, descriptor):
        if (owner, name) == ("net/minecraftforge/common/MinecraftForge", "EVENT_BUS"):
            return Object("net/minecraftforge/eventbus/api/IEventBus")
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (DEATH_EVENT, "<init>"):
            receiver.fields["victim"] = args[0]
            return None
        if key == ("net/minecraftforge/eventbus/api/IEventBus", "post"):
            self.posts += 1
            self.vm.invoke(DEATH, None, [args[0]])
            return self.veto
        if key == (DAMAGE, "m_7639_") or key == (LIVING, "m_21232_"):
            return None
        if method.owner == LIVING:
            if method.name in ("m_213877_", "m_5803_", "m_8077_"):
                return False
            if method.name == "m_9236_":
                return receiver.fields["f_19853_"]
        return super().invoke(method, receiver, args)


def forge_death_post(classes, seed, veto):
    w = DeathPost(classes, seed, veto)
    actor = w.buy_record_to_active_carrier()
    [row] = w.roster["Soldiers"]
    identity = active_identity(w, row, actor)
    actor.fields.update(health=0.0, f_20890_=False, f_20897_=0)
    w.vm.execute(DIE, {0: actor, 1: Object(DAMAGE)}, 0, stop_before=111)
    marked_dead = bool(actor.fields["f_20890_"])
    expect(w.posts == 1 and marked_dead == (not veto) and row["State"] == "WOUNDED"
           and row["EntityData"]["UUID"] == identity["carrier_uuid"],
           "Death notification should precede Forge's veto and the engine dead flag")
    return {"original_identity": identity, "event_bus_fixture_veto_after_roster_callback": veto,
            "event_posts": w.posts, "native_dead_flag_after_prefix": marked_dead,
            "paid_state": row["State"], "record_snapshot_health": row["EntityData"]["Health"]}


def periodic_snapshot_unload(classes, seed, tail_pc):
    w = Settlement(classes, seed)
    w.set_level(w.return_world)
    w.room = w.roster.setdefault("Encounter", {"Phase": "PREPARE"})
    w.open_desk(None)
    expect(w.command(40)[1] and w.command(10)[1], "Could not deploy the archived paid row")
    [actor], [row] = w.admitted, w.roster["Soldiers"]
    identity = active_identity(w, row, actor)
    w.room["Phase"] = "ACTIVE"
    actor.fields["health"] = 321.
    actor.fields["tag"]["ArmyAttackCooldown"] = 23
    for tick in (39, 40):
        actor.fields["f_19797_"] = tick
        w.vm.execute(GOAL_TICK, {0: Object(GOAL, {"this$0": actor}), 1: actor,
                                2: w.player, 3: actor.fields["tag"]}, tail_pc)
        expect(("EntityData" in row) == (tick == 40), "Snapshot cadence is different")
    payload = deepcopy(row["EntityData"])
    expect(payload["UUID"] == identity["carrier_uuid"] and payload["ForgeData"]["ArmyGeneration"] == identity["generation"],
           "Stored snapshot should identify the currently active carrier")
    w.visible_carriers.clear()
    w.vm.run(SETTLE, None, [w.player])
    expect(w.finish_reasons == ["全军覆没"] and row["State"] == "WOUNDED" and row["Health"] == 0
           and row["EntityData"] == payload and payload["Health"] == 321 and actor.fields["health"] == 321,
           "Unloaded carrier changed the positive historical snapshot or escaped fallback")
    return {"formation_periodic_snapshot_entry_pc": tail_pc,
            "original_identity": identity, "live_snapshot_before_temporarily_hidden": payload,
            "roster_summary_after_settlement": {"state": row["State"], "health": row["Health"]}}


def existing_reference():
    source = json.loads(RECRUIT_INDEX.read_text())
    entry, = [row for row in source["verifiedFiles"] if row["path"] == RECRUIT_ENTRY]
    recruit = checked(RECRUIT_ROOT / RECRUIT_ENTRY, entry["sha256"])
    lines = recruit.read_text().splitlines()
    expect("public void die(DamageSource dmg)" in lines[1599] and "super.die(dmg)" in lines[1601]
           and "if (this.dead)" in lines[1602] and "removeRecruits" in lines[1620],
           "Fixed recruit terminal policy shifted")
    review = ROOT / "docs/cod6/functional-reference-review-20261023.json"
    family, = [c for c in json.loads(review.read_text())["valid_cases"] if c["id"] == "F014"]
    expect(family["sources"][0]["source_sha256"] != entry["sha256"],
           "Older accepted source and later verification should remain separate inputs")
    return {"source_verification": pin(RECRUIT_INDEX), "local_source": pin(recruit),
            "fixed_commit": source["commit"], "source_lines": [1600, 1625], "older_review": pin(review),
            "older_case": family,
            "comparison": "The later Recruits source waits for super.die and dead before server-side roster mutation. "
                          "Its garrison exemption and roster deletion are specific policies. Reuses COD6 F014's terminal "
                          "phase distinction. Neither case proves an offline durable terminal receipt or an at-most-once flow.",
            "formal_reference_credit": 0}


def main():
    history = frozen_history()
    archive, seed = purchase_source()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS | FORGE)
    matrix = {}
    for redeployed in (False, True):
        cases = {order: casualty(classes, seed, ordered_death=order, redeployed=redeployed)
                 for order in ("before_finish", "after_finish", "never")}
        early, late, unknown = [c["paid_record_after_reload"] for c in cases.values()]
        distinguishing = sorted(k for k in early.keys() | unknown.keys() if early.get(k) != unknown.get(k))
        expect(late == unknown and distinguishing == ["EntityData"],
               "Expected only the accepted early event snapshot to differ")
        matrix["after_redeploy" if redeployed else "first_deploy"] = {
            "released_paths": cases, "early_death_distinguishing_roster_fields": distinguishing,
            "same_saved_row_for_late_death_and_no_death": True,
        }
    settle = {visibility: automatic_settlement(classes, seed, visibility)
              for visibility in ("loaded_alive", "unloaded", "loaded_zero_health_without_death_callback")}
    die_prefix = {row["offset"]: row for row in classes[LIVING].method_body(DIE)}
    expect(" / f_20890_ / Z" in die_prefix[108]["constant"] and die_prefix[108]["op"] == "putfield",
           "Engine death marker is no longer at the pinned boundary")
    terminals = [forge_death_post(classes, seed, veto) for veto in (False, True)]
    snapshot_cases = {}
    for carrier, (goal, sha) in goal_inputs().items():
        pc = {"project_install": 956, "shared_release_carrier": 1037}[carrier]
        snapshot_cases[carrier] = {"formation_class_sha256": sha,
                                   "case": periodic_snapshot_unload(classes | {GOAL: goal}, seed, pc)}
    project, release = (d["case"] for d in snapshot_cases.values())
    expect({k: v for k, v in project.items() if k != "formation_periodic_snapshot_entry_pc"} ==
           {k: v for k, v in release.items() if k != "formation_periodic_snapshot_entry_pc"},
           "Installation and release periodic snapshot results diverged")
    print(json.dumps({"scope": "COD6 roster death attribution versus encounter finish with an unavailable exact carrier",
                      "history": history, "released_class_binding": binding, "native_paid_seed": archive,
                      "prior_visibility_fixture": pin(checked(RESUME / PRIOR, PRIOR_SHA)),
                      "deployment_matrix": matrix, "automatic_settle_outcome": settle,
                      "forge_death_hook_and_terminal_flag": terminals,
                      "formation_periodic_snapshot_before_unload": snapshot_cases,
                      "deduplicated_terminal_reference": existing_reference(),
                      "fixture_limits": ["Invokes the released roster death handler with a synthetic server death event. "
                                         "Engine-generated damage and event arbitration are outside this fixture.",
                                         "Executes release settleOutcome, troops, the loaded-troop predicate, and encounter "
                                         "finish before reward/distribution. Visibility is synthetic. Save and reload is "
                                         "the project's compound-tag fixture. Historical TCP reconnect evidence is read-only.",
                                         "Executes the Forge death-hook method and native die prefix. The event-bus veto "
                                         "after the roster callback is an injected order, with no installed late listener claimed.",
                                         "EntityData is a general carrier snapshot. Its presence alone cannot certify death "
                                         "without joining the prior active carrier UUID and generation. The absent snapshot "
                                         "cannot rule out a callback after the encounter cleared its binding."],
                      "native_game_status": "NOT_RUN", "save_writes": 0, "formal_reference_credit": 0},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
