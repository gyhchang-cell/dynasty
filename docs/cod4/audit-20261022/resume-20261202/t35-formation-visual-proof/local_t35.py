"""Use frozen local T35 evidence without starting its original probes."""
import hashlib
import csv
import json
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
OLD_CONTACT = HERE.parent/"t35-nine-guard-contact"
sys.path.insert(0, str(OLD_CONTACT))
from guard_contact_geometry import ROOT, PREV, pin, prior


def json_file(path):
    return json.loads(path.read_bytes())


def write_csv(name, rows):
    path=HERE/name
    with path.open("w",newline="") as out:
        writer=csv.DictWriter(out,rows[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return pin(path)


def source_members():
    previous = json_file(PREV/"t35-guard-weapon-clearance.json")
    path = ROOT/previous["item_source"]["path"]
    entry_keys = {
        "living_renderer":"net/minecraft/client/renderer/entity/LivingEntityRenderer.java",
        "entity_dispatcher":"net/minecraft/client/renderer/entity/EntityRenderDispatcher.java",
        "walk_state":"net/minecraft/world/entity/WalkAnimationState.java",
        "math":"net/minecraft/util/Mth.java",
        "shield_model":"net/minecraft/client/model/ShieldModel.java",
        "shield_renderer":"net/minecraft/client/renderer/BlockEntityWithoutLevelRenderer.java",
    }
    with ZipFile(path) as source:
        raw = {k:source.read(key) for k,key in entry_keys.items()}
    text = {k:v.decode() for k,v in raw.items()}
    limbs = text["walk_state"]
    assert "this.f_267406_ = this.f_267371_" in limbs
    assert "this.f_267358_ - this.f_267371_ * (1.0F -" in limbs
    assert "return Mth.m_14179_(p_268054_, this.f_267406_, this.f_267371_)" in limbs
    assert "m_14189_(p_115310_, p_115308_.f_20884_, p_115308_.f_20883_)" in text["living_renderer"]
    assert "180.0F - p_115320_" in text["living_renderer"]
    assert "return p_14191_ + p_14190_ * m_14177_(p_14192_ - p_14191_)" in text["math"]
    assert "Items.f_42740_" in text["shield_renderer"]
    return {"archive":previous["item_source"],"entries_sha256":{
        key:hashlib.sha256(raw[k]).hexdigest() for k,key in entry_keys.items()}}
