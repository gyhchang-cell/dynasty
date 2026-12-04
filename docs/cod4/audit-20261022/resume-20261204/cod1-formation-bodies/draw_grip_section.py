"""Draw the measured cross section of the pike and both grip channels."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "resume-20261203/cod1-marsh-procession-body"))
from evidence import RELEASE, bones
from poses import Pose


def polygon(draw, box, transform, fill):
    from itertools import product
    points = sorted(set(tuple(np.round(transform(p), 5)) for p in box.vertices))
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    hulls = []
    for sequence in (points, list(reversed(points))):
        hull = []
        for point in sequence:
            while len(hull) > 1 and cross(hull[-2], hull[-1], point) <= 0:
                hull.pop()
            hull.append(point)
        hulls.extend(hull[:-1])
    draw.polygon(hulls, fill=fill, outline="#292b31", width=2)


def main():
    actor = "juma_changqiangbing"
    with ZipFile(RELEASE) as archive:
        rig = bones(archive.read(f"assets/dynasty/geo/blueprint/{actor}.geo.json"))
        clips = json.loads(archive.read(f"assets/dynasty/animations/blueprint/{actor}.animation.json"))["animations"]
    card = Image.new("RGB", (1080, 540), "#f5f3ee")
    draw = ImageDraw.Draw(card)
    font = lambda size: ImageFont.load_default(size=size)
    draw.text((36, 27), "COD1 pike support grip", fill="#21252a", font=font(38))
    draw.text((36, 78), "Offline cross section in the pike frame. One square = one model pixel.",
              fill="#3c414e", font=font(21))
    for offset, clip, tick in ((28, "idle", 0), (555, "brace", 8)):
        pose = Pose(rig, clips[f"animation.{actor}.{clip}"]["bones"], tick)
        world_to_weapon = pose.matrices["spear"][:3, :3].T
        origin = pose.pivot("spear")
        to_screen = lambda p: (offset + 340, 309) + (world_to_weapon @ (p - origin))[[0, 2]] * 54
        draw.rounded_rectangle((offset, 125, offset + 497, 476), radius=14, fill="#fffefa", outline="#d5d4cd", width=2)
        draw.text((offset + 20, 143), f"{clip.upper()}   t = {tick}", fill="#21252a", font=font(22))
        for grid in range(-5, 3):
            x = offset + 340 + grid * 54
            draw.line((x, 197, x, 422), fill="#eeece3", width=2)
        for grid in range(-2, 3):
            y = 309 + grid * 54
            draw.line((offset + 22, y, offset + 480, y), fill="#eeece3", width=2)
        for box in pose.parts["left_grip"]:
            polygon(draw, box, to_screen, "#c48061")
        for box in pose.parts["right_grip"]:
            polygon(draw, box, to_screen, "#8a9caa")
        polygon(draw, pose.parts["spear_1"][0], to_screen, "#d7ae47")
        left, axis = to_screen(pose.pivot("left_grip")), to_screen(origin)
        for pivot in (left, axis):
            x, y = pivot
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#272932")
        for x in np.arange(left[0], axis[0], 14):
            draw.line((x, 309, min(axis[0], x + 8), 309), fill="#272932", width=2)
        draw.text((offset + 162, 325), "4.020 px", fill="#21252a", font=font(19))
        draw.text((offset + 55, 428), "Left hand", fill="#793d25", font=font(19))
        draw.text((offset + 326, 428), "Right hand", fill="#3e586a", font=font(19))
    draw.text((34, 496), "Gold: shaft section.  Distance is between centers, while the smallest surface gap is 1.335 px.",
              fill="#3c414e", font=font(19))
    card.save(HERE / "pike-support-section.png")


if __name__ == "__main__":
    main()
