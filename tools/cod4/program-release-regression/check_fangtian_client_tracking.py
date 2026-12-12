"""Execute the archived sweep receiver through the pre-draw client boundary."""

from io import BytesIO
from hashlib import sha256
import json
from math import isfinite
from zipfile import ZipFile

from check_guard_active_alliance import components, load_class, must, vec
from release_program import Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, pin, release_jar


RENDERER = "com/dynasty/client/FangtianSweepRenderer"
PACKET = "com/dynasty/cod3/Cod3VisualPacket"
SWEEP = "com/dynasty/cod3/FangtianSweep"
LEVEL = "net/minecraft/client/multiplayer/ClientLevel"
MINECRAFT = "net/minecraft/client/Minecraft"
LIVING = "net/minecraft/world/entity/LivingEntity"
CLIENT_TICK = "net/minecraftforge/event/TickEvent$ClientTickEvent"
PHASE = "net/minecraftforge/event/TickEvent$Phase"
RENDER_EVENT = "net/minecraftforge/client/event/RenderLevelStageEvent"
OVERWORLD = "minecraft:overworld"
CUE = "equipment_confirmed_fangtian_sweep"
BUFFER = "net/minecraft/network/FriendlyByteBuf"
VECTOR = "net/minecraft/world/phys/Vec3"
NATIVE = ROOT / ("tools/cod4/legacy-migration-acceptance/.work/sources/"
                 "minecraft-forge-1.20.1-47.4.10")
CLIENT_CLASSES = {
    RENDERER: "f92142437df5f96ab5530a27acbc82f25587e5fa0a377ce8cf026610f606e780",
    PACKET: "83c91bbe885581691753ba66b7f57094c3cba22178af3bdf328436253cc53ddd",
}


class Client:
    def __init__(self, classes):
        self.state = {"world": None, "ACTIVE": []}
        self.vm = Evaluator(classes, self)
        self.minecraft = Object(MINECRAFT, {"f_91073_": None})
        self.actor = Object(LIVING, {"alive": True, "removed": False})
        self.end = Object(PHASE)
        self.after_particles = Object(RENDER_EVENT + "$Stage")
        self.change_level()

    def change_level(self, dimension=OVERWORLD):
        self.minecraft.fields["f_91073_"] = Object(LEVEL, {"clock": 100, "dimension": dimension, "actors": {}})

    @property
    def level(self):
        return self.minecraft.fields["f_91073_"].fields

    def track(self, actor_id=7):
        self.level["actors"][actor_id] = self.actor

    def static(self, owner, name, descriptor):
        if owner == RENDERER:
            return self.state[name]
        if (owner, name) == (PHASE, "END"):
            return self.end
        if (owner, name) == (RENDER_EVENT + "$Stage", "AFTER_PARTICLES"):
            return self.after_particles
        raise ValueError((owner, name, descriptor))

    def put_static(self, owner, name, descriptor, value):
        must((owner, name) == (RENDERER, "world"), f"Unexpected static write: {owner}.{name}")
        self.state[name] = value

    @staticmethod
    def evaluate(method):
        return True

    @staticmethod
    def instance_of(value, name):
        return value is not None and value.type_name == name

    def invoke(self, method, receiver, values):
        if (method.owner, method.name) == ("java/util/List", "removeIf"):
            old_size = len(receiver)
            receiver[:] = [row for row in receiver if not values[0](row)]
            return len(receiver) < old_size
        fn = {
            "m_91087_": lambda: self.minecraft,
            "m_46472_": lambda: receiver.fields["dimension"],
            "m_135782_": lambda: receiver,
            "toString": lambda: receiver,
            "m_46467_": lambda: receiver.fields["clock"],
            "m_6815_": lambda: receiver.fields["actors"].get(values[0]),
            "m_6084_": lambda: receiver.fields["alive"],
            "m_213877_": lambda: receiver.fields["removed"],
            "m_135820_": lambda: values[0],  # Fixtures use valid fixed resource IDs.
            "m_82556_": lambda: sum(value * value for value in components(receiver)),
            "isFinite": lambda: isfinite(values[0]),
            "abs": lambda: abs(values[0]),
            "length": lambda: len(receiver),
            "equals": lambda: receiver == values[0],
            "contains": lambda: values[0] in receiver,
            "size": lambda: len(receiver),
            "remove": lambda: receiver.pop(values[0]),
            "add": lambda: receiver.append(values[0]) is None,
            "clear": lambda: receiver.clear(),
            "isEmpty": lambda: not receiver,
            "getStage": lambda: receiver.fields["stage"],
        }
        return fn[method.name]()

    def receive(self, **fields):
        return self.receive_packet(Object(PACKET, dict(
            dimension=OVERWORLD, template=2, entityId=7, seed=0, start=100, duration=6, scale=1.0,
            origin=vec(0, 0, 0), direction=vec(0, 0, 1), sequence=CUE, tick=0, tint=0x91B6B7,
        ) | fields))

    def receive_packet(self, packet):
        return bool(self.vm.run(Method(RENDERER, "receive", f"(L{PACKET};)Z"), None, [packet]))

    def client_end(self):
        self.vm.run(Method(RENDERER, "tick", f"(L{CLIENT_TICK};)V"), None,
                    [Object(CLIENT_TICK, {"phase": self.end})])

    def pre_draw(self):
        event = Object(RENDER_EVENT, {"stage": self.after_particles})
        self.vm.execute(Method(RENDERER, "render", f"(L{RENDER_EVENT};)V"), {0: event}, 0, stop_before=32)
        return len(self.state["ACTIVE"])


class WireClient(Client):
    write_types = {"m_130072_": "utf", "m_130130_": "varint", "writeInt": "int",
                   "writeLong": "long", "writeDouble": "double"}
    read_types = {"m_130136_": "utf", "m_130242_": "varint", "readInt": "int",
                  "readLong": "long", "readDouble": "double"}

    @staticmethod
    def new(owner):
        must(owner == VECTOR, f"Unexpected allocation: {owner}")
        return vec(0, 0, 0)

    def invoke(self, method, receiver, values):
        if method.owner == BUFFER:
            trace = receiver.fields["trace"]
            if method.name in self.write_types:
                trace.append((self.write_types[method.name], tuple(values)))
                return receiver
            kind, stored = trace.pop(0)
            must(kind == self.read_types[method.name] and stored[1:] == tuple(values), "Codec field or limit changed")
            return stored[0]
        if method.name == "<init>" and method.owner == VECTOR:
            receiver.fields.update(vec(*values).fields)
            return None
        if method.name == "<init>" and method.owner == "java/lang/Record":
            return None
        return super().invoke(method, receiver, values)


def check_wire(classes):
    client = WireClient(classes)
    client.track()
    sample = [
        ("utf", (OVERWORLD, 128)), ("varint", (2,)), ("int", (7,)),
        ("long", (0,)), ("long", (4_294_967_400,)), ("varint", (6,)), ("double", (1.0,)),
        *[("double", (v,)) for v in (2.5, .9, -3.0, 0.0, 0.0, 1.0)],
        ("utf", (CUE, 128)), ("varint", (0,)), ("int", (0x91B6B7,)),
    ]
    buffer = Object(BUFFER, {"trace": sample.copy()})
    packet = client.vm.run(Method(PACKET, "decode", f"(L{BUFFER};)L{PACKET};"), None, [buffer])
    must(not buffer.fields["trace"], "Decode left unread fields")
    client.vm.run(Method(PACKET, "encode", f"(L{PACKET};L{BUFFER};)V"), None, [packet, buffer])
    must(buffer.fields["trace"] == sample, "Encode field order or value changed")
    client.level["clock"] = 4_294_967_401
    must(client.receive_packet(packet) and client.pre_draw() == 1, "Decoded cue did not reach render boundary")
    return {"typed_fields": len(sample), "decoded_start": packet.fields["start"],
            "entries_at_draw_boundary": 1}


def checks(classes):
    results = {}
    for actor_arrives in ("before_first_cleanup", "after_client_end", "after_first_render"):
        client = Client(classes)
        must(client.receive() and len(client.state["ACTIVE"]) == 1, "Valid cue was not queued")
        if actor_arrives == "after_client_end":
            client.client_end()
        if actor_arrives == "after_first_render":
            must(client.pre_draw() == 0, "Untracked actor passed the render prefix")
        client.track()
        client.level["clock"] = 101
        actual = client.pre_draw()
        must(actual == int(actor_arrives == "before_first_cleanup"), "Tracking order changed")
        results[actor_arrives] = {"queued_on_receive": True, "entries_after_actor_is_tracked": actual}

    client = Client(classes)
    client.track(8)
    must(client.receive() and client.receive(entityId=8), "Both dedicated cues should be claimed")
    client.track()
    actual_ids = [p.fields["entityId"] for p in client.state["ACTIVE"]]
    must(client.pre_draw() == 1 and actual_ids == [8],
         "A second dedicated receipt should clean the first untracked cue before render")
    results["second_receipt_before_first_actor"] = {"actor_ids_at_draw_boundary": actual_ids}

    for age, active in ((-3, 0), (-2, 1), (5, 1), (6, 0)):
        client = Client(classes)
        client.track()
        must(client.receive(start=100 - age) and len(client.state["ACTIVE"]) == active,
             f"Unexpected receive boundary at age {age}")
        results[f"receive_age_{age}"] = {"queued": bool(active)}

    for endpoint in ("removed_actor", "same_dimension_new_client_level", "cue_expired_before_first_frame"):
        client = Client(classes)
        client.track()
        must(client.receive(), "Positive setup cue not claimed")
        if endpoint == "removed_actor":
            client.actor.fields["removed"] = True
        elif endpoint == "same_dimension_new_client_level":
            client.change_level()
            client.track()
        else:
            client.level["clock"] = 106
        must(client.pre_draw() == 0, f"Stale entry survived {endpoint}")
        results[endpoint] = {"entries_at_draw_boundary": 0}

    client = Client(classes)
    client.track()
    must(not client.receive(sequence="mesh_weapon") and not client.state["ACTIVE"], "Sweep claimed mesh cue")
    must(client.receive(dimension="minecraft:the_nether") and not client.state["ACTIVE"],
         "Wrong-dimension cue was queued")
    must(client.receive(direction=vec(0, 1, 0)) and not client.state["ACTIVE"],
         "Nonhorizontal sweep direction passed")
    results["dispatch_boundaries"] = {"mesh_claimed": False, "wrong_dimension_queued": False,
                                       "nonhorizontal_direction_queued": False}
    results["typed_wire_fields_through_predraw"] = check_wire(classes)
    return results


def near_vs_tracking(classes):
    # Replay only the two source-bound predicates. Players are in one dimension,
    # are nonspectators, have no passengers and use 100% entity tracking range.
    source_checks = {
        "net/minecraftforge/network/PacketDistributor.java":
            "broadcast(tp.excluded, tp.x, tp.y, tp.z, tp.r2, tp.dim, p)",
        "net/minecraft/server/players/PlayerList.java":
            "d0 * d0 + d1 * d1 + d2 * d2 < p_11246_ * p_11246_",
        "net/minecraft/server/level/ChunkMap.java": (
            "entitytype.clientTrackingRange() * 16",
            "Math.min(this.getEffectiveRange(), ChunkMap.this.viewDistance * 16)",
            "d1 <= d2 && this.entity.broadcastToPlayer(p_140498_)",
            "Mth.clamp(p_140168_, 2, 32)",
        ),
        "net/minecraft/world/entity/EntityType.java":
            'register("player", EntityType.Builder.<Player>createNothing(MobCategory.MISC).noSave().noSummon().sized(0.6F, 1.8F).clientTrackingRange(32)',
        "net/minecraft/server/dedicated/DedicatedServer.java":
            "this.getProperties().entityBroadcastRangePercentage * p_139659_ / 100",
    }
    pins = []
    for relative, snippets in source_checks.items():
        path = NATIVE / relative
        lines = path.read_text().splitlines()
        matches = []
        for snippet in (snippets,) if isinstance(snippets, str) else snippets:
            matches.extend(i for i, line in enumerate(lines, 1) if snippet in line)
            must(any(snippet in line for line in lines), f"Changed native source: {path}")
        pins.append(pin(path) | {"lines": matches})
    sweep_source = ROOT / "src/main/java/com/dynasty/cod3/FangtianSweep.java"
    must("TargetPoint(r.origin.x,r.origin.y,r.origin.z,32,p.serverLevel().dimension())" in sweep_source.read_text(),
         "Sweep radius or cue origin changed")
    pins.append(pin(sweep_source))

    result = {}
    # Attacker x=0, victim x=2, observer x=33, identical y and z.
    # The cue is 0.9 above the target base for this geometry.
    effect_distance_sq = (33 - 2) ** 2 + .9 ** 2
    attacker_distance_sq = 33 ** 2
    for view in (2, 10):
        radius = min(32 * 16, view * 16)
        sends = effect_distance_sq < 32 ** 2
        tracks = attacker_distance_sq <= radius ** 2
        client = Client(classes)
        if tracks:
            client.track()
        must(sends and client.receive(origin=vec(2, .9, 0)), "Observer did not receive the cue")
        count = client.pre_draw()
        must(count == int(view == 10) and tracks == bool(count), "NEAR/actor-tracking difference changed")
        result[str(view)] = {"tracking_radius": radius, "sends": sends, "tracks_actor": tracks,
                             "entries_at_draw_boundary": count}
    return {"fixed_sources": pins, "effect_distance_squared": effect_distance_sq,
            "attacker_distance_squared": attacker_distance_sq, "view_distance_cases": result}


def run():
    old = AUDIT / "resume-20261129/cod4-fangtian-offline-delivery-readback.json"
    binding = json.loads(old.read_text())["package_binding"]
    prepared = ROOT / binding["prepared_private"]["path"]
    must(pin(prepared) == binding["prepared_private"], "Prepared candidate has changed")
    release, release_evidence = release_jar()
    decoder = read_decoder(PARSER)
    outputs = []
    with ZipFile(BytesIO(release)) as shipped, ZipFile(prepared) as candidate:
        for package, variant in ((shipped, "released"), (candidate, "private")):
            digests = CLIENT_CLASSES | {
                SWEEP: binding["four_matching_private_members"][SWEEP + ".class"][variant + "_sha256"]
            }
            classes = {owner: load_class(package, decoder, owner, digest) for owner, digest in digests.items()}
            outputs.append(checks(classes))
            outputs[-1]["near_receiver_vs_actor_tracking"] = near_vs_tracking(classes)
    must(outputs[0] == outputs[1], "Candidate and release differ at the client boundary")
    sibling_carriers = []
    for filename in ("dynasty-1.4.0.mrpack", "dynasty-modpack-1.4.0.zip"):
        path = ROOT / "dist" / filename
        with ZipFile(path) as carrier:
            payload = carrier.read(release_evidence["member"])
        digest = sha256(payload).hexdigest()
        with ZipFile(BytesIO(payload)) as core:
            digests = {owner: sha256(core.read(owner + ".class")).hexdigest()
                       for owner in (*CLIENT_CLASSES, SWEEP)}
        must(digests == CLIENT_CLASSES | {
            SWEEP: binding["four_matching_private_members"][SWEEP + ".class"]["released_sha256"]
        }, f"Shipped sweep classes differ in {filename}")
        sibling_carriers.append({"path": str(path.relative_to(ROOT)), "jar_sha256": digest,
                                 "verified_class_sha256": digests})
    print(json.dumps({"release": release_evidence, "prepared": binding["prepared_private"],
                      "identical_client_classes": CLIENT_CLASSES, "sibling_carriers": sibling_carriers,
                      "cases": outputs[0]}, indent=2))


if __name__ == "__main__":
    run()
