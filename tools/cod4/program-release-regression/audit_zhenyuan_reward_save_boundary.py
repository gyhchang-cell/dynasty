"""Pin Zhenyuan's chest handoff and the underlying SavedData failure semantics."""

import json
from zipfile import ZipFile

from deadline_loot_inputs import expect, inputs
from release_program import Method
from verify_sweep_guard_merge import Reader, SRG, parse


RITUAL = "com/dynasty/ritual/ZhenyuanRitualService"
SESSION = "com/dynasty/ritual/ZhenyuanRitualSavedData$Session"
DATA = SESSION.removesuffix("$Session")
STORAGE = "net/minecraft/world/level/storage/DimensionDataStorage"
SAVED_DATA = "net/minecraft/world/level/saveddata/SavedData"
SV = Method(SAVED_DATA, "m_77757_", "(Ljava/io/File;)V")
NATIVE = {
    STORAGE: "23d2b243ae39b30968b13223684c622aa7d6dcb5d28d7483da3bcc1e10f60395",
    SAVED_DATA: "684c78fe9e0e1227344ba83c9bf8a42a6d8e8ed43ed4bdce6de9633ee549a25f",
}


def body(cls, name):
    [method] = [row for row in cls.scope["methods"] if row["name"] == name]
    return method


def anchors(method, *names):
    return [{"offset": r["offset"], "constant": r["constant"], "op": r["op"]}
            for r in method["instructions"] if any(n in r.get("constant", "") for n in names)]


def handlers(cls, method):
    with ZipFile(SRG) as jar:
        raw = jar.read(method.owner + ".class")
    attrs = parse(raw)["methods"][(method.name, method.descriptor)]["attributes"]
    reader = Reader(attrs["Code"])
    reader.u2()
    reader.u2()
    reader.take(reader.u4())
    return [{"start": reader.u2(), "end": reader.u2(), "handler": reader.u2(),
             "exception": cls.scope["sym"](reader.u2())} for _ in range(reader.u2())]


def main():
    classes, binding = inputs({RITUAL, DATA, SESSION}, NATIVE)
    service = classes[RITUAL]
    deposit = body(service, "depositReward")
    claim = body(service, "claim")
    steps = anchors(deposit, "Reward", "reward", " / m_78151_ / ", " / m_8419_ / ",
                    " / setItem / ", " / m_6836_ / ", " / m_128359_ / ")
    fields = [row for row in steps if row["op"] == "putfield"]
    storage_saves = [row["offset"] for row in steps if " / m_78151_ / " in row["constant"]]
    chest_copies = anchors(deposit, " / m_6836_ / ")
    expect(len(storage_saves) == 3 and len(chest_copies) == 1, "Ritual save or insertion pattern changed")
    expect(storage_saves[1] < chest_copies[0]["offset"] < storage_saves[2], "Ritual save order changed")
    expect(any(" / rewardPending / " in row["constant"] and row["offset"] < storage_saves[1] for row in fields)
           and any(" / rewardIssued / " in row["constant"] and row["offset"] > chest_copies[0]["offset"]
                   for row in fields), "Ritual pending/issued markers changed")
    saved = classes[SAVED_DATA]
    io_anchors = anchors(body(saved, SV.name), " / m_128944_ / ", " / error / ", " / m_77760_ / ")
    [write, error, dirty] = [row["offset"] for row in io_anchors]
    [exception] = handlers(saved, SV)
    expect(exception["exception"] == "java/io/IOException"
           and exception["start"] <= write < exception["end"] <= exception["handler"] < error < dirty,
           "Native save exception region changed")
    program = {row["offset"]: row["op"] for row in saved.method_body(SV)}
    expect(program[dirty - 1] == "op_03" and program[dirty + 3] == "return", "Native dirty flag or return changed")
    storage = classes[STORAGE]
    foreach = body(storage, "m_78151_")
    [recipe] = [row for row in foreach["instructions"] if row["op"] == "invokedynamic"]
    _, index, _ = storage.scope["cp"][int(recipe["operands_hex"][:4], 16)]
    linked = storage.scope["boot"][index]["arguments"]
    expect(any(" / m_164865_ / " in arg for arg in linked)
           and anchors(body(storage, "m_164865_"), " / m_77757_ / "), "Native wrapper save target changed")
    print(json.dumps({
        "scope": "Reusable source candidate for COD6 6.14 and the durability of its chest receipt",
        "binding": binding,
        "deposit_offsets": steps,
        "claim_lookup_offsets": anchors(claim, " / forOwner / ", " / depositReward / "),
        "settlement_and_retry": [
            "Victory session selects and saves a pending destination before placing the chest.",
            "A matching existing chest acknowledges its original session and is never filled again.",
            "Occupied pending destinations return without paying; successful content is saved before issued is set.",
            "The issued tombstone refuses a refill after existing loot has been removed.",
        ],
        "native_save": {"wrapper": storage.scope["boot"][index], "try_catch": exception, "offsets": io_anchors,
                        "fault_path": "Write IOException is logged and dirty is cleared before returning void."},
        "decision": "Direct precedent for a recoverable destination and recognizing a prior deposit. "
                    "The world ledger call supplies no durable success acknowledgement to the caller. "
                    "Preserve this limitation in any army design involving both player data and world files.",
        "limits": "Static bytecode proof for the exception path and call order. No actual filesystem errors or "
                  "chunk/player save boundaries are exercised, and normal pending chest protections do not prove "
                  "owner-only access for the contents after issuance.",
        "java_starts": 0, "production_writes": 0, "native_game_status": "NOT_RUN",
    }, indent=2))


if __name__ == "__main__":
    main()
