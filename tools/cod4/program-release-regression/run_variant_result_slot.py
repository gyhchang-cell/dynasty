"""Replay one normal ResultSlot take for each shipped tagged recipe, without a JVM."""
from collections import Counter
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from zipfile import ZipFile
from deadline_loot_inputs import AUDIT, checked, expect, FORGE_SHA, PARSER, SHARED, SHARED_SHA, SRG
from release_program import CompiledClass, Evaluator, Method, Object, read_decoder

SLOT = "net/minecraft/world/inventory/ResultSlot"
GRID = "net/minecraft/world/inventory/CraftingContainer"
PLAYER = "net/minecraft/world/entity/player/Player"
LEVEL = "net/minecraft/world/level/Level"
STACK = "net/minecraft/world/item/ItemStack"
LIST = "net/minecraft/core/NonNullList"
RECIPES = "net/minecraft/world/item/crafting/"
SHAPELESS = RECIPES + "ShapelessRecipe"
ASSEMBLE = Method(SHAPELESS, "m_5874_", f"(L{GRID};Lnet/minecraft/core/RegistryAccess;)L{STACK};")
TAKE = Method(SLOT, "m_142406_", f"(L{PLAYER};L{STACK};)V")
ACHIEVEMENTS = Method(SLOT, "m_5845_", f"(L{STACK};)V")


MENU = "net/minecraft/world/inventory/CraftingMenu"
BASE_SLOT = "net/minecraft/world/inventory/Slot"
MOVE = Method(MENU, "m_7648_", f"(L{PLAYER};I)L{STACK};")
QUICK_COUNT = Method(BASE_SLOT, "m_40234_", f"(L{STACK};L{STACK};)V")
QUICK_AWARD = Method(SLOT, "m_7169_", f"(L{STACK};I)V")


class CraftingEvaluator(Evaluator):
    @cache
    def program(self, method):
        # For the two count operands in Slot.onQuickCraft, isub equals the supported
        # lsub operation. Both counts are in the range 0..1 in these cases.
        body = super().program(method)
        if method != QUICK_COUNT:
            return body
        return {pc: (0x65 if op == 0x64 else op, raw, ref)
                for pc, (op, raw, ref) in body.items()}

    def invoke(self, method, receiver, values):
        if receiver is self.adapter.slot and method.owner == BASE_SLOT and method.name in (
                TAKE.name, QUICK_AWARD.name):
            method = Method(SLOT, method.name, method.descriptor)
        return super().invoke(method, receiver, values)


class StopAfterEvent(Exception):
    """Negative control representing an interrupted take."""


class PaidGrid:
    def __init__(self, recipe, stop_after_event):
        self.actor = Object(PLAYER)
        self.level = Object(LEVEL)
        self.manager = Object(RECIPES + "RecipeManager")
        self.crafting_type = Object(RECIPES + "RecipeType")
        self.empty = {"item": "minecraft:air", "count": 0}
        self.grid = [self.empty.copy() for _ in range(9)]
        self.slot = Object(SLOT, {"f_40162_": self.grid, "f_40163_": self.actor,
                                  "f_40164_": 1, "f_40218_": Object("fixture/RecipeHolder")})
        self.recipe = Object(SHAPELESS, {"f_44243_": recipe["result"]})
        # Repeated ingredients occupy separate slots. Spare units expose over-consumption.
        for slot, ingredient in zip((0, 2, 4, 8), recipe["ingredients"], strict=True):
            self.grid[slot] = {"item": ingredient["item"], "count": 2}
        self.events = []
        self.product = None
        self.room = False
        self.destination = []
        self.stop_after_event = stop_after_event

    def counts(self):
        return [s["count"] for s in self.grid]

    def evaluate(self, method):
        return method in (ASSEMBLE, TAKE, ACHIEVEMENTS, MOVE, QUICK_COUNT, QUICK_AWARD)

    def instance_of(self, value, owner):
        if owner == BASE_SLOT:
            return value is self.slot
        if owner == STACK:
            return isinstance(value, dict) and "item" in value
        if owner == "net/minecraft/world/inventory/RecipeHolder":
            return value is self.slot.fields["f_40218_"]
        raise ValueError(owner)

    def static(self, owner, name, descriptor):
        if (owner, name) == (STACK, "f_41583_"):
            return self.empty
        expect((owner, name) == (RECIPES + "RecipeType", "f_44107_"), name)
        return self.crafting_type

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (BASE_SLOT, "m_6657_"):
            return self.product["count"] > 0
        if key == (BASE_SLOT, "m_7993_"):
            return self.product
        if key == (STACK, "m_41613_"):
            return receiver["count"]
        if key == (BASE_SLOT, "m_269060_"):
            self.product, = args
            return
        if key == ("net/minecraft/world/inventory/ContainerLevelAccess", "m_39292_"):
            # No external level callback in this fixture.
            return
        if key == (MENU, "m_38903_"):
            product, start, end, reverse = args
            expect((start, end, reverse) == (10, 46, 1), "Wrong transfer range")
            if self.room:
                self.destination.append(deepcopy(product))
                product["count"] = 0
            return self.room
        if key == (PLAYER, "m_36176_"):
            expect(args[0]["count"] == 0, "Unexpected leftover to drop")
            return None
        if key == (STACK, "m_41777_"):
            return deepcopy(receiver)
        if key == (PLAYER, "m_9236_"):
            expect(receiver is self.actor, "Wrong player")
            return self.level
        if key == (LEVEL, "m_7465_"):
            return self.manager
        if key == (STACK, "m_41678_"):
            expect(args == [self.level, self.actor, 1], "Different crafted quantity or actor")
            return
        if key == ("net/minecraftforge/event/ForgeEventFactory", "firePlayerCraftingEvent"):
            actor, result, grid = args
            expect(actor is self.actor and grid is self.grid, "Different event actor or grid")
            self.events.append({"result": deepcopy(result), "counts_at_event": self.counts()})
            if self.stop_after_event:
                raise StopAfterEvent
            return
        if key == (GRID, "m_280657_"):
            return list(receiver)
        if key == ("net/minecraft/world/inventory/RecipeHolder", "m_58395_"):
            return
        if key == ("net/minecraftforge/common/ForgeHooks", "setCraftingPlayer"):
            expect(args[0] is self.actor or args[0] is None, "Wrong crafting context")
            return
        if key == (RECIPES + "RecipeManager", "m_44069_"):
            expect(args == [self.crafting_type, self.grid, self.level], "Wrong remainder lookup")
            return [self.empty] * len(self.grid)
        if key == (LIST, "size"):
            return len(receiver)
        if key in ((LIST, "get"), (GRID, "m_8020_")):
            return receiver[args[0]]
        if key == (STACK, "m_41619_"):
            return receiver["count"] <= 0
        if key == (GRID, "m_7407_"):
            idx, n = args
            stack = receiver[idx]
            expect(n == 1 and stack["count"] >= n, "Wrong removal")
            stack["count"] -= n
            return dict(stack, count=n)
        raise ValueError(f"Unsupported call: {method}")


def main():
    decoder = read_decoder(PARSER)
    with ZipFile(checked(SRG, FORGE_SHA)) as jar:
        classes = {n: CompiledClass.read(decoder, jar.read(n + ".class")) for n in (SLOT, SHAPELESS, MENU, BASE_SLOT)}
    source = json.loads((AUDIT / "resume-20261202/variant-objective-readback.json").read_bytes())
    cases = []
    with ZipFile(checked(SHARED, SHARED_SHA)) as jar:
        for row in source["rows"]:
            raw = jar.read(f"data/dynasty/recipes/cod4/{row['recipe']}.json")
            expect(sha256(raw).hexdigest() == row["installed_recipe_sha256"], "Recipe drift")
            recipe = json.loads(raw)
            expect(recipe["type"] == "minecraft:crafting_shapeless", "Different serializer")
            for route in ("direct", "interrupted_at_event", "shift_room", "shift_full"):
                interrupted = route == "interrupted_at_event"
                trial = PaidGrid(recipe, interrupted)
                vm = CraftingEvaluator(classes, trial)
                before = trial.counts()
                product = vm.run(ASSEMBLE, trial.recipe, [trial.grid, None])
                expect(product == recipe["result"] and product is not recipe["result"], "Output mismatch")
                expect(not trial.events and before == trial.counts(), "Preview consumed ingredients")
                try:
                    if route.startswith("shift_"):
                        trial.product = deepcopy(product)
                        trial.room = route == "shift_room"
                        trial.slot.fields["f_40164_"] = 0
                        menu = Object(MENU, {"f_38839_": [trial.slot], "f_39350_": Object("fixture/access")})
                        returned = vm.run(MOVE, menu, [trial.actor, 0])
                        expect(returned == (product if trial.room else trial.empty), "Wrong shift result")
                        expect(trial.destination == ([product] if trial.room else []), "Wrong transfer")
                    else:
                        vm.run(TAKE, trial.slot, [trial.actor, product])
                except StopAfterEvent:
                    if not interrupted:
                        raise
                expected_events = [] if route == "shift_full" else [{"result": product, "counts_at_event": before}]
                expect(trial.events == expected_events, "Event order")
                spent = Counter()
                for initial, stack in zip(before, trial.grid, strict=True):
                    if initial:
                        expect(initial - stack["count"] == int(route in ("direct", "shift_room")), "Wrong ingredient delta")
                        spent[stack["item"]] += initial - stack["count"]
                cases.append({"recipe": row["recipe"], "route": route,
                              "debits": dict(spent), "result_nbt": product["nbt"]})
    print(json.dumps(cases, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
