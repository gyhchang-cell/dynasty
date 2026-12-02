"""Bind the older native artifacts as local equipment and ordinary-following controls."""
from collections import defaultdict
import itertools
import json
import math
import re

import numpy as np
from PIL import Image

from check_guard_contact import arm_surfaces
from guard_contact_geometry import HERE, PREV, ROOT, pin, prior, world_arms

ART = ROOT/"docs/art/guard-proportion-v3"
NATIVE = ART/"native/guard-proportion-final-02"
ROLES = ("BLADE","CROSSBOW","SHIELD")


def keyed_dimensions(vertices):
    return np.linalg.norm(vertices[[4,2,1]]-vertices[0],axis=1)


def active_guard_comparison():
    dimensions = {}
    for role in ROLES[1:]:
        row = {"slot":2,"direction":45,"spacing":.35,"frame":0,"amount":0,"body_yaw":45,"role":role}
        chains, _ = world_arms(row,{name:np.zeros((8,3)) for name,_ in prior.EQUIPPED[role]})
        dimensions[role] = {name:keyed_dimensions(cube) for name,cube in arm_surfaces(chains).items()}
    result = []
    for number, role, label in ((5,"CROSSBOW","crossbow-45"), (6,"CROSSBOW","crossbow-side"),
                                (9,"SHIELD","shield-45"), (10,"SHIELD","shield-side"),
                                (19,"CROSSBOW","live-walk-front"), (20,"CROSSBOW","live-walk-45")):
        base = f"{number:02}"
        state, mesh, image = (NATIVE/(base+tail) for tail in ("-state.json","-mesh.json",f"-{label}.png"))
        state_data = json.loads(state.read_bytes())
        assert state_data["entities"] == 1
        assert state_data["mainHand"] == ("1 crossbow" if role=="CROSSBOW" else "1 iron_sword")
        assert state_data["offHand"] == ("0 air" if role=="CROSSBOW" else "1 shield")
        measured = {}
        for r in json.loads(mesh.read_bytes())["cubes"]:
            name = r["joint"]
            if name.endswith("_forearm"):
                name += ("","_armour","_wrap_0","_wrap_1")[r["index"]]
            elif name.endswith("_hand") and r["index"]:
                finger,segment = divmod(r["index"]-1,2)
                name = name.removesuffix("_hand")+f"_finger{finger}_{segment}"
            if name in dimensions[role]:
                assert name not in measured
                measured[name] = keyed_dimensions(np.asarray(r["vertices"]))
        assert set(measured) == set(dimensions[role]) and len(measured) == 36
        errors = [float(np.max(abs(measured[name]-dim))) for name,dim in dimensions[role].items()]
        assert max(errors) < 2.e-6
        with Image.open(image) as frame:
            assert list(frame.size) == state_data["viewport"]
        result.append({"stage":number,"role":role,"parts_confirmed_locally":len(errors),"maximum_size_error":max(errors),
                       "body_mesh":pin(mesh),"native_picture":pin(image),"native_frame_metadata":pin(state),
                       "scope":"single equipped actor" if number<19 else "single FollowOwnerGoal crossbow"})
    return result


def formation_snapshot_controls():
    qa = ROOT/"tools/art/secondary-cuboid/qa/com/dynasty/client/GuardProportionClientQa.java"
    prior_sync = json.loads((ART/"primary-sync.json").read_bytes())
    listed = [r for r in prior_sync["files"] if r["path"] == str(qa.relative_to(ROOT))]
    assert listed == [pin(qa)]
    source = qa.read_text()
    for key in ("for(var mob:fixtures)rows.add(", "liveClose()?1:i%3", "world.addFreshEntity(mob);fixtures.add(mob);",
                "if(role==2)mob.setItemSlot(EquipmentSlot.OFFHAND,new ItemStack(Items.SHIELD))",
                "?64:liveClose()?85:340"):
        assert key in source
    snapshots, ids = [], None
    for age in (80,150,300):
        path = NATIVE/f"18-server-t{age}.json"
        d = json.loads(path.read_bytes())
        actors = d["entities"]
        order = [r["id"] for r in actors]
        assert len(order)==18 and (ids is None or ids==order)
        ids = order
        for i in range(len(actors)):
            assert actors[i]["noAi"] is False
        role_pair = defaultdict(list)
        for a,b in itertools.combinations(range(18),2):
            p,q = actors[a],actors[b]
            assert p["position"][1] == q["position"][1]
            gap = math.dist(p["position"],q["position"])
            role_pair[tuple(sorted((ROLES[a%3],ROLES[b%3])))].append((gap,p["id"],q["id"],
                    [p["navigationDone"],q["navigationDone"]]))
        nearest = {}
        for pair,gaps in sorted(role_pair.items()):
            gap,a,b,done = min(gaps)
            nearest["+".join(pair)] = {"distance":gap,"camera_joinable_actor_ids":False,
                                       "fixture_entity_ids":[a,b],"navigation_done_at_sample":done}
        snapshots.append({"counter":age,"readout":pin(path),"smallest_horizontal_distance_by_fixture_role":nearest})
    group_frame = NATIVE/"18-18-follow-ai-load.png"
    return {"scope":"ordinary followers. Roles recovered from exact ordered spawn/write loop, not stored ArmyRole.",
            "ids_same_in_three_server_reads":ids,"source":pin(qa),"snapshots":snapshots,
            "frame":pin(group_frame),"capture_starts_at_settled_340":True,
            "positions_same_time_as_png":False, "per_actor_world_yaw_and_grip_recorded":False}


def old_paid_server_only():
    found = prior.OLD/"t35-t36-contact-order/t35-t36-order-readback.json"
    historical = json.loads(found.read_bytes())["t35"]
    logs = ROOT/"build/pr-repair-tests/cod6-formation-approach-20261022/logs/latest.log"
    if not logs.is_file():
        return {"scope":"historical server summary, optional raw log missing", "report":pin(found)}
    data = logs.read_text()
    rows = re.findall(r"COD6 native formation stage=(\d+) slot=(\d+) error=([eE\d.+-]+) entityTicks=(\d+)",data)
    assert "All 44 required tests passed" in data and "'cod6_native_formation_walk:1'" in data
    assert len({(i,j) for i,j,_,_ in rows}) == len(rows)
    return {"log":pin(logs),"raw_per_slot_rows_here":len(rows),
            "historical_reported_samples":historical["historical_samples"], "report":pin(found),
            "scope":"historical paid nine-BLADE server checks only; local fixture client images and body yaw unavailable",
            "source":pin(ROOT/"src/main/java/com/dynasty/army/ArmyFormationAcceptanceGameTests.java"),
            "nearby_root_direction_or_equipment_contact_same_tick":False}


def main():
    manifest = NATIVE/"runtime-manifest.json"
    old = {file["path"]:file["sha256"] for tree in json.loads(manifest.read_bytes())["trees"] for file in tree["files"]}
    recent = json.loads((PREV/"bound-package-members.json").read_bytes())
    current = recent["reference_entries_sha256"]
    classes = {n:{"historical":old[n],"current_rebuild":current[n],"same_bytes":old[n]==current[n]}
               for n in current if n.endswith(("DynastyCharacterModel.class","DynastyCharacterRenderer.class",
                                              "ImperialSoldier$FormationGoal.class","ArmyRoster.class"))}
    assert len(classes)==4 and not any(r["same_bytes"] for r in classes.values())
    out = {"status":"NATIVE_COMPARATORS_BOUND_SCOPE_ONLY", "archive_manifest":pin(manifest),
           "runtime_class_comparison":classes, "matched_arm_geometry":active_guard_comparison(),
           "ordinary_group":formation_snapshot_controls(), "paid_server_only":old_paid_server_only(),
           "same_deployment_same_tick_native_contact_frames":0}
    (HERE/"native-guard-comparators.json").write_text(json.dumps(out,indent=2)+"\n")
    print([len(out["matched_arm_geometry"]),len(out["ordinary_group"]["snapshots"])],out["paid_server_only"]["scope"])


if __name__ == "__main__":
    main()
