"""Lay out the selected native frames without changing their source images."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from evidence import HERE, ROOT, read


PICKS = (
    ("阴阳纸轿游魂", "spirits-procession1", 33, "special-contact", "发行资源一致 · 第 24 刻挂住目标"),
    ("墓穴飞颅", "shield-details3", 8, "actual-dive-flight", "旧体块 · 同一飞颅俯冲后的位移"),
    ("赤目朱蛤", "beasts-priest2", 33, "actual-jump-flight", "旧体块 · 同一只朱蛤起跳后第 16 刻"),
    ("枯木树精", "army-details2", 33, "wake-special-contact", "旧体块 · 第 20 刻醒树展枝"),
    ("冥沙石蝎", "creature-mc-v37/native-evidence/creature-v37-mechanicals/samples.json", 43,
     "attack-contact", "V37 · 钳击第 12 刻"),
    ("碧水玄蛟幼子", "creature-mc-v37/native-evidence/creature-v37-beasts/samples.json", 21,
     "special-contact", "V37 · 缠绕剪辑第 18 刻"),
    ("穴居盲骨鱼", "creature-mc-v37/native-evidence/creature-v37-floaters/samples.json", 21,
     "special-contact", "V37 · 共鸣第 30 刻"),
    ("百目魔蜈", "creature-mc-v37/native-evidence/creature-v37-beasts/samples.json", 9,
     "special-contact", "V37 · 瞪视第 26 刻"),
    ("铜臂飞天夜叉", "creature-mc-v39/tongbi_feitian_yecha/native/samples.json", 33,
     "special-contact", "V39 · 抓取第 20 刻，目标字段为空"),
)


def main():
    source = read(HERE / "evidence.json")
    frames = source["pose_archives"] | source["later_art_sample_index"]
    tile_w, tile_h = 470, 308
    card_w, card_h = 430, 234
    screen = Image.new("RGB", (tile_w * 3 + 24, 1094), "#f4f0e8")
    draw = ImageDraw.Draw(screen)
    font = Path("/System/Library/Fonts/STHeiti Medium.ttc")
    large, regular, small = (ImageFont.truetype(str(font), s) for s in (36, 24, 17))
    draw.text((34, 23), "九只基础怪的存档原帧", font=large, fill="#202f31")
    draw.text((36, 72), "原始客户端画面。V37／V39 来自美术回执，缺对应运行清单。", font=small, fill="#526265")
    for i, (title, origin, stage, view, caption) in enumerate(PICKS):
        rows = frames[origin]["frames"]
        candidates = [r for r in rows if r["view"] == view and r.get("stage") == stage and r["image"]]
        if not candidates:
            candidates = [r for r in rows if r["view"] == view and r["image"]]
        row, = candidates
        x, y = (i % 3) * tile_w + 18, (i // 3) * tile_h + 112
        draw.rounded_rectangle((x, y, x + 454, y + 292), radius=14, fill="#fffdf7", outline="#dad6cc")
        with Image.open(ROOT / row["image"]["path"]) as native:
            image = native.convert("RGB")
            w, h = image.size
            visible = image.crop((round(w * .08), round(h * .10), round(w * .92), round(h * .92)))
            cropped = ImageOps.pad(visible, (card_w, card_h), method=Image.Resampling.LANCZOS, color="#e8ecef")
        screen.paste(cropped, (x + 12, y + 9))
        draw.text((x + 13, y + 247), title, font=regular, fill="#202f31")
        draw.text((x + 14, y + 274), caption, font=small, fill="#46595b")
    draw.text((36, 1051), "各格取不同动作与相机，截图用于查看动作身份。接触距离以离线数据及原始状态记录为准。",
              font=small, fill="#526265")
    screen.save(HERE / "native-body-contact-sheet.png")


if __name__ == "__main__":
    main()
