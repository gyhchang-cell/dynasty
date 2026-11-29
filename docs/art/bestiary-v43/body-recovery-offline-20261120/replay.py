"""Two current bodies: authored-track replay, not GeckoLib/native simulation.

Run from project root. No source/model/texture mutation, Java or network.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'tools/art/secondary-cuboid'))
import review_models as view

IDS = ('snail_maiden', 'wooden_magpie')
ASSET = ROOT / 'src/main/resources/assets/dynasty'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def timeline(id):
    # Conditional successful neutral hurt, or uninterrupted living hostile target.
    # This selects clips from literal local Java order; physics/blend are excluded.
    rows = []
    state = 'flee' if id == 'snail_maiden' else 'circle'
    timer = 30 if id == 'snail_maiden' else 12
    clip_start = 0
    for t in range(121 if id == 'snail_maiden' else 81):
        before = state
        if t:
            if timer > 0:
                timer -= 1
            else:
                state = ('flee' if t < 80 else 'idle') if id == 'snail_maiden' else 'hunt'
            if id == 'wooden_magpie' and t < 46:
                state = 'circle' if t <= 20 or t >= 31 else 'dive'
                timer = 12
            if state != before:
                clip_start = t
        rows.append({'tick': t, 'clip': state, 'elapsed': t - clip_start,
                     'timer': timer,
                     'shell_active': t < 40 if id == 'snail_maiden' else None,
                     'action_active': t < 46 if id == 'wooden_magpie' else None})
    return rows


def projection_bounds(meshes, yaw):
    y, e = math.radians(yaw), math.radians(6)
    toward = np.array([math.sin(y)*math.cos(e), math.sin(e), -math.cos(y)*math.cos(e)])
    right = np.array([math.cos(y), 0, math.sin(y)])
    up = np.cross(toward, right)
    if up[1] < 0:
        up = -up
    points = np.concatenate([v for q in meshes for v, _, _ in q])
    p = points @ np.vstack((right, up, toward)).T
    return p.min(0), p.max(0)


def main():
    protected = [ASSET / f'{kind}/secondary/{id}.{suffix}'
                 for id in IDS for kind, suffix in [('geo', 'geo.json'),
                    ('animations', 'animation.json'), ('textures/entity', 'png')]]
    protected += [ROOT / p for p in [
        'src/main/java/com/dynasty/expansion/SecondaryMob.java',
        'src/main/java/com/dynasty/expansion/SecondaryCombatActions.java',
        'src/main/java/com/dynasty/expansion/ExpansionClient.java',
        'src/main/java/com/dynasty/expansion/SecondaryMobs.java',
        'tools/art/secondary-cuboid/review_models.py',
        'tools/art/secondary-cuboid/build_fliers.py',
        'tools/art/secondary-cuboid/build_additional.py']]
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in protected}
    result = {'scope': 'OFFLINE_CURRENT_ASSETS_ONLY', 'inputs': inputs, 'targets': {}}
    view.OUT = OUT
    for id in IDS:
        g = json.loads((ASSET/f'geo/secondary/{id}.geo.json').read_text())['minecraft:geometry'][0]
        anim = json.loads((ASSET/f'animations/secondary/{id}.animation.json').read_text())['animations']
        names = [b['name'] for b in g['bones']]
        assert len(names) == len(set(names)) == 14
        seen = set()
        for b in g['bones']:
            assert not b.get('parent') or b['parent'] in seen
            seen.add(b['name'])
        tw, th = g['description']['texture_width'], g['description']['texture_height']
        tex = Image.open(ASSET/f'textures/entity/secondary/{id}.png').convert('RGBA')
        assert tex.size == (tw, th) and tex.getextrema()[3] == (255,255)
        faces = 0
        for b in g['bones']:
            for c in b.get('cubes', []):
                for uv in view.face_uv(c).values():
                    u,v = uv['uv'];du,dv = uv['uv_size']
                    assert 0 <= min(u,u+du) <= max(u,u+du) <= tw
                    assert 0 <= min(v,v+dv) <= max(v,v+dv) <= th
                    faces += 1
        loop_errors = {}
        for name, clip in anim.items():
            assert set(clip['bones']).issubset(seen)
            errs = [float(np.max(np.abs(view.sample(track, 0)-view.sample(track, clip['animation_length']))))
                    for ch in clip['bones'].values() for track in ch.values()]
            loop_errors[name] = max(errs, default=0)
        assert max(loop_errors.values()) < 1e-9
        rows = timeline(id)
        meshes = []
        for r in rows:
            duration = anim[r['clip']]['animation_length'] * 20
            r['clip_tick'] = round(r['elapsed'] % duration, 6)
            q = view.geometry(id, r['clip'], r['clip_tick'])
            assert all(np.isfinite(p).all() for p,_,_ in q)
            meshes.append(q)
        bounds = {y: projection_bounds(meshes, y) for y in (0,45,90)}
        def picture(i, yaw):
            r = rows[i]
            im = view.raster(meshes[i], yaw, 6, size=(360,320), frame_bounds=bounds[yaw])
            d = ImageDraw.Draw(im)
            d.text((12,10), f"{id} / {yaw} deg", fill='#282832',font=view.font(15))
            d.text((12,30), f"tick {r['tick']} / {r['clip']} / local {r['clip_tick']:.1f}",fill='#282832',font=view.font(13))
            d.text((12,299), 'AUTHORED TRACKS ONLY / NO PHYSICS OR BLEND',fill='#454550',font=view.font(11))
            return im
        frames = []
        for i in range(0,len(rows),2):
            frame = Image.new('RGB',(720,320))
            for j,yaw in enumerate((45,90)):
                frame.paste(picture(i,yaw),(360*j,0))
            frames.append(frame)
        frames[0].save(OUT/f'{id}-tracks.gif',save_all=True,append_images=frames[1:],duration=100,loop=0,optimize=False)
        keyticks = [0,20,39,40,79,80] if id == 'snail_maiden' else [0,20,21,30,31,46,57,58]
        images = [picture(t,45) for t in keyticks]
        view.sheet(images,[f"tick {t}: {rows[t]['clip']}" for t in keyticks],f'{id}-timeline.png',id+' / CONDITIONAL CLIP TIMELINE',4)
        for yaw,label in [(0,'front'),(45,'45'),(90,'side')]:
            picture(0,yaw).save(OUT/f'{id}-{label}.png')
        tracks = {}
        if id == 'wooden_magpie':
            # Distal wing mesh moves through the ancestor chain despite zero local rotation.
            for wing in ('left_wingtip','right_wingtip'):
                vertices = [np.concatenate([p for p,_,b in meshes[t] if b == wing]) for t in range(21,31)]
                distal = int(np.argmax(np.abs(vertices[0][:,0])))
                points = [p[distal] for p in vertices]
                local = anim['dive']['bones'][wing]['rotation']
                tracks[wing] = {'local_rotation_all_zero': all(np.allclose(v,0) for v in local.values()),
                    'distal_vertex_travel_model_pixels': float(sum(np.linalg.norm(b-a) for a,b in zip(points,points[1:]))),
                    'vertex_selection':'Maximum absolute model X at dive start; same flattened vertex index thereafter.',
                    'note':'Model-space only. Zero local channel does not mean stationary inherited mesh.'}
                assert tracks[wing]['distal_vertex_travel_model_pixels'] > 0
        result['targets'][id] = {'bones':14,'uv_faces_in_bounds':faces,'atlas':list(tex.size),
            'loops_endpoint_max_error_degrees_or_units':loop_errors,
            'sampled_ticks':len(rows),'timeline':rows,'wingtip_checks':tracks}
    assert inputs == {str(p.relative_to(ROOT)):sha(p) for p in protected}
    result.update({'protected_inputs_unchanged':True, 'java_game_network':False,
        'production_modified':False,'new_reference_acceptance':0,
        'applicable_1000_gate_verified':False,
        'limitations':['Not GeckoLib playback: 4-tick transition easing and controller clock offset are excluded.',
          'Timeline assumes successful neutral damage or uninterrupted living hostile target; native goal arbitration, packet timing, velocity, world transforms, collisions, lighting and death excluded.',
          'Snail fallback after tick80 shown as idle assumes no horizontal motion; actual movement may select wander.',
          'UV bounds and finite transforms do not establish visual quality or native attachment/contact acceptance.']})
    (OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'out':str(OUT),'targets':list(result['targets']), 'protected_inputs_unchanged':True}))


if __name__ == '__main__':
    main()
