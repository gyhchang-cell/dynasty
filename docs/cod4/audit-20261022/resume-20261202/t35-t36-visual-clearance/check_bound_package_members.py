"""Carry the offline checks only across byte-identical asset and class entries."""
import hashlib
from io import BytesIO
import json
from zipfile import ZipFile

from check_t36_corpse_contact import AUDIT, HERE, ROOT, pin

MEMBER = "overrides/mods/dynasty-1.4.0.jar"
RELEASE = "dist/dynasty-1.4.0-modrinth.mrpack"
PRIVATE = AUDIT/"resume-20261122/t45-v43-private-pack.json"
SOURCE_RECORD = AUDIT/"resume-20261129/turn-geometry/t35-guard-turn-geometry.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    t35 = json.loads(SOURCE_RECORD.read_bytes())["input"]
    corpse = json.loads((HERE/"t36-corpse-leap-contact.json").read_bytes())["sources"]
    assassin = json.loads((HERE/"t36-ink-field-contact.json").read_bytes())
    private = json.loads(PRIVATE.read_bytes())["package"]
    baseline = {"path": t35["path"], "sha256": t35["sha256"]}
    assert baseline == corpse["built_20261122_jar"] == assassin["rebuild"]
    prefix = "com/dynasty/blueprint/elite/"
    sections = {
        "T35_pose_and_movement": sorted(t35["classes"]),
        "T36_corpse": sorted([str((ROOT/p["path"]).relative_to(ROOT/"src/main/resources"))
                             for p in corpse["resources"]] +
                            [prefix+c+".class" for c in corpse["built_class_entries"]]),
        "T36_ink_field": sorted([*assassin["clip_resources_sha256"],
            prefix+"InkAssassin.class", prefix+"InkAssassin$1.class",
            prefix+"client/InkAssassinRenderer.class", prefix+"client/InkAssassinRenderer$1.class",
            "com/dynasty/blueprint/combat/CombatGeometry.class"]),
    }
    with ZipFile(ROOT/baseline["path"]) as jar:
        hashes = {n: sha(jar.read(n)) for entries in sections.values() for n in entries}
    assert all(hashes[n] == h for n, h in t35["classes"].items())
    comparisons = {}
    for label, name in (("local_release", RELEASE), ("private_candidate", private["path"])):
        path = ROOT/name
        record = pin(path)
        if label == "private_candidate":
            assert record == private
        with ZipFile(path) as outer:
            raw = outer.read(MEMBER)
        jar_sha = sha(raw)
        with ZipFile(BytesIO(raw)) as jar:
            selected = set(jar.namelist()) & hashes.keys()
            actual = {n: sha(jar.read(n)) for n in sorted(selected)}
        del raw
        comparisons[label] = {
            "archive": record, "embedded_jar": {"path": MEMBER, "sha256": jar_sha},
            "sections": {
                k: {"matched_count": sum(hashes[n] == actual.get(n) for n in names),
                    "changed_or_missing": {n: actual.get(n) for n in names if hashes[n] != actual.get(n)}}
                for k,names in sections.items()
            },
        }
    report = {"status": "ENTRY_PARITY_CHECK_ONLY", "baseline": baseline, "reference_entries_sha256": hashes,
              "release_and_candidate": comparisons}
    (HERE/"bound-package-members.json").write_text(json.dumps(report, indent=2)+"\n")
    for name, comparison in comparisons.items():
        print(name, comparison["sections"])


if __name__ == "__main__":
    main()
