"""Read-only variant acquisition audit; never loads a world or grants progress.

Base-item objectives are reported as candidates, never as NBT receipt proof.
The generated-list reader is deliberately limited to this repository's SNBT.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/art"))
from quest_snbt import inline_fields, list_compounds, object_id

TARGETS = {
    "crab_soldier_shell_charm": ("dynasty:scale_plate", {"DynastyInfusion": {"version": 1, "slot0": "crab_shell"}}),
    "gray_wolf_fang_charm": ("dynasty:tiger_claw", {"DynastyInfusion": {"version": 1, "slot0": "wolf_fang"}}),
    "warm_wine": ("dynasty:marching_wine", {"cod4WarmWine": True}),
    "poison_smoke_bomb": ("minecraft:lingering_potion", {"Potion": "minecraft:poison", "cod4PoisonSmoke": True}),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def contains(actual, required):
    if isinstance(required, dict):
        return isinstance(actual, dict) and all(k in actual and contains(actual[k], v) for k, v in required.items())
    # Python considers True == 1; NBT identity must not silently inherit that rule.
    return type(actual) is type(required) and actual == required


def classify_objective(task, base):
    fields = inline_fields(task)
    kind = json.loads(fields["type"]).removeprefix("ftbquests:")
    if kind == "advancement":
        if json.loads(fields["advancement"]) == "dynasty:cod4_obtain_" + base.split(":")[1]:
            return "BASE_ID_ONLY_NOT_VARIANT_RECEIPT"
    elif kind == "item":
        stack = fields["item"]
        item = inline_fields(stack) if stack.startswith("{") else {"id": stack}
        if json.loads(item["id"]) == base:
            if "tag" in item:
                return "TAGGED_STACK_REQUIRES_NBT_AND_MATCH_MODE_REVIEW"
            return "BASE_ID_ONLY_NOT_VARIANT_RECEIPT"
    return None


def audit(root=ROOT):
    inputs, quests, duplicates = {}, {}, []

    def read(path):
        raw = path.read_bytes()
        inputs[str(path.relative_to(root))] = digest(raw)
        return raw

    for path in sorted((root / "modpack/config/ftbquests/quests/chapters").glob("*.snbt")):
        text = read(path).decode()
        for block in list_compounds(text, "quests"):
            qid = object_id(block)
            if qid is None:
                raise ValueError(f"Quest without ID in {path}")
            qid = qid.lower()
            if qid in quests:
                duplicates.append(qid)
            inner = "\n".join(line[2:] if line.startswith("\t\t") else line for line in block.splitlines())
            dep = re.search(r'^\tdependencies:\s*\[([^\]]*)\]', inner, re.M)
            quests[qid] = dict(
                id=qid, source=str(path.relative_to(root)),
                line=text.count("\n", 0, text.index(block)) + 1,
                dependencies=re.findall(r'"([0-9a-fA-F]{16})"', dep[1]) if dep else [],
                tasks=list_compounds(inner, "tasks"),
                rewards_sha256=digest("\n".join(list_compounds(inner, "rewards")).encode()),
            )
    if not quests or duplicates:
        raise ValueError(f"Empty or duplicate quest graph: {duplicates}")

    jar_path = root / "modpack/mods/dynasty-1.4.0.jar"
    rows = []
    with zipfile.ZipFile(jar_path) as jar:
        for name, (base, required) in TARGETS.items():
            recipe_path = root / f"src/main/resources/data/dynasty/recipes/cod4/{name}.json"
            raw = read(recipe_path)
            recipe = json.loads(raw)
            result = recipe["result"]
            valid_identity = result["item"] == base and contains(result.get("nbt"), required)
            member = f"data/dynasty/recipes/cod4/{name}.json"
            try:
                deployed = jar.read(member)
                deployed_recipe = json.loads(deployed)
            except KeyError:
                deployed, deployed_recipe = None, None
            candidates = []
            for quest in quests.values():
                matches = []
                for task in quest["tasks"]:
                    classification = classify_objective(task, base)
                    if classification:
                        matches.append({"raw": task, "classification": classification})
                if matches:
                    candidates.append({**{k: v for k, v in quest.items() if k != "tasks"}, "matching_tasks": matches})
            rows.append(dict(
                recipe=name, base_item=base, required_functional_identity=required,
                recipe_identity_valid=valid_identity, ingredients=recipe.get("ingredients"),
                output_count=result.get("count", 1), source_recipe_sha256=digest(raw),
                installed_recipe_sha256=digest(deployed) if deployed is not None else None,
                installed_recipe_bytes_equal=raw == deployed,
                installed_recipe_structure_equal=recipe == deployed_recipe,
                base_objective_candidates=candidates,
                receipt_status="NATIVE_PAID_VARIANT_RECEIPT_NOT_VERIFIED",
            ))
        class_presence = {name: f"com/dynasty/{name}.class" in jar.namelist()
                          for name in ["LegacyItemMappings", "LegacyPlayerProgression", "expansion/ContentProgress"]}
    with jar_path.open("rb") as stream:
        jar_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(
        scope="Four existing NBT outputs; source/current runtime-resource binding and base-objective inventory",
        quest_count=len(quests), rows=rows, inputs_sha256=inputs,
        installed_jar_sha256=jar_sha256, installed_class_presence_only=class_presence,
        runtime_class_behavior_verified=False,
        limitations=[
            "Generated-list structural reader; not a general SNBT/NBT matcher or FTB runtime execution.",
            "Candidate objectives, recipe equality and class presence do not prove paid crafting or player ownership.",
            "Infusion variants can legally occupy other slots; exact recipe output is not all equivalent valid infusion states.",
            "Poison smoke acquisition is distinct from projectile/cloud admission, effect application and combat success.",
            "No new reference credit, production changes, quest/reward edits, world access or task deletion.",
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT):
        parser.error("Output must remain inside the Dynasty project")
    if output.exists():
        parser.error("Refusing to replace a historical audit; use a new output path")
    report = audit()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "quests": report["quest_count"],
                      "variants": [{"recipe": r["recipe"], "identity": r["recipe_identity_valid"],
                                    "installed_equal": r["installed_recipe_structure_equal"],
                                    "base_candidates": len(r["base_objective_candidates"])} for r in report["rows"]]}, ensure_ascii=False))
    return 0 if all(r["recipe_identity_valid"] and r["installed_recipe_structure_equal"] for r in report["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
