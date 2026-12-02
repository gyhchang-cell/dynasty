"""Verify a repeat whole-source across two archived studies and prior acceptance boundary."""
from hashlib import sha1
import json

from reconstruct import ART, BASE, HERE, ROOT, digest, read


def main():
    first = ART / "armor-ashen-whole-20261112"
    second = ART / "armor-ashen-whole-20261114"
    first_pin = read(first / "provenance.json")["commit"]
    second_pin = read(second / "provenance.json")["commit"]
    assert first_pin == second_pin
    original = read(first / "verified-source-entries.json")
    these = read(second / "source-index.json")
    common = {}
    for entry in these:
        path = entry["path"]
        if path not in original:
            continue
        earlier, later = first / "source" / path, second / "source" / path
        raw = later.read_bytes()
        assert earlier.read_bytes() == raw
        assert digest(later) == original[path] == entry["sha256"]
        git_blob = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        assert git_blob == entry["git_blob"]
        common[path] = {"first":str(earlier.relative_to(ROOT)), "second":str(later.relative_to(ROOT)),
                        "sha256":entry["sha256"], "git_blob":git_blob}
    assert sum(name.endswith(".png") for name in common)==5
    assert "src/main/java/com/rekindled/embers/model/AshenArmorModel.java" in common
    base=read(BASE)
    compatible=read(ART/"armor-existing-group-applicability-20261129/reference-readback.json")
    check = ART/"armor-vanilla-alignment-20261202/candidate-disposition.json"
    candidate = read(check)
    due = {"readiness_from_linked_receipts": compatible["deduplicated_groups"],
           "unique_compatible_historical_groups":len(compatible["deduplicated_groups"]),
           "formal_gate_credit_from_compatible_historical_groups":0,
           "scoped_independent_candidate":candidate["shadow"]["key"],
           "pending":candidate["shadow"]["pending"], "candidate_receipt_sha256":digest(check)}
    arctic = ART/"armor-arctic-binary-followup-20261114/D86-unchanged-native-image-comparison.json"
    arctic_result = read(arctic)
    assert arctic_result["same_design"] and arctic_result["new_design_credit"] == 0
    assert arctic_result["old_D86_full_receipt_invalidated_by_provenance_overwrite"]
    registry={row["primary_whole_key"] for row in base["pending_whole_families"]}
    pair=["embers:ashen","embers:ashen_armor/no_attached_gems"]
    assert set(pair)<=registry
    output={"embers_ashen":{"keys":pair,"canonical_candidate_id":pair[1],"same_commit":first_pin,
                            "matching_members":common,"canonical_whole_candidates":1,"formal_credit":0},
            "arctic_followup": {"path":str(arctic.relative_to(ROOT)), "sha256":digest(arctic),
                               "existing_group":base["case_to_group"]["twilightforest:arctic"],
                               "same_design":True, "old_full_receipt_invalidated":True, "formal_credit":0},
            "directly_reusable_historical_subset":due}
    (HERE/"overlap-resolution.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
