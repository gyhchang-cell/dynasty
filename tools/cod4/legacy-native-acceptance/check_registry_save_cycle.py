"""Read the archived owner's inventory through Forge aliases, save to memory, then reopen without aliases."""
from copy import deepcopy
from functools import cache
import json
import sys
from zipfile import ZipFile

from check_registry_slots import (
    BOOK, EMPTY, FORGE_SHA, GET, GUIDE, INVENTORY, LEDGER, LIST, LIST_TAG, LOAD, LOCATION,
    LOOKUP, PARSER, REGISTRY, ROOT, SRG, STACK, WRAPPER, CompiledClass, Evaluator, Method,
    Object, RegistrySlots, checked, expect, members, read_decoder,
)

sys.path.insert(0, str(ROOT / "tools/cod4/journey-acceptance"))
from old_equipment_audit import read_nbt

COMPOUND = "net/minecraft/nbt/CompoundTag"
ITEM = "net/minecraft/world/item/Item"
BASE_WRAPPER = "net/minecraftforge/registries/NamespacedWrapper"
SAVE = Method(INVENTORY, "m_36026_", f"(L{LIST_TAG};)L{LIST_TAG};")
SAVE_STACK = Method(STACK, "m_41739_", f"(L{COMPOUND};)L{COMPOUND};")
GET_ITEM = Method(STACK, "m_41720_", f"()L{ITEM};")
GET_KEY = Method(BASE_WRAPPER, "m_7981_", f"(Ljava/lang/Object;)L{LOCATION};")
METHODS = (SAVE, SAVE_STACK, GET_ITEM, GET_KEY, LOAD, LOOKUP, GET, EMPTY)


class SaveVM(Evaluator):
    @cache
    def program(self, method):
        body = super().program(method)
        if method not in (SAVE, SAVE_STACK):
            return body
        return {pc: (0xB8, raw, "fixture/Byte / narrow / (I)B") if op == 0x91
                else (op, raw, ref) for pc, (op, raw, ref) in body.items()}

    def invoke(self, method, receiver, values):
        if method.owner == "fixture/Byte":
            return (values[0] + 128) % 256 - 128
        return super().invoke(method, receiver, values)


class SaveCycle(RegistrySlots):
    def __init__(self, classes, ids, aliases):
        names = {key: Object(key) for key in ids}
        super().__init__(classes, names, aliases)
        self.reverse = {obj: key for key, obj in names.items()}
        self.vm = SaveVM(classes, self)

    def evaluate(self, method):
        return method in METHODS

    def new(self, owner):
        if owner == COMPOUND:
            return {}
        raise ValueError(owner)

    def instance_of(self, obj, owner):
        if owner == STACK:
            return isinstance(obj, Object) and obj.type_name == STACK
        if owner == ITEM:
            return obj in self.reverse or obj is self.air
        return super().instance_of(obj, owner)

    def static(self, owner, name, descriptor):
        if (owner, name) == ("net/minecraft/core/registries/BuiltInRegistries", "f_257033_"):
            return self.wrapper
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (STACK, "m_41712_"):
            row, = args
            stack = super().invoke(method, receiver, [{"id": row["id"], "count": row["Count"]}])
            stack.fields["f_41590_"] = deepcopy(row.get("tag"))
            expect("ForgeCaps" not in row, "Capability-bearing input needs its own adapter")
            return stack
        if key == ("net/minecraft/core/DefaultedRegistry", "m_7981_"):
            return self.vm.run(GET_KEY, receiver, args)
        if key == (REGISTRY, "getKey"):
            return self.reverse.get(args[0])
        if key == (LOCATION, "toString"):
            return receiver
        if key == (STACK, "serializeCaps"):
            return None
        if key == (COMPOUND, "<init>"):
            return None
        if key == (COMPOUND, "m_6426_"):
            return deepcopy(receiver)
        if key == (COMPOUND, "m_128445_"):
            return receiver[args[0]]
        if key in ((COMPOUND, "m_128359_"), (COMPOUND, "m_128344_"), (COMPOUND, "m_128365_")):
            previous = receiver.get(args[0])
            receiver[args[0]] = args[1]
            return previous
        if key == (LIST, "get"):
            return receiver[args[0]]
        if key == (LIST_TAG, "add"):
            receiver.append(args[0])
            return True
        return super().invoke(method, receiver, args)

    def round_trip(self, rows):
        inventory = Object(INVENTORY, {key: [self.empty] * size for key, size in
                                       (("f_35974_", 36), ("f_35975_", 4), ("f_35976_", 1))})
        self.vm.run(LOAD, inventory, [deepcopy(rows)])
        result = self.vm.run(SAVE, inventory, [[]])
        expect(all((m.owner, m.name) in self.vm.hits for m in METHODS), "Missing Forge method")
        return result


def main():
    prior = ROOT / "docs/cod4/audit-20261022/resume-20261202/legacy-staging-id-and-saved-slot-readback.json"
    bindings = json.loads(prior.read_bytes())["inputs_sha256"]
    snapshots = []
    owners = set()
    for name, digest in bindings.items():
        if "/read02-current-candidate/host/saves/legacy-copy/" not in name:
            continue
        data = read_nbt(checked(ROOT / name, digest))
        player = data["Data"]["Player"] if "Data" in data else data
        owners.add(tuple(player["UUID"]))
        snapshots.append(player["Inventory"])
    expect(len(snapshots) == 4 and len(owners) == 1, "Expected four records from one archived owner")
    decoder = read_decoder(PARSER)
    with ZipFile(checked(SRG, FORGE_SHA)) as jar:
        classes = {k: CompiledClass.read(decoder, v) for k, v in
                   members(jar, (INVENTORY, STACK, WRAPPER, BASE_WRAPPER, REGISTRY)).items()}
    cases = {}
    for label, target in (("book", BOOK), ("guide_fallback", GUIDE), ("missing", None)):
        for rows in snapshots:
            expect(len(rows) == 12 and any(row.get("tag") for row in rows),
                   "Expected a complete inventory including the tagged sword")
            ledger, = [row for row in rows if row["id"] == LEDGER]
            expect(ledger == {"id": LEDGER, "Slot": 4, "Count": 1}, "Historical item changed")
            ids = {row["id"] for row in rows} - {LEDGER}
            aliases = {LEDGER: target} if target else {}
            if target:
                ids.add(target)
            expected = [dict(row, id=target) if row == ledger else row for row in rows if target or row != ledger]
            written = SaveCycle(classes, ids, aliases).round_trip(rows)
            expect(written == expected, f"First save mismatch: {label}")
            # Even when FTB is present on the next load, only saved canonical IDs are available.
            reopened = SaveCycle(classes, ids | {BOOK}, {}).round_trip(written)
            expect(reopened == written, f"Reopen without aliases changed slots or tags: {label}")
            later = SaveCycle(classes, ids | {BOOK}, {LEDGER: BOOK}).round_trip(written)
            expect(later == written, f"Later installation of the book alias changed a saved slot: {label}")
        cases[label] = {"occupied": len(written), "saved_slot_4": target}
    print(json.dumps({"archive_records": len(snapshots), "distinct_owners": len(owners),
                      "forge_srg": FORGE_SHA, "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
