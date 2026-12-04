"""Run Forge block traversal for the released Suanni flame over short wall shapes."""

from functools import cache
from io import BytesIO
import json
from math import atan2, copysign, cos, degrees, dist, floor, isclose, radians, sin
from zipfile import ZipFile

from deadline_loot_inputs import body_hash, checked, expect
from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator
from run_fixture import AUDIT, MC, PARSER, ROOT, pin, release_jar
from run_suanni_occlusion import (
    CLIP, COMBAT, EFFECT, EFFECT_SHA, HIT, IMPACT, LENGTH, LEVEL, SERVER, SUANNI, SUANNI_SHA,
    UPDATE_EFFECT, VEC, Bounds, FlameWorld,
)
from run_yasha_footing import FORGE_INPUT


GETTER = MC + 'world/level/BlockGetter'
BLOCK_STATE = MC + 'world/level/block/state/BlockState'
SHAPE = MC + 'world/phys/shapes/VoxelShape'
POS = MC + 'core/BlockPos'
MUTABLE = POS + '$MutableBlockPos'
MTH = MC + 'util/Mth'
WALL_SOURCE = ROOT / ('tools/cod4/legacy-migration-acceptance/.work/sources/'
                      'minecraft-forge-1.20.1-47.4.10/net/minecraft/world/level/block/WallBlock.java')
WALL_SHA = '328e092ff2d0a789326bda99813be0f8f374d7d53477496856ff640f3133e087'
FORGE_SHA = '96a3a234b848539f7477968c216a90ec25ac1ddbf7008df4b1cd8b123640f672'
GETTER_SHA = '312247ed11a8a623252ef19ce6048d90b30b9783931775745b6e6251e0db8d9c'
NATIVE_RAY = Method(GETTER, 'clip', f'(L{CLIP};)L{HIT};')
MUZZLE = Method(SUANNI, 'fireMuzzle', f'(J)L{VEC};')
SWEEP = Method(SUANNI, 'sweep', '(J)D')
RAY_MATH = 'fixture/ClipMath'


def vector(*coords):
    return Object(VEC, {'xyz': coords, **dict(zip('xyz', coords, strict=True)),
                        **dict(zip(('f_82479_', 'f_82480_', 'f_82481_'), coords, strict=True))})


def xyz(vec):
    return vec.fields['xyz']


class ClipEvaluator(ScalarEvaluator):
    @cache
    def program(self, method):
        aliases = {0x6B: (0xB8, f'{RAY_MATH} / multiply / (DD)D'), 0x8A: (0x87, None)}
        return {pc: (aliases[op][0], raw, aliases[op][1]) if op in aliases else (op, raw, ref)
                for pc, (op, raw, ref) in super().program(method).items()}

    def invoke(self, method, receiver, values):
        if method.owner == RAY_MATH:
            return values[0] * values[1]
        return super().invoke(method, receiver, values)

    def dynamic(self, cls, index, stack):
        _, bootstrap, _ = cls.scope['cp'][index]
        args = cls.scope['boot'][bootstrap]['arguments']
        prefix = f'handle 9 {GETTER} / lambda$clip$2 / '
        if len(args) == 3 and args[1].startswith(prefix):
            method = Method.from_reference(args[1].removeprefix('handle 9 '))
            receiver = stack.pop()
            return lambda *values: self.invoke(method, receiver, values)
        return super().dynamic(cls, index, stack)


class ShortWallWorld(FlameWorld):
    def __init__(self, classes, blocks, *, base_height=0, aim_frame=24):
        super().__init__(classes, None, {'low': (0.5, .55, 5.5), 'high': (0.5, 1.62, 5.5)})
        self.blocks = blocks
        self.visited = []
        self.clock = 124
        self.world.fields['f_46443_'] = False
        self.vm = ClipEvaluator(classes, self)
        turn = radians(self.vm.invoke(SWEEP, None, [aim_frame]))
        self.heading = vector(sin(turn), 0, cos(turn))
        # Place the caster so the requested exact sweep frame faces +Z from the same inlet.
        self.origin = vector(.5 - .75 * sin(turn), base_height, .5 - .75 * cos(turn) - 1.25)

    @staticmethod
    def evaluate(method):
        return (method.owner == GETTER and method.name not in ('getBlockState', 'getFluidState')
                or FlameWorld.evaluate(method)
                or method.owner == SUANNI and method.name in ('fixedFacing', 'headDirection', 'fireMuzzle', 'sweep'))

    def new(self, owner):
        return Object(owner) if owner in (VEC, MUTABLE) else super().new(owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == SUANNI and name == 'm_20182_':
            return self.origin
        if (owner, name) == (COMBAT + 'TimedAttack', 'direction'):
            return self.heading
        if (owner, name) == (LEVEL, 'm_46467_'):
            return self.clock
        if owner in (LEVEL, SERVER) and name == 'm_45547_':
            context = args[0]
            self.visited = []
            hit = self.vm.invoke(NATIVE_RAY, self.world, [context])
            label = 'MISS' if hit.fields['type'] is self.types['MISS'] else 'BLOCK'
            self.clips.append({'from': xyz(context.fields['start']), 'to': xyz(context.fields['end']),
                               'visited': self.visited, 'result': label, 'hit_cell': hit.fields['cell'],
                               'point': xyz(hit.fields['position'])})
            return hit
        if owner == CLIP and name != '<init>':
            if name == 'getFrom':
                return receiver.fields['start']
            if name == 'getTo':
                return receiver.fields['end']
            if name == 'getBlockShape':
                return args[0].fields['shape']
            if name == 'getFluidShape':
                return ()  # NONE for all spell rays.
        if owner == GETTER:
            if name == 'getFluidState':
                return None
            if name == 'getBlockState':
                cell = args[0].fields['pos']
                self.visited.append(cell)
                return Object(BLOCK_STATE, {'shape': self.blocks.get(cell, ())})
        if (owner, name) == (BLOCK_STATE, 'getInteractionShape'):
            return receiver.fields['shape']
        if (owner, name) == (SHAPE, 'clip'):
            start, end, cell = xyz(args[0]), xyz(args[1]), args[2].fields['pos']
            fractions = [fraction for box in receiver if (fraction := box.intersection(start, end)) is not None]
            if not fractions:
                return None
            t = min(fractions)
            point = vector(*(a + (b - a) * t for a, b in zip(start, end, strict=True)))
            return Object(HIT, {'type': self.types['BLOCK'], 'position': point, 'cell': cell})
        if owner == HIT:
            if name == 'miss':
                return Object(HIT, {'type': self.types['MISS'], 'position': args[0], 'cell': None})
            if name == 'getLocation':
                return receiver.fields['position']
        if owner == VEC:
            return self.vector_call(name, receiver, args)
        if owner == MUTABLE:
            receiver.fields['pos'] = tuple(args)
            return receiver if name == 'set' else None
        if (owner, name) == (POS, 'containing'):
            return Object(POS, {'pos': tuple(floor(n) for n in xyz(args[0]))})
        if (owner, name) == (MC + 'core/Direction', 'getNearest'):
            return None  # Miss direction is never read by the released Suanni methods.
        if owner == MTH:
            if name == 'lerp':
                return args[1] + args[0] * (args[2] - args[1])
            if name == 'frac':
                return args[0] - floor(args[0])
            if name == 'sign':
                return int(copysign(1, args[0])) if args[0] else 0
            if name == 'floor':
                return floor(args[0])
        if owner == 'java/lang/Math':
            return {'max': max, 'min': min, 'atan2': atan2, 'toDegrees': degrees, 'toRadians': radians,
                    'cos': cos, 'sin': sin}[name](*args)
        if owner.startswith('java/util/function/') and name == 'apply':
            return receiver(*args)
        if (owner, name) == (EFFECT, 'launch'):
            expect(args[0] is self.caster and args[2] == 100, 'Effect launch changed owner or cast start')
            return None
        if owner == EFFECT and name == 'm_146884_':
            receiver.fields['position'] = xyz(args[0])
            return None
        if owner == MC + 'world/entity/LivingEntity' and name == 'm_146892_':
            return vector(*receiver.fields['eye'])
        return super().invoke(method, receiver, args)

    @staticmethod
    def vector_call(name, receiver, args):
        if name == '<init>':
            receiver.fields = vector(*args).fields
            return None
        a = xyz(receiver)
        if name == 'm_82490_':
            return vector(*(n * args[0] for n in a))
        if name == 'm_82520_':
            return vector(*(n + offset for n, offset in zip(a, args, strict=True)))
        if name == 'lengthSqr':
            return sum(n * n for n in a)
        b = xyz(args[0])
        if name == 'm_82549_':
            return vector(*(x + y for x, y in zip(a, b, strict=True)))
        if name == 'm_82554_':
            return dist(a, b)
        if name == 'distanceToSqr':
            return sum((x - y) ** 2 for x, y in zip(a, b, strict=True))
        if name == 'equals':
            return a == b
        if name == 'subtract':
            return vector(*(x - y for x, y in zip(a, b, strict=True)))
        raise ValueError(f'Unexpected spell or Forge vector call: {name}')

    def query(self, args):
        world, start, direction, shape, reach, width, angle, height, predicate = args
        expect(world is self.world and shape is self.types['STRIP'] and (width, angle, height) == (4, 90, 1)
               and callable(predicate), 'Unexpected flame geometry input')
        x, _, z = xyz(start)
        dx, _, dz = xyz(direction)
        selected = []
        for actor in self.victims.values():
            eye_x, _, eye_z = actor.fields['eye']
            vx, vz = eye_x - x, eye_z - z
            if abs(vx * dz - vz * dx) <= width / 2 + .3 and -.3 <= vx * dx + vz * dz <= reach + .3:
                selected.append(actor)
        self.selected = [actor.fields['name'] for actor in selected]
        return selected


def cases(classes):
    stone = {(0, 0, 3): (Bounds((0, 0, 3), (1, 1, 4)),)}
    slab = stone | {(0, 1, 3): (Bounds((0, 1, 3), (1, 1.5, 4)),)}
    # Forge WallBlock's east/west arm has a collision height of 24/16.
    arm = {(0, 0, 3): (Bounds((0, 0, 3.3125), (1, 1.5, 3.6875)),)}
    for label, blocks, base, reach, hits, rays in (
        ('open', {}, 0, 8, ['low', 'high'], ['MISS'] * 3),
        ('one_block_stone_filters_the_low_target', stone, 0, 8, ['high'], ['MISS', 'BLOCK', 'MISS']),
        ('stone_plus_half_slab_clips_the_muzzle_ray', slab, 0, 2.45, [], ['BLOCK']),
        ('short_wall_arm_below_visited_muzzle_cell', arm, 0, 8, ['high'], ['MISS', 'BLOCK', 'MISS']),
        ('same_wall_arm_with_lower_muzzle', arm, -.5, 2.7625, [], ['BLOCK']),
    ):
        env = ShortWallWorld(classes, blocks, base_height=base)
        muzzle = xyz(env.vm.invoke(MUZZLE, env.caster, [24]))
        length = env.vm.invoke(LENGTH, env.caster, [24])
        env.clips.clear()
        env.vm.invoke(IMPACT, env.caster, [24])
        history = list(env.clips)
        [effect] = env.effects
        env.vm.invoke(UPDATE_EFFECT, effect, [env.caster])
        effect_length = effect.fields['f_19804_']['length']
        expect(isclose(muzzle[1], base + 1.4375) and isclose(length, reach) and isclose(effect_length, reach, rel_tol=1e-6)
               and env.hurts == hits and env.ignited == hits and [r['result'] for r in history] == rays,
               f'Unexpected run for {label}: {length=}, {env.hurts=}, {history=}')
        if label == 'short_wall_arm_below_visited_muzzle_cell':
            [shape] = arm[(0, 0, 3)]
            expect(shape.intersection(history[0]['from'], history[0]['to']) is not None
                   and (0, 0, 3) not in history[0]['visited'], 'Expected wall shape to extend outside visited centerline cells')
        yield {'case': label, 'status': 'PASS', 'muzzle': muzzle, 'flame_length': length, 'synced_length': effect_length,
               'selected': env.selected, 'hurt_calls': env.hurts, 'ignited': env.ignited, 'rays': history}

    for label, blocks, length, hurts in (('existing_effect_short_wall', stone, 8, ['high']),
                                         ('existing_effect_slab', slab, 2.45, [])):
        env = ShortWallWorld(classes, blocks, aim_frame=54)
        env.vm.invoke(IMPACT, env.caster, [24])
        [effect] = env.effects
        env.vm.invoke(UPDATE_EFFECT, effect, [env.caster])
        initial_length = effect.fields['f_19804_']['length']
        env.clock = 154
        env.clips.clear()
        env.hurts.clear()
        env.ignited.clear()
        env.vm.invoke(IMPACT, env.caster, [54])
        rays = list(env.clips)
        env.vm.invoke(UPDATE_EFFECT, effect, [env.caster])
        observed = effect.fields['f_19804_']['length']
        expect(env.effects == [effect] and env.spawn_attempts == 1 and isclose(observed, length, rel_tol=1e-6)
               and env.hurts == hurts and env.ignited == hurts, f'Existing effect failed the short-wall comparison: {label}')
        yield {'case': label, 'status': 'PASS', 'frame': 54, 'spawn_attempts_since_frame_24': env.spawn_attempts,
               'synced_length_at_24': initial_length, 'synced_length': observed,
               'selected': env.selected, 'hurt_calls': env.hurts, 'ignited': env.ignited, 'rays': rays}


def main():
    raw, release = release_jar()
    forge = checked(ROOT / json.loads(FORGE_INPUT.read_text())['forge'], FORGE_SHA)
    decoder = read_decoder(PARSER)
    inputs = {SUANNI: SUANNI_SHA, EFFECT: EFFECT_SHA, GETTER: GETTER_SHA}
    classes = {}
    with ZipFile(BytesIO(raw)) as pack, ZipFile(forge) as native:
        for owner, digest in inputs.items():
            data = (native if owner == GETTER else pack).read(owner + '.class')
            expect(body_hash(data) == digest, f'Changed ray input: {owner}')
            classes[owner] = CompiledClass.read(decoder, data)
    print(json.dumps({'scope': 'T36 Bronze Suanni flame over one-block cover, slab and Forge wall arm',
                      'input': {'release': release, 'forge': pin(forge), 'classes': inputs,
                                'wall_shape_source': pin(checked(WALL_SOURCE, WALL_SHA))},
                      'prior': pin(AUDIT / 'resume-20261129/t36-suanni-occlusion-release-fixture-output.json'),
                      'results': list(cases(classes)), 'formal_reference_credit': 0, 'production_fix_gate_met': False,
                      'scope_limits': 'Actual muzzle/sweep, flame length, damage dispatch, effect length and Forge block '
                                      'cell traversal execute. Block states, rectangular shape clipping, candidates, '
                                      'damage acceptance and spawn are fixture inputs. Rendering is not exercised.',
                      'native_pending': 'Use actual placed slabs and walls with per-target eye position, server flame '
                                        'effect UUID/length, damage and synchronized client visibility on one timeline.'},
                     indent=2))


if __name__ == '__main__':
    main()
