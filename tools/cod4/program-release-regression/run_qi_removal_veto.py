"""Execute the release Qi cleanse through Forge's cancellable removal path."""

from collections import Counter
import gzip
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from release_program import Evaluator, Method, Object
from verify_sweep_guard_compat import release_mods
from verify_sweep_guard_merge import (
    AUDIT, FORGE, PARSER, SRG, CompiledClass, digest, pin, pinned_file, read_decoder,
    release_jar, require, unique_entries,
)


QI = "com/dynasty/expansion/QiConstitution"
EFFECTS = "com/dynasty/expansion/ExpansionEffects"
PRESENTATION = "com/dynasty/expansion/EffectPresentation"
EQUIPMENT = "com/dynasty/expansion/EquipmentBehaviors"
LIVING = "net/minecraft/world/entity/LivingEntity"
PLAYER = "net/minecraft/server/level/ServerPlayer"
LEVEL = "net/minecraft/world/level/Level"
EFFECT = "net/minecraft/world/effect/MobEffect"
INSTANCE = EFFECT + "Instance"
REGISTRY_OBJECT = FORGE + "registries/RegistryObject"
REMOVE = FORGE + "event/entity/living/MobEffectEvent$Remove"
PUZZLES = "fuzs/puzzleslib/api/event/v1/entity/living/MobEffectEvents"
BRIDGE = "fuzs/puzzleslib/impl/event/ForgeEventInvokerRegistryImpl.class"
TICK = FORGE + "event/entity/living/LivingEvent$LivingTickEvent"
CHANGE = FORGE + "event/entity/living/LivingEquipmentChangeEvent"
TICK_HANDLER = Method(QI, "tick", f"(L{TICK};)V")
CHANGE_HANDLER = Method(QI, "equipment", f"(L{CHANGE};)V")
REMOVE_HANDLER = Method(PRESENTATION, "removed", f"(L{REMOVE};)V")
SRG_SHA = "0040e7adc08e31da5c07b9c5e264a2847881c6a896a002616674adea868566d6"
COVERAGE = AUDIT / "native-verified.log.gz"
COVERAGE_SHA = "11d49aa3b1a1fa1df3358fb843633e7eb5dfeb9cb66b34611f5532feea90387b"


class ActiveEffects:
    def __init__(self, veto):
        self.veto = veto
        self.log = []
        self.effects = {name: Object(EFFECT, {"name": name}) for name in ("YIN", "YANG", "STAGGER")}
        self.level = Object(LEVEL, {"day": True})
        self.player = Object(PLAYER, {"f_20945_": {}, "pieces": {}, "modifiers": set()})
        self.executor = None

    def apply_initial(self, name):
        effect = self.effects[name]
        self.player.fields["f_20945_"][effect] = Object(INSTANCE, {"type": effect})
        self.player.fields["modifiers"].add(effect)

    def set_condition(self, day, armor, count):
        self.level.fields["day"] = day
        self.player.fields["pieces"] = {armor: count}

    @staticmethod
    def evaluate(method):
        return method.owner == QI or (method.owner == LIVING and method.name in ("m_6234_", "m_21195_", "m_21023_"))

    @staticmethod
    def instance_of(instance, owner):
        return isinstance(instance, Object) and instance.type_name == owner

    @staticmethod
    def new(owner):
        require(owner == REMOVE, f"Unsupported Qi fixture allocation: {owner}")
        return Object(owner)

    def static(self, owner, name, _):
        if owner == EFFECTS:
            return self.effects[name]
        require((owner, name) == (FORGE + "common/MinecraftForge", "EVENT_BUS"), "Unexpected static field")
        return "modeled event bus"

    def invoke(self, method, receiver, values):
        key = method.owner, method.name
        if key == (REGISTRY_OBJECT, "get"):
            return receiver
        if key == (PLAYER, "m_9236_"):
            return self.level
        if key == (LEVEL, "m_46461_"):
            return receiver.fields["day"]
        if key == (EQUIPMENT, "pieces"):
            player, armor = values
            return player.fields["pieces"].get(armor, 0)
        if method.owner == PLAYER and method.name in ("m_21195_", "m_21023_"):
            return self.executor.run(Method(LIVING, method.name, method.descriptor), receiver, values)
        if key == ("java/util/Map", "containsKey"):
            return values[0] in receiver
        if key == ("java/util/Map", "remove"):
            return receiver.pop(values[0], None)
        if key == (LIVING, "m_7285_"):
            effect = values[0].fields["type"]
            self.log.append(("native_cleanup_callback", effect.fields["name"]))
            receiver.fields["modifiers"].remove(effect)
            return None
        if key == (REMOVE, "<init>"):
            entity, effect = values
            receiver.fields.update(entity=entity, effect=effect, canceled=self.veto == "earlier")
            return None
        if key == (FORGE + "eventbus/api/IEventBus", "post"):
            event, = values
            self.log.append(("remove_event", event.fields["effect"].fields["name"]))
            self.executor.run(REMOVE_HANDLER, None, [event])
            return event.fields["canceled"] or self.veto == "same_priority_after_presentation"
        if key == (PRESENTATION, "clear"):
            self.log.append(("presentation_clear_requested", values[1].fields["name"]))
            return None
        if method.owner in (REMOVE, CHANGE, TICK):
            if method.name == "isCanceled":
                return receiver.fields["canceled"]
            if method.name == "getEntity":
                return receiver.fields["entity"]
            if method.name == "getEffect":
                return receiver.fields["effect"]
            if method.name == "getEffectInstance":
                return receiver.fields["entity"].fields["f_20945_"].get(receiver.fields["effect"])
        raise ValueError(f"Unsupported Qi fixture call: {method}")

    def snapshot(self):
        return {"active": sorted(effect.fields["name"] for effect in self.player.fields["f_20945_"]),
                "modeled_modifiers": sorted(effect.fields["name"] for effect in self.player.fields["modifiers"]),
                "calls": list(self.log)}


def removal_veto(classes, handler, condition, names):
    state = ActiveEffects("earlier")
    state.executor = Evaluator(classes, state)
    state.set_condition(*condition)
    target, retained = names
    state.apply_initial(target)
    state.apply_initial(retained)
    event = Object(handler.descriptor[2:-3], {"entity": state.player})

    def run(veto, active, calls):
        state.veto = veto
        state.log.clear()
        state.executor.run(handler, None, [event])
        outcome = state.snapshot()
        require(outcome == {"active": sorted(active), "modeled_modifiers": sorted(active), "calls": calls},
                f"Unexpected Qi removal outcome: {condition}/{veto}/{outcome}")
        return outcome

    requested = ("remove_event", target)
    clear = ("presentation_clear_requested", target)
    cleanup = ("native_cleanup_callback", target)
    return {
        "already_cancelled_skips_clear_and_cleanup": run("earlier", names, [requested]),
        "modeled_same_priority_later_veto_retains_effect_after_clear_request":
            run("same_priority_after_presentation", names, [requested, clear]),
        "next_callback_retries_and_removes_when_veto_is_gone":
            run("allowed", [retained], [requested, clear, cleanup]),
        "already_cleansed_second_callback_is_quiet": run("allowed", [retained], []),
    }


def existing_coverage():
    raw = gzip.decompress(COVERAGE.read_bytes())
    require(digest(raw) == COVERAGE_SHA and b"All 6 required tests passed" in raw, "Qi native archive drift")
    batches = ("cod4_yang_expiry", "qi_transition", "qi_partial", "qi_day", "cod4_yang_primary", "qi_night")
    require(all(f"'{batch}:1'".encode() in raw for batch in batches), "Missing original Qi native batches")
    network = AUDIT / "network-acceptance/report.json"
    main_report = json.loads(network.read_text())
    require(main_report["authoritative_run"] == "run-03", "Wrong archived network run")
    return {"earlier_native_batches": list(batches), "native_log": pin(COVERAGE),
            "network_report": pin(network), "network_run": main_report["authoritative_run"]}


def packaged_remove_listeners(decoder):
    counts = Counter()
    references = []
    bridge = None
    for archive, label, category in release_mods():
        counts[category] += 1
        for name in unique_entries(archive):
            if not name.endswith(".class"):
                continue
            data = archive.read(name)
            if REMOVE.encode() in data or PUZZLES.encode() in data:
                references.append({"archive": label, "class": name, "member_sha256": digest(data)})
                if name == BRIDGE:
                    require(bridge is None, "Duplicate Puzzles Lib bridge")
                    bridge = CompiledClass.read(decoder, data)
    require(bridge is not None, "Missing released Puzzles Lib remove-event bridge")
    [method] = [m for m in bridge.scope["methods"] if f"L{REMOVE};" in m["descriptor"]]
    [setup] = [m for m in bridge.scope["methods"] if m["name"] == "registerEventHandlers"]
    instructions = setup["instructions"]
    [event] = [i for i, row in enumerate(instructions) if row.get("constant") == REMOVE]
    require(instructions[event - 1].get("constant") == PUZZLES + "$Remove", "Wrong removal callback adapter")
    require(instructions[event + 1]["op"] == "invokedynamic" and
            " / register / " in instructions[event + 2].get("constant", ""), "Removal bridge not registered")
    _, slot, _ = bridge.scope["cp"][int(instructions[event + 1]["operands_hex"][:4], 16)]
    require(bridge.scope["boot"][slot]["arguments"][1] ==
            f"handle 6 {BRIDGE.removesuffix('.class')} / {method['name']} / {method['descriptor']}",
            "Removal registration points at a different bridge")
    calls = [row["constant"] for row in method["instructions"] if row["op"].startswith("invoke")]
    [interrupt, cancel] = calls[-2:]
    require("EventResult / isInterrupt / ()Z" in interrupt and f"{REMOVE} / setCanceled / (Z)V" == cancel,
            "Puzzles Lib cancellation boundary drifted")
    direct_consumers = [row for row in references if not row["class"].startswith("fuzs/puzzleslib/")
                        and row["class"] != PRESENTATION + ".class"]
    return {"archive_counts": dict(counts), "constant_pool_references": sorted(references, key=lambda r: r["class"]),
            "bridge_registration_offset": instructions[event + 2]["offset"], "bridge_calls": calls,
            "typed_consumers_beyond_dynasty_and_puzzles_lib": direct_consumers}


def main():
    raw, release = release_jar()
    decoder = read_decoder(PARSER)
    with ZipFile(BytesIO(raw)) as archive, ZipFile(pinned_file(SRG, SRG_SHA)) as srg:
        payload = {name: archive.read(name + ".class") for name in (QI, PRESENTATION)}
        payload[LIVING] = srg.read(LIVING + ".class")
    classes = {name: CompiledClass.read(decoder, data) for name, data in payload.items()}
    outcomes = {
        "night_disha_four_yang_at_living_tick": removal_veto(classes, TICK_HANDLER, (False, "disha", 4),
                                                           ("YANG", "STAGGER")),
        "day_tiangang_four_yin_on_equipment_change": removal_veto(classes, CHANGE_HANDLER, (True, "tiangang", 4),
                                                                ("YIN", "YANG")),
    }
    print(json.dumps({
        "scope": "COD4-8 native effect-removal cancellation boundary",
        "status": "PASS_OFFLINE_VETO_AND_RETRY",
        "release": release, "forge_srg": pin(SRG), "tool": pin(Path(__file__).resolve()),
        "classes": {name: digest(data) for name, data in payload.items()},
        "prior_coverage_reused": existing_coverage(),
        "released_typed_listener_intake": packaged_remove_listeners(decoder),
        "cases": outcomes,
        "limits": [
            "Prior native gameplay scenarios are read back from logs without replay.",
            "Selected release and SRG instructions execute in a Python model. "
            "Other Forge listeners, attribute modifiers and client rendering are modeled boundaries.",
            "A same-priority listener after Dynasty is injected as a counterexample. "
            "The case provides no evidence that a distributed mod actually posts that veto.",
            "Typed listener inventory does not model generic event hooks, transformed classes or listener order.",
        ],
        "game_starts": 0, "native_acceptance_credit": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
