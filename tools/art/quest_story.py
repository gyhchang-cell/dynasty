"""Editorial quest graph. Legacy save identities are immutable, layout/order are not.

Invoked only by gen_ftbquests.build(). Recipes are guidance, NOT implicit AND gates.
All chapters are constructed and validated before any generated file is replaced.
"""
from quest_journey_help import MATERIAL_SOURCES
import copy
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from gen_curios import classifications, SLOT_NAMES

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "src/main/resources/data/dynasty"
OUT = ROOT / "modpack/config/ftbquests/quests"
DOC = ROOT / "docs/quests-remaster"
LEGACY = Path(__file__).with_name("quest_legacy_v1.json")
# Explicit IDs: adding/reordering/renaming a tutorial must not change save identity.
TUTORIAL_IDS = {
    "先读这一页 · 路线怎么走": 0x10000,
    "搭起工作台": 0x10001,
    "安置储物箱": 0x10002,
    "点亮第一晚": 0x10003,
    "烧炼矿物": 0x10004,
    "先学会挡伤害": 0x10005,
    "选择你的防具与饰品": 0x10006,
    "先准备水下生存": 0x10007,
    "返回龙庭，整理终战配装": 0x10008,
    "你来决定毕业流派": 0x10009,
    "出行准备 · 领取指南针材料": 0x1000a,
    "制作两种探险者指南针": 0x1000b,
    "先备好采矿工具": 0x10020,
    "带一桶水出门": 0x10021,
    "建立锻造工位": 0x10022,
    "把战利品安全送回": 0x10023,
    "终战的应急补给": 0x10024,
    "建立复战祭坛": 0x10025,
    "九霄行囊 · 御风": 0x10026,
}
LANG = json.loads((ROOT / "src/main/resources/assets/dynasty/lang/zh_cn.json").read_text())
SLOTS = classifications()
VANILLA = dict(zip(
    "crafting_table furnace chest white_bed torch shield oak_planks stick cobblestone copper_ingot iron_ingot gold_ingot coal paper ink_sac bamboo string sugar glistering_melon_slice ender_pearl redstone diamond leather feather flint gunpowder glass_bottle iron_nugget gold_nugget wheat water_bucket bow nether_star prismarine_shard blaze_powder slime_ball bone obsidian emerald lapis_lazuli black_dye dried_kelp netherite_ingot rotten_flesh spider_eye golden_apple apple egg honey_bottle book carrot potato beef porkchop chicken cod salmon kelp sand quartz amethyst_shard phantom_membrane experience_bottle magma_cream glowstone_dust nautilus_shell heart_of_the_sea".split(),
    "工作台 熔炉 箱子 白色床 火把 盾牌 橡木木板 木棍 圆石 铜锭 铁锭 金锭 煤炭 纸 墨囊 竹子 线 糖 闪烁的西瓜片 末影珍珠 红石粉 钻石 皮革 羽毛 燧石 火药 玻璃瓶 铁粒 金粒 小麦 水桶 弓 下界之星 海晶碎片 烈焰粉 黏液球 骨头 黑曜石 绿宝石 青金石 黑色染料 干海带 下界合金锭 腐肉 蜘蛛眼 金苹果 苹果 鸡蛋 蜂蜜瓶 书 胡萝卜 马铃薯 生牛肉 生猪排 生鸡肉 生鳕鱼 生鲑鱼 海带 沙子 下界石英 紫水晶碎片 幻翼膜 附魔之瓶 岩浆膏 荧石粉 鹦鹉螺壳 海洋之心".split()))
STRUCTURES = {"imperial_tomb":"帝陵地宫", "imperial_mausoleum":"帝王陵", "ritual_circle":"法阵遗迹",
    "temple":"神庙", "palace_ruin":"宫殿遗迹", "watchtower":"烽火台", "barracks":"兵营",
    "palace":"宫殿", "pagoda":"宝塔", "academy":"书院", "great_wall":"长城", "inn":"驿站"}
VANILLA.update({"arrow":"箭","target":"标靶","spyglass":"望远镜","leather_boots":"皮革靴子"})
VANILLA.update(dict(crossbow="弩", tripwire_hook="绊线钩", anvil="铁砧", red_mushroom="红蘑菇", bread="面包", cooked_porkchop="熟猪排", charcoal="木炭", milk_bucket="奶桶", poppy="虞美人"))
VANILLA.update({'candle':'蜡烛','soul_torch':'灵魂火把','red_dye':'红色染料','fermented_spider_eye':'发酵蛛眼','compass':'指南针'})
VANILLA.update({'iron_pickaxe':'铁镐','smithing_table':'锻造台','ender_chest':'末影箱'})


def name(target):
    if target == "#minecraft:planks": return "任意木板"
    ns, short = target.lstrip("#").split(":", 1)
    if ns == "minecraft" and short in VANILLA:
        return VANILLA[short]
    return LANG.get(f"item.{ns}.{short}", LANG.get(f"block.{ns}.{short}",
        LANG.get(f"entity.{ns}.{short}", target)))


def strings(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "minecraft:item":
            yield obj.get("name", "")
        for value in obj.values():
            yield from strings(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from strings(value)


def ingredient(entry):
    if isinstance(entry, list):
        return " / ".join(ingredient(e) for e in entry)
    return entry.get("item", "#" + entry.get("tag", "unknown"))


def recipe_index():
    result = defaultdict(list)
    paths = list((DATA / "recipes").rglob("*.json"))
    for namespace in ("naturescompass", "explorerscompass"):
        paths.extend((DATA.parent / namespace / "recipes").glob("*.json"))
    for path in sorted(paths):
        data = json.loads(path.read_text())
        output = data.get("result")
        # Item-only pages describe the plain stack. A named infusion or potion
        # sharing its registry ID has its own recipe and material guidance.
        if isinstance(output, dict) and output.get("nbt"):
            continue
        target = output.get("item") if isinstance(output, dict) else output
        if not target:
            continue
        entries = data.get("ingredients", [])
        if "pattern" in data:
            entries = [data["key"][char] for row in data["pattern"] for char in row if char != " "]
        if "ingredient" in data:
            entries = [data["ingredient"]]
        if data["type"] == "minecraft:smithing_transform":
            entries = [data[part] for part in ("template", "base", "addition")]
        recipe_id = path.relative_to(DATA / "recipes").with_suffix("").as_posix() if path.is_relative_to(DATA / "recipes") else path.stem
        result[target].append({"id": recipe_id, "type": data["type"],
            "ingredients": dict(Counter(ingredient(e) for e in entries)),
            "output": output.get("count", 1) if isinstance(output, dict) else 1})
    return result


def loot_index():
    result = defaultdict(list)
    for path in sorted((DATA / "loot_tables").rglob("*.json")):
        kind = path.parent.name
        location = (name("dynasty:" + path.stem) if kind in ("entities", "blocks")
                    else STRUCTURES.get(path.stem, path.stem))
        for item in set(strings(json.loads(path.read_text()))):
            result[item].append((kind, location))
    # Some first-kill tokens are event drops, not JSON loot entries. Keep their
    # source auditable against the actual switch rather than inventing recipes.
    event = (ROOT / "src/main/java/com/dynasty/DynastyBossDrops.java").read_text()
    for entity, body in re.findall(r'case "([a-z_]+)" -> (.*?)(?=\n\s*case |\n\s*default)', event, re.S):
        for constant in re.findall(r'drop\(event, Dynasty\w+\.([A-Z_]+),', body):
            result["dynasty:"+constant.lower()].append(("entities",name("dynasty:"+entity)))
    return result


# Text below is hand-authored from local behavior, recipes, loot and biome modifiers.
HINTS = {
 "mu_mao":"先用木矛防身，再把同一把矛逐步升成石戈、铜刀和锻铁长剑。每做出一把，等当前页点亮再用它升级。",
 "jade":"铁镐开采主世界地下玉矿；先留一部分玉做饰品，再把多余的九块玉压成玉石块。",
 "cinnabar":MATERIAL_SOURCES["cinnabar"],
 "bamboo_slip":"去丛林找竹子，线可由蜘蛛掉落。竹简用于兵器图纸，不是一次性的任务交付品。",
 "blueprint":"青铜期装备的关键材料。提前备好纸、徽墨和竹简；先做一张，再按选定装备路线补数量。",
 "bronze_ingot":"工作台无序合成：铜锭×3 + 铁锭×1 → 青铜锭×4。",
 "sword_bronze":"在工作台用上一章的锻铁长剑升级。青铜剑要三块青铜锭，一次普通合金配方可做四块。若还要练镇岳刀或流云剑，给那条路线另备一把锻铁长剑。",
 "jade_pendant":"放入 Curios 的项链槽或万能槽才生效；放背包不生效。需要的丝绸可以查它的配方，不要求先刷某个 Boss。",
 "exam_paper":"纸 + 墨囊，一次合成一份。拿在手中右键，选择答案；答对才会完成下一项科举里程碑。",
 "tiger_tally":"右键打开调兵界面，选择阵型与人数并实际召出部队。兵力条件看界面提示；潜行右键只是威慑，不算列阵。不要攻击自己的军队。",
 "return_talisman":"用符纸 + 末影珍珠制作；右键消耗一张，回主世界出生点附近的安全落脚位置，并清除负面效果。不是回床。出发前至少备两张。",
 "dragon_crystal":"主世界 Y=-60 至 -5 的深层有龙晶矿，先用铁镐采集。任务检测龙晶，不要求精准采集矿石；帝陵宝箱和部分 Boss 也可能掉落。",
 "dragon_crystal_ore":"这是可选矿石样本收藏，普通挖掘掉龙晶；要矿石本体需精准采集。不会阻塞主线。",
 "jade_portal":"合成一次得到两座门。放下第一座并右键前往天朝；把第二座带过去，在安全位置放下作为回程门。对面不会自动生成门。",
 "underworld_portal":"一次合成两座，右键方块往返地府。带第二座门、归乡符、照明和搭路方块，先建立安全据点再探索。",
 "cloud_portal":"凤凰羽来自凤凰的掉落。一次得到两座门，带好回程物品与缓降手段，九霄的高差比地面更危险。",
 "dragon_gate":"第一次去龙宫，先在帝陵搜宝箱，或去天朝碧海云海猎凤凰，凑齐两片龙鳞。带上回程门和水下呼吸药水再入海。",
 "dragon_emperor_seal":"这是龙帝的战利品，也用于祭坛复战和高阶装备。优先留一枚，不要全投入合成。",
 "emperor_bone":"来自不死始皇、龙帝的掉落。用于下一步玄天玉和终盘兵甲；不是普通骷髅的骨头。旧任务检测两块，数量不足可用已有信物在祭坛复战。制作下一步玄天玉前先让这项完成检测。",
 "ritual_altar":"祭坛周围 3×3 环内摆四块玉石块，手持对应 Boss 信物右键召唤。信物先靠首次讨伐获得，不能把祭坛当免费初见入口。",
 "sunbow":"非合成获取：在白天亲自击败凤凰，机缘系统会授予一把射日弓，每位玩家只授予一次。保留它，后羿弓配方需要用到。",
 "gilded_mace":"非合成获取：官阶达到第12阶（尚书）后具有受赐资格，每人一次。用 /dynasty stats 查看官阶。当前版本可能漏发；达到官阶后可以先做其他支线。",
 "supreme_sword":"官至丞相（第17阶）有一次受赐资格。也可在锻造台放入图纸、屠龙刀和龙帝玉玺，取出尚方宝剑。要留用屠龙刀，就另备一把作为锻造底材。",
 "seven_star_saber":"七星宝刀有两条路线。在锻造台放入图纸、龙晶剑和玉，即可升级。也可以在叛将、宦官首脑、不死始皇、九霄天将、龙王、龙帝中亲自击败五种，取得一次受赐资格。",
}
ADV = {
 "exam_passed":"手持科举试卷右键开考，在倒计时结束前从三个答案中选一个。答对一题即中第。答错会显示正确答案；答错或超时后，再次右键同一份试卷即可重考。",
 "army_led":"手持虎符右键，在调兵界面成功召集部队；只打开界面不算完成。",
 "entered_celestial":"留在天朝，先安置回程门。服务器每200个游戏刻核对一次入境，正常速度下最多约10秒可获得入境进度。",
 "entered_underworld":"抵达地府后，留在当地照亮落脚处，等入境进度出现再返程。服务器每200个游戏刻核对一次。",
 "entered_jiuxiao":"抵达九霄后先站稳、放好回程门。入境进度随服务器巡查确认，正常速度下最多约10秒。",
 "entered_dragon_palace":"抵达后先确认水下呼吸，在安全处等待入境进度，正常速度下最多约10秒。在龙宫找到空闲的黄老汉，站到他身边，松开潜行键右键交易，也能记录到访。",
 "slay_emperor":"亲自击败不死始皇后由战斗事件授予成就。",
 "slay_dragon_emperor":"亲自击败龙帝后由战斗事件授予成就。",
 "slay_sky_general":"亲自打出最后一击可取得「天将伏诛」。若士兵已打赢军阵，留好拿到的天将令，再去九霄仙岛亲自讨伐天将。",
 "slay_dragon_king":"亲自击败东海龙王后由战斗事件授予成就。",
 "qilin_friend":"拿蟠桃与麒麟互动；这是友善路线，不要求杀麒麟。",
 "met_minister":"找到大臣并右键交谈。",
 "rebellion_calmed":"叛乱值降至 20 或以下时自动检查；这不是击杀数量任务。",
}
for rank, value in {"official":1,"scholar":3,"hanlin":10,"minister":12,"grand_secretary":13,
                     "chancellor":17,"prince_regent":18,"son_of_heaven":19}.items():
    ADV["rank_" + rank] = f"官阶达到第 {value} 阶时自动检查；通过战斗、科举和探索积累功名，用 /dynasty stats 查看差多少。"
BOSS = {
 "rebel_general":"主世界稀有自然生成，也可留意兵营一带。备好整套防具与恢复品；看到冲锋预警向侧面让开，先清附近叛军。",
 "eunuch_mastermind":"进入天朝·龙庭后寻找自然生成的宦官首脑，不要在主世界宫殿等待。先清刺客等援兵，中了负面状态及时脱离，别在狭窄地形硬扛。",
 "undead_first_emperor":"探索帝陵，或在地府寻找自然生成的不死始皇。带恢复品，避开地面预警，留出能后撤的空间。",
 "nine_heaven_general":"在九霄天界寻找自然生成的天将。落雷前先移动，清理援兵后再输出，不要被击落云台。",
 "dragon_king":"在东海龙宫寻找龙王。先保障水下呼吸，再处理潮汐位移与援兵；不要为了追伤害耗尽氧气。",
 "dragon_emperor":"在天朝·龙庭寻找龙帝。先准备当前能做的高阶防具和饰品，避开龙焰与地面预警；护盾阶段先打破防，再利用输出窗口。",
}

# Routes for the older kill counters. Each biome is in the named dimension's
# generator and lists the target in its spawn table. Nian uses a festival event.
HUNT_ROUTES = {
    "assassin": "主世界可遇到普通刺客。天工山城的墨家绝影刺客另算。",
    "archer": "在主世界寻找野外弓兵。募兵台购买的部队用于军阵。",
    "rebel_soldier": "进入地府，用自然指南针找幽冥荒原或忘川河畔，寻找叛军。",
    "soul_soldier": "进入地府，用自然指南针找忘川河畔，寻找冥卒。",
    "terracotta_warrior": "进入天朝·龙庭，用自然指南针找天朝平原，寻找兵马俑战士。",
    "nine_tailed_fox": "进入天朝·龙庭，用自然指南针找玉林，寻找九尾狐。",
    "phoenix": "进入天朝·龙庭，用自然指南针找碧海云海，寻找凤凰。",
    "merfolk": "进入东海龙宫，用自然指南针找深渊或龙宫正殿，寻找鲛人。",
    "thunder_envoy": "进入九霄天界，用自然指南针找云海或九霄仙岛，寻找雷使。",
    "qilin": "天朝平原可遇到麒麟。想完成「祥瑞麒麟」时，手持蟠桃右键喂食即可。",
    "nian_beast": "服务器日期 2月1日至20日是春节。节日触发时年兽可在玩家身旁出现，手持节令灯右键也能开启当日节日。",
}


def build_source_book():
    legacy = json.loads(LEGACY.read_text())
    recipes, loot = recipe_index(), loot_index()
    original = [q for c in legacy for q in c["quests"]]
    by_key = {(q["kind"], q["target"], q["count"]): q for q in original}
    used, chapters = set(), []
    milestones = json.loads((DATA / "curios_progression.json").read_text())
    milestone_ids = {v["quest_id"] for v in milestones.values()}

    def take(short, purpose, how=None, kind="item", count=None):
        matches = [q for (k,t,n),q in by_key.items() if k == kind and t == "dynasty:"+short and (count is None or n == count)]
        if len(matches) != 1:
            raise ValueError((short, kind, count, len(matches)))
        q = copy.deepcopy(matches[0])
        if q["id"] in used:
            raise ValueError("Quest reused: " + short)
        used.add(q["id"])
        q.update(purpose=purpose, how=how, deps=[], role="main")
        return q

    def new(title, purpose, how, item=None, count=1):
        i = TUTORIAL_IDS[title]
        kind = "item" if item else "checkmark"
        task = (f'{{ id: "2{i:015x}", type: "item", item: {{ id: "{item}", Count: 1b }}, count: {count}L }}'
                if item else f'{{ id: "2{i:015x}", type: "checkmark" }}')
        return {"id":f"1{i:015x}","title":title,"icon":f'{{ id: "{item or "dynasty:dynasty_manual"}" }}',
            "kind":kind,"target":item or "guide", "count":count,"tasks":"["+task+"]","rewards":"[]",
            "purpose":purpose,"how":how,"deps":[],"role":"main"}

    def chapter(title, goal, quests):
        ci = len(chapters)
        # One explicit spine, not a graph of every recipe ingredient / alternative.
        previous = chapters[-1]["quests"][-1]["id"] if chapters else None
        for index,q in enumerate(quests):
            q["deps"] = [previous] if previous else []
            previous = q["id"]
            q["display_title"] = f"{index+1:02d} · {q['title']}"
        chapters.append({"file":f"dynasty_story_{ci+1:02d}", "id":f"4{0x100+ci:015x}", "title":title,
            "goal":goal,"group":1,"quests":quests,"main":True})

    chapter("01 · 安家与第一把兵器", "终点：有安全据点，做出铁剑；不要第一天就挑战王朝 Boss。", [
        new("先读这一页 · 路线怎么走", "不用面对几百个任务猜下一步。先只看『主线旅程』。",
            "按编号和连线推进；六边形为永久加槽里程碑。支线/图鉴随时查，不需要收齐。阅读页手动勾选且没有奖励，其余任务按实际行为检测。老玩家已完成节点保留，不必重领。"),
        new("搭起工作台", "先拥有 3×3 合成空间。", "砍树做四块木板，在背包合成格摆成 2×2。", "minecraft:crafting_table"),
        new("安置储物箱", "先把备用材料存好，再出门冒险。", "八块木板在工作台围成一圈。任务只检测持有；放到据点、记录坐标。", "minecraft:chest"),
        new("点亮第一晚", "照明和退路比第一把神兵重要。", "木棍加煤炭或木炭做火把；造一个封闭小屋，条件允许就做床设置重生点。", "minecraft:torch", 8),
        new("烧炼矿物", "铜锭和铁锭是接下来升级的基础。", "八块圆石围成一圈做熔炉；用燃料烧炼粗铜、粗铁。先留一把镐的材料。", "minecraft:furnace"),
        new('先备好采矿工具','玉矿和深层龙晶需要合适的镐，先准备再下矿。','三块铁锭加两根木棍制作铁镐；采掘时给自己留照明和回程台阶。','minecraft:iron_pickaxe'),
        new('带一桶水出门','一件工具兼顾灭火、下矿落差和返程搭路。','三块铁锭做桶，对水源右键装满；水桶不能代替护甲，也不是所有维度都能放水。','minecraft:water_bucket'),
        take("mu_mao", "认识第一把王朝武器。"),
        take("shi_ge", "学会把旧武器作为下一把的材料。"),
        take("tong_dao", "用已经烧好的铜锭继续升级。"),
        take("tie_jian", "完成本章基础兵器路线；还不适合裸装打 Boss。"),
        new("先学会挡伤害", "拥有攻击手段后，再补防御和食物。", "六块木板加铁锭做盾，放副手使用。盾不是万能防御，Boss 大招仍要躲。下一章准备图纸和王朝装备。", "minecraft:shield"),
    ])
    supplies = new("出行准备 · 领取指南针材料", "先准备导航工具，避免漫无目的找建筑和 Boss。",
        "在背包准备四块圆石，完成后点击奖励领取两个原版指南针；再砍四块原木，下一步分别合成两种罗盘。奖励每人仅领取一次，不收走圆石。", "minecraft:cobblestone", 4)
    supplies["rewards"] = '[{ id: "3000000001000a01", type: "item", item: { id: "minecraft:compass", Count: 2b }, team_reward: false }]'
    compasses = new("制作两种探险者指南针", "一件寻找生物群系，一件寻找建筑；两种工具各司其职。",
        "先领取上一任务的两个原版指南针。工作台中心放指南针，上下左右放原木，四角留空，合成自然指南针；把原木换成圆石，合成探险者指南针。两件都放在背包即可完成，不收走物品。手持右键打开搜索；自然指南针找群系，探险者指南针找建筑。先进入目标所在维度再搜索。找到群系不等于直接找到 Boss，具体位置与召唤方式查看 Boss 图鉴。", "naturescompass:naturescompass")
    compasses["tasks"] = compasses["tasks"][:-1] + ', { id: "200000000001000c", type: "item", item: { id: "explorerscompass:explorerscompass", Count: 1b }, count: 1L }]'
    chapter("02 · 罗盘、工坊与配装", "终点：制作两种导航罗盘、青铜期装备，并知道饰品在哪里佩戴。", [
        supplies,
        compasses,
        take("bronze_ingot", "先解决青铜材料来源。"),
        take("cinnabar", "朱砂串起徽墨、图纸与符箓。先探索遗迹取得。"),
        take("bamboo_slip", "准备图纸的竹简底材。"),
        take("ink_stick", "把煤炭和朱砂制成徽墨，补齐图纸材料。"),
        take("blueprint", "真正进入装备升级阶段。"),
        take('refined_steel','精钢是后续流派兵器和新饰品的共用材料；先建立稳定供给。'),
        new('建立锻造工位','以后进化已经练过的武器，在这里保留等级和历练。','两块铁锭和四块木板制作锻造台。进化时依次放图纸、旧兵器和材料；具体组合看山河录的流派页。这里只检测持有锻造台。','minecraft:smithing_table'),
        take("sword_bronze", "把本章准备的材料用在一把真实武器上。"),
        take("jade", "准备玉器与未来传送门的共用材料。"),
        new("选择你的防具与饰品", "这里开始自由配装，不强迫收齐所有套装。",
            "打开『装备与配方』，选当前材料能做的一套防具；饰品优先补生存。Curios 中分类佩戴，背包内不生效。推荐查玉佩、护心镜的节点。这是阅读确认，不检测穿戴；确认后进入科举和平叛。"),
    ])
    chapter("03 · 入仕与平叛", "终点：答对科举、首次击败叛将，领取两个永久万能槽。", [
        take("exam_paper", "先制作实际用于答题的试卷。"),
        take("exam_passed", "答对一次，解锁第一项永久槽位里程碑。", kind="advancement"),
        take("tiger_tally", "战斗前先了解友军支援。"),
        take("army_led", "真正召集一次部队，认识军队操作。", kind="advancement"),
        take('healing_salve','首战之前备好紧急治疗；不要等残血才查配方。','背包持有一份即可登记。受伤时按住右键约1.2秒，消耗金创药一份，获得瞬间治疗II。'),
        take("rebel_general", "首次 Boss 挑战；成功后获得第二个永久万能槽。", kind="kill", count=1),
        take("rebel_head", "确认收起首战信物，以后可用于武器或复战。"),
    ])
    chapter("04 · 做好回程，再入天朝", "终点：建立天朝往返路线，领取第三个永久万能槽，再取得内廷令牌。", [
        take("talisman_paper", "先制作跨维度旅行的保底回程材料。"),
        take("return_talisman", "必须先有回程办法，再进入陌生维度。"),
        take('pill_longevity','回程之外再备一种持续恢复，补足长距离探索的续航。','先把长生丹放进背包登记。需要回血时按住右键约1.2秒，吃下一颗后获得30秒生命恢复II。'),
        take("dragon_crystal", "先在主世界获得门的核心材料，避免误以为必须先进入天朝。"),
        take("jade_portal", "准备两座门，一座留家里，一座带到对面。"),
        take("celestial_dynasty", "放置传送门并右键，实际到达新世界。", "抵达天朝后，在落脚处放下第二座天朝传送门，记下坐标。用这座门可返回主世界相同横向坐标附近。", kind="dimension"),
        take("entered_celestial", "入境里程碑：获得第三个永久万能槽。", kind="advancement"),
        take("eunuch_mastermind", "入境后才挑战这里的宦官首脑，取得内廷令牌。", kind="kill", count=1),
        take("eunuch_token", "保留这份战利品，兵器路线中的龙晶剑等会用到。"),
    ])
    chapter("05 · 幽冥帝陵", "终点：击败不死始皇，取得帝骸骨和第四个永久万能槽。", [
        take("underworld_portal", "把天朝旅行经验用到第二个维度。"),
        take("underworld", "进入地府，先建立可撤退的据点。", "在主世界放下地府传送门并右键。把第二座带到地府，在落脚处放好做返程门，记下坐标，再出发寻找不死始皇。", kind="dimension"),
        take("entered_underworld", "记录已经抵达地府。", kind="advancement"),
        take("undead_first_emperor", "拿到帝骸骨，推进高阶装备路线。", kind="kill", count=1),
        take("slay_emperor", "斩帝里程碑：领取第四个永久万能槽。", kind="advancement"),
        take("emperor_bone", "战后先确认战利品数量，不要漏捡关键材料。"),
        new('建立复战祭坛','学会用首杀信物复战，之后有目标地补充升级材料。','四块玉石块和龙晶合成法阵·祭坛，也可从遗迹取得。周围同高度八格中至少摆四块玉石块；使用对应Boss信物召唤，会消耗信物。先把帝骸骨留给兵器进化；本任务不要求再次击杀Boss。','dynasty:ritual_altar'),
        take("xuantian_jade", "用已有材料制作玄天玉，为更高阶装备做准备。"),
    ])
    chapter("06 · 九霄试炼", "终点：取得天将令；先改善配装，再挑战高空 Boss。", [
        take("cloud_portal", "准备登天入口和回程入口。"),
        new('九霄行囊 · 御风','登高前准备缓降和机动手段，遇险先拉开距离。','符纸、两根羽毛和丝绸合成御风符。离开坐骑和己方部队后右键用一张，罡风会伤害并击飞周围生物。缓降、速度III和跳跃提升II持续45秒，到期前回到安全平台。','dynasty:wind_talisman'),
        take("jiuxiao", "抵达九霄，先确认站脚点和撤离方向。", "右键九霄传送门进入；准备缓降、搭路方块与归乡符，别直接跳入云海。", kind="dimension"),
        take("entered_jiuxiao", "记录登临九霄。", kind="advancement"),
        take("nine_heaven_general", "检验自己的走位与配装，不是堆击杀数量。", kind="kill", count=1),
        take("slay_sky_general", "确认首次天将讨伐成就。", kind="advancement"),
        take("sky_token", "保存天将信物，可在祭坛复战或制作相关装备。"),
    ])
    chapter("07 · 东海定波", "终点：击败龙王，领取第五个永久万能槽。", [
        new("先准备水下生存", "龙宫之前先解决呼吸问题，不把缺氧当难度。",
            "准备水下呼吸药水，或你已经获取且实际佩戴生效的水下饰品；再检查护甲、食物和两张归乡符。阅读确认不代表游戏已经替你检查装备。"),
        take("dragon_gate", "准备龙宫的双向入口。"),
        take("dragon_palace", "亲自进入龙宫，先设立安全回程点。", "放置龙宫传送门并右键。确认氧气与水下呼吸效果仍有效，别直接下潜追怪。", kind="dimension"),
        take("entered_dragon_palace", "记录龙宫探索。", kind="advancement"),
        new('把战利品安全送回','远征越来越长，为稀有材料准备跨维度的个人仓库。','八块黑曜石围住末影之眼制作末影箱；主世界和龙宫中的末影箱共用你的物品。没有精准采集时拆箱不会掉箱子，请在两端各放一只。任务只检测持有。','minecraft:ender_chest'),
        take("dragon_king", "清楚自己的续航后再挑战龙王。", kind="kill", count=1),
        take("slay_dragon_king", "完成第五项里程碑：开局一格加五格，共六个万能槽。", kind="advancement"),
        take("sea_token", "拿走龙宫玉印，完成这一条探索线路。"),
    ])
    chapter("08 · 问鼎与毕业路线", "终点：击败龙帝；毕业装备按自己的流派选择，不要求全收集。", [
        new("返回龙庭，整理终战配装", "用前几章的战利品改善装备，再打龙帝。",
            "回到天朝·龙庭。检查一整套防具、实际佩戴的饰品和恢复品；查兵器谱选择自己能做的进阶武器。任务书不会要求先做必须用龙帝掉落才能合成的毕业装备。"),
        new('终战的应急补给','准备吸收生命与恢复，给自己留一次撤退机会。','八块金锭围住苹果制作金苹果；受伤前吃下获得吸收与短时再生。它不能硬扛龙帝的大招，仍要离开预警区。','minecraft:golden_apple'),
        take("dragon_emperor", "完成旅程最终讨伐。", kind="kill", count=1),
        take("slay_dragon_emperor", "记录龙帝首杀；不是要求重复再杀一次。", kind="advancement"),
        take("dragon_emperor_seal", "把终战战利品带回，开启自己的毕业配装。"),
        new("你来决定毕业流派", "主线到此收束，后续是自己的目标。",
            "近战查天子剑、青龙偃月刀；远程查后羿弓。按真实配方逐级制作，选一条就好。还可继续官阶、建设、饰品搭配和祭坛复战。它们是可选玩法，不是通关欠下的清单。"),
    ])

    # Remaining legacy quests stay addressable and keep every task/reward ID.
    # Accessories are grouped by actual Curios slots rather than a wall of 169 icons.
    catalog_titles = {"dynasty_c1":"材料与入门补充", "dynasty_c2":"百工、营造与进阶材料", "dynasty_c3":"兵器路线 · 按需选一条",
        "dynasty_c4":"护甲图鉴 · 选择一套", "dynasty_c5":"官阶与朝堂", "dynasty_c6":"军旅再挑战",
        "dynasty_c7":"天朝战利品与配装", "dynasty_c8":"幽冥战利品与配装", "dynasty_c9":"灵兽与游历",
        "dynasty_c12":"九霄战利品与配装", "dynasty_c13":"龙宫战利品与配装"}
    accessories = defaultdict(list)
    retired = []
    for c in legacy:
        rows = []
        for base in c["quests"]:
            if base["id"] in used:
                continue
            q = copy.deepcopy(base)
            q.update(deps=[],role="optional",purpose="可选补充；不要求完成本页来解锁主线。",how=None)
            short = q["target"].split(":")[-1]
            if q["kind"] == "kill" and short in {"royal_guard","imperial_soldier","jade_guard"}:
                q.update(role="legacy",purpose="旧版进度存档，不是当前推荐目标。",how="旧版曾要求击杀守军；现在保留记录与原奖励以兼容旧档，不再把它放入推荐路线。不要为了推进主线攻击友军。")
                retired.append(q)
            elif q["kind"] == "item" and short in SLOTS:
                accessories[SLOTS[short]].append(q)
            else:
                rows.append(q)
        if rows:
            chapters.append({"file":c["file"],"id":c["id"],"title":catalog_titles.get(c["file"],"补充图鉴"),
                "goal":"自由查询，无需清空；物品任务不消耗物品。制作材料见节点内配方，不作为隐形门槛。",
                "group":3 if c["file"] in {"dynasty_c3","dynasty_c4","dynasty_c2","dynasty_c1"} else 2,"quests":rows,"main":False})
    for i,(slot,slot_name) in enumerate(SLOT_NAMES.items()):
        rows = accessories[slot]
        # Preserve c10 identity for the first slot; other categories are new chapters.
        chapters.append({"file":"dynasty_c10" if i==0 else "dynasty_accessory_"+slot,
            "id":next(c["id"] for c in legacy if c["file"]=="dynasty_c10") if i==0 else f"4{0x200+i:015x}",
            "title":"饰品 · "+slot_name,"goal":"佩戴位置清楚，按需求挑选；分类槽或万能槽均可，放背包不生效。",
            "group":4,"quests":rows,"main":False})
    chapters.append({"file":"dynasty_legacy","id":"4000000000000300","title":"旧版记录 · 非推荐路线",
        "goal":"仅兼容旧存档，不连接主线，不建议为清任务攻击守军。","group":5,"quests":retired,"main":False})

    allquests = [q for c in chapters for q in c["quests"]]
    where = {q["target"]:c["title"] for c in chapters for q in c["quests"] if q["kind"]=="item"}
    for ci,c in enumerate(chapters):
        c["order"] = ci
        rows = c["quests"]
        columns = 5 if c["main"] else min(10, max(4, math.ceil(math.sqrt(len(rows)))))
        rowcount = math.ceil(len(rows)/columns)
        for index,q in enumerate(rows):
            row,col = divmod(index,columns)
            # Main uses a two/three-row serpentine, keeping arrows local.
            if c["main"] and row % 2:
                col = columns-1-col
            q["x"] = (col-(columns-1)/2)*1.8
            q["y"] = (row-(rowcount-1)/2)*2.4
            short = q["target"].split(":")[-1]
            q["shape"] = "hexagon" if q["id"] in milestone_ids else "square" if q["kind"]=="checkmark" else "circle"
            q["subtitle"] = "永久 +1 万能饰品槽" if q["id"] in milestone_ids else "主线 · 按连线前进" if c["main"] else "可选 · 不阻塞主线"
            desc = ["&6&l为什么做&r",q["purpose"],"","&e&l现在怎么做&r"]
            if q["how"]:
                desc.append(q["how"])
            elif q["kind"]=="item":
                desc.append(f"获得{name(q['target'])} ×{q['count']}，放在背包等待检测。")
                if short in HINTS:
                    desc.append(HINTS[short])
                if short == "fire_talisman":
                    desc.append("先把火符放进背包登记。对准26格内的地面或墙面右键，用掉一张，在落点周围4.5格内造成伤害并点燃生物8秒。避开村民、坐骑和己方士兵。")
                if short == "thunder_talisman":
                    desc.append("瞄准28格内的方块右键，用掉一张。三道闪电标出落点，周围5格内结算一次范围伤害，并使生物缓慢、虚弱。")
            elif q["kind"]=="kill":
                route = BOSS.get(short) or HUNT_ROUTES.get(short)
                if route:
                    desc.append(route)
            elif q["kind"]=="advancement":
                desc.append(ADV.get(short,"这是旧版成就补充记录。以游戏进度界面中的实际条件为准；该补充节点不阻塞主线。"))
            if q["kind"]=="item":
                rs = recipes.get(q["target"],[])
                q["recipe_ids"] = [r["id"] for r in rs]
                if rs:
                    desc.extend(["","&b&l材料与制作&r"])
                    for r in rs:
                        parts = [f"{name(k) if ' / ' not in k else ' 或 '.join(name(v) for v in k.split(' / '))}×{v}" for k,v in r["ingredients"].items()]
                        method = "烧炼" if r["type"].endswith(("smelting","blasting","smoking")) else "合成"
                        desc.append(f"{method}：{' + '.join(parts)} → {name(q['target'])}×{r['output']}。")
                    desc.append("点击本页任务栏里的物品图标，直接打开 JEI 合成界面。多条配方任选一种；也可悬停按 R 看配方、按 U 看用途。标签材料以配方界面为准。")
                    refs = sorted({where[k] for r in rs for k in r["ingredients"] if k in where and where[k]!=c["title"]})
                    if refs:
                        desc.append("材料任务可查："+"；".join(refs)+"。这些是导航，不是额外锁定条件。")
                sources = loot.get(q["target"],[])
                if sources:
                    desc.extend(["","&a&l掉落与探索&r"])
                    for kind,loc in sources:
                        desc.append(("可能掉落：" if kind=="entities" else "探索宝箱：" if kind=="chests" else "方块掉落表：")+loc+"（留意概率与工具条件）。")
                if not rs and not sources and short not in HINTS and not q["target"].startswith("minecraft:"):
                    q["unverified_source"] = True
                    desc.append("暂未从数据配方/掉落表核实生存来源；此项仅留作收藏记录，不作为主线要求。")
                if short in SLOTS:
                    desc.extend(["","&d&l佩戴方法&r",f"{SLOT_NAMES[SLOTS[short]]}槽或万能饰品槽；必须实际佩戴，背包/副手不生效。",
                                 "先看物品提示中的效果，再按生存、输出或探索需求搭配；不要求把同类饰品全做出来。"])
                desc.append("&8仅检测物品，不会收走；升级会消耗旧装备，先让该任务完成检测再合成下一件。")
            if q["id"] in milestone_ids:
                desc.extend(["","&6&l里程碑奖励&r","永久 +1 万能饰品槽。原任务与奖励 ID 保留，旧档已领取不会重复增加。"])
            if c["main"]:
                nxt = rows[index+1]["title"] if index+1<len(rows) else chapters[ci+1]["title"] if ci<7 else "自由选择毕业装备、营造或复战"
                desc.extend(["","&a&l完成后去哪&r", "下一步："+nxt+"。"])
            else:
                desc.extend(["","&a&l完成后去哪&r","回到『主线旅程』继续未完成节点，或留在此页选择真正需要的装备。无需清空本页。"])
            q["description"] = desc
    from boss_quest_guides import add_guides
    from quest_story_branches import add_branches
    add_branches(chapters,recipes,name)
    add_guides(chapters)
    from quest_routes import add_routes, add_home, load_contracts
    from quest_atlas import add_catalog_navigation, decorate
    add_routes(chapters, recipes, name, load_contracts())
    from quest_boss_ascent import add_boss_ascent
    add_boss_ascent(chapters, recipes, name)
    from quest_world_mainline import add_world_mainline
    add_world_mainline(chapters)
    add_home(chapters)
    add_catalog_navigation(chapters, SLOTS)
    decorate(chapters)
    # Preserve the optional infusion task when regenerating the quest book.
    infusion = {'id': '10000000000F1001',
     'title': '炼物入器 · 可选工艺',
     'icon': '{ id: "dynasty:infusion_table" }',
     'kind': 'advancement',
     'target': 'dynasty:first_infusion',
     'count': 1,
     'tasks': '[{ id: "20000000000F1001", type: "advancement", advancement: "dynasty:first_infusion", '
              'criterion: "" }]',
     'rewards': '[]',
     'purpose': '给已有特殊材料增加装备用途，保留其原功能。',
     'how': '获得玉后，使用炼入台；2份材料和3级经验炼入一次。',
     'deps': [],
     'role': 'side',
     'display_title': '炼物入器 · 可选工艺',
     'x': 3.0,
     'y': -5.8,
     'shape': 'square',
     'subtitle': '可选 · 装备深化',
     'description': ['获得玉后，使用炼入台。2份材料和3级经验；三处炼入位，装备容量3至5。点击纹章可替换或移除；移除消耗1级经验。材料不再通用修复耐久。']}
    next(c for c in chapters if c["file"] == "dynasty_home")["quests"].append(infusion)
    from quest_cod4 import add_cod4
    add_cod4(chapters)
    from quest_cod6 import apply
    apply(chapters)
    from quest_snbt import normalize_legacy_xp_rewards
    for chapter in chapters:
        for quest in chapter["quests"]:
            quest["rewards"] = normalize_legacy_xp_rewards(quest["rewards"])
    from quest_presentation import apply_presentation
    apply_presentation(chapters)
    validate(chapters, original)
    return chapters


def build_book():
    from quest_journey import apply
    return apply(build_source_book())


def validate(chapters, original=None):
    from boss_quest_guides import validate_links
    validate_links(chapters)
    original = original if original is not None else [q for c in json.loads(LEGACY.read_text()) for q in c["quests"]]
    allq = [q for c in chapters for q in c["quests"]]
    byid = {q["id"]:q for q in allq}
    assert len(byid)==len(allq), "Duplicate quest ID"
    for old in original:
        q = byid[old["id"]]
        from quest_cod6 import expected_tasks
        from quest_snbt import normalize_legacy_xp_rewards
        assert q["tasks"]==expected_tasks(old) and q["rewards"]==normalize_legacy_xp_rewards(old["rewards"]), "Save contract changed: "+old["id"]
    main = [q for c in chapters if c["main"] for q in c["quests"] if q['role']=='main']
    mainids = {q["id"] for q in main}
    assert not main[0]["deps"], "No accessible root"
    for i,q in enumerate(main):
        assert q["deps"]==([] if i==0 else [main[i-1]["id"]]), "Broken main spine"
        assert not q.get("unverified_source"), "Unobtainable main target: "+q["target"]
        assert all(d in mainids for d in q["deps"]), "Catalog gates main quest"
        assert not (q["kind"]=="kill" and q["target"] in {"dynasty:royal_guard","dynasty:imperial_soldier","dynasty:jade_guard"}), "Friendly kill gate"
    for q in allq:
        assert all(d in byid for d in q["deps"]), "Dangling dependency"
        if q["role"] not in {"main", "build", "chapter_branch", "exploration_branch", "cod4_branch"}:
            assert not q["deps"], "Optional content is gated"
        if q["role"] == "cod4_branch":
            assert all(byid[d]["role"] in {"main", "cod4_branch"} for d in q["deps"]), "Cod4 branch depends on an unrelated catalog"
        if q["role"] == "exploration_branch":
            chapter=next(c for c in chapters if q in c['quests'])
            assert chapter['main'] and all(d in {n['id'] for n in chapter['quests']} for d in q['deps']), "Exploration must stay in its own chapter"
        if q["role"] == "build":
            assert all((byid[d].get("route")==q["route"] and byid[d]["role"]=="build") or
                       (q.get('route')=='boss_ascent' and d==q.get('world_story_gate') and
                        byid[d]['role']=='main' and byid[d]['target']=='dynasty:story_visit_longque_sanctuary')
                       for d in q["deps"]), "Build gates another route"
        if q["kind"]=="checkmark":
            assert q["rewards"]=="[]", "Reading page must not farm rewards"
    identities = [c["id"] for c in chapters] + list(byid)
    identities += [link["id"] for c in chapters for link in c.get("quest_links",[])]
    identities += [i for q in allq for i in re.findall(r'\{ id: "([0-9a-f]{16})", type:',q["tasks"]+q["rewards"])]
    assert len(identities)==len(set(identities)), "Duplicate object IDs"
    assert all(0<int(i,16)<0x8000000000000000 for i in identities), "Invalid signed long ID"
    from quest_routes import GROUPS, ROUTES
    assert all(c["group"] in dict(GROUPS) for c in chapters), "Unknown chapter group"
    graph={q["id"]:q["deps"] for q in allq}
    visiting, visited=set(),set()
    def visit(qid):
        assert qid not in visiting, "Cycle in quest dependencies"
        if qid in visited:
            return
        visiting.add(qid)
        for dep in graph[qid]: visit(dep)
        visiting.remove(qid); visited.add(qid)
    for qid in graph: visit(qid)
    chapterids={c["id"] for c in chapters}
    for c in chapters:
        for link in c.get("quest_links",[]):
            assert link["linked_quest"] in byid, "Broken QuestLink"
            assert byid[link["linked_quest"]]["target"]==link["target"], "QuestLink target mismatch"
        for decoration in c.get("images",[]):
            resource=decoration["image"]
            assert resource.startswith("dynasty:textures/gui/quests/") and ".." not in resource, "Non-local atlas art"
            path=ROOT/"src/main/resources/assets"/resource.replace(":","/",1)
            assert path.is_file(), "Missing chapter image: "+resource
            click=decoration.get("click","")
            assert not click or click.startswith("#") and click[1:] in (set(byid)|chapterids), "Broken image jump"
            assert 0 <= decoration["alpha"] <= 255 and decoration["width"]>0 and decoration["height"]>0
        if c.get("route"):
            from weapon_evolution_paths import PATHS, recipe_id
            paths=PATHS[c['route']]
            assert sum(q.get("route")!="cod4" for q in c["quests"])==35+len(paths), "Build content count must preserve all existing quests and new evolutions"
            assert sum(q["kind"]!="checkmark" for q in c["quests"])>=10, "Build must use real gameplay goals"
            assert not c.get("quest_links",[]), "Duplicate equipment reference icons must stay removed"
            actual={q.get('evolution_recipe'):q for q in c['quests'] if q.get('evolution_recipe')}
            assert set(actual)=={'dynasty:'+recipe_id(c['route'],p[0]) for p in paths}, 'Missing weapon evolution task'
            for key,base,result,material,_ in paths:
                rid=recipe_id(c['route'],key)
                data=json.loads((ROOT/f'src/main/resources/data/dynasty/recipes/{rid}.json').read_text())
                assert data['type']=='minecraft:smithing_transform', 'Evolution must preserve weapon NBT'
                assert data['base']=={'item':'dynasty:'+base} and data['addition']=={'item':'dynasty:'+material}
                assert data['result']=={'item':'dynasty:'+result} and data['template']=={'item':'dynasty:blueprint'}
                q=actual['dynasty:'+rid]
                assert q['target']=='dynasty:'+result and len(q['deps'])==1
                assert byid[q['deps'][0]]['target']=='dynasty:'+base, 'Evolution must connect to its actual predecessor'
    for slot in SLOT_NAMES:
        c=next(c for c in chapters if c["file"]==("dynasty_c10" if slot=="head" else "dynasty_accessory_"+slot))
        targets=[q["target"] for q in c["quests"] if q["kind"]=="item"]+[l["target"] for l in c.get("quest_links",[])]
        expected={"dynasty:"+item for item,kind in SLOTS.items() if kind==slot}
        assert set(targets)==expected and len(targets)==len(set(targets)), "Incorrect Curios atlas coverage: "+slot


def encode(chapter):
    from quest_presentation import icon_stack, task_presentation, reward_presentation
    quote = lambda s: json.dumps(s,ensure_ascii=False)
    blocks = []
    for q in chapter["quests"]:
        lines = ["\t\t{", f'\t\t\tid: "{q["id"]}"', '\t\t\ttitle: '+quote(q.get("display_title",q["title"])),
            '\t\t\tsubtitle: '+quote(q["subtitle"]), f'\t\t\tshape: "{q["shape"]}"',
            f'\t\t\tsize: {q.get("size",1.0):.2f}d',f'\t\t\tx: {q["x"]:.2f}d',f'\t\t\ty: {q["y"]:.2f}d',
            '\t\t\ticon: '+icon_stack(q["icon"]), '\t\t\tdescription: '+quote(q["description"]),
            '\t\t\tdisable_jei: false', '\t\t\ttasks: '+task_presentation(q), '\t\t\trewards: '+reward_presentation(q)]
        if q["deps"]:
            lines.append('\t\t\tdependencies: '+quote(q["deps"]))
        if q.get('hide_dependency_lines'):
            lines.append('\t\t\thide_dependency_lines: true')
        if q["role"] in {"build", "cod4_branch"}:
            lines.extend(['\t\t\tcan_repeat: false', '\t\t\thide_until_deps_complete: false'])
        lines.append('\t\t}')
        blocks.append('\n'.join(lines))
    def value(v):
        if isinstance(v,float): return f"{v:.3f}d"
        if isinstance(v,bool): return str(v).lower()
        if isinstance(v,int): return str(v)
        return quote(v)
    images='[\n'+',\n'.join('\t\t{ '+', '.join(k+': '+value(v) for k,v in d.items())+' }' for d in chapter.get("images",[]))+'\n\t]'
    links='[\n'+',\n'.join('\t\t{ '+', '.join(k+': '+value(v) for k,v in d.items() if k in {"id","linked_quest","x","y","shape","size"})+' }' for d in chapter.get("quest_links",[]))+'\n\t]'
    return ('{\n\tdefault_hide_dependency_lines: false\n\tdefault_quest_shape: ""\n'
        + ('\tautofocus_id: '+quote(chapter['autofocus_id'])+'\n' if chapter.get('autofocus_id') else '') +
        f'\tfilename: "{chapter["file"]}"\n\tgroup: "5{chapter["group"]:015x}"\n'
        f'\ticon: {icon_stack(chapter["icon"])}\n\tid: "{chapter["id"]}"\n'
        f'\torder_index: {chapter["order"]}\n\timages: {images}\n\tquest_links: {links}\n\tquests: [\n'+',\n'.join(blocks)+'\n\t]\n'
        '\tsubtitle: '+quote([chapter["goal"]])+'\n\ttitle: '+quote(chapter["title"])+'\n}\n')


def survival_source_report(chapters):
    quests = [q for chapter in chapters for q in chapter["quests"]]
    # Chapter 09 continues the main story after the original eight-chapter spine.
    final, = (q for q in quests if q["kind"] == "kill" and q["target"] == "dynasty:zhenyuan_sovereign")
    prerequisites = {q["id"]: q["deps"] for q in quests}
    required = set()
    pending = [final["id"]]
    while pending:
        current = pending.pop()
        if current not in required:
            required.add(current)
            pending.extend(prerequisites[current])
    unresolved = {q["target"] for q in quests if q.get("unverified_source")}
    required_items = {q["target"] for q in quests if q["id"] in required}
    # The current altar still consumes its jade even if another player opens the arena.
    required_items.update(q["target"] for q in quests if q.get("required_for_new_altar"))
    return {"required_unverified": sorted(unresolved & required_items),
            "optional_unverified": sorted(unresolved - required_items)}


def build(defaults):
    chapters = build_book()
    files = {c["file"]+".snbt":encode(c) for c in chapters}
    previous = {p.name for p in (OUT/"chapters").glob("*.snbt")}
    # The user authorized consolidation. Only remove chapters in the explicit map;
    # the previous definitions were archived before this migration.
    from quest_journey import known_removed, GROUPS
    unknown = previous - set(files)
    assert not unknown-known_removed(), "Unexpected chapters; inspect before migration: "+str(unknown-known_removed())
    for filename in unknown:
        (OUT/"chapters"/filename).unlink()
    for filename,text in files.items():
        (OUT/"chapters"/filename).write_text(text)
    (OUT/"chapter_groups.snbt").write_text('{\n\tchapter_groups: [\n'+ '\n'.join(
        f'\t\t{{ id: "5{i:015x}", title: "{t}" }}' for i,t in GROUPS)+'\n\t]\n}\n')
    (OUT/"data.snbt").write_text(defaults)
    DOC.mkdir(parents=True,exist_ok=True)
    (DOC/"book.json").write_text(json.dumps(chapters,ensure_ascii=False,indent=2)+'\n')
    sources = survival_source_report(chapters)
    (DOC/"source-audit.json").write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n')
    print(f'Quest remaster: {len(chapters)} chapters / {sum(len(c["quests"]) for c in chapters)} nodes; '
          f'{len(sources["required_unverified"])} required and {len(sources["optional_unverified"])} optional item sources need follow-up.')


if __name__ == "__main__":
    raise SystemExit("Run gen_ftbquests.py, the single quest generation entry point.")
