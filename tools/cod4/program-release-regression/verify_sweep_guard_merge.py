"""Check a six-class SRG release overlay without creating a JAR on disk."""

from collections import Counter
from contextlib import ExitStack
from copy import copy
from functools import cache
from hashlib import sha256, sha512
from io import BytesIO
import json
from pathlib import Path
import sys
import tomllib
from warnings import catch_warnings, simplefilter
from zipfile import ZipFile

from release_program import CompiledClass, read_decoder
from run_fixture import AUDIT, PARSER, RELEASE, ROOT, file_hash, pin, release_jar
from verify_fangtian_delivery import require

sys.path.insert(0, str(ROOT / "tools/cod4/legacy-migration-acceptance"))
from check_private_srg import JAVA_HOME, SRG, Reader, parse


STAGE = AUDIT / "resume-20261129"
SWEEP = "com/dynasty/cod3/FangtianSweep"
GUARD = "com/dynasty/expansion/SummonedGuard"
MOB = "com/dynasty/expansion/SecondaryMob"
RENDERER = "com/dynasty/client/FangtianSweepRenderer"
COMBAT = "com/dynasty/DynastyCombatEvents"
EQUIPMENT = "com/dynasty/expansion/EquipmentBehaviors"
VISUAL = "com/dynasty/cod3/Cod3VisualPacket"
FORGE = "net/minecraftforge/"
MOD = f"L{FORGE}fml/common/Mod;"
SUBSCRIBER = MOD.removesuffix(";") + "$EventBusSubscriber;"
SUBSCRIBE = f"L{FORGE}eventbus/api/SubscribeEvent;"
DIST = f"L{FORGE}api/distmarker/Dist;"
BUS = SUBSCRIBER.removesuffix(";") + "$Bus;"
LOADER = FORGE + "fml/javafmlmod/FMLModContainer"
SCANNER = FORGE + "fml/javafmlmod/AutomaticEventSubscriber"
JAVA_BASE = JAVA_HOME / "jmods/java.base.jmod"
REOBF = AUDIT / "legacy-native-acceptance/reobf-20261102T130148-997818Z.json"
CHECKPOINT = STAGE / "program-eligible-deliveries-and-army-checkpoint.json"
CHECKPOINT_SHA = "bc9b66c7bd29a00d57294c69e8af63b422f2b5ec69ac22c57c855e63e68cd3b4"
MAPPED_NEGATIVE = ROOT / ("tools/cod4/sweep-receipt-research/delivery/official-mapped/"
                          "classes/com/dynasty/cod3/FangtianSweep.class")
MAPPED_SHA = "5846561d18c4a1bf170d11e7773bcdbcb856af48289c7234e3ba3a154b112bd6"
LIVING = "Lnet/minecraft/world/entity/LivingEntity;"
HIT = ("m_7327_", "(Lnet/minecraft/world/entity/Entity;)Z")
AI = ("m_8107_", "()V")
TARGET = ("m_6779_", f"({LIVING})Z")
PROJECTILE = ("fireSkillProjectile", f"({LIVING})Lcom/dynasty/expansion/SecondaryProjectile;")


def digest(data):
    return sha256(data).hexdigest()


def pinned_file(path, expected):
    require(file_hash(path) == expected, f"SHA-256 drift: {path}")
    return path


def pinned_record(record):
    return pinned_file(ROOT / record["path"], record["sha256"])


def pinned_member(archive, name, expected):
    payload = archive.read(name)
    require(digest(payload) == expected, f"Member SHA-256 drift: {name}")
    return payload


def unique_entries(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), "Duplicate ZIP member")
    return names


def overlay_plan(base, groups):
    names = set(unique_entries(base))
    plan = {}
    for rows in groups:
        for name, before, after, payload in rows:
            if name in plan:
                require(plan[name] != payload, f"Duplicate overlay: {name}")
                raise ValueError(f"Conflicting overlay: {name}")
            require(name in names, f"Unknown overlay target: {name}")
            require(digest(base.read(name)) == before, f"Wrong base member: {name}")
            require(digest(payload) == after and after != before, f"Wrong replacement member: {name}")
            require(parse(payload)["name"] + ".class" == name, f"Wrong class identity: {name}")
            plan[name] = payload
    return plan


def assemble(base, plan):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as candidate:
        candidate.comment = base.comment
        for info in base.infolist():
            payload = plan[info.filename] if info.filename in plan else base.read(info)
            candidate.writestr(copy(info), payload)
    return buffer


def check_archive(base, candidate, plan):
    names = unique_entries(candidate)
    require(names == unique_entries(base) and candidate.comment == base.comment, "Archive inventory drift")
    changed = []
    for name in names:
        old, new = base.getinfo(name), candidate.getinfo(name)
        fields = ("date_time", "compress_type", "external_attr", "internal_attr", "comment", "extra")
        require(all(getattr(old, key) == getattr(new, key) for key in fields), f"ZIP metadata drift: {name}")
        if base.read(name) != candidate.read(name):
            require(name in plan and candidate.read(name) == plan[name], f"Unexpected difference: {name}")
            changed.append(name)
    require(set(changed) == set(plan), "Missing planned differences")
    return {"total_entries": len(names), "unchanged_entries": len(names) - len(changed),
            "changed_members": {name: digest(plan[name]) for name in changed}}


class ClassIndex:
    def __init__(self, archive, libraries, substitute=None):
        self.archive = archive
        self.libraries = libraries
        self.substitute = substitute or {}
        self.used = {}

    @cache
    def payload(self, name):
        entry = name + ".class"
        if name in self.substitute:
            return self.substitute[name]
        if entry in self.archive.NameToInfo:
            payload = self.archive.read(entry)
            self.used[("candidate", entry)] = digest(payload)
            return payload
        for path, archive in self.libraries.items():
            key = "classes/" + entry if path.suffix == ".jmod" else entry
            if key in archive.NameToInfo:
                payload = archive.read(key)
                self.used[(str(path), key)] = digest(payload)
                return payload
        return None

    @cache
    def load(self, name):
        payload = self.payload(name)
        if payload is None:
            return None
        cls = parse(payload)
        require(cls["name"] == name, f"Class path disagrees with definition: {name}")
        return cls

    def resolve(self, owner, name, descriptor, kind, seen=None):
        seen = set() if seen is None else seen
        if owner in seen:
            return None
        seen.add(owner)
        cls = self.load(owner)
        if cls is None:
            return None
        member = cls[kind + "s"].get((name, descriptor))
        if member is not None:
            return owner, member
        if name in ("<init>", "<clinit>"):
            return None
        parents = [cls["parent"], *cls["interfaces"]]
        for parent in filter(None, parents):
            member = self.resolve(parent, name, descriptor, kind, seen)
            if member is not None:
                return member
        return None

    def extends(self, name, expected):
        while name:
            if name == expected:
                return True
            cls = self.load(name)
            name = cls["parent"] if cls is not None else None
        return False


def check_linkage(index, names):
    results = {}
    for name in sorted(names):
        cls = index.load(name)
        require(cls is not None and (cls["major"], cls["minor"]) == (61, 0), f"Wrong Java class version: {name}")
        for dependency in sorted(cls["classes"]):
            require(index.load(dependency) is not None, f"Unresolved class: {name} -> {dependency}")
        members = []
        for ref in cls["refs"]:
            owner = ref["owner"]
            if owner.startswith("[") and (ref["name"], ref["descriptor"]) == ("clone", "()Ljava/lang/Object;"):
                declared = owner
            else:
                resolution = index.resolve(owner, ref["name"], ref["descriptor"], ref["kind"])
                require(resolution is not None, f"Unresolved member: {name} -> {ref}")
                declared = resolution[0]
            members.append({**ref, "declared_in": declared})
        results[name] = {"class_dependencies": len(cls["classes"]), "members": members}
    return results


def normalized_methods(decoder, data):
    scope = CompiledClass.read(decoder, data).scope
    methods = {}
    for method in scope["methods"]:
        offsets = {insn["offset"]: i for i, insn in enumerate(method["instructions"])}
        operations = []
        for insn in method["instructions"]:
            opcode, raw = insn["op"], insn["operands_hex"]
            op = int(opcode[3:], 16) if opcode.startswith("op_") else -1
            value = insn.get("constant", raw)
            if opcode == "invokedynamic":
                _, slot, name_type = scope["cp"][int(raw[:4], 16)]
                recipe = scope["boot"][slot]
                value = (scope["sym"](name_type), recipe["handle"], recipe["arguments"])
            elif 0x99 <= op <= 0xA8 or op in (0xC6, 0xC7, 0xC8, 0xC9):
                target = insn["offset"] + int.from_bytes(bytes.fromhex(raw), "big", signed=True)
                value = offsets[target]
            operations.append(("ldc" if opcode == "ldc_w" else opcode, value))
        methods[method["name"], method["descriptor"]] = operations
    return methods


def method_delta(before, after):
    return {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
            "changed": sorted(k for k in before.keys() & after.keys() if before[k] != after[k])}


def guard_delta(decoder, release, plan, historical):
    old = normalized_methods(decoder, release.read(MOB + ".class"))
    current = normalized_methods(decoder, plan[MOB + ".class"])
    tested = normalized_methods(decoder, historical)
    clean_delta = method_delta(old, current)
    historic_delta = method_delta(old, tested)
    require(clean_delta == {"added": [TARGET], "removed": [], "changed": sorted([AI, HIT])},
            "Guard remap includes unrelated operations")
    require(all(current[key] == tested[key] for key in (TARGET, AI, HIT)), "Guard methods drifted from tested bytes")
    require(PROJECTILE in historic_delta["changed"] and current[PROJECTILE] == old[PROJECTILE],
            "Historical projectile negative control disappeared")
    return {"clean_mob_delta": clean_delta, "historical_mob_delta": historic_delta,
            "three_normalized_bodies_match_historical": [TARGET, AI, HIT]}


def enum_or_value(reader, symbol):
    tag = chr(reader.u1())
    if tag in "BCDFIJSZsc":
        return symbol(reader.u2())
    if tag == "e":
        return symbol(reader.u2()), symbol(reader.u2())
    if tag == "[":
        return [enum_or_value(reader, symbol) for _ in range(reader.u2())]
    if tag == "@":
        return annotation(reader, symbol)
    raise ValueError(f"Unknown annotation tag: {tag}")


def annotation(reader, symbol):
    name = symbol(reader.u2())
    values = {symbol(reader.u2()): enum_or_value(reader, symbol) for _ in range(reader.u2())}
    return name, values


def annotations(member, symbol):
    raw = member["attributes"].get("RuntimeVisibleAnnotations", b"\x00\x00")
    reader = Reader(raw)
    rows = [annotation(reader, symbol) for _ in range(reader.u2())]
    require(reader.pos == len(raw), "Trailing annotation data")
    return dict(rows)


def event_handlers(index, decoder, owner, expected_sides, expected):
    cls = index.load(owner)
    symbols = CompiledClass.read(decoder, index.payload(owner)).scope["sym"]
    attributes = annotations(cls, symbols).get(SUBSCRIBER)
    require(attributes is not None and attributes.get("modid") == "dynasty", f"Wrong subscriber mod ID: {owner}")
    kind = SUBSCRIBER[1:-1]
    defaults = index.load(kind)
    default_symbols = CompiledClass.read(decoder, index.payload(kind)).scope["sym"]
    for key in ("bus", "value"):
        if key not in attributes:
            [member] = [m for (n, _), m in defaults["methods"].items() if n == key]
            raw = member["attributes"]["AnnotationDefault"]
            reader = Reader(raw)
            attributes[key] = enum_or_value(reader, default_symbols)
            require(reader.pos == len(raw), f"Unread subscriber default: {key}")
    require(attributes["bus"] == (BUS, "FORGE"), f"Wrong event bus: {owner}")
    require(set(attributes["value"]) == {(DIST, side) for side in expected_sides}, f"Wrong sides: {owner}")
    handlers = {}
    for (name, descriptor), member in cls["methods"].items():
        if SUBSCRIBE not in annotations(member, symbols):
            continue
        require(descriptor.startswith("(L") and descriptor.endswith(";)V") and descriptor.count(";") == 1,
                f"Wrong handler descriptor: {owner}.{name}")
        require(member["access"] & 0x9 == 0x9, f"Non-public or instance handler: {owner}.{name}")
        event = descriptor[2:-3]
        require(index.extends(event, FORGE + "eventbus/api/Event"), f"Handler has non-event parameter: {event}")
        handlers[name] = event
    require(handlers == expected, f"Wrong handler inventory: {owner}: {handlers}")
    return {"modid": attributes["modid"], "bus": attributes["bus"][1], "sides": sorted(expected_sides),
            "handlers": handlers}


def call_edges(index, decoder, caller, callee, expected):
    scope = CompiledClass.read(decoder, index.payload(caller)).scope
    found = {}
    for method in scope["methods"]:
        for insn in method["instructions"]:
            if insn["op"] not in ("invokevirtual", "invokespecial", "invokestatic", "invokeinterface"):
                continue
            owner, name, descriptor = insn["constant"].split(" / ")
            if owner != callee or name not in expected:
                continue
            result = index.resolve(owner, name, descriptor, "method")
            require(result is not None, f"Unresolved call edge: {caller} -> {owner}.{name}{descriptor}")
            resolved_owner, member = result
            static = bool(member["access"] & 0x8)
            require(static == (insn["op"] == "invokestatic"), f"Wrong call kind: {owner}.{name}")
            if not member["access"] & 0x1:
                same_package = caller.rsplit("/", 1)[0] == resolved_owner.rsplit("/", 1)[0]
                allowed = caller == resolved_owner or (same_package and not member["access"] & 0x2)
                require(allowed, f"Unexpected restricted call: {caller} -> {owner}.{name}")
            found.setdefault(name, []).append({"from": method["name"] + method["descriptor"],
                                               "to": owner + "." + name + descriptor,
                                               "declared_in": resolved_owner, "opcode": insn["op"]})
    require(found.keys() == set(expected), f"Missing expected call edge: {caller} -> {callee}: {sorted(found)}")
    return found


def startup(index, decoder):
    archive = index.archive
    mods = tomllib.loads(archive.read("META-INF/mods.toml").decode())
    require(mods["modLoader"] == "javafml", "Wrong mod loader")
    require([(mod["modId"], mod["version"]) for mod in mods["mods"]] == [("dynasty", "1.4.0")],
            "Wrong mod identity/version")
    annotated = []
    for entry in archive.namelist():
        if not entry.endswith(".class"):
            continue
        payload = archive.read(entry)
        if MOD.encode() not in payload:
            continue
        cls = parse(payload)
        symbols = CompiledClass.read(decoder, payload).scope["sym"]
        if MOD in (rows := annotations(cls, symbols)):
            annotated.append((cls["name"], rows[MOD]))
    require(annotated == [("com/dynasty/Dynasty", {"value": "dynasty"})], "Wrong @Mod constructor owner")
    common = ("CLIENT", "DEDICATED_SERVER")
    event = FORGE + "event/"
    handlers = {
        SWEEP: event_handlers(index, decoder, SWEEP, common, {
            "attack": event + "entity/player/AttackEntityEvent",
            "damage": event + "entity/living/LivingDamageEvent",
            "tick": event + "TickEvent$ServerTickEvent",
            "stopped": event + "server/ServerStoppedEvent"}),
        GUARD: event_handlers(index, decoder, GUARD, common, {
            "drops": event + "entity/living/LivingDropsEvent",
            "xp": event + "entity/living/LivingExperienceDropEvent"}),
        RENDERER: event_handlers(index, decoder, RENDERER, ("CLIENT",), {
            "tick": event + "TickEvent$ClientTickEvent",
            "render": FORGE + "client/event/RenderLevelStageEvent"}),
    }
    pairs = (
        (LOADER, SCANNER, ("inject",)),
        (SCANNER, FORGE + "eventbus/api/IEventBus", ("register",)),
        ("com/dynasty/Dynasty", "com/dynasty/DynastyContent", ("register",)),
        ("com/dynasty/DynastyContent", "com/dynasty/expansion/ExpansionContent", ("register",)),
        ("com/dynasty/expansion/ExpansionContent", "com/dynasty/expansion/SecondaryMobs", ("bootstrap",)),
        (COMBAT, SWEEP, ("begin", "finish")),
        (RENDERER, SWEEP, ("accepts", "geometry")),
        (VISUAL, RENDERER, ("receive",)),
        (EQUIPMENT, GUARD, ("maintain",)),
        (MOB, GUARD, ("canAttack", "tick")),
    )
    return {"mod_loader": mods["modLoader"], "annotated_mod": annotated, "subscribers": handlers,
            "call_edges": {f"{src} -> {dst}": call_edges(index, decoder, src, dst, names)
                           for src, dst, names in pairs}}


def load_libraries(stack):
    prior = json.loads((ROOT / "build/cod4-current-combined-qa-20261120/linkage.json").read_text())
    pins = {SRG: prior["used_archives"][str(SRG)], JAVA_BASE: prior["used_archives"][str(JAVA_BASE)]}
    for path, metadata in json.loads(REOBF.read_text())["libraries"].items():
        if "_mapped_official_" not in path and Path(path).name.startswith((
                "0005-", "0026-", "0027-", "0040-", "0099-")):
            pins[Path(path)] = metadata["sha256"]
    with ZipFile(RELEASE) as pack:
        distribution = json.loads(pack.read("modrinth.index.json"))
    library_versions = {}
    for item in distribution["files"]:
        name = Path(item["path"]).name
        if name.startswith(("geckolib-forge-", "curios-forge-")):
            path = ROOT / "modpack" / item["path"]
            raw = path.read_bytes()
            require(sha512(raw).hexdigest() == item["hashes"]["sha512"], f"Release dependency drift: {name}")
            pins[path] = digest(raw)
            library_versions[name] = item["hashes"]["sha512"]
    libraries = {path: stack.enter_context(ZipFile(pinned_file(path, expected))) for path, expected in pins.items()}
    return libraries, pins, library_versions


def rejection(prefix, operation):
    try:
        operation()
    except ValueError as exc:
        require(str(exc).startswith(prefix), f"Expected {prefix}, received {exc}")
        return str(exc)
    raise ValueError(f"Negative control unexpectedly passed: {prefix}")


def controls(base, candidate, groups, plan, libraries, decoder, historical):
    sweep, guard = groups
    name, old, new, payload = sweep[0]
    original = base.read(name)
    with BytesIO() as stream:
        with catch_warnings():
            simplefilter("ignore", UserWarning)
            with ZipFile(stream, "w") as archive:
                archive.writestr("duplicate", b"a")
                archive.writestr("duplicate", b"b")
        with ZipFile(stream) as archive:
            zip_rejection = rejection("Duplicate ZIP member", lambda: unique_entries(archive))
    mapped = pinned_file(MAPPED_NEGATIVE, MAPPED_SHA).read_bytes()
    receipt = SWEEP + "$Receipt"
    return {
        "duplicate_zip_member": zip_rejection,
        "repeated_identical_overlay": rejection("Duplicate overlay", lambda: overlay_plan(base, [sweep, sweep])),
        "same_member_conflict": rejection("Conflicting overlay", lambda: overlay_plan(
            base, [sweep, [(name, old, old, original)]])),
        "unknown_target": rejection("Unknown overlay target", lambda: overlay_plan(
            base, [[("unlisted.class", old, new, payload)]])),
        "wrong_replacement_hash": rejection("Wrong replacement member", lambda: overlay_plan(
            base, [[(name, old, new, original)]])),
        "wrong_class_identity_with_matching_digest": rejection("Wrong class identity", lambda: overlay_plan(
            base, [[(name, old, digest(guard[0][3]), guard[0][3])]])),
        "already_overlaid_base": rejection("Wrong base member", lambda: overlay_plan(candidate, groups)),
        "historical_full_mob_remap": rejection("Guard remap includes unrelated", lambda: guard_delta(
            decoder, base, plan | {MOB + ".class": historical}, historical)),
        "partial_sweep_with_old_receipt": rejection("Unresolved member", lambda: check_linkage(
            ClassIndex(candidate, libraries, {receipt: base.read(receipt + ".class")}), [SWEEP])),
        "partial_guard_with_old_guard": rejection("Unresolved member", lambda: check_linkage(
            ClassIndex(candidate, libraries, {GUARD: base.read(GUARD + ".class")}), [MOB])),
        "development_mapping_under_srg": rejection("Unresolved member", lambda: check_linkage(
            ClassIndex(candidate, libraries, {SWEEP: mapped}), [SWEEP])),
        "client_renderer_in_dedicated_subscribers": rejection("Wrong sides", lambda: event_handlers(
            ClassIndex(candidate, libraries), decoder, RENDERER, ("CLIENT", "DEDICATED_SERVER"), {})),
    }


def main():
    previous = json.loads(pinned_file(CHECKPOINT, CHECKPOINT_SHA).read_text())
    sweep = json.loads(pinned_record(previous["sweep"]["result"]).read_text())["package_binding"]
    guard = previous["guard"]
    decoder = read_decoder(PARSER)
    release, release_binding = release_jar()
    with ExitStack() as stack:
        base = stack.enter_context(ZipFile(BytesIO(release)))
        private = stack.enter_context(ZipFile(pinned_record(sweep["prepared_private"])))
        rebuild = stack.enter_context(ZipFile(pinned_record(guard["offline_rebuild"])))
        historical = stack.enter_context(ZipFile(pinned_record(guard["tcp_bound_inputs"]["host"]["tested_jar"])))
        for archive in (private, rebuild, historical):
            unique_entries(archive)
        sweep_rows = [(name, row["released_sha256"], row["private_sha256"],
                       pinned_member(private, name, row["private_sha256"]))
                      for name, row in sweep["four_matching_private_members"].items()]
        guard_rows = [(name, row["release"]["sha256"], row["offline_rebuild"]["sha256"],
                       pinned_member(rebuild, name, row["offline_rebuild"]["sha256"]))
                      for name, row in guard["released_class_comparison"].items()]
        groups = (sweep_rows, guard_rows)
        plan = overlay_plan(base, groups)
        require(set(plan) == {n + ".class" for n in (SWEEP, SWEEP + "$Contact", SWEEP + "$Start",
                                                     SWEEP + "$Receipt", MOB, GUARD)}, "Wrong merge scope")
        require(plan == overlay_plan(base, reversed(groups)), "Overlay order affects class selection")
        original_guard = pinned_member(historical, GUARD + ".class",
                                       guard["released_class_comparison"][GUARD + ".class"]["tested_tcp_overlay"]["sha256"])
        require(original_guard == plan[GUARD + ".class"], "Guard class differs from historical tested class")
        historical_mob = pinned_member(historical, MOB + ".class",
                                       guard["released_class_comparison"][MOB + ".class"]["tested_tcp_overlay"]["sha256"])
        buffer = assemble(base, plan)
        candidate = stack.enter_context(ZipFile(buffer))
        archive = check_archive(base, candidate, plan)
        libraries, library_pins, release_libraries = load_libraries(stack)
        index = ClassIndex(candidate, libraries)
        linkage = check_linkage(index, [name.removesuffix(".class") for name in plan])
        discovery = startup(index, decoder)
        deltas = {name: method_delta(normalized_methods(decoder, base.read(name)),
                                     normalized_methods(decoder, plan[name])) for name in plan}
        exact_scope = guard_delta(decoder, base, plan, historical_mob)
        negatives = controls(base, candidate, groups, plan, libraries, decoder, historical_mob)
        print(json.dumps({
            "status": "PASS_OFFLINE_RELEASE_OVERLAY",
            "release": release_binding,
            "source_receipt": pin(CHECKPOINT),
            "inputs": [sweep["prepared_private"], guard["offline_rebuild"],
                       guard["tcp_bound_inputs"]["host"]["tested_jar"]],
            "candidate": {"memory_only": True, "sha256": digest(buffer.getbuffer()), **archive},
            "method_instruction_deltas": deltas,
            "guard_delta": exact_scope,
            "linkage": linkage,
            "discovery": discovery,
            "resolved_archive_pins": {str(path): sha for path, sha in library_pins.items()},
            "embedded_pack_dependency_sha512": release_libraries,
            "resolved_entry_counts": dict(Counter(path for path, _ in index.used)),
            "negative_controls": negatives,
            "zero_native_credit": True,
            "limitations": [
                "Static member resolution, selected invocation opcodes and class-file annotations only.",
                "Instruction comparisons omit debug attributes and exception tables.",
                "No JVM class definition, Forge discovery execution, Mixin transformation or game launch.",
            ],
        }, indent=2))


if __name__ == "__main__":
    main()
