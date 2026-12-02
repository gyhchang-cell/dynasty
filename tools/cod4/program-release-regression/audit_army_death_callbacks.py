"""Read death/drop cancellation callbacks from the pinned release and project install."""

from hashlib import file_digest
from io import BytesIO
import json
from zipfile import ZipFile

from deadline_loot_inputs import body_hash, checked, expect, ROOT
from release_program import CompiledClass, Method, read_decoder
from run_fixture import AUDIT, PARSER, pin
from verify_sweep_guard_merge import annotations, parse


PREVIOUS = AUDIT / "resume-20261129/cod6-army-drop-callback-intake.json"
FORGE = "net/minecraftforge/event/entity/living/"
EVENTS = tuple(FORGE + name for name in ("LivingDeathEvent", "LivingDropsEvent"))
SUBSCRIBE = "Lnet/minecraftforge/eventbus/api/SubscribeEvent;"
JARJAR = "META-INF/jarjar/metadata.json"


def inspect_archive(archive, origin, issues, decoder, counts):
    counts["archives"] += 1
    for entry in archive.namelist():
        if not entry.endswith(".class"):
            continue
        counts["classes"] += 1
        raw = archive.read(entry)
        if not any(event.encode() in raw for event in EVENTS):
            continue
        metadata = parse(raw)
        program = None
        for (name, desc), member in metadata["methods"].items():
            names = [evt.rsplit("/", 1)[-1] for evt in EVENTS if f"L{evt};" in desc]
            if not names or "Code" not in member["attributes"]:
                continue
            if program is None:
                program = CompiledClass.read(decoder, raw)
            flags = annotations(member, program.scope["sym"]).get(SUBSCRIBE, {})
            body = program.method_body(Method(metadata["name"], name, desc))
            candidates = ("setCanceled", "isCanceled", "setHealth", "cancel", "clear", "dispatch",
                          "fireEventHandlers", "invoker", " / post / ", " / m_6469_ / ")
            calls = [{"offset": row["offset"], "target": row["constant"]} for row in body
                     if row["op"].startswith("invoke") and any(
                         term.lower() in str(row.get("constant", "")).lower() for term in candidates)]
            if not (calls or flags):
                continue
            issues.append({"jar": origin, "class": entry, "class_sha256": body_hash(raw), "method": name,
                           "descriptor": desc, "events": names,
                           "annotation_priority": flags.get("priority", [None, None])[1],
                           "annotation_receive_canceled": flags.get("receiveCanceled"),
                           "candidate_calls": calls})
    if JARJAR in archive.NameToInfo:
        for item in json.loads(archive.read(JARJAR))["jars"]:
            nested = item["path"]
            with ZipFile(BytesIO(archive.read(nested))) as child:
                inspect_archive(child, origin + "!/" + nested, issues, decoder, counts)


def check_archive_paths(outer, release, local):
    if not release:
        for path in sorted(local.glob("*.jar")):
            yield str(path.relative_to(ROOT)), path
        return
    for entry in sorted(outer.namelist()):
        if entry.startswith("overrides/mods/") and entry.endswith(".jar"):
            yield entry, BytesIO(outer.read(entry))
    index = json.loads(outer.read("modrinth.index.json"))
    for row in sorted(index["files"], key=lambda item: item["path"]):
        if not (row["path"].startswith("mods/") and row["path"].endswith(".jar")):
            continue
        path = local / row["path"].removeprefix("mods/")
        with path.open("rb") as stream:
            expect(file_digest(stream, "sha512").hexdigest() == row["hashes"]["sha512"],
                   f"Release dependency drift: {path}")
        yield row["path"], path


def scan(paths, decoder):
    rows = []
    counts = {"top_level": 0, "archives": 0, "classes": 0}
    top_levels = {}
    for origin, path_or_buffer in paths:
        if isinstance(path_or_buffer, BytesIO):
            top_levels[origin] = body_hash(path_or_buffer.getbuffer())
        else:
            with path_or_buffer.open("rb") as stream:
                top_levels[origin] = file_digest(stream, "sha256").hexdigest()
        with ZipFile(path_or_buffer) as archive:
            counts["top_level"] += 1
            inspect_archive(archive, origin, rows, decoder, counts)
    return {"counts": counts, "top_level_sha256": top_levels, "typed_callbacks": rows}


def main():
    prior = json.loads(PREVIOUS.read_text())
    carrier = checked(ROOT / prior["release"]["path"], prior["release"]["sha256"])
    decoder = read_decoder(PARSER)
    local = ROOT / "modpack/mods"
    with ZipFile(carrier) as wrapper:
        release = scan(check_archive_paths(wrapper, True, local), decoder)
    project = scan(check_archive_paths(None, False, local), decoder)
    expect(release["counts"]["top_level"] == prior["counts"]["top_level"]
           and release["counts"]["classes"] == prior["counts"]["classes"], "Release scan changed archive census")
    print(json.dumps({
        "scope": "COD6 6.14 typed LivingDeathEvent and LivingDropsEvent callbacks",
        "binding": {"release": prior["release"], "prior_toss_and_join_intake": pin(PREVIOUS)},
        "release": release, "project_install": project,
        "limits": [
            "Direct typed bytecode search. Highlighted method calls are candidate gates or relays. "
            "The scan excludes generic consumers, reflective registration, callbacks without these descriptors, "
            "configuration-dependent behavior, and the actual runtime event ordering.",
            "Project install names identify the workspace artifacts. They do not identify the user's running pack. "
            "The CurseForge manifest and the other Modrinth wrapper are outside this dependency scan.",
        ],
        "java_starts": 0, "native_game_status": "NOT_RUN",
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
