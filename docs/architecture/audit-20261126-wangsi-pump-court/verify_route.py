"""Read the production Wangsi voxel layout and trace the pump and court legs."""
from collections import Counter
from hashlib import sha256
from itertools import product
from math import dist, floor
from pathlib import Path
import json
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/blueprint"))
sys.path.insert(0, str(OUT.with_name("research-20261122-barbican-348")))
from build_wangsi import AIR, D, H, IRON, JAVA, W, WATER, geometry, outputs
from check_wangsi_sluice import reachable, voxel_index as index

PUMP = (14, 17, 84)
PUMP_ENTRY = (9, 13, 76)
ROOM_LANDING = (9, 13, 80)
WEST_COURT = (24, 17, 101)
SUMP = set(product(range(14, 17), range(6, 9), range(94, 100)))
ENTRY_GATE = set(product((13,), range(6, 9), (95,)))
EXIT_GATE = set(product(range(14, 17), range(6, 9), (100,)))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def path(points, end):
    result = []
    assert end in points, end
    while end is not None:
        result.append(end)
        end = points[end]
    return result[::-1]


def compressed(points):
    parts = []
    for start, end in zip(points, points[1:]):
        move = [b-a for a,b in zip(start,end)]
        if parts and parts[-1]["delta"] == move:
            parts[-1]["end"] = end
            parts[-1]["steps"] += 1
        else:
            parts.append(dict(start=start, end=end, delta=move, steps=1))
    return parts


def load_grid():
    generated, _ = outputs()
    assert generated == JAVA.read_text()
    grid = bytearray(W * H * D)
    for row in geometry()[0]:
        a,b,c,d,e,f = row["bounds"]
        run = bytes([row["palette"]]) * (d-a+1)
        for y in range(b,e+1):
            for z in range(c,f+1):
                grid[index(a,y,z):index(d,y,z)+1] = run
    assert all(grid[index(*p)] == WATER for p in SUMP)
    assert all(grid[index(*p)] in range(2,8) for p in ENTRY_GATE | EXIT_GATE)
    grid[index(*PUMP)] = IRON  # Registered solid controller on top of base.
    grid[index(15,11,88)] = AIR  # Invisible noncolliding core.
    return grid


def run_legs(grid, waypoints):
    result = [waypoints[0]]
    for start,end in zip(waypoints, waypoints[1:]):
        result.extend(path(reachable(grid,start),end)[1:])
    return result


def visible_anchor_samples(grid, seen):
    # Only standing eye positions inside one's foot cell, no jumping. Allow
    # unobstructed sight through iron bars and sample all accessible cube faces.
    stands = sorted(p for p in seen if p[0]<19 and 76<=p[2]<=89 and dist(p,PUMP)<7)
    samples = (0.05, 0.25, 0.5, 0.75, 0.95)
    anchor_hits = set()
    blockers = Counter()
    surface = [p for p in product(samples, repeat=3) if any(v in (.05,.95) for v in p)]
    for foot in stands:
        for ox,oz in product((.09,.3,.5,.7,.91),repeat=2):
            eye = (foot[0]+ox,foot[1]+1.62,foot[2]+oz)
            for pos in surface:
                target = tuple(a+b for a,b in zip(PUMP,pos))
                if dist(eye,target)>4.55:
                    continue
                for i in range(81):
                    cell = tuple(floor(a+(b-a)*i/80) for a,b in zip(eye,target))
                    if cell == PUMP:
                        anchor_hits.add(foot)
                        break
                    material = grid[index(*cell)]
                    if material not in (AIR, IRON):
                        blockers[(cell,material)] += 1
                        break
    return dict(stand_cells=stands, sampled_clear=sorted(anchor_hits),
                common_blockers=[(p,m,c) for (p,m),c in blockers.most_common(6)])


def main():
    closed = load_grid()
    opened = closed.copy()
    for p in SUMP | ENTRY_GATE | EXIT_GATE:
        opened[index(*p)] = AIR
    near = reachable(closed,ROOM_LANDING)
    assert (14,6,95) not in near and WEST_COURT in near
    routes = {
        "market_bank_to_pump":run_legs(closed,[(9,13,65),PUMP_ENTRY,ROOM_LANDING]),
        "through_both_open_grates":run_legs(opened,[ROOM_LANDING,(11,13,88),(11,6,95),(13,6,95),
            (15,6,97),(15,6,100),(15,6,101),(15,6,111),(16,6,111),(16,17,100),(20,17,100),WEST_COURT]),
        "court_to_hall_side":run_legs(closed,[WEST_COURT,(28,17,101),(28,17,110),(29,17,110),(30,17,110)]),
        "closed_above_sump":path(near,WEST_COURT),
        "north_bank_via_main_bridge":run_legs(closed,[(9,13,65),(48,13,64),(48,17,75),
            (48,17,88),(48,17,101),WEST_COURT]),
    }
    assert all(p[0]==9 and p[1]==13 for p in routes["market_bank_to_pump"])
    for name in ("market_bank_to_pump","through_both_open_grates","court_to_hall_side"):
        grid = opened if name=="through_both_open_grates" else closed
        forward = routes[name]
        for start,end in zip(forward,forward[1:]):
            assert abs(start[0]-end[0])+abs(start[2]-end[2])==1 and abs(start[1]-end[1])<=1
            # The existing walker checks up-step clearance on its source.
            x,y,z = end
            if start[1]>y:
                assert grid[index(x,y+2,z)]==AIR
    first = (10,13,75)
    second = (8,13,75)
    for x,y,z in (first,second):
        assert (x,y,z) in near
        water = (x+(1 if x==10 else -1),11,z)
        assert closed[index(*water)]==opened[index(*water)]==WATER
        assert all(closed[index(water[0],level,z)]==AIR for level in (12,13))
    main_channel_samples = ((6,11,75),(30,11,75),(65,11,75))
    for x,y,z in main_channel_samples:
        assert all(closed[index(x,level,z)]==WATER for level in range(8,y+1))
        assert closed[index(x,y+1,z)]==AIR
    for p in ((12,6,95),(15,6,101)):
        assert closed[index(*p)]==opened[index(*p)]==AIR
    assert all(closed[index(*p)]==opened[index(*p)] for p in product(range(W),range(H),range(66,86)))
    assert (48,6,123) not in reachable(opened,ROOM_LANDING)
    assert opened[index(15,6,121)] not in (AIR,WATER)
    receipt=OUT.with_name("research-20261122-barbican-348")/"check_wangsi_sluice.py"
    input_paths=[ROOT/"tools/blueprint/build_wangsi.py",receipt]
    input_paths.extend(JAVA.with_name(n+".java") for n in ("WangsiArchitecture","WangsiPiece",
        "WangsiSluice","DungeonMechanismBlock","DungeonMechanismBlockEntity"))
    result=dict(
        route_legs={name:dict(steps=len(route)-1,segments=compressed(route),walk=route) for name,route in routes.items()},
        opened_route_return=list(reversed(routes["through_both_open_grates"])),
        station=visible_anchor_samples(closed,near),
        grates=[sorted(ENTRY_GATE),sorted(EXIT_GATE)],
        water=dict(main_river_samples=main_channel_samples,main_river_y_span=[8,11],
            isolated_sump_y_span=[6,8],sump_cells=len(SUMP),main_river_changed_cells=0,
            dry_flanks=[[12,6,95],[15,6,101]]),
        drop_edges=[dict(ledge=p,nearby_water=(p[0]+sign,11,p[2])) for p,sign in ((first,1),(second,-1))],
        limits="局部坐标，东为 X 增加，南为 Z 增加。只查体素、干足步行和静态射线采样。未测试游泳、浮力、跳跃、实际摄像机、动态门和寻路。",
        input_sha256={str(p.relative_to(ROOT)):digest(p) for p in input_paths},java_runs=0,game_starts=0,
    )
    assert not result["station"]["sampled_clear"]
    print({n:len(p)-1 for n,p in routes.items()})
    print(result["station"])
    (OUT/"pump-court-readback.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")


if __name__ == "__main__":
    main()
