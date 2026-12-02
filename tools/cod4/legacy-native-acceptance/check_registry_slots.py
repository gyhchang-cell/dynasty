"""Run the pinned Forge registry and inventory readers against the saved slot projection."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "program-release-regression"))
from deadline_loot_inputs import FORGE_SHA, PARSER, ROOT, SRG, checked, expect, members
from release_program import CompiledClass, Evaluator, Method, Object, read_decoder

INVENTORY = "net/minecraft/world/entity/player/Inventory"
STACK = "net/minecraft/world/item/ItemStack"
WRAPPER = "net/minecraftforge/registries/NamespacedDefaultedWrapper"
REGISTRY = "net/minecraftforge/registries/ForgeRegistry"
LOCATION = "net/minecraft/resources/ResourceLocation"
LIST = "net/minecraft/core/NonNullList"
LIST_TAG = "net/minecraft/nbt/ListTag"
LOAD = Method(INVENTORY, "m_36035_", f"(L{LIST_TAG};)V")
LOOKUP = Method(WRAPPER, "m_7745_", f"(L{LOCATION};)Ljava/lang/Object;")
GET = Method(REGISTRY, "getValue", LOOKUP.descriptor)
EMPTY = Method(STACK, "m_41619_", "()Z")
GUIDE, LEDGER, BOOK = "dynasty:dynasty_guide", "dynasty:quest_ledger", "ftbquests:book"
SNAPSHOT = ROOT / ("tools/cod4/legacy-native-acceptance/.work/"
                   "input-20261102T122852-069354Z/native-input.json")
SNAPSHOT_SHA = "24fab4f75478434beea34d092ed831210fa7f4fcc09636ab12c0bdf643bb0e13"


class RegistrySlots:
    def __init__(self, classes, names, aliases):
        self.air = Object("minecraft:air")
        self.empty = Object(STACK)
        registry = Object(REGISTRY, {"names": names, "aliases": aliases, "defaultValue": self.air})
        self.wrapper = Object(WRAPPER, {"delegate": registry})
        self.vm = Evaluator(classes, self)

    def evaluate(self, method):
        return method in (LOAD, LOOKUP, GET, EMPTY)

    def instance_of(self, value, expected):
        return expected == LOCATION and isinstance(value, str)

    def static(self, owner, name, descriptor):
        return {(STACK, "f_41583_"): self.empty,
                ("net/minecraft/world/item/Items", "f_41852_"): self.air}[owner, name]

    def invoke(self, method, receiver, args):
        key = (method.owner, method.name)
        if key in (("java/util/Map", "get"), ("com/google/common/collect/BiMap", "get")):
            return receiver.get(args[0])
        if key == (STACK, "m_41712_"):
            row, = args
            item = self.vm.run(LOOKUP, self.wrapper, [row["id"]])
            # Model just Count and the resolved holder. Tag/capability decoding is outside this check.
            return Object(STACK, {"delegate": item, "f_41587_": row["count"]})
        if key == ("net/minecraft/core/Holder$Reference", "get"):
            return receiver
        if key in ((LIST_TAG, "size"), (LIST, "size")):
            return len(receiver)
        if key == (LIST, "clear"):
            receiver[:] = [self.empty] * len(receiver)
            return
        if key == (LIST, "set"):
            index, stack = args
            previous = receiver[index]
            receiver[index] = stack
            return previous
        if key == (LIST_TAG, "m_128728_"):
            return receiver[args[0]]
        if key == ("net/minecraft/nbt/CompoundTag", "m_128445_") and args == ["Slot"]:
            return receiver["slot"]
        raise ValueError(f"Unexpected adapter call: {method}")

    def read_main_slots(self, rows):
        fields = {key: [None] * size for key, size in
                  (("f_35974_", 36), ("f_35975_", 4), ("f_35976_", 1))}
        self.vm.run(LOAD, Object(INVENTORY, fields), [rows])
        expect(all(stack is self.empty for k in ("f_35975_", "f_35976_") for stack in fields[k]),
               "Unexpected item in armor or offhand")
        return {i: (s.fields["delegate"].type_name, s.fields["f_41587_"])
                for i, s in enumerate(fields["f_35974_"]) if s is not self.empty}


def main():
    snapshot = json.loads(checked(SNAPSHOT, SNAPSHOT_SHA).read_bytes())
    players = [snapshot[key] for key in ("disk_player", "integrated_player")]
    rows = players[0]["inventory"]
    expect(rows == players[1]["inventory"] and players[0]["uuid"] == players[1]["uuid"],
           "Expected two records of the same original player")
    expected = {r["slot"]: (r["id"], r["count"]) for r in rows}
    expect(len(rows) == len(expected) == 12 and expected[4] == (LEDGER, 1)
           and expected[0] == (GUIDE, 1), "Saved inventory changed")
    decoder = read_decoder(PARSER)
    with ZipFile(checked(SRG, FORGE_SHA)) as archive:
        classes = {key: CompiledClass.read(decoder, data) for key, data in
                   members(archive, (INVENTORY, STACK, WRAPPER, REGISTRY)).items()}
    scenarios = [
        ("ftb_alias", {LEDGER: BOOK}, {BOOK}, BOOK),
        ("guide_alias", {LEDGER: GUIDE}, set(), GUIDE),
        ("absent_alias", {}, set(), None),
        ("absent_target", {LEDGER: BOOK}, set(), None),
        ("canonical_precedence", {LEDGER: GUIDE}, {LEDGER}, LEDGER),
        ("two_hop_alias", {LEDGER: "fixture:intermediate", "fixture:intermediate": BOOK}, {BOOK}, BOOK),
    ]
    result = {}
    for name, aliases, extra, target in scenarios:
        ids = {r["id"] for r in rows} - {LEDGER} | extra
        trial = RegistrySlots(classes, {item: Object(item) for item in ids}, aliases)
        wanted = expected.copy()
        if target is None:
            del wanted[4]
        else:
            wanted[4] = target, 1
        for player in players:
            actual = trial.read_main_slots(player["inventory"])
            expect(actual == wanted, f"{name}: different slot, count or item")
        expect(trial.vm.hits == {(m.owner, m.name) for m in (LOAD, LOOKUP, GET, EMPTY)},
               "A required method was skipped")
        result[name] = {"occupied_main_slots": len(actual), "slot_4": actual.get(4)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
