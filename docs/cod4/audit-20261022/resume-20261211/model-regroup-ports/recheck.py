"""T35 movement identity review and T36 first-frame port clearance from existing data."""

import csv
from itertools import combinations
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile
from uuid import UUID

import numpy as np

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
sys.path.insert(0, str(AUDIT / 'resume-20261203/cod1-marsh-procession-body'))
from evidence import ROOT, RELEASE, REBUILD, bones, digest, read, reference
from poses import Box, CORNERS, Pose, box_gap


def slot(yaw, index, formation):
    x, z = (index % 3 - 1) * 2.5, 2.5 + (index // 3) * 2.5
    if formation == 1:
        x *= 1.5
        z += abs(x) * .45
    elif formation == 2:
        x *= 1.7
        z *= 1.3
    elif formation == 3:
        x, z = (index - 4) * 2.3, 3
    elif formation == 4:
        angle, radius = (index % 9) * math.tau / 9, 5 + (index // 9) * 2.5
        x, z = math.cos(angle) * radius, math.sin(angle) * radius
    s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    return (x * c - z * s, x * s + z * c)


def regroup():
    java = ROOT / 'src/main/java/com/dynasty'
    army = java / 'army'
    menu, roster = [(army / n).read_text() for n in ('ArmyMenu.java','ArmyRoster.java')]
    assert all(v in menu for v in ('action==13&&!deployed()', 'action>=20&&action<25&&!deployed()',
                                  'String("State").equals("RESERVE")?slot++:-1',
                                  'soldier.getString("State").equals("WOUNDED")',
                                  'action>=186&&action<195&&!deployed()'))
    assert all(v in roster for v in ('n.putString("State","RESERVE")','soldier.moveTo(target.x,target.y,target.z,p.getYRot(),0)',
                                    'record.getLong("Generation")+1','n.remove("UUID")',
                                    'if(!row.getString("State").equals("RESERVE")||row.getInt("Slot")<0)continue;'))
    collision = re.search(r'\.sized\(([\d.]+)F, ([\d.]+)F\).*?build\("imperial_soldier"\)',
                          (java/'entity/DynastyEntities.java').read_text())[1]
    logs = sorted((ROOT/'build/pr-repair-tests').glob('cod6-formation*-20261022/logs/latest.log'))
    intake = []
    for log in logs:
        lines = log.read_text(errors='replace').splitlines()
        matching = [i for i,s in enumerate(lines,1) if 'cod6_native_formation_identity:' in s]
        intake.append({'file':reference(log),'explicit_casualty_batch_lines':matching})
    source_fixture = army/'ArmyFormationAcceptanceGameTests.java'
    assert 'Survivor automatically filled casualty' in source_fixture.read_text()
    initial = {i:i for i in range(9)}
    cases = []
    for casualty in (1,4,7):
        survived = {i:old for i,old in initial.items() if i != casualty}
        packed = dict(zip(survived, range(len(survived))))
        for formation in range(5):
            for yaw in (0, 45, 180, -95):
                hole = slot(yaw, casualty, formation)
                for mode, final in (
                    ('same_deployment_after_casualty',survived),
                    ('recall_then_deploy_without_repack',survived),
                    ('quick_pack_then_deploy',packed),
                    ('preset_then_deploy_wounded',survived),
                    ('preset_then_repair_and_deploy',initial),
                ):
                    endpoints = {i:slot(yaw,index,formation) for i,index in final.items()}
                    cases.append({'wounded_fixture_index':casualty,'formation':formation,'reused_yaw':yaw,
                        'mode':mode,'active_slots_by_paid_fixture':final,
                        'moved_ideal_slots': {i:round(math.dist(slot(yaw,i,formation),endpoints[i]),5)
                                              for i in final if i!=final[i]},
                        'old_hole_occupant':next((i for i,loc in endpoints.items() if loc == hole),None),
                        'min_endpoint_center_dist':min(math.dist(a,b) for a,b in combinations(endpoints.values(),2)),
                        'carrier_matches_previous_deployment': mode == 'same_deployment_after_casualty'})
    no_repack = [row for row in cases if row['mode']=='same_deployment_after_casualty']
    assert all(row['old_hole_occupant'] is None and not row['moved_ideal_slots'] for row in no_repack)
    model_path=java/'client/character/DynastyCharacterModel.java'
    assert 'Math.floorMod(e.getUUID().hashCode(),3)' in model_path.read_text()
    assert all(expr in model_path.read_text() for expr in
               ('"variant_beard").visible=general||ensemble==2','"variant_moustache").visible=general||ensemble==1',
                '"variant_scar").visible=ensemble==2','"variant_pouch").visible=ensemble!=1',
                '"variant_ridge").visible=(guard||general)&&ensemble==2'))
    guard_features=(['pouch'],['moustache'],['beard','scar','pouch','ridge'])
    def visual_variant(v):
        n=UUID(v).int
        hi=(n>>64)^(n&0xffffffffffffffff)
        i=((hi>>32)^(hi&0xffffffff))&0xffffffff
        return (i-2**32 if i>=2**31 else i)%3
    control_ids=[str(UUID(int=n)) for n in (1,2,3,4)]
    control=[]
    for first,second in combinations(control_ids,2):
        u,v=visual_variant(first),visual_variant(second)
        control.append({'old_carrier_fixture_uuid':first,'new_carrier_fixture_uuid':second,
                        'same_paid_identity_assumed':True,'old_bones':guard_features[u],'new_bones':guard_features[v]})
    vanilla=ROOT/'tools/cod4/ecology-availability-research/sources/native-artifact-forge-1.20.1-47.4.10/net/minecraft/world/entity'
    move=(vanilla/'Entity.java').read_text().split('public void moveTo(double p_20108_',1)[1].split('public final void setOldPosAndRot',1)[0]
    assert 'setOldPosAndRot()' in move and 'setDeltaMovement' not in move
    return {'visual_uuid_controls':control,'model_source':reference(model_path),
            'movement_source':reference(vanilla/'Entity.java'),
            'walk_clock_source':reference(vanilla/'LivingEntity.java'),
            'registered_hitbox_width':float(collision),'fixture_source':reference(source_fixture),
            'original_server_log_intake':intake, 'archived_report':reference(ROOT/'docs/cod6/verification-20261022-army.json'),
            'source_inputs':[reference(army/n) for n in ('ArmyMenu.java','ArmyRoster.java')],
            'cases':cases, 'limit':'Ideal endpoints on the same clear ground and owner yaw; the redeploy modes use new carrier UUIDs. None of these rows describe interpolation, a physical walk, or an in-game image.'}


ID='yinyang_liandan_fangshi'
WHO={'geo':f'assets/dynasty/geo/blueprint/elite/{ID}.geo.json',
     'animation':f'assets/dynasty/animations/blueprint/elite/{ID}.animation.json'}
MODEL_TO_PLUS_Z=np.array([-1,1,-1])
FACTORY='com/dynasty/blueprint/elite/'


def point_box(verts, point):
    edges = verts[[4,2,1]]-verts[0]
    ext = np.linalg.norm(edges,axis=1)/2
    axes = edges/(2*ext[:,None])
    face_deltas=np.abs(axes@(point-verts.mean(0)))-ext
    return float(np.linalg.norm(np.maximum(face_deltas,0))+min(0,face_deltas.max()))


def helix():
    jars=(RELEASE,REBUILD,ROOT/'build/libs/dynasty-1.4.0.jar')
    classes=[FACTORY+n for n in ('Alchemist.class','AlchemistOrb.class','client/AlchemistRenderer.class')]
    ball_geo='assets/dynasty/geo/blueprint/elite/alchemist_cast_orb.geo.json'
    ball_animation='assets/dynasty/animations/blueprint/elite/alchemist_cast_orb.animation.json'
    members, hashes={},{}
    for p in jars:
        with ZipFile(p) as j:
            found={k:j.read(k) for k in (*WHO.values(),ball_geo,ball_animation,*classes)}
        assert not members or found==members, p
        members=found
        hashes[str(p.relative_to(ROOT))]={k:digest(v) for k,v in members.items()}
    for k in (*WHO.values(),ball_geo,ball_animation):
        assert members[k]==(ROOT/'src/main/resources'/k).read_bytes()
    source=ROOT/'src/main/java'/FACTORY
    caster,orb=[(source/p).read_text() for p in ('Alchemist.java','AlchemistOrb.java')]
    assert all(s in caster for s in ('List.of(16)', 'scale(.55)).add(0,1.5,0)', 'orb.launch(this,attack.origin(),attack.direction(),side)'))
    assert all(s in orb for s in ('age*.32','age*.3','.65*Math.cos(phase)', '.65*Math.sin(phase)','setPos(point(0))'))
    height=width=.35
    assert '.sized(.35F,.35F).clientTrackingRange(12)' in (source/'EliteContent.java').read_text()
    rig=bones(members[WHO['geo']])
    channels=json.loads(members[WHO['animation']])['animations'][f'animation.{ID}.helix']['bones']
    ball_rig=bones(members[ball_geo])
    ball_track=json.loads(members[ball_animation])['animations']['animation.alchemist_cast_orb.spin']['bones']
    # Render clock can start at different offsets for each newly tracked projectile.
    offsets={i:[Pose(ball_rig,ball_track,i+phase) for phase in (0,5,10,15)] for i in range(5)}
    rows=[]
    for root_rise in (-.20,0,.20):
        for target_pitch in (-25,0,25):
            forward=np.array([0,math.sin(math.radians(target_pitch)),math.cos(math.radians(target_pitch))])
            for orb_age in range(5):
                age=16+orb_age
                pose=Pose(rig,channels,age)
                for side,name,opposite in ((1,'warm_port','cold_port'),(-1,'cold_port','warm_port')):
                    theta=orb_age*.32+(math.pi if side<0 else 0)
                    # Attack origin is sampled at startup and kept fixed. Model root may move independently.
                    sphere=np.array([-.65*math.cos(theta),1.5+.65*math.sin(theta),.55])+orb_age*.3*forward
                    local_origin=sphere-[0,root_rise,0]
                    own=[b.vertices*MODEL_TO_PLUS_Z/16 for b in pose.parts[name]]
                    other=[b.vertices*MODEL_TO_PLUS_Z/16 for b in pose.parts[opposite]]
                    dynamic_box=Box(local_origin+[ -width/2,0,-width/2]+CORNERS*[width,height,width])
                    own_gap=min(box_gap(dynamic_box,Box(b)) for b in own)
                    other_gap=min(box_gap(dynamic_box,Box(b)) for b in other)
                    mesh_gaps=[min(box_gap(Box(b.vertices*MODEL_TO_PLUS_Z/16+local_origin),Box(a))
                                   for b in mesh.parts['warm' if side>0 else 'cold'] for a in own)
                               for mesh in offsets[orb_age]]
                    main=own[0]
                    cap=main[[0,2,4,6]].mean(0)
                    rows.append({'orb_age':orb_age,'actor_skill_age':age,'side':side,'body_y_change_since_lock':root_rise,
                        'target_pitch_deg':target_pitch,'orb_bottom_center_in_current_body_space':local_origin.tolist(),
                        'own_port_cap_center':cap.tolist(),'own_port_cap_distance_to_orb_anchor':float(np.linalg.norm(cap-local_origin)),
                        'own_port_solid_distance_to_orb_anchor':min(point_box(b,local_origin) for b in own),
                        'orb_box_vs_own_port_axis_gap':own_gap,'orb_box_vs_other_port_axis_gap':other_gap,
                        'sampled_orb_mesh_vs_own_port_axis_gap_min_max':[min(mesh_gaps),max(mesh_gaps)]})
    art=ROOT/'docs/art/creature-mc-v35'
    manifest=read(art/'runtime-manifest.json')['resources']
    assert all(manifest[k]==digest(members[k]) for k in WHO.values())
    checks=read(art/'native-checks.json')
    frames=checks['entities'][ID]['sampledTicks']
    recorded={int(f):int(t) for f,t in re.findall(rf'^{ID} frame=(\d+) clientTick=(\d+)$',checks['result'],re.M)}
    assert list(recorded)==frames and all(t==f+34 for f,t in recorded.items())

    webp=art/ID/'native-action.webp'
    from PIL import Image
    with Image.open(webp) as playback:
        assert playback.n_frames==len(frames)
        start=0
        for i,t in enumerate(frames):
            playback.seek(i)
            playback.load()
            assert start==t*50,(i,t,start)
            start+=playback.info['duration']

    return {'jars':hashes,'source_inputs':[reference(source/p) for p in ('Alchemist.java','AlchemistOrb.java','EliteContent.java')],
            'native_art_receipt':reference(art/'native-checks.json'),'native_capture_frames_with_entity_ticks':recorded,
            'native_capture_clock_scope':'Frame is wait minus 34. Entity tick is time since client spawn. Neither is the actual skill age.',
            'original_native_image':reference(art/ID/'native-action.png'),
            'old_exported_playback':reference(webp),'manifest':reference(art/'runtime-manifest.json'),
            'rows':rows,'limit':'Facing +Z, locked start origin with assumed root-Y controls; no terrain, render interpolation, swept hit, or packet claim. Negative signed SAT means overlap in this fixture, not a measured game collision.'}


if __name__=='__main__':
    for name,data in (('t35-regroup',regroup()),('t36-helix-ports',helix())):
        (HERE/(name+'.json')).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
        with (HERE/(name+'.csv')).open('w',newline='') as f:
            key='cases' if 'cases' in data else 'rows'
            writer=csv.DictWriter(f,fieldnames=data[key][0])
            writer.writeheader()
            for row in data[key]:
                writer.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})
