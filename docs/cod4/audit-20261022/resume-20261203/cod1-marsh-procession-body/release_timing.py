"""Decode the released hasher-pinned skill constructors and compare historical phase fields."""

import json
import sys
from zipfile import ZipFile

from pathlib import Path

from evidence import HERE, OWNER, ROOT, RELEASE, REBUILD, digest, read, reference

sys.path.insert(0, str(ROOT / "tools/cod4/program-release-regression"))
from release_program import CompiledClass, read_decoder
from run_fixture import PARSER


MEMBER = OWNER + "/ArmySkills.class"


def integer(row):
    opcode = int(row["op"].removeprefix("op_"), 16)
    if opcode in range(2, 9):
        return opcode - 3
    assert opcode in (0x10, 0x11), row
    return int.from_bytes(bytes.fromhex(row["operands_hex"]), "big", signed=True)


def decode(data, declared):
    binary = CompiledClass.read(read_decoder(PARSER), data)
    init, = (m for m in binary.scope["methods"] if m["name"] == "<clinit>")
    rows = init["instructions"]
    specs = {}
    for i, row in enumerate(rows):
        key = row.get("constant")
        if key not in declared or row["op"] not in ("ldc", "ldc_w"):
            continue
        j = next(n for n in range(i + 1, len(rows)) if rows[n]["op"] == "invokestatic")
        assert rows[j]["constant"].startswith(OWNER + "/ArmySkills / skill / ")
        start = next(n for n in range(i + 5, j) if rows[n]["op"] == "op_bc")
        assert rows[start]["operands_hex"] == "0a"
        impacts = []
        for part in range(start + 1, j, 4):
            dup, index, value, store = rows[part:part + 4]
            assert dup["op"] == "dup" and integer(index) == len(impacts) and store["op"] == "op_4f"
            impacts.append(integer(value))
        assert integer(rows[start - 1]) == len(impacts)
        windup, active, recovery = [integer(r) for r in rows[i + 1:i + 4]]
        specs[key] = {"id": integer(rows[i - 1]), "bytecode_offset": row["offset"], "windup": windup,
                      "active": active, "recovery": recovery, "impact_ticks": impacts}
    assert set(specs) == set(declared)
    return specs


def archived_input(path):
    for tree in read(path)["trees"]:
        for row in tree["entries"]:
            if row["path"] != MEMBER:
                continue
            member = Path(tree["runtime"]) / MEMBER
            if not member.is_relative_to(ROOT) or not member.is_file():
                return row["sha256"], None
            assert digest(member.read_bytes()) == row["sha256"]
            return row["sha256"], member
    raise ValueError(f"Archived runtime did not list {MEMBER} in {path}")


def phase_at(epoch, spec):
    windup = spec["windup"]
    recovery_start = windup + spec["active"]
    if epoch < 0 or epoch >= recovery_start + spec["recovery"]:
        return "IDLE"
    if epoch < windup:
        return "WINDUP"
    return "ACTIVE" if epoch < recovery_start else "RECOVERY"


def main():
    input_path = HERE / "evidence.json"
    inputs = read(input_path)
    declared = {case["key"]: {"id": int(skill), **case}
                for ids in inputs["skills"].values() for skill, case in ids.items()}
    with ZipFile(RELEASE) as release, ZipFile(REBUILD) as rebuilt:
        data = release.read(MEMBER)
        assert data == rebuilt.read(MEMBER)
        specs = decode(data, declared)
        for key, actual in specs.items():
            assert all(actual[field] == declared[key][field]
                       for field in ("id", "windup", "active", "recovery", "impact_ticks"))
    by_id = {row["id"]: row for row in specs.values()}
    comparisons, runs = [], {}
    for title, run in inputs["dual_archives"].items():
        runtime_path = ROOT / run["runtime"]["path"]
        old_digest, old_class = archived_input(runtime_path)
        old_specs = decode(old_class.read_bytes(), declared) if old_class else {}
        shape_fields = ("id", "windup", "active", "recovery", "impact_ticks")
        changed = [key for key in old_specs if any(old_specs[key][k] != specs[key][k] for k in shape_fields)]
        runs[title] = {"older_skill_class_sha256": old_digest, "older_retained_class": reference(old_class) if old_class else None,
                       "release_same_class_bytes": old_digest == digest(data), "skill_contract_differences": changed,
                       "checked_contracts": len(old_specs)}
        for frame in run["stages"]:
            if not frame["skill"] or frame["host_phase"] == frame["peer_phase"]:
                continue
            spec = by_id[frame["skill"]]
            key = inputs["skills"][frame["actor"]][str(frame["skill"])]["key"]
            comparisons.append({
                "archive": title, "actor": frame["actor"], "stage": frame["stage"], "uuid": frame["uuid"],
                "clip": frame["clip"], "skill": frame["skill"], "host": frame["host"], "peer": frame["peer"],
                "host_age": frame["host_age"], "host_phase": frame["host_phase"],
                "peer_age": frame["peer_age"], "peer_phase": frame["peer_phase"],
                "current_age_projection": phase_at(frame["host_age"], spec),
                "archived_class_age_projection": phase_at(frame["host_age"], old_specs[key]) if key in old_specs else None,
                "current_age_from_first_impact": frame["host_age"] - spec["impact_ticks"][0],
            })
    print(json.dumps({
        "scope": "Current packed skill constants and documented clock mapping. A different historical phase field is not evidence of a different visual clip, a particular packet delay, or an actual hit.",
        "inputs": reference(input_path), "bytecode": {"member": MEMBER, "sha256": digest(data)},
        "current_skills": specs, "older_runtime": runs, "phase_disagreements": comparisons,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
