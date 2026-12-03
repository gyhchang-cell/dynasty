"""Find retained End-travel or portal-entry callbacks in the fixed pack archives."""

from collections import Counter
from hashlib import file_digest
from io import BytesIO
import json
from zipfile import ZipFile

from audit_army_death_callbacks import JARJAR, SUBSCRIBE, check_archive_paths
from deadline_loot_inputs import ROOT, body_hash, checked
from release_program import CompiledClass, Method, read_decoder
from run_fixture import PARSER, RELEASE, WRAPPER_SHA
from verify_sweep_guard_merge import annotations, parse


EVENT_PREFIX = "net/minecraftforge/event/"
EVENTS = ("entity/EntityTravelToDimensionEvent", "entity/EntityTeleportEvent$EnderEntity",
          "entity/EntityTeleportEvent", "level/BlockEvent$PortalSpawnEvent")


def member_entries(archive, origin, counters):
    counters["archives"] += 1
    for name in archive.namelist():
        if name.endswith(".class"):
            counters["classes"] += 1
            yield origin, name, archive.read(name)
    if JARJAR in archive.NameToInfo:
        for item in json.loads(archive.read(JARJAR))["jars"]:
            name = item["path"]
            with ZipFile(BytesIO(archive.read(name))) as child:
                yield from member_entries(child, origin + "!/" + name, counters)


def scan(paths, decoder):
    counters = Counter()
    digests, callbacks = {}, []
    for origin, target in paths:
        with ZipFile(target) as archive:
            if isinstance(target, BytesIO):
                digests[origin] = body_hash(target.getbuffer())
            else:
                with target.open("rb") as stream:
                    digests[origin] = file_digest(stream, "sha256").hexdigest()
            for member_origin, member, raw in member_entries(archive, origin, counters):
                if not any((EVENT_PREFIX + event).encode() in raw for event in EVENTS):
                    continue
                metadata = parse(raw)
                class_vm = None
                for (name, desc), method in metadata["methods"].items():
                    events = [event for event in EVENTS if f"L{EVENT_PREFIX}{event};" in desc]
                    if not events or "Code" not in method["attributes"]:
                        continue
                    if class_vm is None:
                        class_vm = CompiledClass.read(decoder, raw)
                    instructions = class_vm.method_body(Method(metadata["name"], name, desc))
                    annotated = SUBSCRIBE in annotations(method, class_vm.scope["sym"])
                    anchors = [{"offset": row["offset"], "constant": str(row["constant"])} for row in instructions
                               if row.get("constant") and any(term in str(row["constant"]) for term in (
                                   "setCanceled", "/ getDimension ", "/ getEntity ", "/ post ", "/ isCanceled ",
                                   "event", "DIMENSION", "f_46428_", "f_46429_", "f_46430_"))]
                    callbacks.append({"jar": member_origin, "class": member, "class_sha256": body_hash(raw),
                                      "method": name, "descriptor": desc, "events": events,
                                      "subscribe_annotation": annotated, "anchors": anchors})
    return {"top_level_sha256": digests, "counts": dict(counters), "methods": callbacks}


def main():
    decoder = read_decoder(PARSER)
    local = ROOT / "modpack/mods"
    with ZipFile(checked(RELEASE, WRAPPER_SHA)) as outer:
        release = scan(check_archive_paths(outer, True, local), decoder)
    project = scan(check_archive_paths(None, False, local), decoder)
    print(json.dumps({"scope": "COD6 carrier travel and typed portal callbacks", "project_install": project,
                      "modrinth_hashed_dependencies": release, "native_game_status": "NOT_RUN",
                      "limits": ["Includes nested JarJar archives and known direct typed callback descriptors.",
                                 "Does not prove callback registration, generic or reflective dispatch, mixin behavior, "
                                 "configured restrictions or live server event order."]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
