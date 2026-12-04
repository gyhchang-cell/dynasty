"""Project the released Ink Assassin cuboids at three authored ages and idle."""
from numpy import array, cross, dot, vstack
from PIL import Image, ImageDraw, ImageFont

from audit_interrupt import ACTOR, HERE, Pose, inputs

FACES = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))


def main():
    rig, animations, _ = inputs()
    ink = "#212a2e"
    soft = "#4c636d"
    image = Image.new("RGB", (1200, 770), "#ede9de")
    draw = ImageDraw.Draw(image)
    font = lambda size: ImageFont.load_default(size=size)
    draw.text((35, 24), "T36 Ink Assassin", fill=ink, font=font(40))
    draw.text((37, 78), "Model-space endpoints, same root and scale. Authored poses sampled offline.",
              fill=soft, font=font(23))
    for row, (view, toward) in enumerate((("Raised front", array((0, .6, -.8))),
                                          ("Right 45 deg", array((.6, .529150262, -.6))))):
        dy = 309 * row
        right = cross(array((0, 1, 0)), toward)
        right /= dot(right, right) ** .5
        up = cross(toward, right)
        projector = vstack((right, up, toward))
        for col, (clip, age) in enumerate((("field", 4), ("field", 14), ("stealth", 80), ("idle", 0))):
            x = 25 + col * 292
            draw.rounded_rectangle((x, 130 + dy, x + 276, 422 + dy), radius=12, outline="#d3cdc0",
                                   fill="#faf8f1", width=2)
            draw.text((x + 16, 147 + dy), f"{clip.upper()}  /  t={age}", fill=ink, font=font(23))
            draw.text((x + 16, 178 + dy), view, fill=soft, font=font(16))
            geometry = Pose(rig, animations[f"animation.{ACTOR}.{clip}"]["bones"], age)
            rendered = []
            for part, volumes in geometry.parts.items():
                if part == "death_wash":
                    continue
                color = "#b07a3e" if "dagger" in part else "#547c7c" if "fold" in part else "#83949c"
                for box in volumes:
                    vertices = box.vertices @ projector.T
                    for face in FACES:
                        quad = vertices[list(face), :]
                        rendered.append((float(quad[:, 2].mean()), [(float(x + 138 + p[0]*4.6),
                            float(311 + dy - (p[1]-9)*4.6)) for p in quad], color))
            for _, points, color in sorted(rendered, key=lambda v: v[0]):
                draw.polygon(points, fill=color, outline="#29363a")
    for x, color, label in ((38, "#b07a3e", "Blade and carrier"), (290, "#547c7c", "Folding wing"),
                            (496, "#83949c", "Body and supports")):
        draw.rectangle((x, 744, x + 15, 759), fill=color, outline=ink)
        draw.text((x + 21, 741), label, fill=ink, font=font(17))
    image.save(HERE / "ink-body-endpoints.png")


if __name__ == "__main__":
    main()
