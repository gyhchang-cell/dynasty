"""Run shipped Shanxiao contact, body selection and GeckoLib clock code with synthetic walls."""

from collections import deque
from functools import cache
from io import BytesIO
import json
import math
import sys
from zipfile import ZipFile

from deadline_loot_inputs import ROOT, SHARED, body_hash, checked, inputs
from release_program import CompiledClass, Method, Object, read_decoder
from run_fixture import AUDIT, MC, PARSER, pin
from run_jinwu_stun_expiry import ClockWorld, ITEM, NATIVE


MODEL = AUDIT / "resume-20261203/shanxiao-climb-controller"
checked(MODEL / "replay_release_clock.py", "5059990e69e1875d186736399f61cb0729ec47334da3bb172f595b9d23831c7b")
checked(MODEL / "readback.py", "ac3818bfb31028b4a02da12080c4586290fb5b087b6a5471484dd154fe54bb7b")
sys.path.insert(0, str(MODEL))
from replay_release_clock import (  # noqa: E402
    ADJUST, ANIM, CLOCK_END, CTRL, ENTITY, GECKO, GECKO_JAR, ID,
    KIND, LOOP, PROCESS, QUEUE, SUB, ClockEvaluator, Inputs,
)


DIR = MC + "core/Direction"
VEC = MC + "world/phys/Vec3"
LEVEL = MC + "world/level/Level"
DATA = MC + "network/syncher/SynchedEntityData"
HIT = MC + "world/phys/BlockHitResult"
HIT_TYPE = MC + "world/phys/HitResult$Type"
CLIP = MC + "world/level/ClipContext"
STATE = GECKO + "AnimationState"
RAW = GECKO + "RawAnimation"
PROFILE = "com/dynasty/blueprint/AnimationProfile"
PLAY = "software/bernie/geckolib/core/object/PlayState"
OPS = "fixture/WallOpcodes"
EVENTS = "com/dynasty/worldevent/DynastyWorldEventManager"
ECOLOGY = "com/dynasty/blueprint/EcologyManager"
TICK = Method(ENTITY, "tickCombat", "()V")
CONTACT = Method(ENTITY, "updateClimbContact", "()V")
PREDICATE = Method(ENTITY, "lambda$registerControllers$15", f"(L{STATE};)L{PLAY};")
SET = Method(CTRL, "setAnimation", f"(L{RAW};)V")
DISPATCH = Method(CTRL, "process", f"(Lsoftware/bernie/geckolib/core/animatable/model/CoreGeoModel;"
                                  f"L{STATE};Ljava/util/Map;Ljava/util/Map;DZ)V")
ASSET = f"assets/dynasty/animations/blueprint/{ID}.animation.json"
GECKO_SOURCES = ROOT / "docs/art/armor-gecko-bake-20261111/geckolib-4.8.4-sources.jar"
WALL_DEFAULTS = {"CLIMBING": False, "CLIMB_FACE": -1, "CLIMB_START": -1, "CLIMB_DISTANCE": 0.0}
WALL_SERIALIZERS = ("BOOLEAN", "BYTE", "LONG", "FLOAT")
SET_DATA = Method(DATA, "m_135381_", "(Lnet/minecraft/network/syncher/EntityDataAccessor;Ljava/lang/Object;)V")
# Vanilla Direction 2D data values: SOUTH, WEST, NORTH, EAST.
FACES = ((0, 1), (-1, 0), (0, -1), (1, 0))


class WallVM(ClockEvaluator):
    @cache
    def program(self, method):
        conversions = {0x8A: "l2d / (J)D", 0x91: "i2b / (I)B"}
        arrays = {0xBC: "array / (I)Ljava/lang/Object;", 0xBE: "length / (Ljava/lang/Object;)I",
                  0x31: "load / (Ljava/lang/Object;I)D", 0x52: "store / (Ljava/lang/Object;ID)V"}
        aliases = {0xAD: 0xB0}
        instructions = {}
        for pc, (op, operands, ref) in super().program(method).items():
            if op in conversions or op in arrays:
                instructions[pc] = (0xB8, operands, OPS + " / " + (conversions | arrays)[op])
            elif op == 0xB6 and ref == f"{CTRL} / adjustTick / (D)D":
                instructions[pc] = (op, operands, OPS + " / virtualAdjustTick / (D)D")
            else:
                instructions[pc] = (aliases.get(op, op), operands, ref)
        return instructions


class Scene(Inputs):
    def __init__(self, classes, clips):
        super().__init__(classes)
        self.vm = WallVM(classes, self)
        for name in ("CENTIPEDE", "MINING_SPIDER", "SCORPION", "TREE"):
            self.kinds[name] = Object(KIND)
        self.faces = [Object(DIR, {"index": i, "xz": xz}) for i, xz in enumerate(FACES)]
        self.world = Object(LEVEL, {"time": 0, "f_46443_": False})
        self.terrain = {}
        self.loaded = True
        self.rays = []
        self.motion = (0.0, 0.0, 0.0)
        self.tracked = WALL_DEFAULTS.copy()
        self.tracked.update(SKILL=0, START=-1, SPEED=1., PHASE=0, HOOK_TARGET=-1, HOOK_EXPIRES=-1, BUFF_TARGET=-1)
        self.writes = []
        self.mob = Object(ENTITY, {"kind": self.kinds["BEAST"], "army": None, "world": self.world,
                                   "animationPartial": 0.0, "lastAnimationStart": -1,
                                   "skillId": 0, "skillStartTime": -1, "actionAge": 0.0,
                                   "alive": True, "dying": False, "f_20916_": 0,
                                   "f_19804_": Object(DATA, self.tracked), "linkUntil": 0, "highGround": None,
                                   "attack": Object("com/dynasty/blueprint/combat/TimedAttack"),
                                   "f_21344_": Object(MC + "world/entity/ai/navigation/PathNavigation")})
        self.controller = Object(SUB, {"this$0": self.mob, "animatable": self.mob, "tickOffset": 0.0,
                                       "animationState": self.states["STOPPED"], "currentRawAnimation": None,
                                       "needsAnimationReload": False, "lastModel": Object("model"),
                                       "currentAnimation": None, "shouldResetTick": False, "loop_resets": 0,
                                       "animationSpeedModifier": object(), "transitionLength": 0.0,
                                       "lastPollTime": -1.0, "animationQueue": deque(),
                                       "justStartedTransition": False, "justStopped": True, "isJustStarting": True})
        self.clips = clips
        self.queue_builds = 0
        self.explicit_resets = 0
        self.navigation_stops = 0
        self.visual_cancels = 0
        self.combat_gate = None

    @staticmethod
    def evaluate(method):
        if method.owner == ENTITY:
            return method in (CONTACT, PREDICATE) or method.name in {
                "clearClimbContact", "climbFace", "climbStartTime", "m_6147_", "visualAnimation",
                "cancelAction", "finishAction", "syncHook",
            }
        return method == SET or method.owner == CTRL and method.name == "forceAnimationReset" or Inputs.evaluate(method)

    @staticmethod
    def new(owner):
        return Object(owner)

    @staticmethod
    def instance_of(value, owner):
        return (isinstance(value, Object) and value.type_name == owner
                or owner in ("java/lang/Boolean", "java/lang/Byte", "java/lang/Long") and isinstance(value, int)
                or Inputs.instance_of(value, owner))

    def static(self, owner, name, descriptor):
        if owner == ENTITY and name in self.tracked:
            return name
        if owner in (DIR + "$Plane", DIR + "$Axis", HIT_TYPE, CLIP + "$Block", CLIP + "$Fluid", PLAY,
                     MC + "world/entity/ai/attributes/Attributes"):
            return sys.intern(name)
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == OPS:
            if name == "virtualAdjustTick":
                return self.vm.run(ADJUST, receiver, args)
            if name == "store":
                args[0][args[1]] = args[2]
                return None
            return {"array": lambda n: [0] * n, "length": len, "load": lambda a, i: a[i],
                    "l2d": float, "i2b": lambda n: (n + 128) % 256 - 128}[name](*args)
        if owner == DATA:
            if name == "m_135370_":
                return receiver.fields[args[0]]
            if name == "m_135381_":
                self.writes.append(tuple(args))
                receiver.fields[args[0]] = args[1]
                return None
        if owner in {"java/lang/Boolean", "java/lang/Integer", "java/lang/Long", "java/lang/Byte", "java/lang/Float"}:
            if (owner, name) == ("java/lang/Boolean", "valueOf"):
                return bool(args[0])
            return args[0] if name == "valueOf" else receiver
        if owner in (EVENTS, ECOLOGY):
            return self.combat_gate == name
        if owner == MC + "world/entity/ai/navigation/PathNavigation" and name == "m_26573_":
            self.navigation_stops += 1
            return None
        if owner == "com/dynasty/blueprint/BlueprintVisualEvent" and name == "cancel":
            self.visual_cancels += 1
            return None
        if owner == "com/dynasty/blueprint/combat/TimedAttack":
            if name == "cancel":
                return None
            if name == "state":
                return Object("com/dynasty/blueprint/combat/AttackState")
        if owner == "com/dynasty/blueprint/combat/AttackState" and name == "ordinal":
            return 0
        if owner == DIR:
            if name == "m_122407_":
                return self.faces[args[0]]
            idx, (x, z) = receiver.fields["index"], receiver.fields["xz"]
            return {"m_122416_": idx, "m_122429_": x, "m_122431_": z, "m_122424_": self.faces[(idx + 2) % 4],
                    "m_122434_": "X" if x else "Z"}[name]
        if owner == DIR + "$Plane" and name == "iterator":
            return deque(self.faces)
        if owner == "java/util/Iterator":
            return bool(receiver) if name == "hasNext" else receiver.popleft()
        if owner == MC + "core/BlockPos" and name == "m_274446_":
            return tuple(map(math.floor, args[0]))
        if owner == CLIP and name == "<init>":
            receiver.fields["from"], receiver.fields["to"] = args[:2]
            return None
        if owner == LEVEL and name == "m_46805_":
            return self.loaded
        if owner == LEVEL and name == "m_45547_":
            return self.ray(args[0])
        if owner == HIT:
            return receiver.fields[name]
        if owner == VEC:
            if name == "m_82520_":
                return tuple(a + b for a, b in zip(receiver, args, strict=True))
            if name == "m_82546_":
                return tuple(a - b for a, b in zip(receiver, args[0], strict=True))
            if name == "m_165924_":
                return math.hypot(receiver[0], receiver[2])
            if name == "m_165925_":
                return receiver[0] ** 2 + receiver[2] ** 2
        if owner == ENTITY and name in {"m_20182_", "m_20205_", "m_20206_", "m_20184_",
                                       "animationProfile", "blueprintId", "m_21133_", "m_20142_"}:
            return {"m_20182_": (0., 0., 0.), "m_20205_": 1., "m_20206_": 2.,
                    "m_20184_": self.motion, "animationProfile": Object(PROFILE),
                    "blueprintId": ID, "m_21133_": 0.3, "m_20142_": False}[name]
        if owner == ENTITY and name in {"m_5448_", "m_6710_", "m_20186_"}:
            if name == "m_6710_":
                receiver.fields["target"] = args[0]
                return None
            return receiver.fields["target"] if name == "m_5448_" else 0.0
        if owner == MC + "world/entity/LivingEntity" and name == "m_20186_":
            return 0.0
        if owner == MC + "world/entity/monster/Monster" and name == "m_6147_":
            return False
        if owner == "java/lang/Math" and name in ("abs", "round"):
            return abs(args[0]) if name == "abs" else math.floor(args[0] + 0.5)
        if owner == PROFILE:
            if name == "loops":
                return self.clips[args[0]]["loop"]
            if name == "playbackRate":
                return 1.0
        if owner == CTRL and name == "setAnimationSpeed":
            return receiver
        if owner == CTRL and name == "handleAnimationState":
            return self.vm.run(PREDICATE, self.mob, args)
        if owner == CTRL and name in ("createInitialQueues", "saveSnapshotsForAnimation"):
            return None
        if owner == CTRL and name == "processCurrentAnimation":
            tick, time, strict = args
            loc = {0: receiver, 1: tick, 3: time, 5: strict}
            resets = receiver.fields["loop_resets"]
            self.vm.execute(PROCESS, loc, 0, stop_before=CLOCK_END)
            self.running_sample = {"entering_loop_tick": tick, "sampled_tick": loc[1],
                                   "loop_reset": receiver.fields["loop_resets"] != resets,
                                   "paused": receiver.fields["animationState"] is self.states["PAUSED"]}
            return None
        if owner == STATE:
            if name == "getController":
                return self.controller
            if name == "getPartialTick":
                return receiver.fields["partial"]
            if name == "setAndContinue":
                self.last_requested = args[0].fields["stage"][0]
                self.explicit_resets += bool(self.controller.fields["needsAnimationReload"])
                self.vm.run(SET, self.controller, args)
                return "CONTINUE"
        if owner == RAW:
            if name == "begin":
                return Object(RAW, {"stage": None})
            if name in ("thenLoop", "thenPlayAndHold"):
                receiver.fields["stage"] = (args[0].rsplit(".", 1)[1], name)
                return receiver
            if name == "getAnimationStages":
                return [receiver.fields["stage"]]
            if name == "equals":
                return args[0] is not None and receiver.fields["stage"] == args[0].fields["stage"]
        if owner in ("java/util/List", "java/util/Queue") and name == "isEmpty":
            return not receiver
        if owner == "java/util/Queue" and name == "poll":
            return receiver.popleft() if receiver else None
        if owner == "java/util/Map" and name == "values":
            return receiver.values()
        if name == "getAnimationProcessor":
            return Object(GECKO + "AnimationProcessor")
        if owner == GECKO + "AnimationProcessor" and name == "buildAnimationQueue":
            self.queue_builds += 1
            clip, action = args[1].fields["stage"]
            return deque([Object(QUEUE, {"animation": Object(ANIM, {"length": self.clips[clip]["ticks"]}),
                                          "loopType": Object(LOOP, {"implementation": "lambda$static$3"
                                                                          if action == "thenLoop" else "lambda$static$2"})})])
        return super().invoke(method, receiver, args)

    def ray(self, context):
        start, end = context.fields["from"], context.fields["to"]
        x, _, z = (b - a for a, b in zip(start, end, strict=True))
        face = FACES.index((round(math.copysign(1., x)) if x else 0, round(math.copysign(1., z)) if z else 0))
        assert math.isclose(math.hypot(x, z), 0.68)
        self.rays.append((face, start[1]))
        distance = self.terrain.get(face)
        if distance is None or distance > math.hypot(x, z):
            return Object(HIT, {"m_6662_": "MISS"})
        dx, dz = FACES[face]
        return Object(HIT, {"m_6662_": sys.intern("BLOCK"), "m_82434_": self.faces[(face + 2) % 4],
                            "m_82450_": (start[0] + dx * distance, start[1], start[2] + dz * distance)})

    def update(self, now, terrain, *, collision=True, loaded=True, alive=True):
        self.terrain, self.loaded = terrain, loaded
        self.world.fields["time"] = now
        self.mob.fields["alive"] = alive
        self.tracked["CLIMBING"] = collision
        self.writes.clear()
        self.rays.clear()
        self.vm.run(CONTACT, self.mob, [])
        return {"tick": now, **{k: self.tracked[k] for k in WALL_DEFAULTS},
                "rays": len(self.rays),
                "epoch_writes": [value for key, value in self.writes if key == "CLIMB_START"]}

    def frame(self, time, *, hurt=0, skill=0, skill_start=-1):
        self.world.fields["time"] = int(time)
        self.mob.fields.update(f_20916_=hurt, skillId=skill, skillStartTime=skill_start, actionAge=time - skill_start)
        f = self.controller.fields
        was_queued = self.queue_builds
        self.running_sample = None
        loc = {0: self.controller, 1: Object("model"), 2: Object(STATE, {"partial": time % 1}),
               3: {}, 4: {}, 5: time, 7: False}
        self.vm.execute(DISPATCH, loc, 0, stop_before=331)
        f["isJustStarting"] = False
        result = {"tick": time, "clip": self.last_requested, "new_queue": self.queue_builds != was_queued}
        if self.running_sample is not None:
            return {**result, **self.running_sample}
        assert f["animationState"] is self.states["TRANSITIONING"]
        return {**result, "transition_tick": loc[8], "polled_stage": f["lastPollTime"] == time}


def caller_exit_controls(classes, clips):
    results = {}
    for gate in ("pacified", "marching", "pauseCombat"):
        scene = Scene(classes, clips)
        scene.terrain = {3: .4}
        scene.world.fields["time"] = 2000
        scene.mob.fields.update(f_19862_=True, target=Object(MC + "world/entity/LivingEntity"))
        scene.vm.execute(TICK, {0: scene.mob}, 717)
        assert scene.tracked["CLIMB_START"] == 2000 and scene.tracked["CLIMB_FACE"] == 3
        scene.world.fields["time"] = 2001
        scene.combat_gate = gate
        scene.terrain = {}
        scene.mob.fields["f_19862_"] = False
        scene.vm.execute(TICK, {0: scene.mob}, 0, stop_before=66)
        assert scene.mob.fields["target"] is None and scene.visual_cancels == 1
        after_early_return = {k: scene.tracked[k] for k in ("CLIMBING", "CLIMB_FACE", "CLIMB_START")}
        assert after_early_return == {"CLIMBING": True, "CLIMB_FACE": 3, "CLIMB_START": 2000}
        scene.world.fields["time"] = 2002
        scene.combat_gate = None
        scene.vm.execute(TICK, {0: scene.mob}, 0, stop_before=66)
        scene.vm.execute(TICK, {0: scene.mob}, 717)
        normal_path = {k: scene.tracked[k] for k in after_early_return}
        assert normal_path == {"CLIMBING": False, "CLIMB_FACE": -1, "CLIMB_START": -1}
        results[gate] = {"previous_attached_then_collision_gone": after_early_return,
                         "contact_after_normal_tail": normal_path, "navigation_stops": scene.navigation_stops}
    return results


class WallWire(ClockWorld):
    """Run the same native tracker/packet assignment as the close-range phase fixture."""

    def __init__(self, classes):
        super().__init__(classes, 42)
        self.data_keys = {name: i for i, name in enumerate(WALL_DEFAULTS)}
        for actor in (self.server, self.client):
            actor.fields["f_19804_"].fields["f_135345_"] = {
                i: Object(ITEM, {"f_135390_": i, "f_135391_": initial, "f_135392_": False})
                for i, initial in enumerate(WALL_DEFAULTS.values())
            }

    def serializer(self, key):
        return WALL_SERIALIZERS[key]

    def apply_server_writes(self, writes):
        for key, value in writes:
            self.vm.run(SET_DATA, self.server.fields["f_19804_"], [self.data_keys[key], value])
        delta = self.flush()
        values = self.client.fields["f_19804_"].fields["f_135345_"]
        return delta, {key: values[i].fields["f_135391_"] for key, i in self.data_keys.items()}


def synchronized_edges(classes, clips):
    server, client, wire = Scene(classes, clips), Scene(classes, clips), WallWire(classes)
    cases = []
    for now, terrain in ((1095, {3: .4}), (1108, {3: .4}), (1109, {}), (1112, {3: .4})):
        server.world.fields["time"] = now
        server.terrain = terrain
        server.writes.clear()
        server.mob.fields.update(f_19862_=True, target=Object(MC + "world/entity/LivingEntity"))
        server.vm.execute(TICK, {0: server.mob}, 717)
        packets, synced = wire.apply_server_writes(server.writes)
        client.tracked.update(synced)
        assert len(packets) <= 1 and synced == {key: server.tracked[key] for key in WALL_DEFAULTS}
        cases.append({"server_tick": now, "tracked_data_packets": packets, "client_climb_snapshot": synced,
                      "client_body": client.frame(float(now))})
    assert [len(c["tracked_data_packets"]) for c in cases] == [1, 0, 1, 1]
    assert [c["client_body"]["clip"] for c in cases] == ["climb", "climb", "idle", "climb"]
    assert all(set(cases[i]["tracked_data_packets"][0]) == WALL_DEFAULTS.keys() for i in (0, 2, 3))
    # A repeat flush after detach/reattach changes has no stale patch to resend.
    assert wire.apply_server_writes([])[0] == []
    return cases


def main():
    classes, binding = inputs({ENTITY, SUB}, NATIVE)
    gecko = checked(GECKO_JAR, "4518779a31b6c2abb92c98b5ad17ef3d60177df68626bfc86c44de2764913c2b")
    with ZipFile(gecko) as z:
        raw = {k: z.read(k + ".class") for k in (CTRL, LOOP)}
    decoder = read_decoder(PARSER)
    classes.update({k: CompiledClass.read(decoder, data) for k, data in raw.items()})
    with ZipFile(SHARED) as z:
        asset = z.read(ASSET)
    for record in binding["carriers"]:
        if record["role"] == "release_carrier":
            with ZipFile(ROOT / record["path"]) as pack, ZipFile(BytesIO(pack.read(record["nested_entry"]))) as installed:
                assert installed.namelist().count(ASSET) == 1 and installed.read(ASSET) == asset
    with ZipFile(GECKO_SOURCES) as src:
        member = "software/bernie/geckolib/loading/json/typeadapter/KeyFramesAdapter.java"
        schema = src.read(member)
    markers = ("sound_effects", "particle_effects", "timeline")
    assert all(('"' + key + '"').encode() in schema for key in markers)
    authored = json.loads(asset)["animations"]
    clips = {k.rsplit(".", 1)[1]: {"ticks": v["animation_length"] * 20, "loop": v.get("loop") is True}
             for k, v in authored.items()}
    climb = authored[f"animation.{ID}.climb"]
    authored_events = {marker: len(climb.get(marker, {})) for marker in markers}
    assert not any(authored_events.values()), authored_events
    # The current body profile uses hold for these two keys and loops for climb and idle.
    assert clips["climb"]["ticks"] == 12 and clips["hurt"]["ticks"] == 10
    scene = Scene(classes, clips)
    steps = {
        "attach": scene.update(1095, {3: .40}),
        "same_face": scene.update(1107, {3: .41}),
        "corner_hysteresis": scene.update(1108, {0: .37, 3: .41}),
        "lip_clear_with_stale_collision": scene.update(1109, {}),
        "same_wall_again": scene.update(1112, {3: .41}),
        "face_change": scene.update(1113, {0: .29, 3: .41}),
        "unloaded_probe": scene.update(1114, {0: .29}, loaded=False),
        "no_horizontal_collision": scene.update(1115, {0: .29}, collision=False),
        "dead": scene.update(1116, {0: .29}, alive=False),
    }
    for name, face, epoch, writes, rays in (
        ("attach", 3, 1095, [1095], 12), ("same_face", 3, 1095, [], 12),
        ("corner_hysteresis", 3, 1095, [], 12), ("lip_clear_with_stale_collision", -1, -1, [-1], 12),
        ("same_wall_again", 3, 1112, [1112], 12), ("face_change", 0, 1113, [1113], 12),
        ("unloaded_probe", -1, -1, [-1], 0), ("no_horizontal_collision", -1, -1, [-1], 0),
        ("dead", -1, -1, [-1], 0),
    ):
        row = steps[name]
        assert (row["CLIMB_FACE"], row["CLIMB_START"], row["epoch_writes"], row["rays"]) == (face, epoch, writes, rays), row
    scene = Scene(classes, clips)
    scene.update(1095, {3: .4})
    frames = [scene.frame(t) for t in (1095., 1095.5, 1106.5, 1107., 1107.5, 1108.)]
    assert frames[0]["new_queue"] and frames[0]["transition_tick"] == 0 and frames[0]["polled_stage"]
    assert frames[2]["sampled_tick"] == 11.5, frames
    assert all(f["loop_reset"] and f["sampled_tick"] == 0 and not f["new_queue"] for f in frames[3:])
    assert scene.explicit_resets == 0 and scene.queue_builds == 1
    scene.update(1109, {})
    detach = scene.frame(1109.)
    scene.frame(1109.5)
    scene.update(1112, {3: .4})
    reattach = scene.frame(1112.)
    running = [scene.frame(t) for t in (1112.5, 1113.)]
    assert detach["clip"] == "idle" and detach["new_queue"] and detach["transition_tick"] == 0 and detach["polled_stage"]
    assert reattach["clip"] == "climb" and reattach["new_queue"] and reattach["transition_tick"] == 0 and reattach["polled_stage"]
    assert running[-1]["sampled_tick"] == 1.5 and not running[-1]["loop_reset"], running
    scene.update(1125, {3: .4})
    hurt = [scene.frame(t, hurt=5) for t in (1125., 1125.5, 1126.)]
    assert hurt[0]["clip"] == "hurt" and hurt[-1]["entering_loop_tick"] == 14.5 and hurt[-1]["paused"], hurt
    skill = [scene.frame(t, hurt=3, skill=5, skill_start=1127) for t in (1127., 1127.5, 1128.)]
    assert skill[0]["clip"] == "skill" and skill[-1]["entering_loop_tick"] == 1
    assert scene.explicit_resets == 1
    caller = [row["offset"] for row in classes[ENTITY].method_body(TICK)
              if " / updateClimbContact / " in str(row.get("constant", ""))]
    assert caller == [760]
    skipped = Scene(classes, clips)
    skipped.update(2000, {3: .4})
    for t in (2000., 2000.5, 2013.):
        skipped.frame(t)
    skipped.update(2014, {})
    skipped.update(2015, {3: .4})
    skipped_frames = [skipped.frame(t) for t in (2015., 2016.)]
    assert all(f["clip"] == "climb" and not f["new_queue"] and not f["loop_reset"] for f in skipped_frames)
    assert [f["sampled_tick"] for f in skipped_frames] == [0., 1.]
    late = Scene(classes, clips)
    late.update(3000, {3: .4})
    late_frames = [late.frame(t) for t in (3014., 3014.5, 3015.)]
    assert late_frames[0]["transition_tick"] == 0 and late_frames[0]["polled_stage"]
    assert late_frames[1]["sampled_tick"] == 0 and not late_frames[1]["loop_reset"]
    assert late_frames[2]["entering_loop_tick"] == 15.5 and late_frames[2]["loop_reset"]
    print(json.dumps({
        "scope": "Released contact probe/selection/metadata operations, body predicate and GeckoLib setAnimation, adjustTick and loop decision through PC 138.",
        "fixture_boundary": "Synthetic Level ray hits, chunk readiness and motion. The caller's collision/target outcome is supplied. Playback rate fixed at 1. Raw stage equality, queue building and model/bone helpers are provided by the fixture. Executes Gecko process/transition polling through the bone dispatch boundary and processCurrentAnimation through PC 138. Native tracker/delta assignment runs separately with synthetic accessor slot IDs. Real transport, physics and bones are outside the fixture.",
        "binary_inputs": binding, "gecko": pin(gecko), "gecko_members": {k: body_hash(v) for k, v in raw.items()},
        "animation": {"member": ASSET, "sha256": body_hash(asset), "clips": clips, "same_bytes_all_carriers": True,
                      "climb_event_markers": authored_events,
                      "marker_schema": {"jar": pin(GECKO_SOURCES), "member": member, "sha256": body_hash(schema)}},
        "model_helpers": [pin(MODEL / f) for f in ("replay_release_clock.py", "readback.py")],
        "contact_call_pc": caller[0], "contact": steps, "continuous_render": frames,
        "server_early_exit_and_normal_tail": caller_exit_controls(classes, clips),
        "native_sync_delta_and_client_dispatch": synchronized_edges(classes, clips),
        "detach_and_reattach": [detach, reattach, *running], "detach_between_render_samples": skipped_frames,
        "late_observer": late_frames,
        "hurt_still_attached": hurt, "active_skill_control": skill,
        "explicit_reset_calls_on_skill_change_only": scene.explicit_resets,
        "native_game_status": "not run", "formal_reference_credit": 0,
    }, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
