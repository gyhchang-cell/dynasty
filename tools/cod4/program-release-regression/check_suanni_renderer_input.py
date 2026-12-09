"""Replay the packaged flame renderer's scale and culling from pinned length samples."""

from functools import cache
from math import cos, isclose, radians, sin

from deadline_loot_inputs import expect
from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator
from run_fixture import MC, PARSER
from run_suanni_occlusion import AABB, EFFECT, VEC


RENDERER = 'com/dynasty/blueprint/elite/client/BronzeSuanniRenderer$EffectRenderer'
MODEL = RENDERER + '$1'
FRUSTUM = MC + 'client/renderer/culling/Frustum'
GECKO = 'software/bernie/geckolib/'
BONE = GECKO + 'cache/object/GeoBone'
ANIMATE = Method(MODEL, 'setCustomAnimations', f'(L{EFFECT};JL{GECKO}core/animation/AnimationState;)V')
VISIBLE = Method(RENDERER, 'shouldRender', f'(L{EFFECT};L{FRUSTUM};DDD)Z')
RENDER_MATH = 'fixture/RendererMath'


class RendererEvaluator(ScalarEvaluator):
    @cache
    def program(self, method):
        aliases = {0x6E: (0x6F, None), 0x8D: (0x87, None),
                   0x6B: (0xB8, f'{RENDER_MATH} / multiply / (DD)D')}
        return {pc: (aliases[op][0], raw, aliases[op][1]) if op in aliases else (op, raw, ref)
                for pc, (op, raw, ref) in super().program(method).items()}

    def invoke(self, method, receiver, values):
        if method.owner == RENDER_MATH:
            return values[0] * values[1]
        return super().invoke(method, receiver, values)


class RenderInput:
    def __init__(self, classes, origin, length, *, flame=True, bone=True, distance_ok=True, frustum_ok=True):
        self.origin = tuple(origin)
        self.length = length
        self.flame = flame
        self.bone = Object(BONE) if bone else None
        self.distance_ok = distance_ok
        self.frustum_ok = frustum_ok
        self.bone_requests = []
        self.scales = []
        self.frustum_boxes = []
        self.actor = Object(EFFECT)
        self.vm = RendererEvaluator(classes, self)

    @staticmethod
    def evaluate(method):
        return method in (ANIMATE, VISIBLE) or method.owner == MODEL and method.name.startswith('lambda$setCustomAnimations')

    @staticmethod
    def new(owner):
        expect(owner == AABB, f'Unexpected renderer allocation {owner}')
        return Object(owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == GECKO + 'model/GeoModel' and name == ANIMATE.name:
            return None
        if (owner, name) == (MODEL, 'getBone'):
            self.bone_requests.append(args[0])
            return self.bone
        if (owner, name) == ('java/util/Optional', 'ifPresent'):
            if receiver is not None:
                args[0](receiver)
            return None
        if (owner, name) == (BONE, 'setScaleZ'):
            expect(receiver is self.bone, 'Renderer scaled a different bone')
            self.scales.append(args[0])
            return None
        if owner == EFFECT:
            return {'flame': self.flame, 'length': self.length, 'm_146908_': 0.0,
                    'm_20182_': self.origin, 'm_6000_': self.distance_ok}[name]
        if (owner, name) == (VEC, 'm_82520_'):
            return tuple(a + b for a, b in zip(receiver, args, strict=True))
        if owner == AABB:
            if name == '<init>':
                receiver.fields['bounds'] = tuple(min(a, b) for a, b in zip(*args, strict=True)) + tuple(
                    max(a, b) for a, b in zip(*args, strict=True))
                return None
            if name == 'm_82377_':
                bounds = receiver.fields['bounds']
                return Object(AABB, {'bounds': tuple(n - d for n, d in zip(bounds[:3], args, strict=True)) + tuple(
                    n + d for n, d in zip(bounds[3:], args, strict=True))})
        if owner == 'java/lang/Math':
            return {'toRadians': radians, 'cos': cos, 'sin': sin}[name](*args)
        if (owner, name) == (FRUSTUM, 'm_113029_'):
            self.frustum_boxes.append(args[0].fields['bounds'])
            return self.frustum_ok
        raise ValueError(f'Unexpected renderer call {method}')

    def animate(self):
        self.vm.invoke(ANIMATE, Object(MODEL), [self.actor, 1, None])

    def cull(self):
        return bool(self.vm.invoke(VISIBLE, Object(RENDERER), [self.actor, Object(FRUSTUM), 0, 0, 0]))


def replay(payload, prior_cases):
    decoder = read_decoder(PARSER)
    classes = {name: CompiledClass.read(decoder, payload[name + '.class']) for name in (MODEL, RENDERER)}
    selected = ('open', 'stone_plus_half_slab_clips_the_muzzle_ray', 'same_wall_arm_with_lower_muzzle')
    by_name = {case['case']: case for case in prior_cases}
    cases = {}
    for name in selected:
        record = by_name[name]
        length = record['synced_length']
        fixture = RenderInput(classes, record['muzzle'], length)
        fixture.animate()
        visible = fixture.cull()
        [bounds] = fixture.frustum_boxes
        expect(visible and fixture.bone_requests == ['root'] and fixture.scales == [length / 8],
               f'Unexpected render scale for {name}')
        x, y, z = fixture.origin
        expected = (x - 2, y - 1, z - 2, x + 2, y + 1, z + length + 2)
        expect(all(isclose(a, b, abs_tol=1e-12) for a, b in zip(bounds, expected, strict=True)),
               f'Unexpected frustum extent for {name}')
        cases[name] = {'synced_length': length, 'z_scale': fixture.scales[0], 'frustum_bounds': bounds}
    missing_bone = RenderInput(classes, (0, 0, 0), 8, bone=False)
    missing_bone.animate()
    crack = RenderInput(classes, (0, 0, 0), 8, flame=False)
    crack.animate()
    frustum_rejects = RenderInput(classes, (0, 0, 0), 8, frustum_ok=False)
    distance_rejects = RenderInput(classes, (0, 0, 0), 8, distance_ok=False)
    expect(missing_bone.bone_requests == ['root'] and not missing_bone.scales
           and not crack.bone_requests and not crack.scales and not frustum_rejects.cull()
           and len(frustum_rejects.frustum_boxes) == 1 and not distance_rejects.cull()
           and not distance_rejects.frustum_boxes, 'Renderer negative controls changed')
    return {'input_cases': cases, 'negative_controls': 4,
            'limits': 'Supplies the synchronized length, actor-facing axis, model lookup and frustum response. '
                      'Executes the packaged scale and culling methods without client, shader, or visible pixels.'}
