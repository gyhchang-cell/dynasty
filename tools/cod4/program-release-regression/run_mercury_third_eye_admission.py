"""Distinguish third-eye input ordering, persisted preconfiguration, and arrow ownership."""

from copy import deepcopy
import argparse
import json
from uuid import UUID
from zipfile import ZipFile

from deadline_loot_inputs import FORGE_SHA, SRG, body_hash, checked, expect
from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_fixture import (AUDIT, BLOCK_ENTITY, BLOCK_STATE, LEVEL, OLD_MARKERS, PARSER, POSITION,
                         SERVER_PLAYER, STORE, Fixture, load_release, pin)
from run_mercury_eligibility_research import ArrowCustody, PROJECTILE_LOAD, PROJECTILE_SAVE
from run_mercury_old_arrow import ARROW, NATIVE, OWNER, LegacyFixture, ProjectileWorld, active_snapshot
from run_mercury_reload import LOAD, SAVE, stored_room


OTHER = UUID(int=2)
START = 102
DEADLINE = START + 1200
PRIOR = (
    'resume-20261125/cod2-mercury-deadline-initialization-boundary.json',
    'resume-20261129/cod2-mercury-legacy-arrow-and-idle-reload-readback.json',
    'resume-20261203/cod2-mercury-occupancy-handoff.json',
    'resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json',
)
GATE_SHA = 'a7f79596a14a9ae68ef22947b5407518be0db03daabeb71e01c7857f0c7784c9'
TICK = Method(BLOCK_ENTITY, 'tick', f'(L{LEVEL};L{POSITION};L{BLOCK_STATE};L{BLOCK_ENTITY};)V')


class DirtyProjectileWorld(ProjectileWorld):
    def invoke(self, method, receiver, args):
        if (method.owner, method.name) == (STORE, 'm_77762_'):
            self.dirty_events += 1
        return super().invoke(method, receiver, args)


class ThirdEyeFixture(Fixture):
    collision = LegacyFixture.collision

    def __init__(self, classes, saved_store=None):
        super().__init__(classes)
        world = DirtyProjectileWorld()
        world.__dict__.update(vars(self.env))
        world.dirty_events = 0
        self.env = world
        self.owners = {OWNER: self.player, OTHER: self.new_player()}
        self.vm = world.vm = Evaluator(classes, ArrowCustody(world, self.owners))
        if saved_store is not None:
            world.store = self.vm.invoke(LOAD, None, [deepcopy(saved_store)])

    def new_player(self):
        player = Object(SERVER_PLAYER, dict(self.player.fields))
        self.env.players.append(player)
        return player

    def arrow(self, owner=OWNER):
        return Object(ARROW, {'f_37244_': owner, 'f_150163_': None, 'f_37246_': True, 'f_150164_': True})

    def strike(self, arrow, tick, eye=2):
        before = self.env.dirty_events
        self.collision(arrow, tick, eye)
        return {'state': active_snapshot(self), 'dirty_events': self.env.dirty_events - before}

    def save_store(self):
        return self.vm.invoke(SAVE, self.env.store, [{}])

    def tick_marker(self, name, time):
        self.env.tick = time
        marker = self.markers[name]
        pos = marker.fields['f_58858_']
        self.vm.invoke(TICK, None, [self.env.world, pos, self.env.states[pos], marker])


def input_classes():
    classes, release = load_release()
    decoder = read_decoder(PARSER)
    forge = checked(SRG, FORGE_SHA)
    with ZipFile(forge) as jar:
        for owner, digest in NATIVE.items():
            raw = jar.read(owner + '.class')
            expect(body_hash(raw) == digest, f'Changed Forge class: {owner}')
            classes[owner] = CompiledClass.read(decoder, raw)
    return classes, {'release': release, 'forge': pin(forge), 'forge_classes': NATIVE}


def preconfiguration(classes, input_order):
    fixture = ThirdEyeFixture(classes)
    # The marker geometry comes from the fixed prior receipt. The dimension
    # store starts empty, as it can before the core's first registration.
    first = fixture.strike(fixture.arrow(), 96, eye=0)
    fixture.strike(fixture.arrow(OTHER), 97, eye=1)
    if input_order == 'three_then_reload':
        hit = fixture.strike(fixture.arrow(), 98)
        expect(hit['state']['eye_mask'] == 56 and not hit['state']['completed'],
               'Unconfigured room no longer has the default six-bit target mask')
    saved = fixture.save_store()
    [row] = saved['Rooms'].values()
    expect(row['RequiredTargets'] == 63 and not row['TimedTrial'] and not row['TrialRunning'],
           'Preconfiguration must serialize without a running trial')
    resumed = ThirdEyeFixture(classes, saved)
    expect(resumed.save_store() == saved, 'Replay changed the preconfiguration store before registration')
    if input_order == 'two_reload_eye_chunk_first':
        pos = resumed.core.fields['f_58858_']
        eye_pos = resumed.markers['eye_2'].fields['f_58858_']
        expect(pos[0] // 16 != eye_pos[0] // 16, 'Existing geometry no longer splits the third eye and core')
        core = resumed.env.blocks.pop(pos)
        resumed.tick_marker('eye_2', 99)
        hit = resumed.strike(resumed.arrow(), 100)
        expect(hit['state']['eye_mask'] == 56 and not hit['state']['completed'],
               'A marker-only first update should not configure the timed trial')
        resumed.env.blocks[pos] = core
    resumed.core_tick(101)  # Register without reaching the even-tick start logic.
    registered = active_snapshot(resumed)
    expect(not registered['running'] and registered['trial_ticks'] == 0
           and stored_room(resumed).fields['requiredTargets'] == 56, 'Expected the first configured but idle state')
    if input_order == 'two_reload_then_third':
        expect(not registered['completed'] and registered['eye_mask'] == 24, 'Preloaded two eyes were discarded')
        hit = resumed.strike(resumed.arrow(), 101)
    deadline = active_snapshot(resumed)
    expect(deadline['completed'] and not deadline['running'] and deadline['trial_ticks'] == 0
           and deadline['opening_ticks'] == 0, 'Expected baseline completion without a trial')
    for tick in range(102, 115, 2):
        resumed.core_tick(tick)
    after = active_snapshot(resumed)
    expect(after['exit_open'], 'Completed idle room failed to physically open its exit')
    return {'case': input_order, 'status': 'KNOWN_FAIL', 'first_eye': first, 'third_eye': hit,
            'before_core_saved_fields': {key: row[key] for key in ('RequiredTargets', 'Progress', 'Completed', 'TimedTrial')},
            'after_registration': registered, 'after_opening': after}


def ready_to_expire(classes):
    fixture = ThirdEyeFixture(classes)
    fixture.core_tick(START - 2)
    fixture.move_inside()
    fixture.core_tick(START)
    fixture.strike(fixture.arrow(), START + 1, eye=0)
    fixture.core_tick(START + 2)
    fixture.strike(fixture.arrow(OTHER), START + 3, eye=1)
    old = fixture.arrow()
    for tick in range(START + 4, DEADLINE, 2):
        fixture.core_tick(tick)
    state = active_snapshot(fixture)
    expect(state['eye_mask'] == 24 and state['running'] and state['trial_ticks'] == 1198,
           'Baseline did not reach the last two ticks through the core')
    return fixture, old


def double_arrival(classes, core_position, first_is_old, *, expired):
    fixture, old = ready_to_expire(classes)
    fresh = fixture.arrow(OTHER)
    tick = DEADLINE if expired else DEADLINE - 1
    arrows = iter((old, fresh) if first_is_old else (fresh, old))
    samples = []
    for slot in range(3):
        if slot == core_position:
            if expired:
                fixture.core_tick(tick)
                samples.append({'action': 'core', 'state': active_snapshot(fixture)})
        else:
            shot = next(arrows)
            samples.append({'action': 'old_shot' if shot is old else 'fresh_shot', **fixture.strike(shot, tick)})
    hits = [sample for sample in samples if sample['action'] != 'core']
    expect([sample['dirty_events'] for sample in hits] == [1, 0]
           and all(sample['state']['eye_mask'] == 56 and sample['state']['completed'] for sample in hits),
           'Expected first callback to commit once and duplicate callback to be inert')
    return {'case': 'double_expiry' if expired else 'double_timely_control', 'status': 'KNOWN_FAIL' if expired else 'PASS',
            'tick': tick, 'order': ('two_entities_then_core' if core_position == 2 else 'injected_same_tick_order')
            if expired else 'odd_tick_no_core_update', 'callbacks': samples}


def paused_clock_control(classes):
    fixture, _ = ready_to_expire(classes)
    for player in fixture.owners.values():
        player.fields['position'] = (900, -25.25, 126.5)
    fixture.core_tick(DEADLINE)
    paused = active_snapshot(fixture)
    expect(paused['running'] and paused['trial_ticks'] == 1198 and not paused['failed'], 'Unattended room spent trial time')
    fixture.move_inside()
    resumed_at = DEADLINE + 600
    fixture.core_tick(resumed_at)
    resumed = active_snapshot(fixture)
    expect(resumed['trial_ticks'] == 1198 and resumed['trial_last_update'] == resumed_at,
           'Unexpected catch-up at the first loaded and occupied update')
    hit = fixture.strike(fixture.arrow(), resumed_at + 1)
    expect(hit['state']['completed'] and hit['state']['trial_ticks'] == 1198 and hit['dirty_events'] == 1,
           'Fresh arrow was rejected before the active clock expired')
    return {'case': 'fresh_arrow_after_wall_clock_cutoff_with_active_time_left', 'status': 'PASS',
            'paused': paused, 'resumed': resumed, 'hit': hit}


def retry_reconnect(classes, old_owner_back, reload_arrow):
    fixture, arrow = ready_to_expire(classes)
    # Run Projectile.getOwner once before disconnect so both the cached actor
    # and the persisted owner path are exercised across the replacement.
    fixture.collision(arrow, DEADLINE - 1, eye=0)
    expect(arrow.fields['f_150163_'] is fixture.player, 'First callback did not resolve the original owner')
    tag = {}
    fixture.vm.invoke(PROJECTILE_SAVE, arrow, [tag])
    expect(tag == {'Owner': OWNER, 'LeftOwner': True, 'HasBeenShot': True}, 'Unexpected base projectile save fields')
    fixture.core_tick(DEADLINE)
    previous = fixture.player
    previous.fields['removed'] = True
    fixture.env.players.remove(previous)
    del fixture.owners[OWNER]
    fixture.core_tick(DEADLINE + 2)  # Other owner remains near the core, outside the room.
    fixture.owners[OTHER].fields['position'] = (93.5, -25.25, 126.5)
    fixture.core_tick(DEADLINE + 4)
    expect(active_snapshot(fixture)['running'] and active_snapshot(fixture)['eye_mask'] == 24,
           'A separate eligible player should begin the new attempt with the prior two eyes')
    if old_owner_back:
        replacement = fixture.new_player()
        replacement.fields['removed'] = False
        replacement.fields['position'] = (93.5, -30, 132.5)
        fixture.owners[OWNER] = replacement
    if reload_arrow:
        arrow = fixture.arrow()
        fixture.vm.invoke(PROJECTILE_LOAD, arrow, [tag])
    old_hit = fixture.strike(arrow, DEADLINE + 5)
    expect(old_hit['state']['completed'] is old_owner_back and old_hit['dirty_events'] == int(old_owner_back),
           'Release owner lookup changed across retry')
    fresh = fixture.strike(fixture.arrow(OTHER), DEADLINE + 6)
    expect(fresh['state']['completed'] and fresh['dirty_events'] == (0 if old_owner_back else 1),
           'Current attempt should still accept the fresh third eye once')
    return {'case': 'old_arrow_owner_rejoins' if old_owner_back else 'old_arrow_owner_unresolved',
            'status': 'KNOWN_FAIL' if old_owner_back else 'PASS', 'arrow_source': 'reloaded' if reload_arrow else 'cached',
            'old_hit': old_hit, 'fresh_control': fresh, 'saved_arrow_tag_keys': sorted(tag)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strict', action='store_true', help='Fail on the reproduced release defects as well')
    args = parser.parse_args()
    classes, inputs = input_classes()
    results = [preconfiguration(classes, case) for case in
               ('three_then_reload', 'two_reload_then_third', 'two_reload_eye_chunk_first')]
    results += [double_arrival(classes, slot, old_first, expired=True)
                for slot in (0, 1, 2) for old_first in (False, True)]
    results.append(double_arrival(classes, 0, True, expired=False))
    results.append(paused_clock_control(classes))
    results.extend(retry_reconnect(classes, online, reload_arrow)
                   for online in (False, True) for reload_arrow in (False, True))
    gate_record = checked(AUDIT / PRIOR[-1], GATE_SHA)
    gate_met = json.loads(gate_record.read_text())['gate']['applicable_1000_reference_gate_verified']
    print(json.dumps({'scope': 'COD2-DUN-01 third eye, simultaneous impacts and first core registration',
                      'inputs': inputs, 'marker_geometry': pin(OLD_MARKERS), 'prior': [pin(AUDIT / p) for p in PRIOR],
                      'results': results, 'production_fix_gate_met': gate_met, 'formal_reference_credit': 0,
                      'native_pending': ['Actual projectile and block-entity callback order on the expiry tick.',
                                         'Real chunk generation and save/reload before the first core tick.',
                                         'A live arrow retained across two players leaving, retrying and reconnecting.'],
                      'scope_limits': 'Room and projectile tags are processed in memory. Actor lookup, clock, save '
                                      'ordering, projectile timing and callback ordering are controlled. No world file opened.'},
                     ensure_ascii=False, indent=2))
    return int(args.strict and any(row['status'] == 'KNOWN_FAIL' for row in results))


if __name__ == '__main__':
    raise SystemExit(main())
