"""Measure the corpse's visible contact from the bound LEAP clip without Java."""
from collections import defaultdict
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
ROOT = HERE.parents[4]
ACTOR = "banshan_jiazhou_shikuang"
LEAP = "animation." + ACTOR + ".leap"
SOLES = ("left_front_fist", "right_front_fist", "left_hind_foot", "right_hind_foot")
CHAINS = tuple(side + "_chain" + str(i) for side in ("left", "right") for i in range(3))
SELECTED = SOLES + CHAINS + ("coffin_shell",)
GROUND_EPSILON = 1/32


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pin(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": digest(path)}


def model_xyz(point):
    return np.round(point * [-1, 1, -1] / 16, 7).tolist()


def center_path(age):
    """Assume level endpoints and interpolation of sampled server positions."""
    def actual_integer(tick):
        step = min(20, max(0, tick-13)) / 20
        return np.array([0, 8*step*(1-step), 8*step])

    lower = int(age)
    step = age-lower
    return (1-step)*actual_integer(lower) + step*actual_integer(lower+1)


def read_inputs(base):
    source = ROOT / "src/main/java/com/dynasty/blueprint/elite"
    logic = (source/"RageCorpse.java").read_text()
    assert '"corpse_leap",14,20,50,' in logic and 'List.of(33)' in logic
    assert '(age-13)/20D' in logic and 'add(0,8*u*(1-u),0)' in logic
    assert logic.index("move(MoverType.SELF,delta);setDeltaMovement") < logic.index("attack.advance(now,this::impact)")
    assert 'position().distanceToSqr(landing())>.25' in logic
    assert 'isFaceSturdy(world,feet.below(),Direction.UP)' in logic
    assert '"leap"' in logic and 'level().getGameTime()-skillStart()+partial' in logic
    model_source = source/"client/RageCorpseRenderer.java"
    renderer = model_source.read_text()
    assert 'getBone("death_mud").ifPresent(b->b.setHidden(!e.isDeadOrDying()))' in renderer
    assert '"geo/blueprint/elite/"' in renderer and '"animations/blueprint/elite/"' in renderer

    prior_path = AUDIT/"resume-20261126/t36-elite-motion-samples.json"
    prior = json.loads(prior_path.read_text())
    exact = prior["actors"]["RageCorpse"]
    assert exact["motions"]["leap"]["server_callback_ages"] == [33]
    assert exact["historical_native"]["skill"] == 403
    assert all(digest(ROOT/p) == v for p,v in exact["source_sha256"].items())
    old_native = ROOT/exact["historical_native"]["contact_sheet"]
    assert digest(old_native) == exact["historical_native"]["contact_sheet_sha256"]
    workspace_files = [base["RES"]/p for p in exact["assets"]]
    rebuilt = base["REBUILD"]
    assert digest(rebuilt) == prior["jar"]["sha256"]
    with ZipFile(rebuilt) as jar:
        for resource in workspace_files:
            name = str(resource.relative_to(base["RES"]))
            assert digest(resource) == exact["assets"][name] == hashlib.sha256(jar.read(name)).hexdigest()
        source_entries = ("RageCorpse", "RageCorpse$1", "client/RageCorpseRenderer", "client/RageCorpseRenderer$1")
        classes = {name: hashlib.sha256(jar.read("com/dynasty/blueprint/elite/"+name+".class")).hexdigest()
                   for name in source_entries}
    return workspace_files, {
        "built_20261122_jar": pin(rebuilt),
        "source_bindings": [pin(source/"RageCorpse.java"), pin(model_source), pin(source/"EliteContent.java")],
        "built_class_entries": classes,
        "resources": [pin(p) for p in workspace_files],
        "historical_real_frame": {"skill": 403, "covers_current_leap": False, "source": pin(old_native)},
        "source_identity": pin(prior_path),
        "same_input_leap_native_sequences": 0,
    }


def scan(base, files):
    geo, anim = [next(p for p in files if p.name.endswith(suffix))
                 for suffix in (".geo.json", ".animation.json")]
    rig = json.loads(geo.read_bytes())["minecraft:geometry"][0]["bones"]
    clip = json.loads(anim.read_bytes())["animations"][LEAP]
    assert clip["animation_length"] == 4.2 and not clip.get("loop")
    bone_names = {n["name"] for n in rig}
    assert set(clip["bones"]) <= bone_names and set(SELECTED) <= bone_names
    assert all(not (set(cube) & {"inflate"}) for bone in rig for cube in bone.get("cubes", []))
    assert all(isinstance(v, list) for ch in clip["bones"].values() for track in ch.values()
               for v in (track.values() if isinstance(track, dict) else [track]))
    rows = []
    visible_lowest = {}
    for sampled_quarter_tick in range(108, 181):
        age = sampled_quarter_tick/4
        quads = base["r"].geometry(ACTOR, LEAP, age, geo_path=geo, animation_path=anim)
        parts = defaultdict(list)
        for points, _, name in quads:
            if name != "death_mud":
                parts[name].append(points)
        center = center_path(age)
        visible_lowest[age] = min((float(np.concatenate(faces)[:, 1].min()/16 + center[1]), name)
                                  for name, faces in parts.items())
        for name in SELECTED:
            vertices = np.unique(np.concatenate(parts[name]), axis=0)
            idx = int(vertices[:,1].argmin())
            local = np.array(model_xyz(vertices[idx]))
            world = center+local
            xz = vertices[:, (0,2)] / -16
            rows.append({"age": age, "bone": name, "center_y": round(float(center[1]),7),
                         "center_z": round(float(center[2]),7),
                         "minimum_local_y": float(local[1]), "flat_clearance": round(float(world[1]),7),
                         "lowest_x_offset": float(local[0]), "lowest_z_offset": float(local[2]),
                         "xmin_offset": round(float(xz[:,0].min()),7), "xmax_offset": round(float(xz[:,0].max()),7),
                         "zmin_offset": round(float(xz[:,1].min()),7), "zmax_offset": round(float(xz[:,1].max()),7)})
    return rows, visible_lowest


def summarize(rows, visible):
    by_name = {n: [r for r in rows if r["bone"] == n] for n in SELECTED}
    def floor_readout(n):
        samples = by_name[n]
        return {
            "at_callback": next(r for r in samples if r["age"] == 33),
            "first_within_two_model_pixels": next((r["age"] for r in samples
                                                   if abs(r["flat_clearance"]) <= 2/16), None),
            "first_within_ground_band": next((r["age"] for r in samples
                                              if abs(r["flat_clearance"]) <= GROUND_EPSILON), None),
            "minimum": min(samples, key=lambda r:r["flat_clearance"]),
            "below_floor_samples_past_callback": sum(r["flat_clearance"] < -GROUND_EPSILON
                                                     for r in samples if r["age"] >= 33),
        }
    def ledge(axis, sign):
        # Root cell remains fully supported. Neighbouring cells beyond the
        # boundary one half block from the root are one block lower.
        landing = [r for r in rows if r["age"] == 33 and r["bone"] in SOLES]
        reach = "max" if sign == 1 else "min"
        return {r["bone"]: {"entire_footprint_outside_root_centre_plateau":
            sign*r[axis+("min" if sign == 1 else "max")+"_offset"] > .5,
            "any_overhang": sign*r[axis+reach+"_offset"] > .5} for r in landing}

    minimum_age = min(visible, key=lambda age:visible[age][0])
    callback_foot_y = floor_readout(SOLES[0])["at_callback"]["minimum_local_y"]
    return {"flat_ground_band_blocks": GROUND_EPSILON,
            "limbs_and_shell": {n: floor_readout(n) for n in SELECTED},
            "minimum_visible_mesh": {"age": minimum_age, "clearance": round(visible[minimum_age][0],7),
                                     "bone": visible[minimum_age][1]},
            "callback_minimum_visible_mesh": {"age": 33, "clearance": round(visible[33][0],7),
                                              "bone": visible[33][1]},
            "root_delay_sensitivity_at_clip_33_blocks": {
                str(delay): round(float(center_path(33-delay)[1]) + callback_foot_y, 7)
                for delay in (0, .25, .5, 1, 2)
            },
            "ledge_diagnostic": {"inputs": "Half-plane edge 0.5 block from root, one-block drop, keyframe pose only",
                                 "drop_negative_x": ledge("x",-1), "drop_positive_x": ledge("x",1),
                                 "drop_negative_z": ledge("z",-1), "drop_positive_z": ledge("z",1)}}


def draw_contact_series(files):
    render_path = ROOT/"tools/art/secondary-cuboid/review_models.py"
    spec = importlib.util.spec_from_file_location("corpse_contact_renderer", render_path)
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    geo, animation, texture = files
    size = (318, 250)
    width, height = size
    panel = Image.new("RGB", (4*width, 2*(height+29)+69), (238, 235, 225))
    draw = ImageDraw.Draw(panel)
    draw.text((20, 13), "RAGE CORPSE / SKILL 402 / FLAT CONTACT", fill="#252827", font=renderer.font(25))
    draw.text((20, panel.height-24), "Software pose from runtime atlas and Cuboid geometry. "
              "Fixed scale, level floor and actor-centred camera.", fill="#454948", font=renderer.font(15))
    for i, age in enumerate((31, 32.75, 33, 34)):
        quads = renderer.geometry(ACTOR, LEAP, age, geo_path=geo, animation_path=animation)
        renderer.TEX = texture
        quads = [(points + [0, 16*center_path(age)[1], 0], uv, bone)
                 for points, uv, bone in quads if bone != "death_mud"]
        for view, (label, yaw) in enumerate((("Front", 0), ("Side", 90))):
            bounds = (np.array([-49, -5, -50]), np.array([49, 65, 50]))
            scale = min((width-64)/98, (height-70)/70)
            floor = round(height/2+30*scale)
            image = renderer.raster(quads, yaw, 0, size, frame_bounds=bounds)
            ImageDraw.Draw(image).line([(12, floor), (width-12, floor)], fill="#727a73", width=1)
            x, y = i*width, 50+view*(height+29)
            panel.paste(image, (x,y))
            draw.text((x+20, y+height), f"{label} | tick {age:g}", fill="#454948", font=renderer.font(17))
    path = HERE/"t36-corpse-leap-contact.png"
    panel.save(path)
    return pin(path)


def main():
    base = runpy.run_path(str(AUDIT/"resume-20261126/t36-boss-contact-probe.py"))
    workspace_files, sources = read_inputs(base)
    rows, visible = scan(base, workspace_files)
    assert len(rows) == 73*len(SELECTED)
    assert np.allclose(center_path(23), [0,2,4])
    assert np.allclose(center_path(33), [0,0,8])
    output = HERE/"t36-corpse-leap-contact.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = {
        "status": "AUTHORED_LEAP_GEOMETRY_AND_IDEAL_SERVER_PATH_ONLY", "sources": sources,
        "skill": 402, "callback_tick": 33, "sample_age": [27, 45, .25], "mesh_samples": len(rows),
        "assumptions": ["flat fixed floor, no obstruction, terrain destruction disabled",
                        "ideal 8-block path, piecewise linear between discrete root samples",
                        "no measured packet/interpolation delay or post-callback root drift",
                        "separate minimal edge shape measures overhang and leaves native support unresolved"],
        "analysis": summarize(rows, visible), "csv": pin(output), "contact_sheet": draw_contact_series(workspace_files),
        "production_geometry_and_animation_changed": False,
    }
    (HERE/"t36-corpse-leap-contact.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report["analysis"]["minimum_visible_mesh"], report["analysis"]["callback_minimum_visible_mesh"])


if __name__ == "__main__":
    main()
