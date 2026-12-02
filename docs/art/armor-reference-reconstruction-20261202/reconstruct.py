"""Rebuild traceable reference identities from immutable specialist receipts."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ART = HERE.parent
ROOT = HERE.parents[2]
BASE = ART / "armor-untouched-priority-20261120/combined-semantic-ledger.json"
OLD = ART / "armor-original-uv-20261120/origin-comparison.json"
PAIR = ART / "armor-pinned-pair-intake-20261129/slot-and-dedup-readback.json"
INTAKE = ART / "armor-open-face-intake-20261202/reference-readback.json"
REVIEW = ART / "armor-existing-group-applicability-20261129/reference-readback.json"
COORDINATOR = ROOT / "docs/cod4/audit-20261022/coordinator-armor-D54-actual-author-ACK-final-local-whole-20261112.json"


def read(path):
    return json.loads(path.read_text())


def sha(data):
    return sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def as_path(value):
    if not isinstance(value, str):
        return None
    path = Path(value)
    if path.is_absolute() and path.is_relative_to(ROOT):
        return path
    if path.parts[:2] in (("docs", "art"), ("docs", "cod4")):
        return ROOT / path
    return None


def file_records(row):
    expected = row.get("sha256")
    candidates = {}
    for field, value in row.items():
        path = as_path(value)
        if path is None or not path.suffix in (".json", ".md"):
            continue
        found = digest(path) if path.is_file() else None
        field_expected = row.get("prior_sha256") if field == "prior_ledger" else expected
        candidates[field] = {"path": str(path.relative_to(ROOT)), "sha256": found,
                             "matches_record_sha256": found == field_expected if found and field_expected else None}
    return candidates


def recover_bounded(proofs):
    if any(record["matches_record_sha256"] for record in proofs.values()):
        return []
    bridges = []
    for item in proofs.values():
        if item["sha256"] is None:
            continue
        path = ROOT / item["path"]
        for receipt in sorted(path.parent.glob("bounded-receipt*.json")):
            receipt_hash = digest(receipt)
            if receipt.stem.startswith("bounded-receipt-"):
                assert receipt_hash == receipt.stem.removeprefix("bounded-receipt-")
            data = read(receipt)
            members = data.get("inputs", data.get("files", {}))
            expected = members.get(path.name, members.get(item["path"]))
            if expected != item["sha256"]:
                continue
            bridges.append({"path":item["path"], "sha256":expected,
                           "bounded_receipt":str(receipt.relative_to(ROOT)), "bounded_receipt_sha256":receipt_hash})
    return bridges


def suites():
    release = ART / "armor-five-slot-provenance-20261126/release-worn-readback-20261128.json"
    slot = ART / "armor-five-slot-provenance-20261126/slot-provenance.json"
    history = read(release)
    scope = read(ART / "armor-vanilla-alignment-20261202/uv-mask-audit.json")["coverage"]
    fixed = {}
    for entry in read(OLD)["rows"]:
        path = entry["path"]
        current = digest(ROOT / path)
        initial = subprocess.check_output(["git", "show", f'{entry["earliest_asset_commit"]}:{path}'], cwd=ROOT)
        assert current == sha(initial) == entry["earliest_asset_sha256"] == history["atlas_sha256"][path]
        fixed[path] = {"current_sha256": current, "first_revision": entry["earliest_asset_commit"],
                       "first_revision_sha256": sha(initial), "released_readback_sha256": history["atlas_sha256"][path]}
    archive_receipts = [{"archive":row["archive"], "jar_sha256":row["jar_sha256"]}
                        for row in history["exports"]]
    icon_count = 0
    for row in read(slot)["rows"]:
        icon = row["icon"]
        assert digest(ROOT / icon["path"]) == icon["sha256"]
        icon_count += 1
    assert len(fixed) == 10 and icon_count == 20
    return {"checked_original_wear_atlases": fixed, "checked_inventory_art": icon_count,
            "archived_release_evidence_reused_without_reopening": archive_receipts,
            "raw_uv_findings_reused": {key: {"head":row["front_combined"]["visible"],
                  "upper_waist":sum(row["upper_side_overflow"].values())}
                  for key,row in scope.items() if key.startswith("dynasty:")}}


def registry():
    base = read(BASE)
    named = set(base["reviewed_case_keys"])
    forward = base["case_to_group"]
    reverse = {row["semantic_group"]:row for row in base["groups"]}
    assert len(named) == 654 and len(reverse) == 215
    assert set(forward.values()) <= reverse.keys()
    assert all(key in reverse[group]["cases"] for key,group in forward.items())
    records = {}
    sources = defaultdict(set)
    for group, row in reverse.items():
        explicit = [key for key in row["cases"] if forward.get(key) != group]
        assert not explicit, (group, explicit)
        for observation in row["observations"]:
            source = observation.get("source")
            if isinstance(source, str):
                sources[source].add(group)
        records[group] = {"ids":row["cases"], "observation_count":len(row["observations"]),
                          "observations_are_historical_only":True}
    followups = {}
    for key, row in base["case_scope_followups"].items():
        proofs = file_records(row)
        followups[key] = {"group":forward.get(key), "evidence":proofs,
            "bounded_receipt_bridges":recover_bounded(proofs),
            "expected_sha256":row.get("sha256"), "independent_gate_credit":False}
    pending = {}
    for row in base["pending_whole_families"]:
        key = row["primary_whole_key"]
        assert key not in pending
        proofs = file_records(row)
        pending[key] = {
            "existing_group":forward.get(key.split("/")[0]), "declared_slots":row.get("whole_slots"),
            "proofs":proofs, "bounded_receipt_bridges":recover_bounded(proofs), "remaining":row.get("pending", row.get("claim")),
            "exact_scoped_disposition": "pending",
        }
    accepted = base["local_independently_accepted_whole_families"]
    assert len(accepted) == 1
    root = accepted[0]
    final = read(COORDINATOR)
    assert root["Main_receipt"]["sha256"] == digest(COORDINATOR)
    assert root["whole_key"] == final["whole_key"] and final["new_local_independently_accepted_whole_family"] == 1
    return {
        "ledger_sha256":digest(BASE), "historic_groups":records, "historic_reviewed_ids":len(named),
        "mapped_ids":len(forward), "reviewed_ids_without_explicit_group":sorted(named-forward.keys()),
        "largest_group_ids":len(records["vanilla_outline_elemental_palette"]["ids"]),
        "legacy_sources": {name:sorted(groups) for name,groups in sorted(sources.items())},
        "followup":followups, "pending":pending,
        "local_independent_existing_credit": {"key":root["whole_key"], "sha256":digest(COORDINATOR),
                                              "five_suite_uv_gate_credit":0, "decision":final["decision"]},
        "formal_global_total":None, "exact_gap_to_1000":None
    }


if __name__ == "__main__":
    data = {"original_suites":suites(), "historical_registry":registry()}
    (HERE/"registry-reconstruction.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
