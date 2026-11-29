"""Read back and replay the existing Fangtian sweep offline delivery."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from release_program import CompiledClass, read_decoder
from run_fixture import AUDIT, PARSER, ROOT, pin, release_jar


RESEARCH = AUDIT / "sweep-receipt-research"
NATIVE = AUDIT / "sweep-native-acceptance"
SWEEP = "com/dynasty/cod3/FangtianSweep.class"
JDK = Path("/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home")
GATE = "c13a16d62edf4724f41284e30a78672d862c4b0d3ad7d0cef521a62e9d8feeff"
RELEASE_CLASS = "fcc7605a2ad8ba02d54c33179f3af23ed7c1ecf9036403b062978b49a586c05a"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text())


def checked_pin(path, expected):
    row = pin(path)
    require(row["sha256"] == expected, f"Different bytes: {path}")
    return row


def replay(source, receipt):
    base = ROOT / receipt["fixed"]["log"]
    fixture = base.parent / "fixtures"
    relative = "com/dynasty/cod3/FangtianSweep.java"
    expected = receipt["fixture_source_hashes"]
    require({p.relative_to(fixture).as_posix() for p in fixture.rglob("*.java")} == set(expected),
            "Fixture inputs differ from the archived compiler receipt")
    files = [fixture / name for name in sorted(expected) if name != relative]
    for path in files:
        checked_pin(path, expected[path.relative_to(fixture).as_posix()])
    # Use main's exact source in place of the historical copy.
    checked_pin(source, expected[relative])
    build = ROOT / "build"
    environment = {key: val for key, val in os.environ.items()
                   if key not in {"JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH"}}
    with TemporaryDirectory(prefix="program-sweep-replay-", dir=build) as work:
        classes = Path(work) / "classes"
        classes.mkdir()
        subprocess.run([str(JDK / "bin/javac"), "--release", "17", "-proc:none", "-implicit:none",
                        "-sourcepath", work, "-classpath", str(classes), "-d", str(classes),
                        str(source), *map(str, files)], cwd=work, env=environment, timeout=30, check=True)
        run = subprocess.run([str(JDK / "bin/java"), "-Djava.awt.headless=true", "-cp", str(classes),
                              "com.dynasty.cod3.ReceiptBoundaryTest"], cwd=work, env=environment,
                             timeout=30, capture_output=True, check=True)
    baseline = base.read_bytes()
    require(run.stdout == baseline and not run.stderr, "Replay output differs from the archived successful log")
    passed = [line.removeprefix("PASS ") for line in run.stdout.decode().splitlines() if line.startswith("PASS ")]
    require(len(passed) == len(set(passed)) == receipt["fixed"]["passes"] == 55, "Wrong offline case count")
    before = ROOT / receipt["before"]["log"]
    require("AssertionError: native4991_to_END4992" in before.read_text() and receipt["before"]["run_exit"] == 1,
            "Archived negative control missing")
    return {"passed": passed, "archive_log_verified": pin(base), "archive_before_log": pin(before),
            "javac": pin_jdk("javac"), "java": pin_jdk("java"), "run_exit": run.returncode}


def pin_jdk(name):
    p = JDK / "bin" / name
    return {"path": str(p), "sha256": sha256(p.read_bytes()).hexdigest()}


def tick_slice(payload, start, end):
    decoder = read_decoder(PARSER)
    methods = CompiledClass.read(decoder, payload).scope["methods"]
    [tick] = [m for m in methods if m["name"] == "tick"]
    return [i for i in tick["instructions"] if start <= i["offset"] <= end]


def package_binding(integration, compatibility):
    private = ROOT / integration["private_jar"]
    latest = ROOT / compatibility["candidate"]["path"]
    raw_release, release = release_jar()
    output = {}
    with ZipFile(BytesIO(raw_release)) as shipped, ZipFile(private) as earlier, ZipFile(latest) as a:
        tracked = integration["changed_entries"]
        names = [n for n in a.namelist() if n.startswith(SWEEP.removesuffix(".class")) and n.endswith(".class")]
        require(len(tracked) == 4 and set(names) == set(tracked), "Private overlay class membership changed")
        for n in tracked:
            current, previous = a.read(n), earlier.read(n)
            require(current == previous, f"Four-class integration drifted: {n}")
            output[n] = {"private_sha256": sha256(current).hexdigest(),
                         "released_sha256": sha256(shipped.read(n)).hexdigest()}
        old, fixed = tick_slice(shipped.read(SWEEP), 67, 109), tick_slice(a.read(SWEEP), 67, 110)
    require(output[SWEEP]["released_sha256"] == RELEASE_CLASS, "Public package did not match the old release")
    require(any(i["offset"] == 74 and i["op"] == "op_9a" for i in old), "Public equality check changed")
    found = {i["offset"]: i["op"] for i in fixed}
    require(all(found.get(k) == v for k, v in {73: "op_65", 80: "op_9b", 87: "op_9d"}.items()),
            "Private age bounds changed")
    return {"release": release, "shared_release_tick_guard": old, "private_tick_guard": fixed,
            "historical_private": checked_pin(private, integration["private_jar_sha256"]),
            "prepared_private": checked_pin(latest, compatibility["candidate"]["sha256"]),
            "four_matching_private_members": output}


def main():
    delivery_path = RESEARCH / "fix-delivery-receipt.json"
    delivery = read(delivery_path)
    ledger = ROOT / delivery["research"]["ledger"]
    ledger_pin = checked_pin(ledger, GATE)
    rows = [json.loads(s) for s in ledger.read_text().splitlines()]
    require(len(rows) == len({x["candidate_id"] for x in rows}) == 1000
            and all(row["decision"] == "accepted" for row in rows), "Sweep research gate is not 1000 accepted IDs")
    integration_path = NATIVE / "current-bundle-private-integration.json"
    compatibility_path = NATIVE / "current-combined-helper-compat-20261120.json"
    offline_path = RESEARCH / "offline-boundary-receipt.json"
    source = ROOT / delivery["production"]["affected_source"]
    records = {
        "scope": "Fangtian sweep cosmetic receipt; runnable offline source replay and actual distribution readback",
        "research": {"accepted": len(rows), "ledger": ledger_pin,
                     "existing_scope_receipt": pin(delivery_path), "new_research_credit": 0},
        "main_source": checked_pin(source, delivery["production"]["after_sha256"]),
        "offline_replay": replay(source, read(offline_path)) | {"source_receipt": pin(offline_path)},
        "package_binding": package_binding(read(integration_path), read(compatibility_path)),
        "prior_native_admission": pin(NATIVE / "loopback-pair-absolute-path-boundary-20261122.json"),
        "conclusion": "Current source and private four-class payload are ready for offline handoff. "
                      "The shipped nested JAR still rejects one-tick receipts. "
                      "The existing admission refusal and native C2S/two-view acceptance remain open.",
        "game_starts": 0,
    }
    print(json.dumps(records, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
