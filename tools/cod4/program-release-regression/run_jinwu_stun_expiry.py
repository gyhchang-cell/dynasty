"""Distinguish an expired server stun from Jinwu's released synchronized phase."""

from copy import deepcopy
from functools import cache
import json
from pathlib import Path
import re

from deadline_loot_inputs import ROOT, checked, expect, inputs
from release_program import CompiledClass, Method, Object, OPCODES, read_decoder
from release_scalar import OWNER as SCALAR, ScalarEvaluator
from run_army_roster_recovery import method_signature
from run_fixture import AUDIT, Cursor, MC, PARSER, pin


JINWU = "com/dynasty/blueprint/elite/Jinwu"
TIMED = "com/dynasty/blueprint/combat/TimedAttack"
PHASE = "com/dynasty/blueprint/combat/AttackState"
SKILL = "com/dynasty/blueprint/combat/SkillDefinition"
VISUAL = "com/dynasty/blueprint/BlueprintVisualEvent"
MONSTER = MC + "world/entity/monster/Monster"
ENTITY = MC + "world/entity/Entity"
LEVEL = MC + "world/level/Level"
VEC = MC + "world/phys/Vec3"
TAG = MC + "nbt/CompoundTag"
DATA = MC + "network/syncher/SynchedEntityData"
ITEM = DATA + "$DataItem"
VALUE = DATA + "$DataValue"
ACCESSOR = MC + "network/syncher/EntityDataAccessor"
TRACKER = MC + "server/level/ServerEntity"
LISTENER = MC + "client/multiplayer/ClientPacketListener"
PACKET = MC + "network/protocol/game/ClientboundSetEntityDataPacket"
NATIVE = {
    DATA: "ddf62a8a011467b5679b8495f74ea5c9a1faa8a95eb416a0ad4728287118139a",
    ITEM: "714b650a1dd9a0ca5f8f6fa933a1173c49b3193f402b10f3ee1797cc2d60f56a",
    TRACKER: "84815fce5d26de1c5559d7c9d658f25936ca6aac2fed3f0289eb1b4b39d41bf7",
    LISTENER: "4e956d1e01b7c9bc4212bbac68a0e6f5dd49721008370ec679236f5df7aec862",
}
COMBAT = Method(JINWU, "m_8024_", "()V")
NO_AI_TICK = Method(JINWU, "m_8119_", "()V")
RENDER = Method(JINWU, "visualAnimation", "()Ljava/lang/String;")
SYNC = Method(JINWU, "sync", "()V")
READ = Method(JINWU, "m_7378_", f"(L{TAG};)V")
STATE = Method(TIMED, "state", f"(J)L{PHASE};")
SYNC_PACKET = Method(TRACKER, "m_8543_", "()V")
CLIENT_PACKET = Method(LISTENER, "m_6455_", f"(L{PACKET};)V")
ARRAY = "fixture/JinwuArray"
PRIOR = "resume-20261203/cod1-continuous-body-traces/restart-body-identity-and-jinwu-stun-selection.json"
PRIOR_SHA = "b9eb64ddaa599e2647023f9649b4b1404abbea8ad03937edec01629f0d57e426"
OLD_RUN = "docs/blueprint-cod1/ingame/local-20261011-jinwu-combat-network24"
MANIFEST_SHA = "d91e0caa2864b69612d10abb227e08c89aecca7dda59efce786f8fb92b5a7cdd"


class ClockVM(ScalarEvaluator):
    @cache
    def program(self, method):
        if (method.owner, method.name) in {(JINWU, "combat"), (DATA, "m_135375_")}:
            opcodes = OPCODES | {"newarray": 0xBC, "anewarray": 0xBD}
            body = {row["offset"]: (opcodes[row["op"]] if row["op"] in opcodes else int(row["op"][3:], 16),
                                     bytes.fromhex(row["operands_hex"]), row.get("constant"))
                    for row in self.classes[method.owner].method_body(method)}
        else:
            body = super().program(method)
        aliases = {0x61: 0x60, 0xAD: 0xB0}  # ladd and lreturn use Python integers.
        body = {pc: (0xB8, data, SCALAR + " / i2l / (I)J") if op == 0x85 else (aliases.get(op, op), data, ref)
                for pc, (op, data, ref) in body.items()}
        arrays = {0x32: "get / (Ljava/lang/Object;I)Ljava/lang/Object;", 0x2E: "get / (Ljava/lang/Object;I)I",
                  0xBE: "length / (Ljava/lang/Object;)I"}
        return {pc: (0xB8, data, ARRAY + " / " + arrays[op]) if op in arrays else (op, data, ref)
                for pc, (op, data, ref) in body.items()}


class ClockWorld:
    def __init__(self, classes, entity_id):
        self.vm = ClockVM(classes, self)
        self.saved_id = entity_id
        self.world = Object(LEVEL, {"f_46443_": False})
        self.now = 0
        self.no_ai = False
        self.charge_moves = 0
        self.data_keys = {name: i for i, name in enumerate(("SKILL", "PHASE", "START"))}
        self.phase = {k: Object(PHASE, {"key": k, "ordinal": i}) for i, k in enumerate(
            ("IDLE", "WINDUP", "ACTIVE", "RECOVERY", "STUN"),
        )}
        self.definitions = {i: Object(SKILL) for i in (341, 342, 343)}
        self.attack = Object(TIMED, {"current": None, "started": -1, "stunnedUntil": 0,
                                    "target": None, "cooldowns": {}, "fired": set()})
        self.server = self.actor(self.attack)
        self.client = self.actor(None)
        self.tracker = Object(TRACKER, {"f_8510_": self.server})
        self.listener = Object(LISTENER)
        self.sent = []
        self.target_searches = 0

    def actor(self, attack):
        actor = Object(JINWU, {"attack": attack, "f_20916_": 0, "f_21344_": Object("navigation"),
                              "velocity": self.vector(0.0, 0.0, 0.0), "nextChoice": 0})
        table = {i: Object(ITEM, {"f_135390_": i, "f_135391_": initial, "f_135392_": False})
                 for i, initial in enumerate((0, 0, -1))}
        actor.fields["f_19804_"] = Object(DATA, {"f_135344_": actor, "f_135345_": table,
                                              "f_135346_": Object("lock"), "f_135348_": False})
        return actor

    @staticmethod
    def vector(x, y, z):
        return Object(VEC, {"f_82479_": x, "f_82480_": y, "f_82481_": z})

    @staticmethod
    def evaluate(method):
        if method.owner == JINWU:
            return method.name in {"sync", "combat", "stun", "phase", "skillId", "enemy", COMBAT.name, NO_AI_TICK.name}
        return method.owner in {TIMED, ITEM} or method.owner == DATA and method.name not in {"m_135379_", "m_252804_"}

    @staticmethod
    def new(owner):
        return [] if owner == "java/util/ArrayList" else Object(owner)

    @staticmethod
    def instance_of(value, owner):
        if owner in ("java/lang/Integer", "java/lang/Long"):
            return isinstance(value, int)
        if owner == "java/lang/String":
            return isinstance(value, str)
        return isinstance(value, Object) and value.type_name == owner

    def static(self, owner, name, descriptor):
        if owner == JINWU:
            return self.definitions[342] if name == "CHARGE" else self.data_keys[name]
        if owner == PHASE:
            return self.phase[name]
        if owner in (MC + "sounds/SoundEvents", MC + "world/entity/MoverType"):
            return name
        raise ValueError(f"Unhandled static stun control {owner}.{name}")

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        key = owner, name
        if owner == ARRAY:
            return len(args[0]) if name == "length" else args[0][args[1]]
        if owner == TAG:
            defaults = {"m_128469_": {}, "m_128454_": 0, "m_128451_": 0, "m_128459_": 0.0, "m_128465_": []}
            if name == "m_128431_":
                return receiver.keys()
            if name == "m_128403_":
                return args[0] in receiver
            return receiver.get(args[0], defaults[name])
        if owner == VEC:
            if name == "<init>":
                receiver.fields.update(self.vector(*args).fields)
                return None
            if name == "m_165925_":
                return receiver.fields["f_82479_"] ** 2 + receiver.fields["f_82481_"] ** 2
            if name == "m_82490_":
                return self.vector(*(v * args[0] for v in receiver.fields.values()))
        if owner == JINWU:
            if name == "m_9236_":
                return self.world
            if name == "m_6084_":
                return True
            if name == "m_21224_":
                return False
            if name == "m_21525_":
                return self.no_ai
            if name == "m_5448_":
                self.target_searches += 1
                return None
            if name == "m_20184_":
                return receiver.fields["velocity"]
            if name == "m_20182_":
                return receiver.fields["position"]
            if name == "m_6478_":
                expect(args[0] == "SELF", "Charge tried a different movement type")
                self.charge_moves += 1  # No progress through the fixture wall.
                return None
            if name == "m_20334_":
                receiver.fields["velocity"] = self.vector(*args)
                return None
            if name in ("m_6710_", "m_5496_"):
                return None
            if name == "skill":
                return self.definitions.get(args[0])
        if key == (LEVEL, "m_46467_"):
            return self.now
        if key in {(MONSTER, "m_8024_"), (MONSTER, "m_8119_"), (VISUAL, "cancel")} or name == "m_26573_":
            return None
        if owner == PHASE:
            return list(self.phase.values()) if name == "values" else receiver.fields["ordinal"]
        if owner in ("java/lang/Integer", "java/lang/Long"):
            if name == "parseInt":
                return int(args[0])
            return args[0] if name == "valueOf" else receiver
        if owner == "java/lang/Math":
            return {"min": min, "max": max}[name](*args)
        if key == ("java/util/function/IntFunction", "apply"):
            return receiver(*args)
        if name == "clear":
            receiver.clear()
            return None
        if key == ("java/util/Set", "add"):
            added = args[0] not in receiver
            receiver.add(args[0])
            return added
        if key == ("java/util/Map", "put"):
            previous = receiver.get(args[0])
            receiver[args[0]] = args[1]
            return previous
        if key == ("java/util/Map", "getOrDefault"):
            return receiver.get(*args)
        if name == "iterator":
            return Cursor(receiver)
        if owner == "java/util/Iterator":
            return receiver.has_next() if name == "hasNext" else receiver.take()
        if key == ("java/util/List", "add"):
            receiver.append(args[0])
            return True
        if key in {("java/util/ArrayList", "<init>"), (ENTITY, "m_7350_"), (ENTITY, "m_269505_")}:
            return None
        if owner == DATA:
            if name == "m_135379_":
                return receiver.fields["f_135345_"][args[0]]
            if name == "m_252804_":
                return []
        if key == ("org/apache/commons/lang3/ObjectUtils", "notEqual"):
            return args[0] != args[1]
        if key == ("java/util/Objects", "equals"):
            return args[0] == args[1]
        if owner == "java/util/concurrent/locks/ReadWriteLock":
            return receiver
        if owner == "java/util/concurrent/locks/Lock":
            return None
        if owner == "it/unimi/dsi/fastutil/ints/Int2ObjectMap":
            return receiver.values() if name == "values" else receiver.get(args[0])
        if owner == VALUE:
            if name == "m_252847_":
                return Object(VALUE, {"f_252469_": args[0], "f_252511_": self.serializer(args[0]), "f_252525_": args[1]})
            return receiver.fields[name]
        if owner == ACCESSOR:
            return self.serializer(receiver)
        if key == (ENTITY, "m_20088_"):
            return receiver.fields["f_19804_"]
        if key == (ENTITY, "m_19879_"):
            return self.saved_id
        if owner == PACKET:
            if name == "<init>":
                receiver.fields.update(entity=args[0], values=args[1])
                return None
            return receiver.fields["entity" if name == "f_133143_" else "values"]
        if key == (TRACKER, "m_8538_"):
            packet = args[0]
            payload = {name: next(value.fields["f_252525_"] for value in packet.fields["values"]
                                  if value.fields["f_252469_"] == i)
                       for name, i in self.data_keys.items()
                       if any(value.fields["f_252469_"] == i for value in packet.fields["values"])}
            self.sent.append(payload)
            self.listener.fields["f_104889_"] = Object("client_world")
            self.listener.fields["f_104888_"] = Object("client_executor")
            self.vm.run(CLIENT_PACKET, self.listener, [packet])
            return None
        if owner == MC + "network/protocol/PacketUtils":
            return None
        if owner == MC + "client/multiplayer/ClientLevel" and name == "m_6815_":
            return self.client if args[0] == self.saved_id else None
        raise ValueError(f"Unhandled stun fixture call {method}")

    def serializer(self, key):
        return "LONG" if key == self.data_keys["START"] else "INT"

    def flush(self):
        start = len(self.sent)
        self.vm.execute(SYNC_PACKET, {0: self.tracker}, 0, stop_before=44)
        return self.sent[start:]

    def read_attack(self, tag):
        self.vm.execute(READ, {0: self.server, 1: {"EliteAttack": deepcopy(tag)}}, 138)
        self.flush()

    def observe(self):
        state = self.vm.invoke(STATE, self.attack, [self.now]).fields["key"]
        data = self.client.fields["f_19804_"].fields["f_135345_"]
        expect(data[0].fields["f_135391_"] == 0 and not self.client.fields["f_20916_"],
               "The idle-body slice requires zero skill and base hurt time")
        clip = self.vm.execute(RENDER, {0: self.client}, 62)
        return {"world_tick": self.now, "logical_phase": state,
                "server_synced_phase": self.synced(self.server), "client_phase": self.synced(self.client),
                "clip_selector": clip}

    def synced(self, actor):
        table = actor.fields["f_19804_"].fields["f_135345_"]
        return list(self.phase)[table[self.data_keys["PHASE"]].fields["f_135391_"]]


def archived_samples():
    prior = checked(AUDIT / PRIOR, PRIOR_SHA)
    source = json.loads(prior.read_text())
    trace = source["restart_same_uuid_and_action"]["jinwu-combat-network24"]
    identity = trace["entity_uuid"]
    saved, restored = [json.loads(checked(ROOT / trace[k]["path"], trace[k]["sha256"]).read_text())
                       for k in ("saved", "first_native_tick")]
    expect(saved["actor"]["uuid"] == restored["actor"]["uuid"] == identity
           and saved["actor"]["attack"] == restored["actor"]["attack"]
           and saved["actor"]["phase"] == restored["actor"]["phase"] == "RECOVERY",
           "First historical reloaded tick no longer matches its saved attack")
    evidence = []
    seed = None
    for documented in source["jinwu_server_reported_stun_after_saved_deadline"]:
        ref = documented["original"]
        raw = json.loads(checked(ROOT / ref["path"], ref["sha256"]).read_text())
        episode = []
        for item in raw["samples"]:
            a, tick = item["actor"], item["tick"]
            if a["uuid"] != identity or a["phase"] != "STUN" or a["skill"] != 0:
                continue
            until = int(re.search(r"StunUntil:(\d+)L", a["attack"])[1])
            if tick >= until:
                episode.append((tick - until, until, tick, a))
        worst = max(episode, key=lambda row: row[0])
        elapsed, until, tick, actor = worst
        evidence.append({"raw_source": ref, "entity_uuid": identity, "numeric_id": actor["entityId"],
                         "expired_samples": len(episode), "stun_until": until, "sample_tick": tick,
                         "max_expired_ticks": elapsed})
        if seed is None:
            values = re.search(r"Cooldowns:\{([^}]*)\}", actor["attack"])[1]
            cooldowns = {k: int(v.removesuffix("L")) for k, v in (chunk.split(":") for chunk in values.split(","))}
            tag = {k: float(re.search(r"(?:^|[,{])" + k + r":([-+\de.E]+)d", actor["attack"])[1])
                   for k in ("X", "Y", "Z", "DX", "DY", "DZ")}
            seed = tag | {"Started": -1, "Skill": 0, "StunUntil": until, "Cooldowns": cooldowns, "Fired": []}
    expect([(x["expired_samples"], x["max_expired_ticks"]) for x in evidence] == [(237, 458), (42, 202)],
           "Archived same-entity stun trace changed")
    clients = {}
    for role, observed in source["jinwu_resumed_client_renderer_observation"].items():
        ref = observed["observed_renderer_state"]
        raw = json.loads(checked(ROOT / ref["path"], ref["sha256"]).read_text())
        expect(raw["actor"]["uuid"] == identity and raw["actor"]["phase"] == observed["phase"] == "STUN",
               "Archived renderer identity or phase changed")
        clients[role] = {"raw_source": ref, "tick": raw["tick"], "phase": raw["actor"]["phase"]}
    reload = {"saved": trace["saved"], "first_native_tick": trace["first_native_tick"], "entity_uuid": identity,
              "phase": "RECOVERY", "same_attack_snbt": True}
    return pin(prior), evidence, clients, reload, seed


def recorded_runtime(current):
    manifests = [checked(ROOT / (OLD_RUN + suffix) / "native-runtime-manifest.json", MANIFEST_SHA)
                 for suffix in ("", "-resume")]
    data = json.loads(manifests[0].read_text())
    decoder = read_decoder(PARSER)
    binds = {}
    frozen = {}
    for owner in (JINWU, TIMED):
        name = owner + ".class"
        [(path, expected)] = [(Path(tree["runtime"]) / name, entry["sha256"]) for tree in data["trees"]
                             for entry in tree["entries"] if entry["path"] == name]
        path = checked(path, expected)
        binds[owner] = pin(path)
        frozen[owner] = CompiledClass.read(decoder, path.read_bytes())

    def signature(cls, name):
        method, = (entry for entry in cls.scope["methods"] if entry["name"] == name)
        return method_signature(method, cls)

    clock_equal = {name: signature(frozen[TIMED], name) == signature(current[TIMED], name) for name in ("state", "stun")}
    expect(all(clock_equal.values()), "Original native stun clock differs in deadline logic")
    anchors = {}
    for build, cls, reader, no_ai in (
        ("original_launched", frozen[JINWU], "readAdditionalSaveData", "isNoAi"),
        ("current_release", current[JINWU], READ.name, "m_21525_"),
    ):
        rows = signature(cls, "combat")
        [after_attack] = [i for i, r in enumerate(rows) if r[0] == 20 and " / current / " in str(r[2])]
        jump, opcode, delta = rows[after_attack + 1]
        expect(opcode == "op_c6", "Combat no longer skips the active body when the skill is null")
        landing = jump + int.from_bytes(bytes.fromhex(delta), "big", signed=True)
        [sync] = [pc for pc, op, ref in rows if " / sync / " in str(ref)]
        [next_choice_gate] = [pc for pc, op, ref in rows if f" / {no_ai} / " in str(ref)]
        expect(sync < landing < next_choice_gate and not any(" / sync / " in str(ref) for pc, _, ref in rows if pc >= landing),
               "The no-skill path now refreshes the tracked phase")
        [restored_sync] = [pc for pc, op, ref in signature(cls, reader) if " / sync / " in str(ref)]
        [hurt_clip] = [pc for pc, op, ref in signature(cls, "visualAnimation") if ref == "hurt"]
        anchors[build] = {"null_skill_jump": jump, "skipped_sync_call": sync, "null_skill_target": landing,
                          "read_sync_call": restored_sync, "hurt_choice": hurt_clip}
    return {"runtime_manifests": [pin(path) for path in manifests], "readback_classes": binds,
            "equal_stun_clock_method_signatures": clock_equal, "combat_and_render_sites": anchors}


def replay(classes, episode, seed):
    until = seed["StunUntil"]
    w = ClockWorld(classes, episode["numeric_id"])
    w.now = until - 40
    w.read_attack(seed | {"StunUntil": 0})
    # Use the recorded charge's starting tick (121) and boundary (191).
    # Supply the pre-collision action and contact flag, then run combat itself.
    expect(w.now == 151, "The first historical window's collision control drifted")
    w.attack.fields.update(current=w.definitions[342], started=121)
    w.server.fields.update(position=w.vector(seed["X"], seed["Y"], seed["Z"]), f_19862_=True)
    w.vm.invoke(COMBAT, w.server, [])
    expect(w.charge_moves == 1 and w.flush() == [{"PHASE": 4}] and w.attack.fields["stunnedUntil"] == until
           and w.attack.fields["current"] is None, "Release charge contact did not cancel and publish its stun")
    controls = []
    anchors = {until - 1, until, until + 1, episode["sample_tick"]}
    first_tick = w.now + 1
    for now in range(first_tick, episode["sample_tick"] + 1):
        w.now = now
        w.vm.invoke(COMBAT, w.server, [])
        updates = w.flush()
        expect(not updates, f"Unexpected phase packet without a target at tick {now}")
        if now not in anchors:
            continue
        row = w.observe()
        row["entity_data_updates"] = updates
        expected = "STUN" if now < until else "IDLE"
        expect(row["logical_phase"] == expected and row["clip_selector"] == "hurt"
               and row["server_synced_phase"] == row["client_phase"] == "STUN" and not row["entity_data_updates"],
               "Unexpected live Jinwu result at the deadline")
        controls.append(row)
    expect(w.target_searches and {str(k): v for k, v in w.attack.fields["cooldowns"].items()} == seed["Cooldowns"],
           "Expiry comparison did not reach target selection or changed real skill cooldowns")

    w.vm.invoke(SYNC, w.server, [])
    changed = w.flush()
    after_sync = w.observe()
    expect(changed == [{"PHASE": 0}] and after_sync["clip_selector"] == "idle" and not w.flush(),
           "A forced single resynchronization did not send only IDLE")

    reloads = {}
    for name, offset in (("before_deadline", -1), ("at_deadline", 0), ("after_deadline", 1),
                         ("historical_max_expired_tick", episode["max_expired_ticks"])):
        f = ClockWorld(classes, episode["numeric_id"])
        f.now = until + offset
        f.read_attack(seed)
        first = f.observe()
        f.no_ai = True
        f.now = max(until + 1, f.now + 1)
        f.vm.invoke(NO_AI_TICK, f.server, [])
        second = f.observe()
        clip = "hurt" if offset < 0 else "idle"
        expect(first["clip_selector"] == second["clip_selector"] == clip
               and second["logical_phase"] == "IDLE" and not f.flush(), "Current read or no-AI tick behavior changed")
        reloads[name] = {"after_read": first, "after_no_ai_tick_past_deadline": second}
    return {"charge_contact": {"charge_started": 121, "synthetic_contact_at": until - 40, "published_stun_until": until},
            "consecutive_post_contact_ticks": episode["sample_tick"] - first_tick + 1,
            "live_without_target": controls, "isolated_resync": after_sync | {"entity_data_updates": changed},
            "reload_controls": reloads, "retained_cooldowns": w.attack.fields["cooldowns"]}


def main():
    prior, episodes, clients, reload, seed = archived_samples()
    classes, binding = inputs({JINWU, TIMED, PHASE, SKILL}, NATIVE)
    calls = {m.name: {r["offset"]: r for r in classes[JINWU].method_body(m)} for m in (RENDER, READ)}
    expect(calls[RENDER.name][17]["op"] == "op_aa" and calls[RENDER.name][63]["constant"].endswith("f_20916_ / I")
           and calls[READ.name][143]["constant"] == "EliteAttack", "Pinned client or read slice moved")
    receipt = {"scope": "Jinwu expired authoritative stun and independently sent synced phase",
               "prior": prior, "archive_same_actor": episodes, "archive_renderer_observations": clients,
               "archived_first_reload": reload, "historical_class_readback": recorded_runtime(classes),
               "binding": binding, "runtime_replay": replay(classes, episodes[0], seed),
               "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
               "limits": ["Executes the released AI, clock, save-read suffix, body choice, tracked data dirty logic and "
                          "packet handlers. Entity membership, accessors, serialization transport and base movement use "
                          "fixture objects; no native game tick, wire transmission or GeckoLib animation was rendered."]}
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
