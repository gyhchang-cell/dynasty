"""Verify step-by-step routes on the authored Chensha block grid. No JVM."""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/blueprint"))
from review_chensha_architecture import load_coordinates

_, piece, _, _, _ = load_coordinates()
parent = OUT.with_name("audit-20261126-chensha-lift")
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

baselines = {
    "../audit-20261126-chensha-lift/route-readback.json": "a016397d1a9ee94f2f44ac5232158bf752a3f15e9b43c7198801e397c07beccb",
    "../audit-20261126-chensha-lift/shaft-shell-readback.json": digest(parent / "shaft-shell-readback.json"),
}
assert all(digest(OUT / path) == sha for path, sha in baselines.items())
source_root = ROOT / "src/main/java/com/dynasty/dungeon"
source = (source_root / "ChenshaPiece.java").read_text()
assert 'gate(result,"mercury","mercury_exit",52,25);' in source
assert 'for(int x=30;x<=34;x++)for(int dy=0;dy<4;dy++)' in source
assert 'mechanismId.startsWith("trial_entry")?!room.trialRunning():room.doorOpen()' in (
    source_root / "DungeonMechanismBlockEntity.java"
).read_text()
assert 'kind==Kind.DOOR||kind==Kind.FLOOR||kind==Kind.SHORTCUT' in (
    source_root / "DungeonMechanismBlock.java"
).read_text()
corners = ((20, 1, 9), (20, 1, 22), (43, 1, 22), (43, 1, 9))
mechanisms = set(corners) | {(31, 10, 17), (41, 1, 8)}
exit_gate = {(x, y, 52) for x in range(30, 35) for y in range(25, 29)}
lamps = ((20, 6, 10), (44, 6, 21))
stars = set(piece.vaultStars())


@cache
def block(x, y, z, gate_open):
    p = (x, y, z)
    if p in exit_gate:
        return "AIR" if gate_open else "CLOSED_EXIT_GATE"
    if p in mechanisms:
        return "MECHANISM"
    if p in lamps:
        return "SOUL_LANTERN"
    if p in stars:
        return "PEARLESCENT_FROGLIGHT"
    return piece.cell(x, y, z)


def steps(start, *moves):
    pos = start
    result = [pos]
    for dx, dy, dz, count in moves:
        for _ in range(count):
            pos = (pos[0] + dx, pos[1] + dy, pos[2] + dz)
            result.append(pos)
    return result


def stand(pos, gate_open):
    x, y, z = pos
    floor = block(x, y - 1, z, gate_open)
    allowed = {"QUARTZ_BLOCK", "SMOOTH_QUARTZ", "QUARTZ_BRICKS"}
    return (floor in allowed or (floor or "").startswith("MASONRY_")) and (
        block(x, y, z, gate_open) == block(x, y + 1, z, gate_open) == "AIR"
    )


def verify(path, gate_open):
    for i, pos in enumerate(path):
        assert stand(pos, gate_open), (i, pos, gate_open)
        if i == 0:
            continue
        prev = path[i - 1]
        x, y, z = pos
        dx, dy, dz = (a - b for a, b in zip(pos, prev))
        assert abs(dx) + abs(dz) == 1 and abs(dy) <= 1, (prev, pos)
        if dy == 1:
            assert block(prev[0], y + 1, prev[2], gate_open) == "AIR", (prev, pos)
        if dy == -1:
            assert block(x, y + 2, z, gate_open) == "AIR", (prev, pos)


def legs(path):
    names = {(1, 0): "东", (0, 1): "南", (-1, 0): "西", (0, -1): "北"}
    segment = []
    prev_vector = None
    for start, end in zip(path, path[1:]):
        vector = (end[0] - start[0], end[2] - start[2])
        if vector != prev_vector:
            turn = "起步"
            if prev_vector is not None:
                cross = prev_vector[0] * vector[1] - prev_vector[1] * vector[0]
                assert cross != 0
                turn = "右转" if cross > 0 else "左转"
            segment.append(dict(start=start, to=end, direction=names[vector], turn=turn, count=1))
            prev_vector = vector
        else:
            segment[-1]["to"] = end
            segment[-1]["count"] += 1
    return segment


west_end = ((1, 1, 0, 1), (0, 0, 1, 2), (1, 0, 0, 8), (0, -1, 1, 1), (0, 0, 1, 2))
routes = {
    corners[0]: steps((21, 1, 9), (0, 0, 1, 14), *west_end),
    corners[1]: steps((20, 1, 23), (1, 0, 0, 1), *west_end),
    corners[2]: steps((43, 1, 23), (-1, 0, 0, 1), (-1, 1, 0, 1), (0, 0, 1, 2),
                      (-1, 0, 0, 7), (0, -1, 1, 1), (0, 0, 1, 2)),
}
records = {}
for stele, approach in routes.items():
    assert sum(abs(a - b) for a, b in zip(stele, approach[0])) == 1
    x, y, z = approach[-1]
    assert y == 1 and z == 28
    flight = steps(approach[-1], (0, 1, 1, 24), (0, 0, 1, 1))
    verify(approach, gate_open=False)
    verify(flight[:-2], gate_open=False)
    verify(flight, gate_open=True)
    assert flight[-3:] == [(x, 24, 51), (x, 25, 52), (x, 25, 53)]
    assert not stand(flight[-2], gate_open=False)
    assert flight[-2] in exit_gate
    assert all(block(x, 0, z, False) == "QUARTZ_BLOCK" for z in (26, 27))
    records[str(stele)] = dict(
        stele=stele, starting_stand=approach[0], stairs_foot=approach[-1],
        dry_approach=approach, approach_turns=legs(approach),
        stair_flight=flight, upper_gate_cell=flight[-2], upper_exit=flight[-1],
    )

assert all(block(x, 0, 26, False) == "MERCURY_CHANNEL" for x in (29, 35))
inputs = ["tools/blueprint/review_chensha_architecture.py", *(
    "src/main/java/com/dynasty/dungeon/" + name + ".java" for name in (
        "ChenshaPiece", "ChenshaArchitecture", "ChenshaVaultLayout",
        "ChenshaMercuryMoat", "DungeonMechanismBlock", "DungeonMechanismBlockEntity",
        "DungeonRoomController"
    )
)]
result = dict(
    coordinate_system="局部脚格。东为 X 增加，南为 Z 增加。转向相对玩家上段朝向。",
    interpretation="回程梯对应下层到中层的五格宽石砌阶梯，单独记录顶部水银出口闸条件。",
    source_sha256={name: digest(ROOT / name) for name in inputs},
    baseline_sha256=baselines,
    routes=records,
    player_landmarks=dict(
        dry_bridge=dict(x_span=[30,34],z_span=[26,27],foot_y=1,
                        nearby_mercury_floor_at=[[29,0,26],[35,0,26]]),
        stair_mouth=dict(z=28,foot_y=1,x_span=[30,34],walls_x=[29,35]),
        authored_lamps=[dict(pos=lamp, substrate=block(lamp[0],lamp[1]-1,lamp[2],False)) for lamp in lamps]
    ),
    gate=dict(name="mercury_exit",top_opening=[30,34,25,28,52],
              closed_last_stand="同一梯道 X 上 (X,24,51)",open_link="(X,25,52) → (X,25,53)",
              state="服务端根据 mercury 房间 doorOpen，同一实例的状态仍需实机确认"),
    scope="沿轴逐格校验脚底、两格净空与上下台阶过渡。原生判定、动作、视线、自然地形、光照和实时房间状态未测。",
    java_runs=0,game_starts=0,
)
(OUT / "return-stair-readback.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
for key, route in records.items():
    print(key, len(route["dry_approach"]), len(route["stair_flight"]), route["upper_exit"])
