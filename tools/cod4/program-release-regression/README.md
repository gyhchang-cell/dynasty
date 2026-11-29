# Program release regression fixtures

Run from the project root with Python 3.11 or newer.

```sh
python3 -B tools/cod4/program-release-regression/run_fixture.py
python3 -B tools/cod4/program-release-regression/run_yasha_footing.py
```

- COD2-DUN-01 exercises the five timed Mercury Gate orders through the release block callback, core ticker, room storage and gate block states. `--case deadline_same_tick` selects just the deadline cases.
- T36 checks skill 393 against the release dash branch and the cached Forge collision-flag instructions. The floor geometry, requested chunk readiness and collision results are fixture data.

Each command writes JSON to standard output. The default exits successfully for the pinned release baseline when results match its known outcomes. `--strict` fails on a known defect as well. `NOT_RUN` marks native in-game coverage because these fixtures run without a game JVM, save, launcher or marker. A release or decoder hash mismatch also fails the run.

