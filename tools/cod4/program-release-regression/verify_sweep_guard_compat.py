"""Check release class providers, wire registration and shared combat predicates."""

from collections import Counter
from functools import cache
from hashlib import sha512
from io import BytesIO
import json
from math import isfinite, isnan
from pathlib import Path, PurePosixPath
from uuid import UUID
from zipfile import ZipFile

from release_program import Evaluator, Method, Object
from verify_sweep_guard_merge import (
    CHECKPOINT, CHECKPOINT_SHA, COMBAT, EQUIPMENT, FORGE, GUARD, HIT, MOB, PARSER,
    RELEASE, RENDERER, ROOT, SRG, STAGE, SWEEP, VISUAL, CompiledClass, Reader, digest, parse,
    pin, pinned_file, pinned_member, pinned_record, read_decoder, release_jar, require,
    rejection, unique_entries,
)


MERGE = STAGE / "cod4-sweep-guard-release-merge-readback.json"
NET = "com/dynasty/network/DynastyNetwork"
REGISTRAR = "com/dynasty/network/Cod3NetworkRegistration"
ENTRY = "overrides/mods/dynasty-1.4.0.jar"
MC_ENTITY = "net/minecraft/world/entity/"
ENTITY = MC_ENTITY + "Entity"
LIVING = MC_ENTITY + "LivingEntity"
NATIVE_MOB = MC_ENTITY + "Mob"
PATHFINDER = MC_ENTITY + "PathfinderMob"
PLAYER = "net/minecraft/server/level/ServerPlayer"
SOURCE = "net/minecraft/world/damagesource/DamageSource"
SOURCES = SOURCE + "s"
DAMAGE_TYPES = "net/minecraft/world/damagesource/DamageTypes"
TAG = "net/minecraft/nbt/CompoundTag"
ALLIED = "m_7307_", f"(L{ENTITY};)Z"
REAL = Method(SWEEP, "real", f"(L{SOURCE};FL{PLAYER};)Z")
FILTER = Method(COMBAT, "lambda$sweep$1", f"(L{LIVING};L{LIVING};L{LIVING};)Z")
FLOAT_COMPARE = Method("fixture/SweepGuard", "fcmpl", "(FF)I")


def class_providers(root, label, targets, results):
    for path in unique_entries(root):
        logical = path
        parts = PurePosixPath(path).parts
        if len(parts) > 3 and parts[:2] == ("META-INF", "versions") and parts[2].isdigit():
            logical = "/".join(parts[3:])
        if logical in targets:
            results[logical].append(f"{label}!/{path}")


def nested_mods(root, label, category):
    yield root, label, category
    jarjar = "META-INF/jarjar/metadata.json"
    if jarjar in root.NameToInfo:
        for row in json.loads(root.read(jarjar))["jars"]:
            path = row["path"]
            with ZipFile(BytesIO(root.read(path))) as nested:
                yield from nested_mods(nested, f"{label}!/{path}", "jarjar")


def check_providers(providers):
    for entry, paths in providers.items():
        require(paths == [f"{ENTRY}!/{entry}"], f"Missing or shadowed release class: {entry}: {paths}")


def release_mods():
    overrides = ("overrides/mods/", "client-overrides/mods/", "server-overrides/mods/")
    with ZipFile(RELEASE) as pack:
        index = json.loads(pack.read("modrinth.index.json"))
        require(index["dependencies"] == {"minecraft": "1.20.1", "forge": "47.4.10"}, "Wrong pack loaders")
        for path in unique_entries(pack):
            if path.startswith(overrides) and path.endswith(".jar"):
                with ZipFile(BytesIO(pack.read(path))) as jar:
                    yield from nested_mods(jar, path, "overrides")
        items = [row for row in index["files"] if row["path"].startswith("mods/") and row["path"].endswith(".jar")]
        require(len(items) == len({row["path"] for row in items}), "Duplicate indexed mod path")
        for row in items:
            path = row["path"]
            raw = (ROOT / "modpack" / path).read_bytes()
            require(sha512(raw).hexdigest() == row["hashes"]["sha512"], f"Indexed dependency drift: {path}")
            with ZipFile(BytesIO(raw)) as jar:
                yield from nested_mods(jar, path, "indexed")


def release_providers(plan):
    targets = set(plan) | {
        name + ".class" for name in (RENDERER, EQUIPMENT, COMBAT, VISUAL, NET, REGISTRAR,
                                     "com/dynasty/Dynasty", "com/dynasty/expansion/SecondaryMobs",
                                     "com/dynasty/expansion/SecondaryMobs$Spec")
    }
    providers = {entry: [] for entry in sorted(targets)}
    archive_counts = Counter()
    for jar, label, category in release_mods():
        class_providers(jar, label, targets, providers)
        archive_counts[category] += 1
    check_providers(providers)
    fake = BytesIO()
    tracked = GUARD + ".class"
    with ZipFile(fake, "w") as jar:
        jar.writestr("META-INF/versions/17/" + tracked, b"class provider sentinel")
    with ZipFile(fake) as jar:
        shadowed = {key: list(value) for key, value in providers.items()}
        class_providers(jar, "fixture-mod.jar", targets, shadowed)
    nested_count = archive_counts.pop("jarjar")
    return {"top_level": dict(archive_counts), "jarjar_archives": nested_count,
            "unique_class_providers": providers,
            "multi_release_shadow_rejected": rejection("Missing or shadowed release class",
                                                       lambda: check_providers(shadowed))}


def class_layout(base, payload, decoder):
    def describe(data):
        cls = parse(data)
        symbols = CompiledClass.read(decoder, data).scope["sym"]
        attrs = cls["attributes"]
        nest_host = None
        if "NestHost" in attrs:
            reader = Reader(attrs["NestHost"])
            nest_host = symbols(reader.u2())
            require(reader.pos == len(reader.data), "Invalid NestHost attribute")
        nest_members = []
        if "NestMembers" in attrs:
            reader = Reader(attrs["NestMembers"])
            nest_members = sorted(symbols(reader.u2()) for _ in range(reader.u2()))
            require(reader.pos == len(reader.data), "Invalid NestMembers attribute")
        return ((cls["parent"], cls["interfaces"], cls["access"], nest_host, nest_members),
                {key: member["access"] for key, member in cls["fields"].items()})

    differences = {}
    for name, data in payload.items():
        old, fields = describe(base.read(name + ".class"))
        new, patched = describe(data)
        require(old == new, f"Class ancestry or nest drift: {name}")
        added = {key: patched[key] for key in patched.keys() - fields.keys()}
        expected = {("level", "Lnet/minecraft/server/level/ServerLevel;"): 0x10} if name == SWEEP + "$Receipt" else {}
        require(added == expected and (patched.keys() - added.keys()) == fields.keys()
                and all(patched[key] == fields[key] for key in fields), f"Unexpected field ABI drift: {name}")
        differences[name] = {"superclass": new[0], "interfaces": new[1], "nest_host": new[3],
                             "nest_members": new[4], "added": [key + (value,) for key, value in added.items()]}
    signature_suffixes = (".SF", ".RSA", ".DSA", ".EC")
    manifest = base.read("META-INF/MANIFEST.MF")
    require(not any(name.upper().startswith("META-INF/") and name.upper().endswith(signature_suffixes)
                    for name in base.namelist()) and b"-Digest:" not in manifest,
            "Release signature metadata forbids an unsigned overlay")
    return differences


def by_name(cls, name):
    [entry] = [m for m in cls.scope["methods"] if m["name"] == name]
    return entry["instructions"]


def reference(cls, method, suffix):
    [row] = [i for i in by_name(cls, method) if suffix in i.get("constant", "")]
    return row


def check_registration(network, registrar, packet):
    body = by_name(registrar, "lambda$setup$0")
    require([i["op"] for i in body] ==
            ["op_10", "ldc", "invokedynamic", "invokedynamic", "invokedynamic",
             "getstatic", "op_04", "invokestatic", "return"], "Unknown visual registrar instruction shape")
    require(body[0]["operands_hex"] == "0c" and body[1]["constant"] == VISUAL,
            "Wrong visual packet ID or class")
    require(body[5]["constant"] == f"{FORGE}network/NetworkDirection / PLAY_TO_CLIENT / "
                                  f"L{FORGE}network/NetworkDirection;",
            "Wrong visual packet direction")
    require(body[7]["constant"].startswith(NET + " / registerExtension / "), "Wrong visual extension registrar")
    delegates = []
    for insn, method in zip(body[2:5], ("encode", "decode", "handle"), strict=True):
        _, bootstrap, _ = registrar.scope["cp"][int(insn["operands_hex"][:4], 16)]
        _, handle, typed = registrar.scope["boot"][bootstrap]["arguments"]
        require(handle == f"handle 6 {VISUAL} / {method} / {typed}", f"Wrong visual delegate: {method}")
        packet.method_body(Method(VISUAL, method, typed))
        delegates.append(method + typed)
    schema = "com.dynasty.cod3.Cod3VisualPacket:PLAY_TO_CLIENT:v1"
    clinit = by_name(network, "<clinit>")
    [schema_row] = [i for i, row in enumerate(clinit) if row.get("constant") == schema]
    require(clinit[schema_row - 2]["operands_hex"] == "0c", "Frozen wire schema moved packet 12")
    reference(network, "acceptsProtocol", "java/lang/String / equals / ")
    reference(registrar, "setup", " / enqueueWork / ")
    return {"extension": 12, "direction": "PLAY_TO_CLIENT", "wire_revision": 1, "delegates": delegates}


class CompareEvaluator(Evaluator):
    @cache
    def program(self, method):
        return {
            pc: (0xB8, raw, f"{FLOAT_COMPARE.owner} / {FLOAT_COMPARE.name} / {FLOAT_COMPARE.descriptor}")
            if op == 0x95 else (op, raw, ref)
            for pc, (op, raw, ref) in super().program(method).items()
        }


class CombatFixture:
    evaluator = None

    @staticmethod
    def evaluate(_):
        return False

    @staticmethod
    def static(owner, name, _):
        require((owner, name) == (DAMAGE_TYPES, "f_268566_"), "Unknown field")
        return "mob_attack"

    def invoke(self, method, receiver, values):
        name, owner = method.name, method.owner
        if method == FLOAT_COMPARE:
            a, b = values
            return -1 if isnan(a) or isnan(b) else (a > b) - (a < b)
        if owner == "java/lang/Float" and name == "isFinite":
            return isfinite(values[0])
        if owner == "java/lang/Object" and name == "<init>":
            return None
        if owner == "net/minecraft/core/Registry" and name == "m_246971_":
            return values[0]
        if owner in (SOURCE, SOURCES):
            return self.evaluator.run(method, receiver, values)
        if receiver is None and name in ("isSyntheticDamage", "isSpell", "isDragonDamage", "isSolarDamage"):
            return False
        if name == "getPersistentData":
            return receiver.fields["tag"]
        if owner == TAG and name == "m_128403_":
            return values[0] in receiver
        if owner == TAG and name == "m_128342_":
            return receiver[values[0]]
        if name == "m_20148_":
            return receiver.fields["uuid"]
        if owner == "java/util/UUID" and name == "equals":
            return receiver == values[0]
        if owner == LIVING and name == "m_6084_":
            return receiver.fields["alive"]
        if owner == LIVING and name == "m_142582_":
            return receiver.fields["visible"]
        if (name, method.descriptor) == ALLIED:
            if owner == LIVING and receiver.type_name == MOB:
                return self.evaluator.run(Method(MOB, *ALLIED), receiver, values)
            if owner in (LIVING, PATHFINDER):
                return False
        raise ValueError(f"Unsupported combat fixture call: {method}")


def shared_combat(classes):
    fixture = CombatFixture()
    runner = CompareEvaluator(classes, fixture)
    fixture.evaluator = runner
    native = reference(classes[NATIVE_MOB], HIT[0], " / m_269333_ / ")
    require(native["constant"] == f"{SOURCES} / m_269333_ / (L{LIVING};)L{SOURCE};",
            "Native melee source factory changed")

    def actor(typ, identity, owner=None, alive=True):
        tag = {"cod4Summoner": UUID(int=owner)} if owner is not None else {}
        return Object(typ, {"uuid": UUID(int=identity), "tag": tag, "alive": alive, "visible": True})

    owner = actor(PLAYER, 1)
    opponent = actor(PLAYER, 2)
    main = actor(LIVING, 3)
    guard = actor(MOB, 4, owner=1)
    other_guard = actor(MOB, 5, owner=2)
    unleased = actor(MOB, 6)
    dead = actor(MOB, 7, owner=2, alive=False)
    results = {}
    for label, attacker, victim, expected in (
        ("owner_sweep_excludes_own_guard", owner, guard, False),
        ("unallied_player_treats_guard_as_normal_candidate", opponent, guard, True),
        ("owner_sweep_can_select_other_players_guard", owner, other_guard, True),
        ("unleased_mob_retains_normal_selection", owner, unleased, True),
        ("dead_guard_is_excluded", owner, dead, False),
    ):
        results[label] = bool(runner.run(FILTER, None, [attacker, main, victim]))
        require(results[label] is expected, f"Sweep/guard candidate mismatch: {label}")
    factory = Method(SOURCES, "m_269333_", f"(L{LIVING};)L{SOURCE};")
    registry = Object(SOURCES, {"f_268645_": {}})
    guard_source = runner.run(factory, registry, [guard])
    player_source = runner.run(factory, registry, [owner])
    initializer = Method(SOURCE, "<init>", f"(Lnet/minecraft/core/Holder;L{ENTITY};L{ENTITY};)V")
    mixed_source = runner.new(SOURCE)
    runner.run(initializer, mixed_source, ["mob_attack", guard, owner])
    for label, source, amount, expected in (
        ("guard_melee_cannot_impersonate_its_owner", guard_source, 4.0, False),
        ("owner_attribution_with_guard_direct_source_is_rejected", mixed_source, 4.0, False),
        ("real_player_secondary_source_remains_eligible", player_source, 4.0, True),
        ("zero_amount_is_rejected", player_source, 0.0, False),
        ("nan_amount_is_rejected", player_source, float("nan"), False),
    ):
        results[label] = bool(runner.run(REAL, None, [source, amount, owner]))
        require(results[label] is expected, f"Sweep damage attribution mismatch: {label}")
    return {"predicate_outcomes": results, "native_melee_damage_source_call": native["constant"]}


def main():
    checkpoint = json.loads(pinned_file(CHECKPOINT, CHECKPOINT_SHA).read_text())
    merge_bytes = MERGE.read_bytes()
    receipt = json.loads(merge_bytes)
    require(receipt["status"] == "PASS_OFFLINE_RELEASE_OVERLAY", "Missing merge acceptance")
    plan = receipt["candidate"]["changed_members"]
    guard = checkpoint["guard"]
    sweep = json.loads(pinned_record(checkpoint["sweep"]["result"]).read_text())["package_binding"]
    raw, binding = release_jar()
    require(receipt["release"] == binding, "Merge and runtime checks have different releases")
    decoder = read_decoder(PARSER)
    with (ZipFile(BytesIO(raw)) as base, ZipFile(pinned_record(sweep["prepared_private"])) as sweep_jar,
          ZipFile(pinned_record(guard["offline_rebuild"])) as guard_jar,
          ZipFile(pinned_file(SRG, receipt["resolved_archive_pins"][str(SRG)])) as srg):
        payload = {}
        for path, sha in plan.items():
            archive = sweep_jar if path.startswith(SWEEP) else guard_jar
            payload[path.removesuffix(".class")] = pinned_member(archive, path, sha)
        require(SWEEP in payload and MOB in payload and GUARD in payload, "Missing cross-feature overlay classes")
        providers = release_providers(plan)
        layout = class_layout(base, payload, decoder)
        inspected = (NET, REGISTRAR, VISUAL, COMBAT, MOB, SWEEP)
        classes = {name: CompiledClass.read(decoder, payload[name] if name in payload else base.read(name + ".class"))
                   for name in inspected}
        classes.update({name: CompiledClass.read(decoder, srg.read(name + ".class"))
                        for name in (SOURCE, SOURCES, NATIVE_MOB)})
        wire = check_registration(classes[NET], classes[REGISTRAR], classes[VISUAL])
        registrar = base.read(REGISTRAR + ".class")
        require(registrar.count(b"PLAY_TO_CLIENT") == 1, "Ambiguous registration negative control")
        wrong = CompiledClass.read(decoder, registrar.replace(b"PLAY_TO_CLIENT", b"PLAY_TO_SERVER"))
        wire["wrong_direction_rejected"] = rejection("Wrong visual packet direction", lambda: check_registration(
            classes[NET], wrong, classes[VISUAL]))
        wire["unchanged_network_class_sha256"] = {name + ".class": digest(base.read(name + ".class"))
                                                  for name in (NET, REGISTRAR, VISUAL)}
        require(not set(wire["unchanged_network_class_sha256"]) & plan.keys(), "Network bytes enter overlay")
        cross = shared_combat(classes)
    print(json.dumps({"status": "PASS_OFFLINE_RELEASE_COHABITATION",
                      "base": binding, "merge": {"path": str(MERGE.relative_to(ROOT)),
                                                 "sha256": digest(merge_bytes),
                                                 "merged_jar_sha256": receipt["candidate"]["sha256"]},
                      "tool": pin(Path(__file__).resolve()),
                      "class_providers": providers, "class_layout": layout, "wire": wire, "shared_combat": cross,
                      "game_starts": 0, "native_acceptance_credit": 0,
                      "limits": ["All indexed mods are searched conservatively regardless of side. "
                                 "JarJar is inspected as an inventory without running Forge's version selection.",
                                 "Wire evidence is registration and byte identity. No actual handshake or packet exchange.",
                                 "The combat cases execute selected release instructions with modeled actors and visibility. "
                                 "They do not simulate an actual event bus, chunk, tick order or client."]}, indent=2))

if __name__ == "__main__":
    main()
