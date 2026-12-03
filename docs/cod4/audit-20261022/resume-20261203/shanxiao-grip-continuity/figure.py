"""Render a contact sheet with separately labeled original and computed poses."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from archive import HERE, ROOT, read


FONT = "/System/Library/Fonts/STHeiti Medium.ttc"
LIGHT, DIM, NIGHT, BORDER = (237, 242, 247), (164, 186, 199), (21, 33, 43), (62, 79, 91)
PLOT = ((107, 213, 234), (239, 179, 96))


def main():
    out = Image.new("RGB", (1500, 1140), (15, 25, 33))
    draw = ImageDraw.Draw(out)

    def label(x, y, text, size=21, color=LIGHT):
        face = ImageFont.truetype(FONT, size) if Path(FONT).is_file() else ImageFont.load_default(size)
        draw.text((x, y), text, fill=color, font=face)

    label(30, 23, "山魈墙面接触与身体关键帧", 34)
    label(30, 73, "上排为留存 Minecraft 画面裁切。下排为发行体模与原服务器位移计算。", 22, DIM)
    archive = read(HERE / "archive.json")
    host = archive["runs"]["template-network-20261005-lifecycle-final"]["clients"][0]["frames"]
    poses = archive["current_rig_mounted_images"]["frames"]
    panels = (
        (host[0]["image"], "旧版同一实体 · 首次贴墙", "1127 tick，0 个挂点距墙 ≤ 0.06 格"),
        (host[1]["image"], "旧版同一实体 · 贴墙第 3 tick", "1130 tick，四个挂点距墙约 0.047 格"),
        (next(r["image"] for r in poses if r["view"] == "mounted-side"), "发行体模 · 原生侧视", "已记录 climb，档案未写贴墙纪元"),
    )
    for i, (frame, name, sub) in enumerate(panels):
        x = 30 + i*488
        draw.rounded_rectangle((x, 117, x+464, 642), radius=12, fill=NIGHT)
        with Image.open(ROOT / frame["path"]) as source:
            assert source.size == (2800, 1800)
            crop = ImageOps.contain(source.crop((1140, 495, 1800, 1410)), (442, 419))
        out.paste(crop, (x+(464-crop.width)//2, 132))
        label(x+15, 568, name, 23)
        label(x+15, 605, sub, 20, DIM)

    trace = read(HERE / "pose.json")["original_network"]["selected_trajectory"]
    samples = [r for r in trace if r["wall_epoch"] == 1095]
    label(30, 679, "持续贴墙至第 13 tick · 当前体模离线对照", 27)

    def chart(x, title, subtitle, yrange, values, legend):
        y, full_w, full_h = 734, 706, 352
        draw.rounded_rectangle((x, y, x+full_w, y+full_h), radius=12, fill=NIGHT)
        label(x+18, y+17, title, 24)
        label(x+18, y+51, subtitle, 17, DIM)
        lx, rx, ty, by = x+72, x+674, y+109, y+264
        low, high = yrange

        def coord(age, value):
            return lx + (rx-lx)*age/13, by - (by-ty)*(value-low)/(high-low)

        for v in (low, 0, high):
            if low <= v <= high:
                p = coord(0, v)[1]
                draw.line((lx, p, rx, p), fill=BORDER)
                label(x+9, p-9, f"{v:g}", 15, DIM)
        for a in (0, 3, 6, 9, 12, 13):
            p = coord(a, low)[0]
            label(p-8, by+13, str(a), 15, DIM)
        p = coord(12, low)[0]
        draw.line((p, ty, p, by), fill=(119, 116, 106))
        for color, series in zip(PLOT, values):
            points = [coord(r["wall_age"], series(r)) for r in samples]
            draw.line(points, fill=color, width=3)
            for px,py in points:
                draw.ellipse((px-3, py-3, px+3, py+3), fill=color)
        for i, (color, name) in enumerate(zip(PLOT, legend)):
            at = x+20+i*310
            draw.line((at, y+319, at+24, y+319), fill=color, width=3)
            label(at+34, y+309, name, 18, DIM)

    def shoulder(row, pose):
        return row["poses"][pose]["right_claw_contact"]["rotations_degrees"]["right_shoulder"][0]

    def foot(row, pose):
        return -row["poses"][pose]["left_foot_contact"]["contact_error_local_blocks"][2]

    chart(30, "右肩原动画 · X 旋转（度）", "抓握关节另计。竖线为 12 tick 循环边界。", (-7, 7),
          (lambda r: shoulder(r, "current_release"), lambda r: shoulder(r, "current_periodic_control")),
          ("发行时钟", "周期回绕对照"))
    chart(764, "左后脚 · 沿墙高度误差（格）", "局部 −Z。对照只替换求解目标中的踝到足底距离。", (-.10, .15),
          (lambda r: foot(r, "current_release"), lambda r: foot(r, "current_locator_offset_control")),
          ("发行版偏移", "按现有挂点复算"))
    label(30, 1106, "两条曲线横轴均为贴墙年龄（tick）。计算使用服务端样点，未包含客户端插值。", 18, DIM)
    out.save(HERE / "contact-sheet.png", optimize=True)


if __name__ == "__main__":
    main()
