"""Replay a deterministic sample from the shipped Chensha test-binding tables."""

from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
from zipfile import ZipFile

from deadline_loot_inputs import SHARED, SHARED_SHA, body_hash, checked, expect, inputs
from release_program import Object
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_native_loot import stack
from run_army_settlement import COMMANDER_ID, STACK
from run_chensha_claim_research import ALLY, ENCOUNTERS, STATE, STORE, WORLD_KEY
from run_chensha_claim_reload import ClaimReload, ESCROW, STORE_SAVE
from run_fixture import AUDIT, pin, release_jar


BOOK = "minecraft:written_book"
BREAD = "minecraft:bread"
ARROW = "minecraft:arrow"
GOLD = "minecraft:gold_ingot"
BLUEPRINT = "dynasty:blueprint"
PLAN = "dynasty:high_grade_mechanism_plan"
NAMES = ("chensha_expedition_notes", "chensha_artisan_supplies")
TABLES = tuple(f"data/dynasty/loot_tables/dungeons/{name}.json" for name in NAMES)
ORIGINAL = "resume-20261203/cod2-chensha-two-player-claim-reload.json"
SHA = "8a7ab9b51eec57328a5ad7bcd14a57ed853683a8c239fe92a3669be73e431f25"


def payloads():
    raw_jar, _ = release_jar()
    with ZipFile(BytesIO(raw_jar)) as release, ZipFile(checked(SHARED, SHARED_SHA)) as installed:
        raw = [release.read(path) for path in TABLES]
        expect(raw == [installed.read(path) for path in TABLES], "Installed tables differ from released tables")
    world, personal = (json.loads(data)["pools"] for data in raw)
    world_pool, = world
    book, = world_pool["entries"]
    choose, blueprint, plan = personal
    expect(choose["rolls"] == {"type": "minecraft:uniform", "min": 3, "max": 5}
           and [entry["name"] for entry in choose["entries"]] == [BREAD, ARROW, GOLD],
           "Fixture sample did not match the published pool")
    expect(book["name"] == BOOK and world_pool["rolls"] == blueprint["rolls"] == plan["rolls"] == 1,
           "Guaranteed table stack quantities changed")
    nbt, name = book["functions"]
    expect(nbt["function"] == "minecraft:set_nbt" and name["function"] == "minecraft:set_name", "Book functions drift")
    book_fields = {"id": BOOK, "count": 1, "tag": {"table_snbt": nbt["tag"], "table_display": name["name"]}}
    # Choose three allowed outcomes deterministically from the random pool.
    sample = [*choose["entries"], *blueprint["entries"], *plan["entries"]]
    personal_fields = [{"id": row["name"], "count": row.get("functions", [{}])[0].get("count", 1)} for row in sample]
    expect(personal_fields == [{"id": item, "count": qty} for item, qty in
                               [(BREAD, 3), (ARROW, 12), (GOLD, 1), (BLUEPRINT, 1), (PLAN, 1)]],
           "Unexpected fixed sample")
    return {"world": [book_fields], "personal": personal_fields}, {
        path: body_hash(body) for path, body in zip(TABLES, raw, strict=True)}


class PublishedPayload(ClaimReload):
    def __init__(self, classes, samples):
        super().__init__(classes)
        self.samples = samples
        for codec in self.players.values():
            codec.items[0] = stack("minecraft:cobblestone", 64)
        self.players[COMMANDER_ID].items[0] = stack(BREAD, 63)
        self.players[COMMANDER_ID].items[2] = Object(STACK, {"id": BOOK, "count": 1, "tag": {"title": "Different book"}})
        self.players[ALLY].items[0] = stack(ARROW, 60)

    def invoke(self, method, receiver, args):
        if (method.owner, method.name) == (ENCOUNTERS, "loot"):
            table, uuid = args[1], args[2].fields["uuid"]
            self.generated[f"{table}/{uuid}"] += 1
            return [Object(STACK, deepcopy(data)) for data in self.samples[table]]
        if (method.owner, method.name) == (STACK, "m_41741_") and receiver.fields["id"] == BOOK:
            return 16
        return super().invoke(method, receiver, args)

    def receive(self):
        wrapped_book, = self.samples["world"]
        results = []
        for codec in self.players.values():
            counts = Counter()
            for item in codec.items:
                data = item.fields
                if data["id"] == BOOK and data != wrapped_book:
                    expect(data == {"id": BOOK, "count": 1, "tag": {"title": "Different book"}},
                           "The fixture book merged with prior unrelated NBT")
                    continue
                if data["id"] != "minecraft:cobblestone" and data["count"]:
                    counts[data["id"]] += data["count"]
            results.append(dict(sorted(counts.items())))
        return results


def run(classes, samples):
    initial = PublishedPayload(classes, samples)
    initial.claim(COMMANDER_ID, result="INVENTORY_FULL")
    initial.claim(ALLY, result="INVENTORY_FULL")
    cut = initial.snapshot()
    limited = initial.receive()
    expect(limited == [{BREAD: 64}, {ARROW: 64}] and sum(initial.generated.values()) == 3,
           "Partial read incorrectly credited a whole bundle")
    expect(cut["dungeon"]["Rewards"][WORLD_KEY]["Pending"] == samples["world"],
           "Book should stay in escrow while only the different book is in the claimant's backpack")
    finished = PublishedPayload(classes, samples)
    finished.reload(cut["dungeon"], cut["players"])
    occupied = ((COMMANDER_ID, (1, 3, 4, 5, 6, 7)), (ALLY, (1, 3, 4, 5, 6)))
    for uuid, slots in reversed(occupied):
        for slot in slots:
            finished.open_slot(uuid, slot)
        finished.claim(uuid, result="CLAIMED")
    counts = finished.receive()
    expect(counts == [{BOOK: 1, BREAD: 66, ARROW: 12, GOLD: 1, BLUEPRINT: 1, PLAN: 1},
                      {BREAD: 3, ARROW: 72, GOLD: 1, BLUEPRINT: 1, PLAN: 1}],
           "The restored fixture material or book count differed by owner")
    saved = finished.snapshot()
    finished.reload(saved["dungeon"], saved["players"])
    for uuid in (COMMANDER_ID, ALLY):
        finished.claim(uuid, result="ALREADY_CLAIMED")
    receipts = finished.vm.invoke(STORE_SAVE, finished.store, [{}])["Rewards"]
    expect(not finished.generated and not finished.transfers and finished.receive() == counts
           and len(receipts) == 3 and all(row["Pending"] == [] for row in receipts.values()),
           "Completed fixture table replay should keep three empty receipt keys")
    return {"at_partial_boundary_including_owned_stacks": limited, "stored_rewards": cut["dungeon"]["Rewards"],
            "after_reload_including_owned_stacks": counts, "loot_rerolls_after_restore": 0, "tombstones": receipts}


def main():
    prior = pin(checked(AUDIT / ORIGINAL, SHA))
    samples, tables = payloads()
    classes, binding = inputs({STATE, ENCOUNTERS, STORE, ESCROW}, FORGE_INPUTS)
    print(json.dumps({"scope": "COD2-DUN-01 shipped fixture table sample with two partial inventories",
                      "prior": prior, "binding": binding, "table_members_equal_between_install_and_release": tables,
                      "sample": samples, **run(classes, samples),
                      "limits": ["Published test-binding tables, no production Zhaoming binding.",
                                 "The selection of legal entries and ItemStack/tag construction are injected. "
                                 "Book table NBT and custom name are tracked losslessly as fixture fields.",
                                 "The comparison runs fixed dungeon and inventory save/claim code, no native loot-roll run."],
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
