# Program release regression fixtures

Run from the project root with Python 3.11 or newer.

```sh
python3 -B tools/cod4/program-release-regression/run_fixture.py
python3 -B tools/cod4/program-release-regression/run_yasha_footing.py
python3 -B tools/cod4/program-release-regression/verify_sweep_guard_merge.py
python3 -B tools/cod4/program-release-regression/verify_sweep_guard_compat.py
python3 -B tools/cod4/program-release-regression/run_qi_removal_veto.py
python3 -B tools/cod4/program-release-regression/run_mercury_old_arrow.py
python3 -B tools/cod4/program-release-regression/run_army_native_loot.py
python3 -B tools/cod4/program-release-regression/run_army_relogin_research.py
python3 -B tools/cod4/program-release-regression/run_mercury_eligibility_research.py
python3 -B tools/cod4/program-release-regression/run_army_first_kill_research.py
python3 -B tools/cod4/program-release-regression/audit_army_quest_claims.py
python3 -B tools/cod4/program-release-regression/run_chensha_claim_research.py
python3 -B tools/cod4/program-release-regression/run_chensha_claim_reload.py --historical
python3 -B tools/cod4/program-release-regression/run_chensha_claim_admission.py
python3 -B tools/cod4/program-release-regression/run_chensha_claim_payloads.py
python3 -B tools/cod4/program-release-regression/audit_army_death_callbacks.py
python3 -B tools/cod4/program-release-regression/audit_zhenyuan_reward_save_boundary.py
python3 -B tools/cod4/program-release-regression/run_army_custody_sequence.py
python3 -B tools/cod4/program-release-regression/audit_bixi_supply.py
python3 -B tools/cod4/program-release-regression/run_bixi_site_fixture.py
python3 -B tools/cod4/program-release-regression/audit_army_reusable_custody.py
python3 -B tools/cod4/program-release-regression/run_army_lifecycle_order.py
python3 -B tools/cod4/program-release-regression/run_army_roster_repair.py
python3 -B tools/cod4/program-release-regression/run_army_roster_recovery.py
python3 -B tools/cod4/program-release-regression/audit_army_roster_archives.py
python3 -B tools/cod4/program-release-regression/audit_army_carrier_travel_callbacks.py
python3 -B tools/cod4/program-release-regression/run_army_recall_storage_edges.py
python3 -B tools/cod4/program-release-regression/run_army_recall_save_pairs.py
python3 -B tools/cod4/program-release-regression/run_army_carrier_native_signals.py
python3 -B tools/cod4/program-release-regression/run_army_carrier_evidence_contract.py
python3 -B tools/cod4/legacy-native-acceptance/audit_release_migration_build_inputs.py
python3 -B tools/cod4/program-release-regression/run_army_split_save.py
```

- COD2-DUN-01 exercises the five timed Mercury Gate orders through the release block callback, core ticker, room storage and gate block states. `--case deadline_same_tick` selects just the deadline cases.
- T36 checks skill 393 against the release dash branch and the cached Forge collision-flag instructions. The floor geometry, requested chunk readiness and collision results are fixture data.
- The sweep and guard merge uses the shipped Modrinth JAR and six pinned private classes. It assembles the candidate in memory, checks class linkage and Forge discovery metadata, and tests conflicting or incomplete inputs. The companion compatibility check reads the saved merge receipt and checks class providers, wire registration and shared combat predicates.
- COD4-8 checks an early removal veto, a modeled same-priority late veto, and cleanup on the next eligible callback through the shipped Qi classes and Forge SRG instructions.
- The legacy Mercury fixture reads the room and door cells from a pinned QA save and executes the shipped deadline and reload paths. Its arrow cases start at the cached Forge block-hit callback.
- The COD6 settlement fixture executes the shipped loot handler with the fixed Forge inventory and entity-admission paths. Both fixtures check the selected modpack and release-carrier classes before running. Use `--strict` to fail on reproduced defects.
- The COD6 relogin research checks shipped logout, login, clone and respawn behavior. It also compares the existing dungeon receipt under a full inventory, a partial merge and a subsequent retry.
- The Mercury eligibility research checks the current shooter filter, the base projectile's saved owner fields and the legacy room loader's treatment of existing progress and reward flags.
- The army first-kill replay checks rejection before settlement, rejection during transfer, direct inventory receipt and the Sky General's separate advancement. The taskbook audit joins advancement and item nodes to their shipped conditions and checks Chensha's navigation pages.
- The Chensha claim replay checks participation, the actual defeat transition, ownership and retryable partial delivery with fixture loot. The callback and Zhenyuan audits inspect typed veto plumbing and the native save exception path.
- The Chensha reload fixture pairs two player snapshots with three dungeon snapshots. `--case mixed_owners` isolates the cut between the two partial deliveries. The public admission fixture checks the restored encounter's dimension, participant and dependency checks. The payload fixture uses a deterministic sample of the published test-binding tables and tracks nested book data and per-item quantities after reloading.
- The custody sequence replay follows ordinary drops, same-tick commander and boss deaths, the respawn inventory and Clone branches, and controlled late or refused handoffs through the released code.
- The Bixi audit checks spawn registration, structure and feature data, existing material sources and taskbook consumers. Its companion fixture runs the scan admission prefix, direct placement admission, stored marker and local layout reads, and cross-dimension release against separate in-memory states.
- The army custody comparison reuses prior pinned evidence and runs the shipped pending-reward codec and inventory transfer instructions. It checks wrong, dead and spectator recipients before replaying a tagged remainder for a replacement player with the same UUID.
- The army lifecycle fixture runs the shipped server END handler, logout storage request, selected player NBT read/write instructions, and the cross-dimension callback order. It compares separated deaths, relogin and respawn, duplicate settlement, and a later encounter with the same boss type. Disk I/O, packet transport, and world mutations are modeled.
- The roster repair fixture exercises the issued desk, silver payment, trinket scan cache and first deployment after loading the paid player tag. Use `--case deploy` to isolate the menu/reload/deploy sequence. The recovery fixture checks separately restored carrier and player states, rollback after a refused second spawn, clone ownership, malformed saved rosters and archived GameTest evidence.
- The recall follow-up reads frozen player/entity records and checks direct dimension listeners. It starts with a native Survival purchase recording and exercises the Forge End-portal and recall methods with controlled admission and visibility. The save-pair fixture supports `--pair only_world_updated` to isolate the carrier-removal save paired with the older player roster.
- The carrier signals fixture runs native removal and destination admission checks with controlled membership. The separate receipt contract exercises a proposed recovery policy, including reverse order and conflicting receipts. The migration build audit traces the retained reobfuscated output and exact source paths to the published carrier bytes without running an exporter.
- The split-save fixture pairs before/after player and world-event reward tags across a complete or partial insert. `--probe partial --pair world_after` isolates one pairing. The complete run also checks same-tag ownership ambiguity, a two-owner mixed snapshot, a full-inventory reconnect and integrated-host tag selection. `--historical` checks the archived WorldEvent GameTest class and native batch log.

Each command writes JSON to standard output and checks the pinned release inputs. The Mercury and T36 runners support `--strict` to fail on a known defect as well. The checks run without a game JVM, save, launcher or marker.

