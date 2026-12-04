"""Feed block shapes into the released Yasha dash and Forge's step and footing branches."""

import argparse
from dataclasses import replace
from functools import cache
from io import BytesIO
import json
from math import isclose
from zipfile import ZipFile

from deadline_loot_inputs import body_hash, checked, expect
from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator, float32
from run_fixture import AUDIT, MC, PARSER, ROOT, pin
from run_yasha_footing import (DASH, DASH_ENTRY, DASH_EXIT, ENTITY, FOOTPRINT, FOOTPRINT_SHA, HALF_WIDTH,
                              LEVEL, VEC, Footing, TerrainAdapter, position, read_inputs, vector)
from run_yasha_support_query import AABB, COLLISION, COLLISION_SHA, SupportBlock, SupportWorld, box_at, coords


COLLIDE = Method(ENTITY, 'collide', f'(L{VEC};)L{VEC};')
WITH_SHAPES = Method(ENTITY, 'collideWithShapes', f'(L{VEC};L{AABB};Ljava/util/List;)L{VEC};')
AXIS = MC + 'core/Direction$Axis'
SHAPES = MC + 'world/phys/shapes/Shapes'
RADIUM = 'me/jellysquid/mods/lithium/'
MIXIN = RADIUM + 'mixin/entity/collisions/movement/EntityMixin'
DISPATCH = RADIUM + 'common/entity/LithiumEntityCollisions'
SWEEPER = RADIUM + 'common/entity/movement/ChunkAwareBlockCollisionSweeper'
REDIRECT = Method(MIXIN, 'adjustMovementForCollisionsGetEntitiesLater',
                  f'(L{ENTITY};L{VEC};L{AABB};L{LEVEL};Ljava/util/List;)L{VEC};')
SRG_BOX_COORDS = tuple(f'f_{i}_' for i in range(82288, 82294))
THIRD_DASH = 34
HALF_SLAB = 0.5
CENTER_CHUNK = frozenset({(0, 0)})


class MovementEvaluator(ScalarEvaluator):
    @cache
    def program(self, method):
        mapping = {0x8D: 0x87, 0x95: 0x97}  # finite f2d and fcmpl share the numeric fixture representation
        return {pc: (mapping.get(op, op), raw, ref) for pc, (op, raw, ref) in super().program(method).items()}


class DashWorld(TerrainAdapter):
    def __init__(self, classes, start, blocks, ready, *, radium=False):
        super().__init__(Footing('', start, (0, 0, 0), (), ready, None, None, False))
        self.support = SupportWorld(classes, start, blocks, ready)
        self.actor.fields.update(self.support.actor.fields, level=self.world)
        self.support.actor = self.actor
        self.support.world = self.world
        self.blocks = [b for b in blocks if (b.pos[0] // 16, b.pos[2] // 16) in ready]
        self.radium = radium
        self.displacements = []
        self.vm = self.support.vm = MovementEvaluator(classes, self)

    def set_readiness(self, chunks):
        self.terrain = replace(self.terrain, chunks_ready=chunks)
        self.support.ready = chunks
        self.blocks = [b for b in self.support.supports if (b.pos[0] // 16, b.pos[2] // 16) in chunks]

    def evaluate(self, method):
        if method.owner == ENTITY and method.name in {'getBoundingBox', 'level', 'position', 'getStepHeight',
                                                       'collideBoundingBox'}:
            return False
        return (method.owner == MIXIN or (method.owner, method.name) == (DISPATCH, 'getBlockCollisions')
                or TerrainAdapter.evaluate(method) or self.support.evaluate(method))

    def static(self, owner, name, descriptor):
        if (owner, name) == (VEC, 'f_82478_'):
            return vector(0, 0, 0)
        return name if owner == AXIS else super().static(owner, name, descriptor)

    def new(self, owner):
        return Object(owner) if owner in (VEC, SWEEPER) else self.support.new(owner)

    def instance_of(self, value, owner):
        return self.support.instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (DASH.owner, 'm_6478_'):
            expect(args[0] == 'SELF', 'Unexpected move type')
            self.request = position(args[1])
            self.move_calls += 1
            self.move(self.request)
            return None
        if owner == ENTITY:
            if name == 'level':
                return self.world
            if name == 'getStepHeight':
                return float32(0.6)
            if name == 'collideBoundingBox':
                actor, delta, box, world, entity_shapes = args
                expect(actor is self.actor and world is self.world and not entity_shapes, 'Unexpected collision context')
                if self.radium:
                    delta.fields.update(dict(zip(('f_82479_', 'f_82480_', 'f_82481_'), position(delta), strict=True)))
                    return self.vm.invoke(REDIRECT, actor, [actor, delta, self.radium_box(box), world, entity_shapes])
                return self.vm.invoke(WITH_SHAPES, None, [delta, box, self.blocks])
            if name == 'getBoundingBox':
                x, y, z = self.coords
                return box_at(x - HALF_WIDTH, y, z - HALF_WIDTH, x + HALF_WIDTH, y + float32(1.8), z + HALF_WIDTH)
        if (owner, name) == (LEVEL, 'getEntityCollisions'):
            return []  # No other entity contributes a collision shape in this fixture.
        if owner == DISPATCH:
            if name == 'getCollisionShapeBelowEntity':
                return None  # Exercise the general sweep, with no special directly-below cache hit.
            if name == 'getEntityWorldBorderCollisions':
                return []
        if owner == SWEEPER:
            if name == '<init>':
                return None
            if name == 'collectAll':
                return self.blocks
        if owner == AABB and name == '<init>':
            receiver.fields = self.radium_box(box_at(*args)).fields
            return None
        if owner == AABB and name in ('move', 'expandTowards', 'm_82386_', 'm_82369_'):
            offset = position(args[0]) if len(args) == 1 else tuple(args)
            low, high = coords(receiver)[:3], coords(receiver)[3:]
            if name in ('move', 'm_82386_'):
                return self.radium_box(box_at(*(n + d for n, d in zip(low + high, offset * 2, strict=True))))
            return self.radium_box(box_at(*(n + min(0, d) for n, d in zip(low, offset, strict=True)),
                                         *(n + max(0, d) for n, d in zip(high, offset, strict=True))))
        if owner == VEC:
            if name == '<init>':
                receiver.fields = vector(*args).fields
                return None
            if name in ('lengthSqr', 'horizontalDistanceSqr'):
                x, y, z = position(receiver)
                return x * x + z * z + (y * y if name == 'lengthSqr' else 0)
            if name == 'add':
                return vector(*(a + b for a, b in zip(position(receiver), position(args[0]), strict=True)))
        if owner == SHAPES and name in ('collide', 'm_193135_'):
            return self.clip_axis(*args)
        if (owner, name) == ('java/util/List', 'isEmpty'):
            return not receiver
        if (owner, name) == ('java/lang/Math', 'abs'):
            return abs(args[0])
        support_call = (owner, name) in {(LEVEL, 'findSupportingBlock'), (ENTITY, 'position')}
        support_position = owner == MC + 'core/BlockPos' and name in ('distToCenterSqr', 'compareTo', 'immutable')
        if (support_call or support_position or owner in (COLLISION, MC + 'world/level/BlockCollisions')
                or owner == 'java/util/Optional'):
            self.support.feet = self.coords
            return self.support.invoke(method, receiver, args)
        return super().invoke(method, receiver, args)

    @staticmethod
    def radium_box(box):
        box.fields.update(dict(zip(SRG_BOX_COORDS, coords(box), strict=True)))
        return box

    @staticmethod
    def clip_axis(axis, box, blocks, delta):
        k = 'XYZ'.index(axis)
        low, high = coords(box)[:3], coords(box)[3:]
        for block in blocks:
            start = block.pos
            end = (start[0] + 1, block.top, start[2] + 1)
            if any(high[i] <= start[i] or low[i] >= end[i] for i in range(3) if i != k):
                continue
            if delta > 0 and high[k] <= start[k]:
                delta = min(delta, start[k] - high[k])
            elif delta < 0 and low[k] >= end[k]:
                delta = max(delta, end[k] - low[k])
        return delta

    def move(self, request):
        delta = position(self.vm.invoke(COLLIDE, self.actor, [vector(*request)]))
        self.displacements.append({'requested': request, 'applied': delta})
        self.apply_collision_result(request, delta)

    def snapshot(self):
        support = self.actor.fields['mainSupportingBlockPos']
        return {'feet': self.coords, 'ground': bool(self.actor.fields['onGround']),
                'cached_support': None if support is None else support.fields['pos'],
                'velocity': self.velocity, 'stunned': self.stun_ticks, 'move_calls': self.move_calls}


def floor_cells(*zs, x_range=range(6, 9), bottom=0, top=1):
    return tuple(SupportBlock((x, bottom, z), top) for x in x_range for z in zs)


def cases(classes, *, radium=False):
    floor = floor_cells(0, 1, 2, 3, 4, 5)
    slab = floor_cells(5, bottom=1, top=1 + HALF_SLAB)
    wall = floor_cells(5, bottom=1, top=2)
    edge = floor_cells(0, 1, 2, 3)
    shared_edge = floor_cells(1, 2, 3, 4, 5, x_range=range(16, 17))
    for label, start, blocks, ready, survives_dash, after_ground, y_displacement, status in (
        ('solid_floor', (7.5, 1, 3), floor, CENTER_CHUNK, True, True, 0, 'KNOWN_FAIL'),
        ('walk_up_bottom_slab', (7.5, 1, 3.5), floor + slab, CENTER_CHUNK, True, True, HALF_SLAB, 'KNOWN_FAIL'),
        ('full_wall', (7.5, 1, 3.6), floor + wall, CENTER_CHUNK, False, True, 0, 'PASS'),
        ('center_over_ledge_footprint_still_supported', (7.5, 1, 5.1), edge, CENTER_CHUNK, True, True, 0, 'KNOWN_FAIL'),
        ('last_footprint_leaves_ledge', (7.5, 1, 5.3), edge, CENTER_CHUNK, True, False, 0, 'PASS'),
        ('solid_neighbor', (15.8, 1, 3), shared_edge, CENTER_CHUNK | {(1, 0)}, True, True, 0, 'KNOWN_FAIL'),
        ('same_neighbor_unavailable', (15.8, 1, 3), shared_edge, CENTER_CHUNK, True, False, 0, 'BASELINE_ONLY'),
    ):
        starting_chunks = ready | {(1, 0)} if label == 'same_neighbor_unavailable' else ready
        env = DashWorld(classes, start, blocks, starting_chunks, radium=radium)
        # Establish the pre-move flag with the same collision and shape path.
        env.move((0, -0.0784, 0))
        env.set_readiness(ready)
        before = env.snapshot()
        expect(before['ground'] and before['cached_support'] is not None, f'Invalid pre-dash support baseline: {label}')
        env.support.queries.clear()
        env.vm.execute(DASH, {0: env.actor, 1: 134, 3: THIRD_DASH}, DASH_ENTRY, DASH_EXIT)
        after = env.snapshot()
        dash_movement = env.displacements[-1]
        expect(not after['ground'] and after['cached_support'] is None and (after['stunned'] == 0) is survives_dash
               and isclose(dash_movement['applied'][1], y_displacement) and after['velocity'][1] < 0,
               f'Package no longer matches dash, step or floor flags: {label}')
        after_queries = list(env.support.queries)
        env.support.queries.clear()
        env.move((0, -0.0784, 0))
        following = env.snapshot()
        expect(following['ground'] is after_ground and (following['cached_support'] is not None) is after_ground,
               f'Separate downward move did not distinguish support from open air: {label}')
        if radium:
            expect((REDIRECT.owner, REDIRECT.name) in env.vm.hits
                   and (DISPATCH, 'getBlockCollisions') in env.vm.hits, f'Missing Radium redirect or dispatch: {label}')
        yield {'case': label, 'status': status, 'center_checked': env.checked_center,
               'missing_footprint_chunks': sorted(env.required_chunks() - ready),
               'before_dash': before, 'after_dash': after, 'dash_move': dash_movement,
               'dash_support_queries': after_queries, 'following_downward_move': env.displacements[-1],
               'following_ground': following, 'following_support_queries': env.support.queries}


def radium_inputs():
    prior = json.loads(checked(FOOTPRINT, FOOTPRINT_SHA).read_text())
    package = prior['inputs']['radium_full_member']
    with ZipFile(ROOT / package['archive_path']) as archive:
        raw = archive.read(package['archive_member'])
    expect(body_hash(raw) == package['sha256'], 'Released Radium dependency changed')
    classes = {}
    decoder = read_decoder(PARSER)
    with ZipFile(BytesIO(raw)) as jar:
        for key in ('mover', 'dispatch'):
            row = prior['released_radium_classes'][key]
            payload = jar.read(row['member'])
            expect(body_hash(payload) == row['sha256'], f'Changed Radium {key} class')
            classes[row['member'].removesuffix('.class')] = CompiledClass.read(decoder, payload)
    return classes, package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strict', action='store_true', help='Return nonzero for confirmed released defects')
    args = parser.parse_args()
    classes, binding = read_inputs()
    forge = ROOT / binding['forge_archive']
    with ZipFile(forge) as jar:
        raw = jar.read(COLLISION + '.class')
    expect(body_hash(raw) == COLLISION_SHA, 'Changed native support query class')
    classes[COLLISION] = CompiledClass.read(read_decoder(PARSER), raw)
    results = list(cases(classes))
    radium_classes, radium_member = radium_inputs()
    with_radium = list(cases(classes | radium_classes, radium=True))
    expect(results == with_radium, 'Radium redirect and Forge now disagree on the supplied collision shapes')
    print(json.dumps({'scope': 'T36 Tide Yasha combo 393 frame 34 against selected terrain and neighboring chunks',
                      'input': binding | {'forge': pin(forge), 'collision_getter': COLLISION_SHA, 'radium': radium_member},
                      'results': results, 'radium_cases_identical': len(with_radium),
                      'prior': pin(AUDIT / 'resume-20261126/t36-yasha-footing-release-fixture-output.json'),
                      'production_fix_gate_met': False, 'formal_reference_credit': 0,
                      'scope_limits': 'Forge step selection, movement flags and support cache execute from pinned '
                                      'classes, with Forge and the Radium redirect compared. The fixture supplies '
                                      'block-shape collection, rectangular clips, step height and chunk readiness. '
                                      'No runtime mixin application, full Entity.move, world tick, or render.',
                      'native_pending': 'Record collision displacements, ground flag and actual combo triggers on one '
                                        'isolated server actor over slab, departing ledge, wall and chunk boundary.'},
                      indent=2))
    return int(args.strict and any(row['status'] == 'KNOWN_FAIL' for row in results))


if __name__ == '__main__':
    raise SystemExit(main())
