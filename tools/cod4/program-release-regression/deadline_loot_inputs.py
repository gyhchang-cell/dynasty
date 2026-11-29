"""Byte-address the local install, three release carriers, and cached Forge classes."""

from hashlib import sha256
from io import BytesIO
import json
from collections import Counter
from zipfile import ZipFile

from release_program import CompiledClass, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, file_hash, pin
from verify_sweep_guard_merge import SRG


RELEASES = AUDIT / "resume-20261126/program-distribution-mercury-immune-heavy-readback.json"
SHARED = ROOT / "modpack/mods/dynasty-1.4.0.jar"
SHARED_SHA = "6a840692615affc65303007ded896eece215f0326575d7f91b39fceaa25e854f"
RELEASE_SHA = "eb9faca14934773092fe506c4c5471bd6f407944f60eec50044d6388d29d8e85"
FORGE_SHA = "0040e7adc08e31da5c07b9c5e264a2847881c6a896a002616674adea868566d6"


def body_hash(data):
    return sha256(data).hexdigest()


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def checked(path, sha):
    expect(file_hash(path) == sha, f"Input SHA-256 drift: {path}")
    return path


def members(archive, names):
    counts = Counter(archive.namelist())
    for name in names:
        expect(counts[name + ".class"] == 1, f"Ambiguous or missing class: {name}")
    return {name: archive.read(name + ".class") for name in sorted(names)}


def inputs(dynasty, native):
    decoder = read_decoder(PARSER)
    records = []
    canonical = None
    for expected in json.loads(RELEASES.read_text())["current_local_release_files"]:
        path = checked(ROOT / expected["path"], expected["sha256"])
        with ZipFile(path) as pack:
            entry = expected["nested_jar"]["path"]
            expect(pack.namelist().count(entry) == 1, "Ambiguous nested mod")
            raw = pack.read(entry)
        expect(body_hash(raw) == expected["nested_jar"]["sha256"] == RELEASE_SHA, "Different release mod")
        if canonical is None:
            with ZipFile(BytesIO(raw)) as archive:
                canonical = members(archive, dynasty)
        records.append({"role": "release_carrier", **pin(path), "nested_entry": entry,
                        "dynasty_jar_sha256": RELEASE_SHA})
    expect(len(records) == 3 and canonical is not None, "Incomplete release carrier inventory")
    with ZipFile(checked(SHARED, SHARED_SHA)) as archive:
        installed = members(archive, dynasty)
    expect(canonical == installed, "Installed and exported classes differ for this fixture")
    records.append({"role": "project_modpack_install", **pin(SHARED), "dynasty_jar_sha256": SHARED_SHA})
    with ZipFile(checked(SRG, FORGE_SHA)) as archive:
        forge = members(archive, native)
    expect(all(body_hash(forge[name]) == sha for name, sha in native.items()), "Different Forge class")
    bindings = {"carriers": records, "shared_executed_class_sha256": {k: body_hash(v) for k, v in canonical.items()},
                "forge": pin(SRG), "forge_classes": native, "preferred_record": pin(RELEASES),
                "execution_binding": "One replay for byte-identical selected classes. Installed config, live instance "
                                     "selection and native scheduling are outside this equivalence."}
    return {name: CompiledClass.read(decoder, raw) for name, raw in (canonical | forge).items()}, bindings
