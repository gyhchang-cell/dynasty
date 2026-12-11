"""Replay the prepared sweep candidate's unsampled queue capacity boundaries."""

import json
from zipfile import ZipFile

from release_program import Evaluator, Method, Object, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, pin
from check_guard_active_alliance import load_class, must


SWEEP = "com/dynasty/cod3/FangtianSweep"
MC = "net/minecraft/"
PLAYER = MC + "server/level/ServerPlayer"
LIVING = MC + "world/entity/LivingEntity"
ATTACK = "net/minecraftforge/event/entity/player/AttackEntityEvent"
DAMAGE = "net/minecraftforge/event/entity/living/LivingDamageEvent"


class Queues:
    def __init__(self, classes):
        self.vm = Evaluator(classes, self)
        self.starts = []
        self.pending = []
        self.active = []

    def static(self, owner, name, descriptor):
        must(owner == SWEEP, f"Unbound field: {owner}.{name}")
        return {"STARTS": self.starts, "PENDING": self.pending, "ACTIVE": self.active}[name]

    @staticmethod
    def evaluate(method):
        return True

    @staticmethod
    def instance_of(value, name):
        return value is not None and value.type_name == name

    @staticmethod
    def invoke(method, receiver, values):
        if method.owner == "java/util/List" and method.name == "removeIf":
            previous = len(receiver)
            receiver[:] = [row for row in receiver if not values[0](row)]
            return len(receiver) != previous
        if method.owner == "java/lang/ThreadLocal" and method.name == "remove":
            receiver.clear()
            return None
        fn = {
            "isCanceled": lambda: False,
            "getEntity": lambda: receiver.fields["actor"],
            "getTarget": lambda: receiver.fields["target"],
            "m_21205_": lambda: "halberd_fangtian",
            "idOf": lambda: values[0],
            "equals": lambda: receiver == values[0],
            "m_284548_": lambda: "server",
            "m_46467_": lambda: 4980,
            "m_21223_": lambda: receiver.fields["health"],
            "size": lambda: len(receiver),
            "add": lambda: receiver.append(values[0]) is None,
            "remove": lambda: receiver.pop(values[0]),
            "stream": lambda: iter(receiver),
            "anyMatch": lambda: any(values[0](item) for item in receiver),
            "<init>": lambda: None,  # java.lang.Record super constructor
        }
        return fn[method.name]()


def run():
    old = AUDIT / "resume-20261129/cod4-fangtian-offline-delivery-readback.json"
    binding = json.loads(old.read_text())["package_binding"]
    candidate = binding["prepared_private"]
    artifact = ROOT / candidate["path"]
    must(pin(artifact) == candidate, "Prepared candidate has changed")
    decoder = read_decoder(PARSER)
    with ZipFile(artifact) as archive:
        classes = {name.removesuffix(".class"): load_class(
            archive, decoder, name.removesuffix(".class"), hashes["private_sha256"]
        ) for name, hashes in binding["four_matching_private_members"].items()}
    queues = Queues(classes)
    vm = queues.vm
    cases = {}
    attack = Method(SWEEP, "attack", f"(L{ATTACK};)V")
    finish = Method(SWEEP, "finish", f"(L{SWEEP}$Receipt;)V")
    damage = Method(SWEEP, "damage", f"(L{DAMAGE};)V")
    actors = [Object(PLAYER) for _ in range(33)]
    target = Object(LIVING, {"health": 20.0})
    for actor in actors[:32]:
        vm.run(attack, None, [Object(ATTACK, {"actor": actor, "target": target})])
    vm.run(attack, None, [Object(ATTACK, {"actor": actors[0], "target": target})])
    must([row.fields["player"] for row in queues.starts] == actors[1:32] + [actors[0]],
         "Same player should replace its own start without evicting another player")
    vm.run(attack, None, [Object(ATTACK, {"actor": actors[32], "target": target})])
    must([row.fields["player"] for row in queues.starts] == actors[2:32] + [actors[0], actors[32]],
         "33rd distinct player should evict the oldest start")
    cases["start_replacement_then_overflow"] = {"starts": 32, "evicted_player_index": 1}

    receipts = [Object(SWEEP + "$Receipt", {"contacts": []}) for _ in range(33)]
    receipts[0].fields["contacts"].append(Object(SWEEP + "$Contact", {"target": target, "health": 21.0}))
    for receipt in receipts:
        queues.active[:] = [receipt]
        vm.run(finish, None, [receipt])
        must(not queues.active, "Finish must clear the active receipt")
    must(queues.pending == receipts[1:] and receipts[0].fields["secondary"],
         "33rd finish should evict the oldest pending receipt even when its contact was confirmed")
    cases["pending_overflow"] = {"pending": 32, "first_confirmed_receipt_evicted": True}

    # Enter after the candidate's source/type/owner checks with 63 valid observations.
    receipt = Object(SWEEP + "$Receipt", {"contacts": []})
    contacts = receipt.fields["contacts"]
    contacts.extend(Object(SWEEP + "$Contact", {"target": target, "health": 20.0}) for _ in range(63))
    admitted = Object(LIVING, {"health": 20.0})
    overflow = Object(LIVING, {"health": 20.0})
    for victim in (admitted, overflow):
        vm.execute(damage, {0: Object(DAMAGE, {"actor": victim}), 1: receipt}, 75, stop_before=117)
    must(len(contacts) == 64 and contacts[-1].fields["target"] is admitted, "Contact cap changed")
    overflow.fields["health"] = 19.0
    vm.run(finish, None, [receipt])
    must(not receipt.fields["secondary"], "The unrecorded 65th contact supplied a receipt")
    admitted.fields["health"] = 19.0
    vm.run(finish, None, [receipt])
    must(receipt.fields["secondary"], "The recorded 64th contact was not observed")
    cases["secondary_contact_capacity"] = {"retained": 64, "latched_if_only_65th_loses_health": False,
                                           "latched_if_64th_loses_health": True}
    print(json.dumps({"candidate": candidate, "existing_receipt": pin(old), "cases": cases}, indent=2))


if __name__ == "__main__":
    run()
