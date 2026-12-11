"""Check the retained Tianyun downloads and their current FTB update without running Forge."""

from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/art"))
from package_quest_chapters import saved_objectives
from verify_release_core import HANDLERS, check_artifact, release_properties


AUDIT = ROOT / "docs/cod4/audit-20261022"
LEGACY_RECEIPT = AUDIT / "resume-20261204/cod4-release-gate-and-first-receipts.json"
ALTAR_RECEIPT = AUDIT / "resume-20261209/old-altar-and-party-entry.json"
STAGING_CORE = ROOT / "modpack/mods/dynasty-1.4.0.jar"
EMBEDDED_CORE = "overrides/mods/dynasty-1.4.0.jar"
JADE = b"dynasty:tianming_jade"


def identity(path):
    with path.open("rb") as stream:
        return {"path": str(path.relative_to(ROOT)), "sha256": file_digest(stream, "sha256").hexdigest()}


def bound(record):
    path = ROOT / record["path"]
    if identity(path) != record:
        raise ValueError(f"Evidence input changed: {path}")
    return path


def member_hashes(archive, members):
    return {name: sha256(archive.read(name)).hexdigest() for name in sorted(members)}


def compare_pack(path, properties, expected_members, objectives):
    issues, digest = check_artifact(path, properties)
    if issues:
        raise ValueError(f"{path.name}: {issues}")
    with ZipFile(path) as pack, pack.open(EMBEDDED_CORE) as stream, ZipFile(stream) as core:
        if member_hashes(core, expected_members) != expected_members:
            raise ValueError(f"{path.name}: migration or first-kill bytes differ")
        for chapter, saved in objectives.items():
            if saved_objectives(pack.read("overrides/" + chapter)) != saved:
                raise ValueError(f"{path.name}: saved FTB state differs in {chapter}")
        # The earlier full-provider audit is separate. These are exact-ID occurrences
        # in Dynasty's JSON resources in the two newer delivery cores.
        jade_occurrences = sorted(
            name for name in core.namelist()
            if name.startswith("data/") and name.endswith(".json") and JADE in core.read(name)
        )
    return {
        "artifact": identity(path),
        "sha256_of_embedded_core": digest,
        "release_core_check": "passed",
        "matching_chapters": len(objectives),
        "matching_quest_ids_and_objectives_and_rewards": sum(map(len, objectives.values())),
        "jade_id_occurrences_in_core_data_json": jade_occurrences,
    }


def audit():
    legacy = json.loads(LEGACY_RECEIPT.read_bytes())
    altar = json.loads(ALTAR_RECEIPT.read_bytes())
    reference = bound(legacy["accepted_core"])
    book = bound(altar["book"])
    properties = release_properties(ROOT)
    fields = {owner + ".class" for owner in HANDLERS} | {
        "com/dynasty/DynastyBossCombat.class",
        "com/dynasty/DynastyBossCombat$FirstKill.class",
    }
    with ZipFile(reference) as prior, ZipFile(book) as update:
        expected = member_hashes(prior, fields)
        objectives = {name: saved_objectives(update.read(name)) for name in update.namelist()}
    results = [compare_pack(bound(row), properties, expected, objectives) for row in altar["tianyun_packs"]]
    staging_issues, staging_digest = check_artifact(STAGING_CORE, properties)
    return {
        "runtime_reference_receipt": identity(LEGACY_RECEIPT),
        "book_reference_receipt": identity(ALTAR_RECEIPT),
        "reviewed_core_member_sha256": expected,
        "carriers": results,
        "staging_core": {"artifact": identity(STAGING_CORE), "core_sha256": staging_digest, "issues": staging_issues},
        "coverage": "Packed handlers and byte equality. FTB comparison covers existing saved objectives and rewards.",
        "open": ["Real old-save login, two distinct original UUIDs, Clone, reopen, and one-time first-kill reward.",
                 "Survival acquisition of tianming_jade on the current altar."],
        "native_run_count": 0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
