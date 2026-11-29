"""Verify scoped Geo renderer bindings and visible bone branches offline."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE.parent.parent / "resume-20261126/t36-boss-contact-probe.py"))
ROOT = BASE["ROOT"]
ASSETS = ROOT / "src/main/resources/assets/dynasty"
JAVA = ROOT / "src/main/java/com/dynasty/blueprint/elite"
ELITE = "blueprint/elite"
ACTORS = {
    "fubo_xunhai_yecha": ("TideYashaRenderer", "TideYasha", "TIDE_YASHA"),
    "mojia_jueying_cike": ("InkAssassinRenderer", "InkAssassin", "INK_ASSASSIN"),
    "liefeng_jindiao_yushi": ("GoldenEagleRenderer", "GoldenEagle", "GOLDEN_EAGLE"),
    "gudu_tianzhunv": ("SpiderWomanRenderer", "SpiderWoman", "SPIDER_WOMAN"),
    "tianzhu_brood": ("SpiderWomanRenderer", "SpiderBrood", "SPIDER_BROOD"),
    "assassin_finite_ink_cloud": ("InkAssassinRenderer", "InkCloud", "INK_CLOUD"),
}


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def assets(release, rebuild):
    out, input_seals, code_seals = {}, {}, {}
    for name, (renderer, entity, registration) in ACTORS.items():
        model_source = JAVA / f"client/{renderer}.java"
        code = model_source.read_text()
        assert f".{registration}.get()," in code, registration
        assert f"getModelResource({entity} e)" in code and f"{entity}.ID" in code
        assert f'ID="{name}"' in (JAVA / f"{entity}.java").read_text()
        texture = {"SpiderBrood": "gudu_tianzhunv", "InkCloud": "mojia_jueying_cike"}.get(entity, name)
        paths = (f"geo/{ELITE}/{name}.geo.json", f"animations/{ELITE}/{name}.animation.json",
                 f"textures/entity/{ELITE}/{texture}.png")
        data = []
        for path in paths:
            key = f"assets/dynasty/{path}"
            buf = release.read(key)
            assert buf == rebuild.read(key) == (ASSETS / path).read_bytes(), key
            input_seals[key] = sha(buf)
            data.append(buf)
        code_paths = (f"{entity}.class", *(p.removeprefix("com/dynasty/blueprint/elite/")
                      for p in release.namelist() if p.startswith(f"com/dynasty/blueprint/elite/client/{renderer}")
                      and p.endswith(".class")))
        for path in code_paths:
            key = f"com/dynasty/blueprint/elite/{path}"
            blob = release.read(key)
            assert blob == rebuild.read(key), key
            code_seals[key] = sha(blob)
        bones = json.loads(data[0])["minecraft:geometry"][0]["bones"]
        animations = json.loads(data[1])["animations"]
        out[name] = (bones, animations)
    return out, input_seals, code_seals


def actual_render_markers():
    expectations = {
        JAVA / "client/TideYashaRenderer.java": (
            "age>=9&&age<30", "b.setChildrenHidden(submerged)", 'getBone("reef_shell")', 'getBone("planted_trident")'),
        JAVA / "client/InkAssassinRenderer.java": ("b.setChildrenHidden(e.concealed())", 'getBone("death_wash")',
                                                  "b.setHidden(!e.isWaiting())"),
        JAVA / "InkAssassin.java": ("age>=1&&age<80", "setInvisible(false)"),
        JAVA / "client/GoldenEagleRenderer.java": ('getBone("drawn_arrow")', "e.skillId()!=441", "e.skillStart()>=30"),
        JAVA / "client/SpiderWomanRenderer.java": ("(float)Math.PI:0", 'name.equals("egg")==e.hatched()',
                                                   "b.setChildrenHidden(hidden)"),
        JAVA / "SpiderBrood.java": ("if(age>=60)", "entityData.set(HATCHED,true)"),
        JAVA / "SpiderWoman.java": ("set(CEILING,false)", "onGround()"),
    }
    for path, markers in expectations.items():
        assert all(marker in path.read_text() for marker in markers), path
    return {str(path.relative_to(ROOT)): BASE["file_sha"](path) for path in expectations}


def cubes_visible(bones, hidden=(), children_hidden=()):
    by_name = {b["name"]: b for b in bones}
    assert set(hidden) | set(children_hidden) <= set(by_name)
    counts = {}
    for bone in bones:
        if bone["name"] in hidden:
            continue
        parent = bone.get("parent")
        while parent and parent not in children_hidden:
            parent = by_name[parent].get("parent")
        if parent is None and bone.get("cubes"):
            counts[bone["name"]] = len(bone["cubes"])
    return counts


def scoped_masks(loaded):
    out = []
    def run(name, condition, hide=(), prune=(), yes=(), no=()):
        bones, _ = loaded[name]
        visible = cubes_visible(bones, hide, prune)
        assert set(yes) <= set(visible) and not (set(no) & set(visible)), (name, condition)
        out.append({"model": name, "condition": condition, "visible_bone_cubes": visible,
                    "visible_cube_count": sum(visible.values())})
        return visible
    yasha = "fubo_xunhai_yecha"
    death_only = ("planted_trident", "reef_shell")
    run(yasha, "alive_before_dive_8", death_only, ("reef_shell",), yes=("trident",), no=death_only)
    assert not run(yasha, "submerged_9_through_29", ("root", *death_only), ("root", "reef_shell"))
    run(yasha, "alive_at_30_or_after_cancellation", death_only, ("reef_shell",), yes=("trident",), no=death_only)
    run(yasha, "death", ("trident",), yes=death_only, no=("trident",))
    assassin = "mojia_jueying_cike"
    assert not run(assassin, "stealth_1_through_79", ("root", "death_wash"), ("root",))
    run(assassin, "stealth_80_or_cancel", ("death_wash",), no=("death_wash",))
    run(assassin, "death_revealed", yes=("death_wash",))
    ink = "assassin_finite_ink_cloud"
    run(ink, "wait_before_cloud_active", yes=("root",))
    assert not run(ink, "ink_cloud_active_pellet_hidden", ("root",))
    eagle = "liefeng_jindiao_yushi"
    run(eagle, "rain_before_30", yes=("drawn_arrow",))
    run(eagle, "rain_30_or_canceled_or_death", ("drawn_arrow",), no=("drawn_arrow",))
    brood = "tianzhu_brood"
    egg = run(brood, "before_hatch_60", ("spider",), ("spider",), yes=("egg",), no=("spider",))
    hatched = run(brood, "after_hatch_60", ("egg",), ("egg",), yes=("spider", "left_leg0"), no=("egg",))
    assert len(egg) == 1 and len(hatched) == 9
    return out


def spider_turn(loaded):
    name = "gudu_tianzhunv"
    bones, animations = loaded[name]
    root, = [b for b in bones if b.get("parent") is None]
    assert root["name"] == "root" and root["pivot"] == [0, 16, 0]
    assert all(not ({"position", "rotation"} & v["bones"].get("root", {}).keys())
               for v in animations.values())
    result = []
    for action, frames in (("idle", [0]), ("acid", [0, 12, 24]), ("drop", [10, 11, 12, 13, 14])):
        for tick in frames:
            clip = f"animation.{name}.{action}"
            mesh = np.concatenate([verts for verts, _, _ in BASE["r"].geometry(
                name, clip, tick, geo_path=ASSETS / f"geo/{ELITE}/{name}.geo.json",
                animation_path=ASSETS / f"animations/{ELITE}/{name}.animation.json")]) / 16
            low = float(mesh[:, 1].min())
            high = float(mesh[:, 1].max())
            result.append({"clip": action, "tick_input": tick, "local_ground_mesh_y_span": [low, high],
                           "local_ceiling_mesh_y_span": [2-high, 2-low]})
    return result


def renderer_bytecode():
    jar = ROOT / "build/altar-visual-update/mods/geckolib-forge-1.20.1-4.8.4.jar"
    name = "software.bernie.geckolib.renderer.GeoRenderer"
    tools = Path("/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home/bin")
    text = subprocess.check_output([tools / "javap", "-p", "-c", "-classpath", jar, name], text=True)
    for method, marker in (("renderCubesOfBone", "GeoBone.isHidden"),
                           ("renderChildBones", "GeoBone.isHidingChildren")):
        block, = [b for b in text.split("\n\n") if f"void {method}(" in b]
        assert marker in block and "7: return" in block, method
    with ZipFile(jar) as package:
        entry = name.replace(".", "/") + ".class"
        return {"path": str(jar.relative_to(ROOT)), "sha256": BASE["file_sha"](jar),
                "renderer_entry": entry, "renderer_sha256": sha(package.read(entry))}


def main():
    with (ZipFile(ROOT / "dist/dynasty-1.4.0-modrinth.mrpack") as wrapper,
          ZipFile(io.BytesIO(wrapper.read("overrides/mods/dynasty-1.4.0.jar"))) as released,
          ZipFile(BASE["REBUILD"]) as rebuilt):
        loaded, resources, classes = assets(released, rebuilt)
    output = {"status": "LOCAL_BINDINGS_BONE_MASKS_AND_SPIDER_PIVOT_ONLY",
              "source_anchors": actual_render_markers(), "local_geckolib_visibility_bytecode": renderer_bytecode(),
              "matching_release_resource_entries": resources,
              "matching_release_class_entries": classes, "masks": scoped_masks(loaded),
              "ceiling_rotation": spider_turn(loaded),
              "native_note": "v35 shows 391 wave, 412 field, 441 rain and 373 eggs in a controlled scene. The concealment, ceiling drop and brood transition require their own observations; synchronized action start was not archived per frame."}
    (HERE / "elite-visibility-bindings.json").write_text(json.dumps(output, indent=2) + "\n")
    print(len(resources), "resource entries,", len(classes), "class entries,", len(output["masks"]), "local mask conditions")


if __name__ == "__main__":
    main()
