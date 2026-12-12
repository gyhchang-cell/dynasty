"""Read native assets, reproduce final-approach geometry and measure helix release clearance."""
from itertools import product
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
sys.path.insert(0, str(AUDIT/'resume-20261211/model-regroup-ports'))
from recheck import ROOT, RELEASE, REBUILD, WHO, ID, MODEL_TO_PLUS_Z, Box, CORNERS, Pose, bones, box_gap, read, reference, digest


def maximum_x_in_wall(start_x, end_x, half, wall_thickness, span):
    """Clip the parametric sweep to when its depth overlaps the wall plane."""
    # Time origins correspond to the endpoints -span/2 and +span/2.
    radius_t = min(.5, (wall_thickness/2+half)/span)
    midpoint = (start_x+end_x)/2
    shift = (end_x-start_x)*radius_t
    return max(abs(midpoint-shift),abs(midpoint+shift))


def door_controls():
    java=ROOT/'src/main/java/com/dynasty'
    soldier=java/'entity/ImperialSoldier.java'
    dimension=java/'entity/DynastyEntities.java'
    fixture=java/'army/ArmyFormationAcceptanceGameTests.java'
    raw=soldier.read_text()
    for term in ('Math.abs(delta.y)>.1','expandTowards(delta).deflate(.01)','for(int i=0;i<=6;i++)',
                 'for(int dy=1;dy>=-2;dy--)','error<.12*.12','error<2.5*2.5','tickCount%5==0'):
        assert term in raw, term
    assert '.sized(0.6F, 1.95F)' in dimension.read_text()
    member='com/dynasty/entity/ImperialSoldier$FormationGoal.class'
    packs={}
    for file in (RELEASE, REBUILD, ROOT/'build/libs/dynasty-1.4.0.jar'):
        with ZipFile(file) as z:
            blob=z.read(member)
            # JVM constant-pool string, not execution of this method.
            packs[str(file.relative_to(ROOT))]={'sha256':digest(blob),'has_direct_approach_symbol':b'canApproachSlot' in blob}
    assert packs[str(REBUILD.relative_to(ROOT))]['has_direct_approach_symbol']
    baseline=AUDIT/'resume-20261209/formation-fox-body/t35-original-boots.json'
    walk=read(baseline)['four_original_close_frames']
    extremities=[]
    for view in walk:
        mesh=next(v for v in view['original_files'] if v['path'].endswith('-mesh.json'))
        path=ROOT/mesh['path']
        assert reference(path)==mesh
        # A held weapon is rendered by a separate layer. Mesh retains body-mounted armor.
        points=np.concatenate([np.asarray(c['vertices']) for c in read(path)['cubes']])
        for heading in (0,20,45,90):
            angle=math.radians(heading)
            lateral=points[:,0]*math.cos(angle)+points[:,2]*math.sin(angle)
            extremities.append({'original_stage':view['stage'],'assumed_body_yaw_to_door':heading,
                'minimum_centered_width_for_that_pose':float(2*np.max(np.abs(lateral))), 'mesh':mesh})
    cases=[]
    half=float(np.float32(.6))/2
    span=1.92
    plane_width=.1875
    for width,(x1,x2),rise in product(
            (.56,.58,.59,.60,.625,.75,1,1.25),
            ((0,0),(.07,.07),(-.20,.20),(-.35,.35),(-.55,.55)),
            (-.5,-.125,-.1,0,.1,.125,.5)):
        broad=max(abs(x1),abs(x2))+half-.01
        exact=maximum_x_in_wall(x1,x2,half,plane_width,span)+half
        straight_len=math.sqrt((x1-x2)**2+span**2+rise**2)
        vertical_ok=abs(rise)<=.1
        legal_broad=broad<=width/2
        cases.append({'opening_width':width,'start_x':x1,'target_x':x2,'standing_delta_y':rise,
            'swept_deflated_x_margin':width/2-broad,'physical_sweep_x_margin':width/2-exact,
            'would_call_direct_control_on_supported_fixture':vertical_ok and legal_broad and straight_len<2.5,
            'straight_xy_clear_at_thin_wall':exact<=width/2,
            'height_gate_allows':vertical_ok})
    src=ROOT/'tools/cod4/mob-load-acceptance/.work/gradle-home/caches/forge_gradle/minecraft_user_repo/net/minecraftforge/forge/1.20.1-47.4.10_mapped_official_1.20.1/forge-1.20.1-47.4.10_mapped_official_1.20.1-sources.jar'
    names=['DoorBlock','SlabBlock','StairBlock','SupportType','state/BlockBehaviour']
    source_members={}
    with ZipFile(src) as archive:
        for name in names:
            member=f'net/minecraft/world/level/block/{name}.java'
            source_members[name]=archive.read(member)
    assert b'16.0D, 16.0D, 3.0D' in source_members['DoorBlock']
    assert b'8.0D, 16.0D' in source_members['SlabBlock']
    assert b'Half.TOP ? TOP_SHAPES : BOTTOM_SHAPES' in source_members['StairBlock']
    assert b'isFaceFull' in source_members['SupportType']
    assert b'UP' in source_members['DoorBlock'] and b'SupportType.FULL' in source_members['state/BlockBehaviour']
    support=[
        {'shape':'bottom_slab','physical_max_top':.5,'full_up_face':False},
        {'shape':'top_slab','physical_max_top':1.,'full_up_face':True},
        {'shape':'bottom_straight_stair','physical_max_top':1.,'full_up_face':False},
        {'shape':'top_straight_stair','physical_max_top':1.,'full_up_face':True},
    ]
    # An open leaf at X=13/16..1 reduces the passable width on this door orientation.
    leaf=3/16
    allowed=1-leaf
    vanilla_door={'open_leaf_thickness':leaf,'available_width':allowed,'registered_width':2*half,
        'optimal_clearance_per_side':allowed/2-half,'clearance_at_nominal_block_center':allowed-.5-half,
        'body_exceeds_available_width_by':{str(row['original_stage']):row['minimum_centered_width_for_that_pose']-allowed
                                          for row in extremities if row['assumed_body_yaw_to_door']==0}}
    logs=ROOT/'build/pr-repair-tests/cod6-scoped-final-20261022/logs/latest.log'
    log=logs.read_text().splitlines()
    log_lines={i:v for i,v in enumerate(log,1)
               if 'cod6_native_formation_obstacles:1' in v or 'All 198 required tests passed' in v}
    assert len(log_lines)==2
    heights=[]
    for owner_y,floor_y,surface,solid_foot_block in (
        (.0,-1,1,False),(.0,0,.5,True),(.0,0,1,True),(.5,0,.5,True),
        (.5,-1,1,False),(1,-1,1,False),(2,-1,1,False),(3,-1,1,False)):
        # The floor argument here describes the already observed/supplied face.
        # Half-height surface does not offer a full sturdy UP face on the block boundary.
        p=math.floor(owner_y)
        selected=next((p+i for i in (1,0,-1,-2)
                       if floor_y==p+i-1 and surface==1),None)
        heights.append({'owner_root_y':owner_y,'support_bottom_block_y':floor_y,
                        'occupied_block_collision_height':surface,'feet_cell_occupied_at_floor_y':solid_foot_block,
                        'full_up_face':surface==1,'chosen_world_root_y':selected})
    assert any(not c['would_call_direct_control_on_supported_fixture'] and c['straight_xy_clear_at_thin_wall']
               and c['standing_delta_y']==0 and c['opening_width']==1 for c in cases)
    small=next(c for c in cases if c['opening_width']==.59 and c['start_x']==c['target_x']==c['standing_delta_y']==0)
    assert small['would_call_direct_control_on_supported_fixture'] and not small['straight_xy_clear_at_thin_wall']
    return {'source':reference(soldier),'fixture':reference(fixture),'dimensions':reference(dimension),'packs':packs,
            'existing_body_mesh_input':reference(baseline),'body_pose_openings':extremities,'door_and_slope_cases':cases,
            'floor_selection_controls':heights,'thin_wall_depth':plane_width,'native_shape_source':reference(src),
            'native_shape_member_hashes':{n:digest(v) for n,v in source_members.items()},
            'open_side_aligned_door_control':vanilla_door,'slab_and_stair_full_face_controls':support,
            'archived_obstacle_batch':{'log':reference(logs),'lines':log_lines},
            'limits':'Open rectangular static jam controls only. No node evaluator, stepped travel, door-open state, movement, full mesh sweep, or group continuity. Local body projection excludes held items.'}


def separation_axes(a,b):
    ea,eb=a.edges,b.edges
    axes=np.concatenate((np.cross(ea[[0,1,2]],ea[[1,2,0]]),np.cross(eb[[0,1,2]],eb[[1,2,0]]),
                         np.cross(ea[:,None,:],eb[None,:,:]).reshape(-1,3)))
    norm=np.linalg.norm(axes,axis=1)
    ok=norm>1e-8
    return axes[ok]/norm[ok,None]


def root_height_interval(port, sphere):
    """Exact vertical root-delta interval for one pair of convex cuboids."""
    axes=separation_axes(port,sphere)
    a,b=port.vertices@axes.T,sphere.vertices@axes.T
    low,high=-math.inf,math.inf
    for min_a,max_a,min_b,max_b,y in zip(a.min(0),a.max(0),b.min(0),b.max(0),axes[:,1],strict=True):
        if abs(y)<1e-10:
            if max_a<min_b or max_b<min_a:
                return None
            continue
        left,right=sorted(((min_b-max_a)/y,(max_b-min_a)/y))
        low,high=max(low,left),min(high,right)
        if low>high:
            return None
    return [float(low),float(high)]


def projectile(t,pitch,side):
    a=math.radians(pitch)
    phase=t*.32+(math.pi if side<0 else 0)
    return np.array([-.65*math.cos(phase),1.5+.65*math.sin(phase)+t*.3*math.sin(a),.55+t*.3*math.cos(a)])


def birth_yaw_controls(port_pose, orb_poses):
    """Rotate only the body around its ground root; keep the launch vector locked."""
    rows = []
    for yaw, side in product(range(-30, 31, 5), (1, -1)):
        angle = math.radians(yaw)
        c, s = math.cos(angle), math.sin(angle)
        rotation = np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))
        port_name = 'warm_port' if side > 0 else 'cold_port'
        color = 'warm' if side > 0 else 'cold'
        ports = [Box((part.vertices * MODEL_TO_PLUS_Z / 16) @ rotation.T)
                 for part in port_pose.parts[port_name]]
        projectile_root = projectile(0, 0, side)
        families = {
            'registered_box': [Box(projectile_root + [-.175, 0, -.175] + CORNERS * .35)],
            'visible_mesh': [Box(part.vertices * MODEL_TO_PLUS_Z / 16 + projectile_root)
                             for pose in orb_poses for part in pose.parts[color]],
        }
        for mode, pieces in families.items():
            intervals = [bounds for port, piece in product(ports, pieces)
                         if (bounds := root_height_interval(port, piece)) is not None]
            heights = [height for height in (-.1, -.0625, 0, .15, .3, .5)
                       if any(lo - 1e-10 <= height <= hi + 1e-10 for lo, hi in intervals)]
            rows.append({'body_azimuth_change_degrees': yaw, 'side': side, 'mode': mode,
                         'body_y_over_lock_touch_intervals': intervals,
                         'touches_at_sampled_body_heights': heights})
    return rows


def helix_controls():
    base=ROOT/'src/main/resources'
    orb_geo='assets/dynasty/geo/blueprint/elite/alchemist_cast_orb.geo.json'
    orb_anim='assets/dynasty/animations/blueprint/elite/alchemist_cast_orb.animation.json'
    members,bindings={},{}
    for path in (RELEASE,REBUILD,ROOT/'build/libs/dynasty-1.4.0.jar'):
        with ZipFile(path) as z:
            data={name:z.read(name) for name in (*WHO.values(),orb_geo,orb_anim)}
        assert not members or members==data
        members=data
        bindings[str(path.relative_to(ROOT))]={name:digest(blob) for name,blob in data.items()}
    assert all((base/name).read_bytes()==blob for name,blob in members.items())
    source=ROOT/'src/main/java/com/dynasty/blueprint/elite'
    code=(source/'AlchemistOrb.java').read_text()
    assert all(token in code for token in ('age*.32','.65*Math.cos(phase)','.65*Math.sin(phase)',
                                          'forward.scale(age*.3)','setPos(point(0))'))
    caster=(source/'Alchemist.java').read_text()
    assert all(token in caster for token in ('scale(.55)).add(0,1.5,0)',
               'setDeltaMovement(0,getDeltaMovement().y,0)','List.of(16)',
               'orb.launch(this,attack.origin(),attack.direction(),side)'))
    timed_attack=source.parent/'combat/TimedAttack.java'
    assert all(token in timed_attack.read_text() for token in (
        'origin = at; direction = forward.normalize()', 'frame == age) impact.accept(frame)'))
    native=ROOT/'tools/art/creature-mc-v35/qa/com/dynasty/client/Cod1CreatureQa.java'
    assert 'wait-34' in native.read_text()
    rig=bones(members[WHO['geo']])
    track=json.loads(members[WHO['animation']])['animations'][f'animation.{ID}.helix']['bones']
    orb_rig=bones(members[orb_geo])
    orb_track=json.loads(members[orb_anim])['animations']['animation.alchemist_cast_orb.spin']['bones']
    rows,thresholds=[],[]
    times=np.arange(41)/40
    port_at={float(t):Pose(rig,track,16+t) for t in times}
    orb_at={float(t):[Pose(orb_rig,orb_track,t+p) for p in (0,2.5,5,7.5)] for t in times}
    for side,pitch,mode in product((1,-1),(-25,0,25),('registered_box','visible_mesh')):
        port_name='warm_port' if side>0 else 'cold_port'
        # Birth plus the real next integer position; a render interpolation control uses their chord.
        start,end=projectile(0,pitch,side),projectile(1,pitch,side)
        for t in times:
            p=start+(end-start)*t
            ports=[Box(v.vertices*MODEL_TO_PLUS_Z/16) for v in port_at[t].parts[port_name]]
            if mode=='registered_box':
                families=[[Box(p+[-.175,0,-.175]+CORNERS*.35)]]
            else:
                color='warm' if side>0 else 'cold'
                families=[[Box(v.vertices*MODEL_TO_PLUS_Z/16+p) for v in orb_pose.parts[color]] for orb_pose in orb_at[t]]
            for k,balls in enumerate(families):
                intervals=[bound for port, ball in product(ports,balls)
                           if (bound:=root_height_interval(port,ball)) is not None]
                if t in (0,.25,.5,.75,1):
                    for rise in (-.2,-.1,-.0625,0,.2,.6):
                        predicted=any(l-1e-10<=rise<=h+1e-10 for l,h in intervals)
                        overlap=any(box_gap(port,Box(ball.vertices-[0,rise,0]))<=1e-10
                                    for port,ball in product(ports,balls))
                        assert predicted==overlap,(t,side,pitch,mode,rise)
                rows.append({'side':side,'pitch_degrees':pitch,'subtick_after_release':float(t),
                             'mode':mode,'phase_index':k,'body_y_over_lock_touch_intervals':intervals})
                if not t and not pitch and not k:
                    thresholds.append({'side':side,'mode':mode,'intervals':intervals})
    transfers=[]
    for side,pitch,mode,rise in product((1,-1),(-25,0,25),('registered_box','visible_mesh'),(-.1,-.0625,0,.1,.2)):
        subset=[row for row in rows if (row['side'],row['pitch_degrees'],row['mode'])==(side,pitch,mode)]
        touches=sorted({r['subtick_after_release'] for r in subset
                        if any(lo-1e-10<=rise<=hi+1e-10 for lo,hi in r['body_y_over_lock_touch_intervals'])})
        transfers.append({'side':side,'pitch':pitch,'mode':mode,'body_root_y_from_locked':rise,
                          'present_at_start':0 in touches,'first_overlap_subtick':min(touches,default=None),
                          'last_overlap_subtick':max(touches,default=None)})
    prior=AUDIT/'resume-20261211/model-regroup-ports/t36-helix-ports.json'
    old=read(prior)
    clocks=old['native_capture_frames_with_entity_ticks']
    path=ROOT/old['old_exported_playback']['path']
    assert reference(path)==old['old_exported_playback']
    frames=[]
    with Image.open(path) as webp:
        present=0
        for i,(frame,c_tick) in enumerate(sorted((int(f),t) for f,t in clocks.items())):
            webp.seek(i)
            rgb=webp.convert('RGB')
            frames.append({'frame':frame,'entity_client_tick':c_tick,'presentation_ms':present,
                           'decoded_rgb_sha256':digest(rgb.tobytes()),
                           'skill_clock_available':False})
            present+=webp.info['duration']
    return {'asset_members_by_jar':bindings,'previous_source':reference(prior),'birth_intervals':thresholds,
            'first_tick_contacts':transfers,'complete_interval_samples':rows,'archived_frames':frames,
            'birth_yaw_controls':birth_yaw_controls(port_at[0.0], orb_at[0.0]),
            'archived_clip':reference(path), 'archive_qa_source':reference(native),
            'projectile_sources':[reference(source/name) for name in ('Alchemist.java','AlchemistOrb.java')]
                                 +[reference(timed_attack)],
            'limits':'+Z control and interpolated projectile chord only. A port cuboid touch is not an entity hit. Sampled body motion, renderer rotation and geometry cannot recover true epoch, height, terrain or packet order.'}


def write(name,data):
    (HERE/name).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')


if __name__=='__main__':
    write('t35-door-and-slope.json',door_controls())
    write('t36-separation.json',helix_controls())
