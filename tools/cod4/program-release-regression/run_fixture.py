"""Run five COD2-DUN-01 timing orders against the pinned local release."""

import argparse
from dataclasses import dataclass
from functools import cache
from hashlib import file_digest, sha256
from io import BytesIO
import json
from math import dist
from pathlib import Path
import time
from zipfile import ZipFile

from release_program import CompiledClass, Evaluator, Method, Object, read_decoder


ROOT = Path(__file__).resolve().parents[3]
RELEASE = ROOT / "dist/dynasty-1.4.0-modrinth.mrpack"
WRAPPER_SHA = "6dafd12934c9ff0a3c13fe65922cf4b5d81f921e52e3618a378af0a1d6d9d302"
JAR_SHA = "eb9faca14934773092fe506c4c5471bd6f407944f60eec50044d6388d29d8e85"
PARSER = ROOT / "docs/art/armor-arctic-binary-followup-20261114/read-class-python.py"
AUDIT = ROOT / "docs/cod4/audit-20261022"
OLD_COVERAGE = AUDIT / "resume-20261126/cod2-mercury-native-test-coverage-readback.json"
OLD_BASELINE = AUDIT / "resume-20261125/cod2-mercury-live-phase-condition-gap.json"
OLD_MARKERS = AUDIT / "resume-20261126/cod2-mercury-native-door-and-room-reload-boundary.json"
OLD_MARKERS_SHA = "4a984238e8958cae3b25816e33c109844c2894ac8223fa0d32802d31ad920848"

DUNGEON = "com/dynasty/dungeon/"
MC = "net/minecraft/"
MECHANISM = DUNGEON + "DungeonMechanismBlock"
BLOCK_ENTITY = DUNGEON + "DungeonMechanismBlockEntity"
PLAYER = MC + "world/entity/player/Player"
SERVER_PLAYER = MC + "server/level/ServerPlayer"
LIVING = MC + "world/entity/LivingEntity"
LEVEL = MC + "world/level/Level"
SERVER_LEVEL = MC + "server/level/ServerLevel"
POSITION = MC + "core/BlockPos"
BLOCK_STATE = MC + "world/level/block/state/BlockState"
STORE = DUNGEON + "DungeonStateStore"
ROOM = DUNGEON + "DungeonRoomController"
KINDS = MECHANISM + "$Kind"
MARKERS = ("mercury_core", "eye_0", "eye_1", "eye_2", "trial_entry", "trial_entry_side_24", "mercury_exit")


def file_hash(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def pin(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": file_hash(path)}


def release_jar():
    wrapper = pin(RELEASE)
    if wrapper["sha256"] != WRAPPER_SHA:
        raise ValueError("Indexed Modrinth release does not match the pinned wrapper")
    member = "overrides/mods/dynasty-1.4.0.jar"
    with ZipFile(RELEASE) as archive:
        raw = archive.read(member)
    if sha256(raw).hexdigest() != JAR_SHA:
        raise ValueError("Nested Dynasty release JAR has changed")
    return raw, {"wrapper": wrapper, "member": member, "jar_sha256": JAR_SHA}


def load_release():
    raw, binding = release_jar()
    decoder = read_decoder(PARSER)
    required = json.loads(OLD_BASELINE.read_text())["members"]
    linked = ("ChenshaMercuryMoat", "WangsiLoop", "WangsiSluice")
    classes = {}
    hashes = {}
    with ZipFile(BytesIO(raw)) as jar:
        for name in (*required, *(DUNGEON + cls + ".class" for cls in linked)):
            data = jar.read(name)
            hashes[name] = sha256(data).hexdigest()
            if name in required and hashes[name] != required[name]:
                raise ValueError(f"Class did not match the old release binding: {name}")
            classes[name.removesuffix(".class")] = CompiledClass.read(decoder, data)
    return classes, binding | {"classes": hashes}


@cache
def saved_markers():
    raw = OLD_MARKERS.read_bytes()
    if sha256(raw).hexdigest() != OLD_MARKERS_SHA:
        raise ValueError("Old idle marker snapshot has changed")
    cells = json.loads(raw)["native_file_pair_snapshots"][0]["cells"]
    return {name: next(cell for cell in cells if cell["marker"] == name) for name in MARKERS}


@dataclass(eq=False)
class BlockState:
    block: Object
    values: dict

    def with_value(self, key, value):
        if self.values.get(key) == value:
            return self
        return BlockState(self.block, self.values | {key: value})


class Cursor:
    def __init__(self, sequence):
        self.sequence = iter(sequence)
        self.end = object()
        self.pending = next(self.sequence, self.end)

    def has_next(self):
        return self.pending is not self.end

    def take(self):
        if not self.has_next():
            raise ValueError("Attempted to advance an exhausted iterator")
        old = self.pending
        self.pending = next(self.sequence, self.end)
        return old


class WorldAdapter:
    """In-memory stand-ins for the world consulted by the selected methods."""

    def __init__(self):
        self.world = Object(SERVER_LEVEL, {"f_46443_": False})
        self.blocks = {}
        self.states = {}
        self.players = []
        self.tick = 0
        self.store = None
        self.storage = object()
        self.fields = {}

    @staticmethod
    def evaluate(method):
        # Inherited native methods resolve through the fake world adapter.
        return method.name not in {"m_58900_", "m_77762_", "m_6596_"}

    def static(self, owner, name, descriptor):
        if owner == POSITION and name == "f_121853_":
            return (0, 0, 0)
        return self.fields.setdefault((owner, name), Object(descriptor[1:-1], {"name": name}))

    @staticmethod
    def new(owner):
        if owner == "java/util/ArrayList":
            return []
        if owner == "java/util/HashSet":
            return set()
        if owner == "java/util/HashMap":
            return {}
        if owner == MC + "world/phys/AABB":
            return Object(owner)
        raise ValueError(f"Unsupported fixture allocation {owner}")

    @staticmethod
    def instance_of(value, owner):
        if isinstance(value, Object):
            compatible = (PLAYER, LIVING) if value.type_name == SERVER_PLAYER else ()
            return owner in (value.type_name, *compatible)
        if owner == POSITION:
            return isinstance(value, tuple) and len(value) == 3
        if owner == "java/lang/Boolean":
            return isinstance(value, bool)
        return isinstance(value, BlockState) and owner == BLOCK_STATE

    def invoke(self, method, receiver, values):
        owner, name = method.owner, method.name
        if name == "<init>":
            return self.initialize(owner, receiver, values)
        if owner.startswith("java/"):
            return self.java_method(owner, name, receiver, values)
        if owner == LEVEL or owner == SERVER_LEVEL:
            return self.level_method(name, receiver, values)
        if owner == BLOCK_STATE:
            if name == "m_60734_":
                return receiver.block
            if name == "m_61143_":
                return receiver.values[values[0].fields["name"]]
            if name == "m_61124_":
                return receiver.with_value(values[0].fields["name"], values[1])
        if owner == BLOCK_ENTITY:
            if name == "m_58900_":
                return self.states[receiver.fields["f_58858_"]]
            if name == "m_6596_":
                return None
        if owner == STORE and name == "m_77762_":
            return None
        if owner == DUNGEON + "DungeonTrapProfile" and name == "forId":
            if values[0] in self.marker_names:
                return None
            raise ValueError(f"Unexpected trap in mercury fixture: {values[0]}")
        if owner == DUNGEON + "DungeonMechanism$Phase" and name == "ordinal":
            if receiver.fields["name"] == "IDLE":
                return 0
        if owner == MC + "world/level/storage/DimensionDataStorage" and name == "m_164861_":
            if receiver is not self.storage or values[2] != "dynasty_dungeons_v1":
                raise ValueError("Unexpected storage request")
            if self.store is None:
                self.store = values[1]()
            return self.store
        if owner == MC + "world/entity/projectile/Projectile" and name == "m_19749_":
            return receiver.fields["owner"]
        if owner == MC + "world/phys/BlockHitResult" and name == "m_82425_":
            return receiver.fields["position"]
        if owner == MC + "world/phys/Vec3" and name == "m_82512_":
            return tuple(i + 0.5 for i in values[0])
        if owner == PLAYER or owner == SERVER_PLAYER:
            return self.player_method(name, receiver, values)
        if owner == POSITION:
            if name == "m_123342_":
                return receiver[1]
            if name == "m_123314_":
                return dist(receiver, values[0]) < values[1]
            if name == "m_7918_":
                return tuple(i + j for i, j in zip(receiver, values))
        if owner == MC + "world/phys/AABB":
            low, high = receiver.fields["bounds"]
            if name == "m_82406_":
                (amount,) = values
                return Object(owner, {"bounds": (tuple(i + amount for i in low), tuple(i - amount for i in high))})
            if name == "m_82399_":
                x, y, z = ((a + b) / 2 for a, b in zip(low, high))
                return Object(MC + "world/phys/Vec3", {"f_82479_": x, "f_82480_": y, "f_82481_": z})
            if name == "m_82362_":
                return high[0] - low[0]
            if name == "m_82385_":
                return high[2] - low[2]
        raise ValueError(f"Unhandled fixture call {method}")

    def initialize(self, owner, receiver, values):
        if owner == MC + "world/phys/AABB":
            low = values[0]
            high = values[1] if len(values) == 2 else tuple(i + 1 for i in low)
            receiver.fields.update(bounds=(low, high))
            return None
        if owner in {"java/lang/Object", "java/util/ArrayList", "java/util/HashSet",
                     "java/util/HashMap", MC + "world/level/saveddata/SavedData"}:
            return None
        raise ValueError(f"Unhandled native constructor {owner}")

    @staticmethod
    def java_method(owner, name, instance, values):
        if owner == "java/lang/Math" and name == "min":
            return min(values)
        if owner == "java/lang/Boolean" and name == "booleanValue":
            return instance
        if owner in {"java/lang/Boolean", "java/lang/Integer", "java/lang/String"} and name == "valueOf":
            box = {"java/lang/Boolean": bool, "java/lang/Integer": int, "java/lang/String": str}
            return box[owner](values[0])
        if owner == "java/lang/String" and name == "isBlank":
            return not instance.strip()
        if owner == "java/lang/String" and name == "startsWith":
            return instance.startswith(values[0])
        if name == "equals" and owner in {"java/lang/String", "java/util/UUID"}:
            return instance == values[0]
        if name == "containsKey" and owner == "java/util/Map":
            return values[0] in instance
        if name == "put" and owner == "java/util/Map":
            old = instance.get(values[0])
            instance[values[0]] = values[1]
            return old
        if name == "get" and owner == "java/util/Map":
            return instance.get(values[0])
        if name == "values" and owner == "java/util/Map":
            return instance.values()
        if name == "forEach" and owner == "java/util/Collection":
            for item in instance:
                values[0](item)
            return None
        if name == "stream" and owner == "java/util/List":
            return instance
        if name == "anyMatch" and owner == "java/util/stream/Stream":
            return any(values[0](item) for item in instance)
        if name == "iterator" and owner in {"java/util/List", "java/util/ArrayList"}:
            return Cursor(instance)
        if name == "hasNext" and owner == "java/util/Iterator":
            return instance.has_next()
        if name == "next" and owner == "java/util/Iterator":
            return instance.take()
        if name == "isEmpty" and owner == "java/util/List":
            return not instance
        if name == "add" and owner == "java/util/ArrayList":
            instance.append(values[0])
            return True
        raise ValueError(f"Unhandled fixture library call {owner}.{name}")

    def level_method(self, name, receiver, values):
        if receiver is not self.world:
            raise ValueError("Unexpected fixture world")
        if name == "m_46467_":
            return self.tick
        if name == "m_6907_":
            return self.players
        if name == "m_8895_":
            return self.storage
        if name == "m_7702_":
            return self.blocks.get(values[0])
        if name == "m_46805_":
            return values[0] in self.blocks
        if name == "m_7731_":
            self.states[values[0]] = values[1]
            return True
        if name == "m_7260_":
            return None
        if name == "m_8767_":
            return 0  # Particle delivery is outside the in-memory fixture.
        if name == "m_6443_":
            entity_type, area, predicate = values
            low, high = area.fields["bounds"]
            return [
                player for player in self.players
                if self.instance_of(player, entity_type)
                and all(start <= pos < end for pos, start, end in zip(player.fields["position"], low, high))
                and predicate(player)
            ]
        raise ValueError(f"Unhandled fixture level call {name}")

    @staticmethod
    def player_method(name, player, values):
        if name == "m_5833_":
            return player.fields["spectator"]
        if name == "m_7500_":
            return player.fields["creative"]
        if name == "m_6084_":
            return True
        if name == "m_20186_":
            return player.fields["position"][1]
        if name == "m_20238_":
            return sum((a - b) ** 2 for a, b in zip(player.fields["position"], values[0]))
        raise ValueError(f"Unhandled fixture player call {name}")


class Fixture:
    def __init__(self, classes):
        self.env = WorldAdapter()
        self.vm = Evaluator(classes, self.env)
        self.env.marker_names = MARKERS
        self.markers = {}
        chosen = saved_markers()
        controller = tuple(chosen["mercury_core"]["position"])
        for name, original in chosen.items():
            kind = "CORE" if name == "mercury_core" else "TARGET" if name.startswith("eye_") else "DOOR"
            position = tuple(original["position"])
            block = Object(MECHANISM, {"kind": self.env.static(KINDS, kind, "L" + KINDS + ";")})
            initial = original["palette_properties"]
            self.env.states[position] = BlockState(block, {
                "OPEN": initial["open"] == "true", "ACTIVE": initial["active"] == "true", "STAGE": int(initial["stage"]),
            })
            part = self.vm.new(BLOCK_ENTITY)
            part.fields.update(
                instance="isolation-instance", roomId="mercury", mechanismId=name, controller=controller,
                symbol=original["symbol"], markers=[], requiredTargets=56 if kind == "CORE" else 63,
                timedTrial=kind == "CORE", f_58857_=self.env.world, f_58858_=position, visualDuration=1,
            )
            self.env.blocks[position] = self.markers[name] = part
        self.core = self.markers["mercury_core"]
        self.core.fields.update(areaMin=(89, -31, 117), areaMax=(102, -25, 130), markers=list(self.env.blocks))
        self.player = Object(SERVER_PLAYER, {"position": (93.5, -30, 132.5), "spectator": False, "creative": False})
        self.env.players.append(self.player)

    def move_inside(self):
        # Raised test platform keeps the entrant above the liquid damage branch.
        self.player.fields["position"] = (93.5, -25.25, 126.5)

    def leave(self):
        self.player.fields["position"] = (93.5, -30, 132.5)

    def core_tick(self, time_point):
        self.env.tick = time_point
        key = Method(BLOCK_ENTITY, "tick", f"(L{LEVEL};L{POSITION};L{BLOCK_STATE};L{BLOCK_ENTITY};)V")
        pos = self.core.fields["f_58858_"]
        self.vm.invoke(key, None, [self.env.world, pos, self.env.states[pos], self.core])

    def hit(self, eye, time_point, owner=None):
        self.env.tick = time_point
        part = self.markers[f"eye_{eye}"]
        pos = part.fields["f_58858_"]
        state = self.env.states[pos]
        shot = Object(MC + "world/entity/projectile/Projectile", {"owner": self.player if owner is None else owner})
        hit = Object(MC + "world/phys/BlockHitResult", {"position": pos})
        sig = f"(L{LEVEL};L{BLOCK_STATE};L{MC}world/phys/BlockHitResult;L{MC}world/entity/projectile/Projectile;)V"
        self.vm.invoke(Method(MECHANISM, "m_5581_", sig), state.block, [self.env.world, state, hit, shot])

    def snapshot(self):
        if self.env.store is None:
            raise ValueError("Fixture had not visited the room")
        [room] = self.env.store.fields["rooms"].values()

        def prop(name, key):
            return bool(self.env.states[self.markers[name].fields["f_58858_"]].values[key])

        return {
            "tick": self.env.tick, "eye_mask": room.fields["progress"],
            "running": bool(room.fields["trialRunning"]), "failed": bool(room.fields["trialFailed"]),
            "completed": bool(room.fields["completed"]), "trial_ticks": room.fields["trialTicks"],
            "opening_ticks": room.fields["openingTicks"], "entry_open": prop("trial_entry", "OPEN"),
            "side_open": prop("trial_entry_side_24", "OPEN"), "exit_open": prop("mercury_exit", "OPEN"),
            "eye_active": [prop(f"eye_{i}", "ACTIVE") for i in range(3)],
        }

CASE_ORDER = {
    "start": "Old native test starts a standalone controller directly; the core enter callback and side-door path were absent.",
    "first_arrow_early": "Old receipt has direct recordTarget assertions. This delivers a synthetic BlockHitResult to the released projectile callback before or after core registration.",
    "deadline_same_tick": "Old 71 aggregate has no callback ordering. The separate deadline receipt used direct controller calls; the new fixture uses both directions through the packaged block and core methods.",
    "timeout_retreat_retains_eyes": "Historical controller and entry/exit checks used syncVisual and allowRetry directly. Here the actual core detects the retreat and updates the side entry.",
    "third_eye_opens_gate": "Older valid completion used a direct third symbol and explicit syncVisual. The new case drives the projectile callback and checks each core reconciliation of the gate.",
}


class Case:
    def __init__(self, name):
        self.name = name
        self.checks = []
        self.executed = set()

    def expect(self, fixture, label, expected, baseline_failure=None):
        state = fixture.snapshot()
        self.executed.update(fixture.vm.hits)
        values = {key: state[key] for key in expected}
        if values == expected:
            verdict = "PASS"
        elif baseline_failure is not None and values == baseline_failure:
            verdict = "KNOWN_FAIL"
        else:
            verdict = "FAIL"
        self.checks.append({
            "label": label, "status": verdict, "expected": expected,
            "observed": values, "snapshot": state,
        })

    def report(self):
        return {"case": self.name, "historical_comparison": CASE_ORDER[self.name],
                "offline_checks": self.checks,
                "evaluated_methods": sorted(f"{owner}.{name}" for owner, name in self.executed),
                "native_game_status": "NOT_RUN"}


def start(classes, begin=102):
    fixture = Fixture(classes)
    fixture.core_tick(begin - 2)
    fixture.move_inside()
    fixture.core_tick(begin)
    return fixture


def at_deadline(classes):
    fixture = start(classes)
    fixture.hit(0, 103)
    fixture.core_tick(104)
    fixture.hit(1, 105)
    for tick in range(106, 1301, 2):
        fixture.core_tick(tick)
    return fixture


def trial_start(classes, case):
    fixture = Fixture(classes)
    fixture.core_tick(100)
    case.expect(fixture, "outside but nearby", {
        "running": False, "eye_mask": 0, "entry_open": True, "side_open": True, "exit_open": False,
    })
    fixture.move_inside()
    fixture.player.fields["creative"] = True
    fixture.core_tick(102)
    case.expect(fixture, "creative player is nearby but cannot start", {"running": False, "entry_open": True})
    fixture.player.fields.update(creative=False, spectator=True)
    fixture.core_tick(104)
    case.expect(fixture, "spectator cannot start", {"running": False, "entry_open": True})
    fixture.player.fields["spectator"] = False
    fixture.core_tick(105)
    case.expect(fixture, "odd tick before core advances", {"running": False, "entry_open": True})
    fixture.core_tick(106)
    case.expect(fixture, "first eligible core update", {
        "running": True, "trial_ticks": 0, "entry_open": False, "side_open": False, "exit_open": False,
    })


def first_arrow_early(classes, case):
    before = Fixture(classes)
    before.hit(0, 99)
    case.expect(before, "player projectile reaches eye before core registration",
                {"eye_mask": 0, "eye_active": [False, False, False]},
                {"eye_mask": 8, "eye_active": [True, False, False]})
    before.core_tick(100)
    case.expect(before, "core registration does not retroactively admit the premature eye",
                {"eye_mask": 0, "running": False}, {"eye_mask": 8, "running": False})

    ready = Fixture(classes)
    ready.core_tick(100)
    ready.hit(0, 101, Object(MC + "world/entity/Entity"))
    case.expect(ready, "non-player projectile owner is excluded", {"eye_mask": 0})
    ready.player.fields["spectator"] = True
    ready.hit(0, 101)
    case.expect(ready, "spectator owner is excluded", {"eye_mask": 0})
    ready.player.fields["spectator"] = False
    ready.hit(0, 101)
    case.expect(ready, "player projectile after registration but before trial",
                {"eye_mask": 0, "running": False}, {"eye_mask": 8, "running": False})


def deadline_same_tick(classes, case):
    arrow_first = at_deadline(classes)
    case.expect(arrow_first, "1198 elapsed and two valid eyes", {
        "running": True, "trial_ticks": 1198, "eye_mask": 24, "exit_open": False,
    })
    arrow_first.hit(2, 1302)
    arrow_first.core_tick(1302)
    wanted = {"eye_mask": 24, "failed": True, "completed": False, "exit_open": False}
    admitted = {"eye_mask": 56, "failed": False, "completed": True, "exit_open": False}
    case.expect(arrow_first, "third eye before core on the 1200th tick", wanted, admitted)

    core_first = at_deadline(classes)
    core_first.core_tick(1302)
    case.expect(core_first, "core-first timeout precedes callback", wanted)
    core_first.hit(2, 1302)
    case.expect(core_first, "third eye after core on the same expired tick", wanted, admitted)


def timeout_retreat(classes, case):
    fixture = at_deadline(classes)
    fixture.core_tick(1302)
    case.expect(fixture, "timeout while entrant is still inside", {
        "running": False, "failed": True, "eye_mask": 24, "eye_active": [True, True, False],
        "entry_open": True, "side_open": True, "exit_open": False,
    })
    fixture.core_tick(1304)
    case.expect(fixture, "still inside cannot restart", {"running": False, "failed": True, "eye_mask": 24})
    fixture.leave()
    fixture.core_tick(1306)
    case.expect(fixture, "all entrants leave but remain near core", {
        "running": False, "failed": False, "eye_mask": 24, "entry_open": True, "side_open": True,
    })
    fixture.move_inside()
    fixture.core_tick(1308)
    case.expect(fixture, "new active attempt retains two valid eyes", {
        "running": True, "failed": False, "trial_ticks": 0, "eye_mask": 24,
        "entry_open": False, "side_open": False, "exit_open": False,
    })


def third_eye_opens(classes, case):
    fixture = start(classes)
    fixture.hit(0, 103)
    fixture.core_tick(104)
    fixture.hit(1, 105)
    fixture.core_tick(106)
    case.expect(fixture, "two eyes cannot release the exit", {
        "running": True, "completed": False, "eye_mask": 24, "exit_open": False,
    })
    fixture.hit(2, 106)
    case.expect(fixture, "third eye after the valid core update", {
        "running": False, "completed": True, "eye_mask": 56, "eye_active": [True] * 3,
        "opening_ticks": 0, "exit_open": False,
    })
    for tick in range(108, 120, 2):
        fixture.core_tick(tick)
        elapsed = tick - 106
        case.expect(fixture, f"opening advance {elapsed}",
                    {"opening_ticks": elapsed, "exit_open": elapsed == 12, "side_open": True})


CASES = dict(zip(CASE_ORDER, (trial_start, first_arrow_early, deadline_same_tick, timeout_retreat, third_eye_opens)))


def historical_coverage():
    receipt = json.loads(OLD_COVERAGE.read_text())
    aggregate = receipt["historical_aggregate"]
    archived_log = ROOT / aggregate["path"]
    if file_hash(archived_log) != aggregate["sha256"]:
        raise ValueError("Historical 71-test aggregate bytes differ from the coverage receipt")
    if "All 71 required tests passed" not in archived_log.read_text():
        raise ValueError("Historical aggregate did not report 71 required tests")
    return {
        "receipt": pin(OLD_COVERAGE), "aggregate": pin(archived_log),
        "aggregate_required_passed": 71, "aggregate_has_per_test_results": False,
        "historical_23_assertion_receipt": pin(OLD_BASELINE), "historical_23_assertions_rerun": False,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", choices=tuple(CASES), action="append", help="Select cases (default all)")
    cli.add_argument("--strict", action="store_true", help="Exit 1 for known release defects too")
    args = cli.parse_args()
    started = time.perf_counter()
    classes, release = load_release()
    coverage = historical_coverage()
    reports = []
    for name in dict.fromkeys(args.case or CASES):
        result = Case(name)
        CASES[name](classes, result)
        reports.append(result.report())
    totals = {status: sum(check["status"] == status for r in reports for check in r["offline_checks"])
              for status in ("PASS", "KNOWN_FAIL", "FAIL")}
    output = {
        "task": "COD2-DUN-01, cod2 original lines 14 and 673, timed mercury trial",
        "input": release,
        "idle_marker_snapshot": pin(OLD_MARKERS),
        "history": coverage,
        "policy": "A timed projectile contact must fall strictly before occupied tick 1200; failed attempts retain accepted eyes.",
        "scope": [
            "Runs the released projectile block callback, bound block entity, state store, clock and visual gate logic in an instruction evaluator.",
            "The world, projectile contact, entity query, positions, block state writes and particle callbacks are in-memory stand-ins.",
            "One marker per door role and all eyes use coordinates of the preserved idle QA region. No Minecraft/Java launch or save access.",
            "Real arrow travel, native entity/block tick scheduling, actual door collision, old-save deserialization and multiplayer render remain untested.",
        ],
        "totals": totals, "cases": reports,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "game_starts": 0, "production_writes": 0,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return int(totals["FAIL"] > 0 or (args.strict and totals["KNOWN_FAIL"] > 0))


if __name__ == "__main__":
    raise SystemExit(main())


