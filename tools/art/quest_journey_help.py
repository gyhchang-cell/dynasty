"""Short source and operation help, derived from the repository's actual data.

These tutorials are optional and rewardless. Reading them never stands in for
an item detector or an advancement, and never adds a gate to the main journey.
"""
import json
import re
from functools import lru_cache

NAMES = {'naturescompass:naturescompass':'自然指南针',
         'explorerscompass:explorerscompass':'结构罗盘',
         'minecraft:compass':'指南针',
         'minecraft:glass':'玻璃','minecraft:scute':'鳞甲',
         'minecraft:brewing_stand':'酿造台','minecraft:nether_wart':'下界疣',
         'minecraft:hay_block':'干草块','minecraft:zombie':'僵尸','minecraft:skeleton':'骷髅',
         'minecraft:ladder':'梯子','minecraft:bucket':'桶','minecraft:smoker':'烟熏炉',
         'minecraft:grindstone':'砂轮','minecraft:raw_iron':'粗铁','minecraft:map':'空地图',
         'minecraft:barrel':'木桶','minecraft:scaffolding':'脚手架',
         'minecraft:magma_block':'岩浆块','minecraft:sea_lantern':'海晶灯',
         'minecraft:writable_book':'书与笔',
         'minecraft:charcoal':'木炭','minecraft:poppy':'虞美人',
         'minecraft:glistering_melon_slice':'闪烁的西瓜片',
         'dynasty:celestial_dynasty':'天朝','dynasty:underworld':'幽冥',
         '#minecraft:logs':'原木'}
VANILLA_SOURCES = {
 'iron_ingot':'用石镐或更好的镐采铁矿，把粗铁放熔炉烧炼。',
 'copper_ingot':'用石镐或更好的镐采铜矿，把粗铜放熔炉烧炼。',
 'gold_ingot':'用铁镐或更好的镐采金矿，把粗金放熔炉烧炼。',
 'coal':'用镐采煤矿；木炭可作燃料，但不能替代配方中的煤炭。',
 'oak_planks':'砍橡树取得橡木原木，在合成栏分解为橡木木板。',
 'stick':'把两块木板竖排合成木棍。',
 'paper':'把三根甘蔗横排合成纸。',
 'ink_sac':'在河流或海中找鱿鱼，击败后拾取墨囊。',
 'bamboo':'在丛林寻找竹子，留一根种回营地。',
 'string':'击败蜘蛛取得线；在安全位置交战。',
 'sugar':'把甘蔗放入合成栏制成糖。',
 'wheat':'播种小麦种子，等作物成熟后收获。',
 'glass':'把沙子放入熔炉烧炼。',
 'glass_bottle':'三块玻璃在工作台摆成V形，制成玻璃瓶。',
 'leather':'牛、马等动物可掉皮革；狐皮也有转成皮革的配方。',
 'cobblestone':'用镐开采普通石头；不要使用精准采集。',
 'compass':'四块铁锭放上下左右，中央放红石粉，合成指南针。',
 'apple':'橡树或深色橡树的树叶有概率掉苹果。',
 'cooked_porkchop':'把生猪排放熔炉或烟熏炉烧熟。',
 'bone':'击败骷髅可取得骨头。',
 'feather':'鸡会掉普通羽毛；合成御风符用两根，不必寻找玄鸟神羽。',
 'scute':'幼龟长成成年龟时掉鳞甲；喂海龟海草繁殖，保护海龟蛋。',
 'ender_pearl':'击败末影人有概率掉落；先备好防具和安全退路。',
 'gunpowder':'击败苦力怕可取得火药，别让它爆炸。',
 'amethyst_shard':'寻找紫水晶洞，用镐采完全长成的紫水晶簇。',
 'glowstone_dust':'进入下界后采荧石；出发前备好回程。',
 'nautilus_shell':'钓鱼或击败持有鹦鹉螺壳的溺尸取得。',
 'book':'三张纸和一块皮革合成一本书。',
 'golden_apple':'八块金锭围住一个苹果，合成金苹果。',
}
MATERIAL_SOURCES = {
 'fox_tail':'在地府的幽冥荒原、忘川河畔或天朝的玉林寻找九尾狐。基础掉落池在九尾狐尾和玉币中抽一种；抽到尾巴时可拾取一至两条。',
 'fox_pelt':'夜间在主世界的森林或山地找赤狐。由玩家击败时，狐皮的基础掉率为55%。留一张狐皮配丝绸和玉做狐尾坠，另掉的赤狐尾须要分开收。',
 'silk':'击败蜘蛛收集9根线，制成3份生丝，再合成1匹丝绸。',
 'gold_coin':'宫殿遗迹宝箱可出金币。工作台每9枚铜钱换1枚银币，每9枚银币换1枚金币。',
 'jade':'用铁镐开采主世界地下玉矿，取得玉。',
 'dragon_crystal':'用铁镐在主世界Y=-60至-5开采龙晶矿，取得龙晶。',
 'cinnabar':'没有朱砂矿。用结构罗盘到主世界新区域找神庙、法阵遗迹、山麓采矿庄园或天工山城，朱砂有概率出现在宝箱里。',
 'bronze_ingot':'铜锭×3＋铁锭×1，无序合成青铜锭×4。',
 'refined_steel':'铁锭×3＋朱砂×1，无序合成精钢×2；也可用蟹甲×1配铁锭×1取得精钢×1。',
 'emperor_bone':'亲自讨伐不死始皇或龙帝取得帝骸骨，普通骷髅不掉。',
 'phoenix_feather':'在天朝的碧海云海或九霄的云海寻找凤凰，有机会掉落一至三根凤凰羽。',
 'dragon_scale':'先在帝陵宝箱找龙鳞，或在天朝碧海云海猎凤凰。造龙宫门要留两片。',
 'sky_token':'进入九霄天界，用自然指南针搜索“九霄仙岛”，探索并击败九霄天将，每次必掉天将令×1；首次不需要令牌召唤。',
 'sea_token':'讨伐东海龙王取得此信物。',
 'dragon_emperor_seal':'讨伐龙帝取得龙帝印，先留一枚作复战信物。',
 'bixi_bronze_shell':'已有赑屃负重青铜壳可先放进背包登记，再加一份煤炭做三块青铜锭。新世界的巨力赑屃傀儡生成路线尚未打通，开荒用三块铜锭和一块铁锭做四块青铜锭。',
 'ancient_stele_rubbing':'巨力赑屃傀儡有机会掉落上古石刻拓片，新世界的生成路线尚未打通。手头已有拓片时，与一张纸无序合成四张符纸。平常用一张纸和一份朱砂就能合成一张符纸。',
 'marble_block':'在主世界平原、草甸或热带草原找书院，带石镐采白色地面或石栏；直接掉汉白玉，无须精准采集。',
 'crimson_pillar':'书院围墙和廊下的红色立柱可采成朱红柱；用镐较快，无须精准采集。',
 'xuanniao_shenyu':'主世界白天，离出生点至少512格且累计击败100只敌对怪后，有机会遇到玄鸟止戈。进入天象64格内参与，天象开始约20秒后结算；15%取得神羽，非必出。',
}

# These are the existing Cod4 obtain/craft pages, not new checkmark objectives.
# Follow the current biome tags, loot, recipes and item-use implementations.
WILD_HELP = {
 'fox_pelt':('red_fox','森林或山地的赤狐', '狐皮×1可换皮革×2；配丝绸和玉可做狐尾坠。'),
 'wolf_fang':('gray_wolf','森林、山地或雪地的灰狼', '狼牙用于破甲矢、壮行酒和灰狼牙饰。普通狼不掉狼牙。'),
 'python_gall':('giant_python','森林、山地、沼泽或丛林的巨蟒', '蟒蛇胆用于避毒丹、状元酒和御寒酒。'),
 'crab_shell':('crab_soldier','河流、海洋或沼泽的蟹兵', '蟹甲配铁锭可制精钢，也用于重钢弩矢和蟹将甲饰。'),
 'kappa_scale':('river_imp','河流、海洋或沼泽的河童', '河童鳞配末影珍珠、玉制避水珠；配面包、海带可制军粮。'),
 'sprite_jade':('stone_sprite','森林、山地或洞穴的石精', '石精玉粒用于回春丹和聚气丹。'),
 'lantern_oil':('lantern_ghost','森林、山地、平原或沙漠夜间的灯笼鬼', '拾入背包后，配木棍和纸做安魂香，配木棍和红石粉做引路香。两种各做一次要两份油。'),
 'locust_dust':('locust_swarm','沙漠、恶地或热带草原的蝗群', '蝗粉用于淬毒矢、毒烟弹，也有避毒丹配方。'),
}
COD4_OPERATIONS = {
 'qimen_gear':['精钢配方一次做两件机括。一件做连弩，另一件留给重弩升级；练射先用普通箭。',
               '若已在沉沙玄宫工匠室取得高阶机关图纸，也可把图纸与铁锭×4、铜锭×2、红石粉×1合成奇门机括×8。'],
 'qimen_cable':['钢索用于绳镖、飞爪和流星锤；修复残破水车也要一条。'],
 'repeating_crossbow':[
    '按住右键蓄满后松手装填，最多装3发；只有一两支箭也能装。再按住右键依次发射，中途松手会保留余弹。',
    '生存模式装填时就扣箭。普通箭和连发弩矢均可，不能装重钢弩矢。'],
 'siege_crossbow':[
    '按住右键蓄满后松手装填，再按住右键发射，一次1发。普通箭或重钢弩矢均可，不能装连发弩矢。',
    '射击会后退，避开悬崖；升级配方会消耗连弩。'],
 'rope_dart':[
    '对准12格内的普通敌人右键，将敌人拉近并踉跄2秒；不能穿墙，Boss免疫牵引。'],
 'flying_claw':[
    '对准12格内方块右键，把自己拉向落点；对准普通敌人则把敌人拉近。',
    '不会穿墙；Boss免疫牵引。先在平地练习落点。'],
 'meteor_hammer':[
    '按住右键至少1秒后松开，横扫周围4格范围内可见敌人；普通敌人会被击退。'],
 'mandarin_duck_axe':[
    '副手放鸳鸯钺，主手持另一把钺或空手；按住右键面对来袭方向，减轻可被格挡的正面伤害。',
    '格挡后3秒内的一次近战命中获得反击加成；只持主手一把钺不能触发此格挡。'],
 'repeating_bolt':['连弩专用弹药；背包带上后给连弩蓄满装填，最多3发。不能装入重弩。'],
 'heavy_bolt':['重弩专用弹药，不能装入连弩。命中附带破甲；普通敌人4秒，Boss2秒。'],
 'poison_arrow':['用普通弓或王朝弓发射，命中可中毒的敌人后施加5秒中毒。'],
 'pierce_arrow':['用弓发射即可，无须先做弩。命中附带破甲；普通敌人4秒，Boss2秒。'],
 'thunder_arrow':['用弓发射，命中施加3秒阳雷；连续叠到第3层触发雷击。'],
 'army_ration':['恢复10点饥饿值，并获得10秒饱和。'],
 'regen_pill':['立即恢复最大生命的12%，并获得5秒生命恢复II。'],
 'qi_pill':['增加2点怒气，上限5点；聚气持续10秒，另施加5秒阳气。'],
 'antidote_pill':['解除中毒，并在30秒内持续清除中毒；不解除凋零。'],
 'zhuangyuan_wine':['饮用后60秒内开考，每题答题时间增加6秒；仍需自己选择答案。'],
 'marching_wine':['施加5秒阳气，同时反胃4秒；在安全位置饮用。'],
 'soul_incense':[
    '清除自身阴气、魂灼，让周围6格范围内亡灵丢失当前目标并后退。',
    '神龛祈福或鬼市小舟请船夫时，手持它右键现场互动点，不要先用掉。'],
 'guide_incense':['搜寻附近法阵遗迹，方向和距离提示持续60秒；换维度后失效，未找到时会提示。'],
 'silk_pouch':['首次获得锦囊，永久增加一个万能饰品槽。在 Curios 面板把锦囊放入腰带槽或万能饰品槽，即可获得水下呼吸和夜视。'],
 'jade_crown':['官阶三阶且持有玉冠时，永久增加一个万能饰品槽。初达三阶时若还没有玉冠，会获赠一顶。玉冠戴在头部饰品槽或万能饰品槽。'],
}
COD4_CONSUMABLES = {
 'army_ration','regen_pill','qi_pill','antidote_pill','zhuangyuan_wine',
 'marching_wine','soul_incense','guide_incense',
}

CAMPAIGN_DROPS = {
    'dynasty:rebel_head': '野外击败叛将，拾取叛将首级×1。',
    'dynasty:eunuch_token': '在天朝·龙庭击败宦官首脑，拾取内廷令牌×1。',
    'dynasty:emperor_bone': '击败亡故始皇可得帝骸骨×1。龙帝也有七成几率掉一份，帝陵宝箱可另寻。',
    'dynasty:sky_token': None,  # The existing sky-island guide supplies the wild route.
    'dynasty:sea_token': '进入东海龙宫，击败东海龙王，拾取龙宫玉印×1。',
    'dynasty:dragon_emperor_seal': '在天朝·龙庭击败龙帝，拾取龙帝玉玺×1。',
}

# Quest IDs are retained save identities. Each link follows a nine-to-one
# workbench recipe from the preceding denomination.
COIN_UPGRADES = {
    '100000000000013a': ('铜钱', '1000000000000012'),
    '1000000000000014': ('银币', '100000000000013a'),
    '1000000000000013': ('金币', '1000000000000014'),
    '1000000000000196': ('玉币', '1000000000000013'),
}

# These inventory objectives accept their finished item from either recipe.
# Their deployed material tutorials remain available alongside the objective.
STEEL_RECIPES = ('refined_steel', 'cod4/crab_steel')
OPTIONAL_MATERIAL_ROUTES = {
    '1000000000000042': ('dragon_slayer', 'evolution_path_sword_dragon_slayer'),
    '1000000000000043': ('qinglong_dao', 'evolve_guard_2'),
    '1000000000000044': ('xuanwu_blade', 'evolve_guard_3'),
    '1000000000070071': ('tianzi_sword', 'evolve_sword_3'),
    '1000000000070074': ('tianlang_bow', 'evolution_path_archer_tianlang'),
    '1000000000070075': ('houyi_bow', 'evolve_archer_3'),
    '1000000000000006': STEEL_RECIPES,
    '10000000000000ca': ('fox_tail_charm', 'cod4/fox_charm'),
    '1000000000070064': ('sea_pearl', 'cod4/kappa_pearl'),
    '1000000000030009': ('bronze_ingot_alloy', 'recover_bixi_bronze_shell'),
    '1000000000030262': STEEL_RECIPES,
    '1000000000030206': ('minecraft:arrow', 'recover_yecha_charred_feather'),
}


def material_route_lines(q, item_recipes):
    route_ids = OPTIONAL_MATERIAL_ROUTES.get(q['id'])
    if route_ids is None and (q.get('section') != 'dynasty_c3' or q['role'] != 'optional' or q['kind'] != 'item'):
        return []
    recipes = {r['id']: r for r in item_recipes}
    smithing = [r['id'] for r in item_recipes if r['type'] == 'minecraft:smithing_transform']
    if route_ids is None:
        crafting = [r['id'] for r in item_recipes if r['type'] in {'minecraft:crafting_shaped', 'minecraft:crafting_shapeless'}]
        if not crafting or not smithing:
            return []
        route_ids = crafting + smithing
    lines = []
    for recipe_id in route_ids:
        if recipe_id == 'minecraft:arrow':
            line = '从上到下竖排燧石、木棍、羽毛，各一份做四支箭；做两次即可备齐八支。'
        else:
            recipe = recipes[recipe_id]
            ingredients = '＋'.join(display_name(k) + '×' + str(n) for k, n in recipe['ingredients'].items())
            line = f"{ingredients} → {display_name(q['target'])}×{recipe['output']}。"
            if smithing:
                station = '锻造台（从左到右）' if recipe['type'] == 'minecraft:smithing_transform' else '工作台'
                line = station + '：' + line
        lines.append(('或：' if lines else '') + line)
    return lines


def wild_drop_hint(item, table):
    """Only describe a plain single-item roll that requires a player kill."""
    entry = {'type': 'minecraft:item', 'name': 'dynasty:' + item}
    matching = [pool for pool in table['pools'] if
                any(e.get('name') == entry['name'] for e in pool['entries'])]
    if len(matching) != 1 or table.get('functions'):
        raise ValueError(f'Check loot table for {item} before describing its drop')
    pool = matching[0]
    chances = [c.get('chance') for c in pool.get('conditions', [])
               if c.get('condition') == 'minecraft:random_chance']
    if len(chances) != 1 or not isinstance(chances[0], (float, int)) or not 0 < chances[0] <= 1:
        raise ValueError(f'Expected one fixed drop chance for {item}')
    chance = chances[0]
    killed = {'condition': 'minecraft:killed_by_player'}
    rolled = {'condition': 'minecraft:random_chance', 'chance': chance}
    if (pool['entries'] != [entry] or pool.get('rolls') != 1 or pool.get('bonus_rolls', 0)
            or pool.get('functions') or pool['conditions'] not in ([killed, rolled], [rolled, killed])):
        raise ValueError(f'Unexpected item, count or condition for {item}')
    return f'由玩家击败时，有{100 * chance:g}%的基础概率掉落一份。'


def cod4_help(q):
    """Keep actual item/craft detection distinct from optional practice/use."""
    item=q.get('cod4_item')
    if item not in WILD_HELP and item not in COD4_OPERATIONS:return
    label=display_name('dynasty:'+item)
    references=[s for s in q['description'] if s.startswith('{')]
    if item in WILD_HELP:
        from quest_story import DATA
        mob, source, use = WILD_HELP[item]
        loot = json.loads((DATA / 'loot_tables/entities' / (mob + '.json')).read_bytes())
        hint = wild_drop_hint(item, loot)
        variant = {
            'wolf_fang': 'gray_wolf_fang_charm',
            'crab_shell': 'crab_soldier_shell_charm',
            'python_gall': 'warm_wine',
            'locust_dust': 'poison_smoke_bomb',
        }.get(item)
        extra = []
        if variant:
            from collections import Counter
            from quest_story import DATA, LANG
            recipe = json.loads((DATA / 'recipes/cod4' / (variant + '.json')).read_text())
            quantities = Counter(entry['item'] for entry in recipe['ingredients'])
            materials = '、'.join(f'{display_name(key)}×{n}' for key, n in quantities.items())
            result = recipe['result']
            label_key = json.loads(result['nbt']['display']['Name'])['translate']
            extra.append(f'工作台无序合成：{materials} → {LANG[label_key]}×{result["count"]}。')
        q['description']=[f'&e取得{label}×1，放入背包；不收走物品。',
            f'主世界寻找{source}。{hint}自然指南针只定位群系。',use,*extra,*references]
        return
    recipes=[s.replace(' + ','＋') for s in q['description'] if '→' in s and '×' in s]
    crafted=item in COD4_CONSUMABLES
    if len(recipes) > 1 and crafted:
        recipes = [recipes[0], *('或：' + line for line in recipes[1:])]
    q['description']=[f'&e亲手合成{label}×1；拾取或购买不计。' if crafted else f'&e取得{label}×1，背包持有即可。',
        *(['合成就记录，无须试用；按住右键直到用完会消耗一份并生效。'] if crafted else []),
        *COD4_OPERATIONS[item],*recipes,*references]

def display_name(target):
    from quest_story import name
    return NAMES.get(target,name(target))

@lru_cache(maxsize=None)
def source_hint(target):
    from quest_story import recipe_index,loot_index
    from quest_cod4 import WILDS
    namespace,short=target.split(':',1)
    if namespace=='minecraft' and short in VANILLA_SOURCES:
        return VANILLA_SOURCES[short]
    if namespace=='dynasty' and short in MATERIAL_SOURCES:
        return MATERIAL_SOURCES[short]
    if namespace=='dynasty' and short in WILDS:
        return '主世界寻找'+WILDS[short][0]+'，掉落有概率。'
    # Prefer normal recipes to recoveries or alternate end-game conversions.
    recipes=recipe_index().get(target,[])
    if recipes:
        r=min(recipes,key=lambda r:(r['id'].startswith(('recover_','cod4/','branch_')),r['id']))
        parts=['或'.join(display_name(v) for v in k.split(' / '))+'×'+str(n)
               for k,n in r['ingredients'].items()]
        method='锻造台' if r['type']=='minecraft:smithing_transform' else '烧炼' if r['type'] in {'minecraft:smelting','minecraft:blasting'} else '合成'
        return method+'：'+'＋'.join(parts)+' → '+display_name(target)+'×'+str(r['output'])+'。'
    chests=[name for kind,name in loot_index().get(target,[]) if kind=='chests' and re.search('[\u4e00-\u9fff]',name)]
    if chests:return '探索'+ '、'.join(chests[:2])+'宝箱，有概率取得。'
    enemies=[name for kind,name in loot_index().get(target,[]) if kind=='entities']
    if enemies:return '来源：'+ '、'.join(dict.fromkeys(enemies))+'的掉落。'
    # Use the already-audited item's own event guide rather than invent a recipe.
    return '在物品用途页查看来源；没有核实配方的收藏不作为主线门槛。'

def item_requirements(tasks):
    """Read every inventory detector, including secondary items and quantities."""
    from quest_snbt import list_compounds
    amounts=[]
    for task in list_compounds('\ttasks: '+tasks,'tasks'):
        if not re.search(r'\btype:\s*"item"',task):continue
        item=re.search(r'\bitem:\s*\{[^}]*\bid:\s*"([^"]+)"',task)
        count=re.search(r'\bcount:\s*(\d+)L',task)
        if item and count:amounts.append((item[1],int(count[1])))
    return amounts

def simplify(q, recipes):
    from boss_quest_guides import jump
    from quest_journey import ASSET,clean
    lines=q['description'];target=q['target']
    # One short loot line avoids a wall of repetitive chest/entity names.
    sources=[s for s in lines if s.startswith(('探索宝箱：','可能掉落：'))]
    if sources:
        chests=[];enemies=[]
        for s in sources:
            label=s.split('：',1)[1].split('（',1)[0]
            if not re.search('[\u4e00-\u9fff]',label):continue
            (chests if s.startswith('探索') else enemies).append(label)
        hint=[]
        if chests:hint.append('宝箱：'+'、'.join(list(dict.fromkeys(chests))[:3]))
        # Optional sources need not invite attacks on friendly NPCs.
        enemies=[x for x in enemies if x not in {'麒麟','大臣','帝国士兵','锦衣卫'}]
        if enemies:hint.append('掉落：'+'、'.join(list(dict.fromkeys(enemies))[:2]))
        first=next(i for i,s in enumerate(lines) if s in sources)
        q['description']=[s for s in lines if s not in sources]
        if hint:q['description'].insert(first,'；'.join(hint)+'（概率取得）。')
    if q.get('role') == 'main' and target in CAMPAIGN_DROPS:
        details = [line for line in q['description'] if not line.startswith(('宝箱：', '掉落：'))]
        wild_route = CAMPAIGN_DROPS[target]
        if wild_route:
            details.insert(1, wild_route)
        details.insert(2 if wild_route else 1, '走军阵时，开战前留好背包空位，主将活着等到结算。拿到信物后查背包，这一页才会点亮。')
        if target == 'dynasty:sky_token':
            details[2 if wild_route else 1] = '先完成「天将伏诛」，再把一枚天将令留在背包里，等本页点亮后再用于祭坛或锻造。'
        q['description'] = details
    if target.startswith('guide:slot_'):
        slot=clean(q['title']).split(' · ')[0]
        refs=[s for s in q['description'] if s.startswith('{"')]
        q['description']=[f'打开物品栏的Curios面板，把饰品拖进{slot}槽或万能槽。',
            '佩戴后按悬浮说明的条件生效。',
            '读完可勾选。收藏只需持有。',*refs,
            f'{{image:{ASSET}curios.png width:220 height:110 align:center fit:true}}']
    if re.fullmatch(r'dynasty:refine_[a-z]+_\d+',target):
        stage=target.rsplit('_',1)[1]
        important=[s for s in q['description'] if s.startswith('本段 ') or '额外伤害：' in s]
        q['description']=[f'&e持有或佩戴本流派淬炼达到+{stage}的饰品。',
            '铁砧左放饰品，右放材料，逐级取出。',
            *important,'每次淬炼扣经验等级，可分阶段完成。']
    if target in NAMES:
        for field in ('title','display_title'):
            q[field]=q.get(field,q['title']).replace(target,NAMES[target])
        q['description']=[s.replace(target,NAMES[target]).replace('#minecraft:logs','原木') for s in q['description']]
    if q.get('for_quest'):
        q['description']=[q['description'][0],source_hint(target)]
        q['source_hint']=True
        q['subtitle']='备料 · 持有一份即可'
    elif target in {'dynasty:marble_block','dynasty:crimson_pillar'}:
        q['description'].append(source_hint(target))
        q['description'].append(f'{{image:{ASSET}academy_materials.png width:220 height:110 align:center fit:true}}')
    if target=='dynasty:xuanniao_shenyu' and q.get('for_quest'):
        q.update(title='可选 · 玄鸟神羽',display_title='可选 · 玄鸟神羽',subtitle='吉兆事件 · 概率收藏')
        q['description'][0]='持有玄鸟神羽×1，可配符纸制成两张御风符。主线可用普通羽毛配方。'
    if target=='dynasty:wind_talisman':
        q['description']=[q['description'][0],
            '无序合成：符纸×1＋普通羽毛×2＋丝绸×1 → 御风符×1。',
            '在开阔平台右键用掉一张，获得45秒缓降、速度III和跳跃提升II。罡风会击飞并伤害周围生物，先离开坐骑和己方部队，再起跳。',
            f'{{image:{ASSET}wind_recipe.png width:220 height:110 align:center fit:true}}']
    if target=='dynasty:altar':
        q.update(title='祭坛 · 建筑装饰',display_title='祭坛 · 建筑装饰')
        q['description'].extend(['这是装饰祭坛；召唤Boss使用另一种“法阵·祭坛”。',
            jump('法阵祭坛 · 摆放与信物','1000000000020006')])
    # Cod6 changes the serialized detector to army_clear, while keeping the old
    # kind/target/save identity. Prose must follow that actual detector.
    army=re.search(r'advancement: "dynasty:army_clear_([a-z_]+)"',q['tasks'])
    if army:
        from quest_cod6 import QUESTS
        from quest_journey import ident
        boss=display_name('dynasty:'+army[1])
        stage_ids=list(QUESTS)
        stage=stage_ids.index(q['id'])
        q.update(title='军阵 · '+boss,display_title='军阵 · '+boss)
        q['description']=['&e完成'+boss+'军阵关卡。',
            '科举中第后到募兵台买兵。先用虎符收回野外部队，再选关卡。入场后有2分钟备战，编好队，点「出阵」，至少部署1名士兵，再点「部署后开战」。',
            '场内首领倒下，关卡结算胜利。若最后一名士兵同刻阵亡，照样过关，战损保留。野外击杀不算本节点。',
            jump('备战 · 买兵与出阵','1000000000000147'),
            jump('首领招式应对',ident('boss:'+army[1]+':应对')),
            f'{{image:{ASSET}army_stage.png width:220 height:110 align:center fit:true}}']
        if army[1] == 'nine_heaven_general':
            q['description'].insert(3, '想在这一场同时取得「天将伏诛」，让士兵牵制，最后一击由你打出。开战前留好背包空位，主将活着等到结算。')
        if stage == 0:
            q['description'].insert(3, '由士兵牵制首领，主将留在战区等结算。主将与首领同时倒下时，即使过关，复活后也可能拿不到战利品。')
            q['description'].insert(3,'首次领取本节点奖励：永久增加1个万能饰品槽。')
            q['description'].insert(4,jump('军阵入场 · 科举中第','100000000000012a'))
        else:
            q['description'][1] = '在募兵台补兵，虎符收阵后选关。进场两分钟内出阵，点「部署后开战」。'
            previous_id=stage_ids[stage-1]
            previous=display_name('dynasty:'+QUESTS[previous_id])
            q['description'][1:1]=[
                f'入场条件：你已取得{previous}的首杀记录，或已打赢{previous}军阵。',
                jump('上一场军阵 · '+previous,previous_id)]
    # Keep stage effects and one actual smithing recipe; remove duplicate prose.
    if q.get('route') and q.get('subtitle')=='进阶饰品':
        from quest_journey import ident
        recipe=next((s for s in q['description'] if '→' in s),None)
        q['description']=[q['description'][0],q['purpose']+'。',
            '锻造台升级；佩戴才生效，保留淬炼、附魔和名称。',
            *([recipe] if recipe else []),
            jump('饰品淬炼操作',ident('refining:'+q['route']))]
    visits={
        'dynasty:story_visit_yunqi_manor':('进入主世界云栖庄园。',
            '用探险者指南针搜索云栖庄园，在新生成区块寻找。进入建筑范围自动记录，无须提交建筑材料。'),
        'dynasty:visit_ruined_battlefield':('进入主世界焦土古战场。',
            '用结构罗盘搜索焦土古战场，白天即可进入残营完成探访。要找军兵，可在夜间回到遗迹，在亮度不超过7的空地留出通路。队伍陆续出现：先是掌旗官和祭酒，随后是两名斥候和三名死士。'),
        'dynasty:story_visit_longque_sanctuary':('进入主世界龙阙。',
            '击败龙帝后，用探险者指南针搜索龙阙。进入巨龙头建筑范围自动记录；供台位于龙嘴内。'),
    }
    if target in visits:
        goal,details=visits[target]
        refs=[s for s in q['description'] if s.startswith('{"')]
        if target=='dynasty:story_visit_longque_sanctuary':
            for i,s in enumerate(refs):
                link=json.loads(s)
                if '青龙' in link.get('text',''):
                    link['text']='去东海寻龙鳞 · 远行准备'
                    refs[i]=json.dumps(link,ensure_ascii=False)
            details+='四方归位后，新坛需一枚天命玉，生存来源待核。旧存档若提示混元珠，由首次供奉者向中央交一颗。'
            refs[:0]=[jump(label,destination) for label,destination in (
                ('《四象试炼与讨伐》· 青龙备贡','100000000009000c'),
                ('白虎 · 用龙晶备贡','1000000000090016'),
                ('朱雀 · 用凤凰羽备贡','1000000000090020'),
                ('玄武 · 用龙鳞和精钢备贡','10d3507c70d6578b'))]
            refs.append(jump('旧祭坛提示混元珠时 · 去哪里找', '100000000000003d'))
        q['description']=['&e'+goal,details,*refs,
            f'{{image:{ASSET}compasses.png width:220 height:110 align:center fit:true}}']
    if target=='dynasty:dynasty_potion':
        q.update(title='王朝药水 · 旧藏记录',display_title='王朝药水 · 旧藏记录',subtitle='历史收藏 · 可跳过')
        q['description']=['旧版本药水的收藏记录。生存酿造请看“酿造入门”，此项不要求完成。']
    # Older optional advancements still have specific conditions; the detector
    # stays unchanged while the page explains the actual action instead of a
    # generic "look at the progress menu" placeholder.
    legacy={
        'dynasty:jade_sword':[
            '&e取得玉剑×1，放入背包。',
            '持有触发旧成就；不要求挥剑，也不收走玉剑。',
            jump('玉剑 · 材料与制作','1000000000000046')],
        'dynasty:full_jade_armor':[
            '&e同时持有玉盔、玉胸甲、玉护腿、玉靴各1件。',
            '四件放在背包一起检测；逐件做完可先留在箱中，集齐后一起取出。',
            *[jump(label,qid) for label,qid in [('玉盔','1000000000000098'),('玉胸甲','100000000000009e'),
                ('玉护腿','10000000000000a4'),('玉靴','10000000000000aa')]]],
        'dynasty:dragon_crystal':[
            '&e取得龙晶×1，放入背包。',source_hint('dynasty:dragon_crystal')],
        'dynasty:keju':[
            '&e取得原版书与笔×1，放入背包。',
            '书×1＋墨囊×1＋羽毛×1，无序合成书与笔。此项是旧科举收藏记录。',
            '正式科举另用科举试卷右键答题，答对一次才算中第。',
            jump('正式科举 · 答题中第','100000000000012a')],
        'dynasty:dynasty_root':[
            '&e取得铜钱×1，放入背包。',
            '这是旧版入门成就，不要求建营地；铜钱来源和换钱见货币节点。',
            jump('铜钱 · 来源与兑换','1000000000000012')],
        'dynasty:beast_friend':[
            '&e手持蟠桃右键麒麟。',
            '带一枚蟠桃寻找麒麟，喂食会消耗蟠桃；普通马匹与鞍不能替代。',
            jump('蟠桃 · 获取方式','100000000000016d')],
        'dynasty:grand_marshal':[
            '旧版军职记录，保留已有进度；此节点可跳过。',
            jump('调兵 · 当前可完成的操作','1000000000000147')],
        'dynasty:first_infusion':[
            '&e获得玉后，在炼入台成功确认一次炼入。',
            '左槽放一把还没炼入过的铁剑，右槽放青铜锭×2。让炉台自动选第一个空位，点「炼入 / 替换」。',
            '生存模式消耗两枚青铜锭和3级经验，占1点容量。首次成功时记录进度，从左槽取回铁剑。',
            '按钮灰色时，把鼠标移上去看原因。多人共用时，若提示「库存已变化」，先重新核对左槽兵器和右槽材料。',
            jump('青铜锭 · 备料','1000000000000005'),
            f'{{image:{ASSET}infusion.png width:220 height:110 align:center fit:true}}'],
    }
    if target in legacy and re.search(r'\badvancement:\s*"'+re.escape(target)+'"',q['tasks']):
        q['description']=legacy[target]
    if target=='dynasty:grand_marshal':
        q.update(title='军职旧录 · 兵马大元帅',display_title='军职旧录 · 兵马大元帅',subtitle='历史记录 · 可跳过')
        q['unverified_trigger']=True
    if target=='dynasty:keju':
        q.update(title='旧科举记录 · 书与笔',display_title='旧科举记录 · 书与笔',subtitle='持有检测 · 正式科举另做')
    if target in {'dynasty:beast_friend','dynasty:dynasty_root'}:
        q['icon']='{ id: "'+('dynasty:immortal_peach' if target.endswith('beast_friend') else 'dynasty:copper_coin')+'" }'
    if q['id'] == '1000000000010000':
        q['description'].append('第一晚可先用两根木棍和一块任意木板做木矛防身；做到木矛页时带在身上即可登记。')
        q['description'].append('组队讨伐时，任务解锁后由队员击败指定目标，全队累计击杀数。')
    if q['id'] == '1000000000000079':
        q['description'].append('留好布甲。若从线开始做，布甲和升级用的丝绸合计九匹，共需81根线。')
    if q['id'] == '1000000000000045':
        q['description'].append(jump('留作升级 · 玉剑', '1000000000000046'))
    if target=='dynasty:dynasty_guide':
        q['description'].append('手持右键查王朝图鉴。要看任务进度，用书和石头各一份无序合成 FTB 任务书。')
    if target=='dynasty:army_led':
        q['description']=[s for s in q['description'] if not s.startswith('上：官道驿站；')]
    if q['id'] in COIN_UPGRADES:
        lower, source_page = COIN_UPGRADES[q['id']]
        coin = display_name(target)
        q['description'] = [line for line in q['description'] if '→' not in line]
        q['description'].append(f'工作台九格各放一枚{lower}，换一枚{coin}。需要找零时，一枚{coin}可拆回九枚{lower}。')
        q['description'].append(jump(lower+'从哪里来',source_page))
    if q['id'] == '1000000000000012':
        q['description'].append('手头有古币锈块时，四块也可合成一枚铜钱。')
    if q['id']=='1000000000000146':
        q['description'].extend([
            '把银币放进背包或快捷栏。先买一名刀卫只需12银币；三个兵种各买一名共48银币。付款后可在兵册找到新兵。',
            jump('筹军费 · 银币兑换','100000000000013a'),
            jump('买到第一名兵后 · 虎符调兵','1000000000000147')])
    if q['id']=='1000000000000147':
        q['description'].extend([
            '有一个阵位悬空、落水或被墙挡住，全队都会留在兵册。换到开阔平地再点「出阵」。需要转阵时，先面朝新方向，再点「转向」。',
            '修整重伤兵：归队后把银币放进背包或快捷栏，右键募兵台，在「兵册」选伤兵，点「修整兵员」。刀卫收3银币、弩卫4银币、盾卫5银币；佩戴御玺佩时每人少收一枚银币。',
            '「已编入」保留原阵位；「预备」可点「编入军阵」。',
            jump('补足军费 · 银币兑换', '100000000000013a'),
            jump('御玺佩 · 修整折扣', '10000000000000e2')])
    army_charms = {
        'dynasty:tiger_crest': '佩戴虎符残片，你的盾卫正面受击时，这一步的伤害倍率由70%降到55%。调兵用的虎符另在工作台合成。',
        'dynasty:war_banner_charm': '战旗坠让跟随你的军籍士兵更快寻路归位，适合行军时佩戴。',
        'dynasty:drum_beater': '你的弩卫能看见敌人且射线畅通时才放箭。鼓槌把两次放箭的冷却从40刻缩短到34刻。',
        'dynasty:war_drum_charm': '戴好战鼓坠，和自己的军籍士兵相距不到64格时，士兵击中敌人的伤害提高12%。',
    }
    if target in army_charms:
        q['description'].extend([army_charms[target], '打军阵关卡时，在「部署后开战」前戴好，开战时锁定本场加成。',
                                 jump('招兵与调兵', '1000000000000147')])
    if q['id']=='10000000000000e2':
        q['description'].extend([
            '佩戴时，募兵台每修整一名重伤兵少收一枚银币。',
            jump('虎符调兵 · 在兵册修整伤兵', '1000000000000147')])
    offering_stands = {
        'dynasty:ritual_qinglong': ('东', '青龙鳞'),
        'dynasty:ritual_baihu': ('西', '白虎牙'),
        'dynasty:ritual_zhuque': ('南', '朱雀羽'),
        'dynasty:ritual_xuanwu': ('北', '玄武壳'),
    }
    if target in offering_stands:
        direction, offering = offering_stands[target]
        q['description'].append(f'主手拿一份{offering}，右键龙口祭坛{direction}侧供台的底座。投下后在祭坛旁等小球亮起，这一位的进度记给投放者。')
    if q['id']=='1000000000090028':
        q['description'].append(jump('玄武壳 · 从两片龙鳞开始','10d3507c70d6578b'))
    if q['id']=='100000000009002a':
        q['description'].append(jump('帝骸骨的用处 · 玄天玉','1000000000000195'))
    if q['id']=='1000000000010001':
        q['description'].append('想给据点挂旗，可在工作台配方书搜索「天运镖局」。每面用三块白色羊毛和一根木棍。另备两份同色染料（红、黄、绿或蓝）和一个墨囊；用三份红色染料代替染料和墨囊，可做另一种红旗。对墙面使用即可挂起。')
    if q['id']=='100000000009003d':
        q['description'].append(jump('地府传送门与返程准备', '10000000000001a2'))
    if q['id']=='1000000000090032':
        q['required_for_new_altar'] = True
        q['unverified_source'] = True
        q['description'].append('四座供台点亮约4.5秒后，中央才可献祭。需另备一枚天命玉；当前整合包尚未确认其生存来源。手上没有玉时可先做其他讨伐。')
        q['description'].append(jump('完成「乱世初征 · 叛将」后可接：讨伐九尾狐', '100000000009003d'))
    if target=='dynasty:ritual_final_offering':
        q['description'].extend([
            '新坛由带队者主手持一枚天命玉右键中央底座。留在中央64格内，保持存活并让祭坛区块加载；约12秒后开始转场。',
            '旧坛若提示混元珠，由首次供奉者主手交一颗，五件祭品齐后约5秒转场。若已献祭但本页尚未登记，主祭者下次登录时会检查祭坛记录。',
            jump('新坛 · 天命玉', '1000000000090032'),
            jump('旧坛 · 混元珠的来源', '100000000000003d')])
    if target=='dynasty:zhenyuan_arena' and q.get('kind')=='dimension':
        q['description'].append(jump('自己带队 · 中央献祭', '1000000000090033'))
    if target == 'dynasty:talisman_paper' and not q.get('for_quest'):
        q['description'] = [s for s in q['description'] if '→' not in s]
        q['description'].append(source_hint(target))
    if q['id'] == '1000000000030306':
        q['description'].append('从零备料时带一张纸、两份朱砂。用掉一份朱砂做符纸，另一份留在背包里登记。')
    routes = material_route_lines(q, recipes.get(target, ()))
    if routes:
        q['description'] = [s for s in q['description'] if '→' not in s] + routes
    if target == 'dynasty:fox_tail':
        if not q.get('for_quest'):
            q['description'] = [q['description'][0], source_hint(target)]
        q['description'].append(jump('寻找九尾狐 · 栖息地与返程门', '100000000009003d'))
    if q['id'] == '10000000000000ca':
        q['description'].append(jump('在主世界备狐皮', '10d3a0313a5ceb9c'))
    if q['id'] == '10000000000000d3':
        q['description'].append('狐灵佩要用九尾狐尾。赤狐掉的狐皮可留给另一件腰饰。')
        q['description'].append(jump('用狐皮做狐尾坠', '10000000000000ca'))
    cod4_help(q)
    amounts=item_requirements(q['tasks'])
    if len(amounts)>1:
        # Every required item must be visible even when no quantity changed.
        # Keep recipes/use instructions, but replace the misleading single-item
        # headline and duplicate material list with short groups of three.
        details=[s for s in q['description'] if not s.startswith(('&e取得','同时准备：'))]
        labels=[display_name(item)+'×'+str(count) for item,count in amounts]
        q['description']=['&e同时备齐：']+['、'.join(labels[i:i+3])+'。' for i in range(0,len(labels),3)]+[
            '同时放入背包即可完成，材料留着备用。',*details]
        q['journey_item_requirements']=amounts
        if q['title'].startswith('进化备料 '):
            title='进化备料 · '+'与'.join(display_name(item) for item,_ in amounts)
            q.update(title=title,display_title=title)
    # Known ingredient display names should not leak resource IDs into instructions.
    # Chinese letters also count as Unicode word characters: a word-boundary
    # before "取得minecraft:..." wrongly skipped those visible resource IDs.
    q['description']=[s if s.startswith('{') else re.sub(r'(?:dynasty|minecraft|naturescompass|explorerscompass):[a-z0-9_/]+',
        lambda m:display_name(m[0]),s) for s in q['description']]
    # Empty editorial headings and travel-next-step boilerplate are not objectives.
    q['description']=[s for s in q['description'] if clean(s) not in {'顺路可做','选择 Boss 查看地点与打法'}
                      and not s.startswith(('林地、河岸、矿洞与夜行四路','备军粮和锦囊；'))]
    q['description']=[s.replace('第 09 章四象镇渊','《四象试炼与讨伐》')
        .replace('第 09 章 · 从青龙贡品路线开始','四象试炼与讨伐 · 青龙路线') for s in q['description']]
    # Use the real serialized kill detector, not the editorial kind (army_clear
    # advancements also have kind=kill). Keep any remaining tactical prose.
    detector=re.search(r'type:\s*"kill"[^}]*entity:\s*"([^"]+)"[^}]*value:\s*(\d+)L',q['tasks'])
    friendly={'dynasty:royal_guard','dynasty:imperial_soldier','dynasty:jade_guard'}
    if detector and detector[1]==target and target not in friendly:
        count=int(detector[2]);enemy=display_name(target)
        for field in ('title','display_title'):
            q[field]=re.sub(r'[一二两三四五六七八九十\d]+(?=名|只)',str(count),q.get(field,q['title']))
        goal='击败'+enemy+'×'+str(count)+'。';out=[]
        for s in q['description']:
            if s.startswith('{'):
                out.append(s);continue
            s=re.sub(r'(击败'+re.escape(enemy)+r'×)\d+',lambda m:m[1]+str(count),s)
            if clean(s).strip()==goal:continue
            out.append(s)
        q['description']=['&e'+goal,*out]
    if q['id']=='1000000000030208':
        q.update(title='靶场准备 · 标靶×1',display_title='靶场准备 · 标靶×1',subtitle='持有检测 · 搭建可自由练习')

def add_operation_steps(chapters, recipes):
    from quest_journey import node,ASSET
    from boss_quest_guides import jump
    from quest_cod4 import MINISTER_WORKSHOP_OFFERS
    byfile={c['file']:c for c in chapters}
    for chapter in chapters:
        for quest in chapter['quests']:
            if quest['kind'] != 'kill':
                continue
            if quest['target'] == 'dynasty:nian_beast':
                quest['description'].append(jump('节令灯 · 配方与使用', '1000000000070031'))
            elif quest['target'] == 'dynasty:qilin':
                quest['description'].append(jump('友善路线 · 祥瑞麒麟', '100000000000016f'))
    equipment = {q['cod4_item']: q for chapter in chapters for q in chapter['quests'] if q.get('cod4_item')}
    minister = next(q for chapter in chapters for q in chapter['quests'] if q['id'] == '1000000000000137')
    minister['description'].extend([
        '去天朝平原或玉林寻找大臣。若已到龙宫正殿或九霄仙岛，也可在当地寻找。',
        jump('前往天朝 · 传送门', '100000000000018a'),
        '官阶或守势达到三阶后，潜行并用主手右键大臣。放入铜钱，从交易结果格取走一件。',
        '机括、钢索每件8枚，绳镖、飞爪每件48枚，流星锤、鸳鸯钺每件64枚。每种货每人限买8件，下个游戏日重新交易可补货。',
        jump('铜钱从哪里来', '1000000000000012')])
    for item, price in MINISTER_WORKSHOP_OFFERS.items():
        page = equipment[item]
        page['description'].extend([
            '可合成，也可从大臣的交易结果格取走成品。拿到后留在背包里等本页登记。',
            jump(f'大臣处另购 · {price}枚铜钱', minister['id'])])
        minister['description'].append(jump(f'{page["title"]} · {price}枚铜钱', page['id']))
    oil = equipment['lantern_oil']
    incense = equipment['soul_incense']
    oil['description'].extend([
        jump('做安魂香 · 祈福与渡口', incense['id']),
        jump('做引路香 · 找法阵遗迹', equipment['guide_incense']['id'])])
    incense['description'].extend([
        jump('持香祈福 · 官道驿站', equipment['wayside_shrine']['id']),
        jump('请出船夫 · 沙海商旅院', equipment['ghost_market_boat']['id'])])
    equipment['sprite_jade']['description'].extend([
        jump('受伤回血 · 回春丹', equipment['regen_pill']['id']),
        jump('战前蓄怒 · 聚气丹', equipment['qi_pill']['id'])])
    silk = next(q for chapter in chapters for q in chapter['quests'] if q['id'] == '100000000000000f')
    pouch = equipment['silk_pouch']
    pouch['description'].extend([
        '从线起步共需28根。用27根做9份生丝，再织成3份丝绸，留最后1根封口。',
        jump('已有丝绸 · 查看其他来源', silk['id'])])
    silk['description'].append(jump('三份丝绸做锦囊 · 开饰品槽', pouch['id']))
    sword_upgrades = {
        q['target']: q for chapter in chapters for q in chapter['quests'] if q.get('evolution_recipe')
    }
    for quest in byfile['dynasty_c3']['quests']:
        if quest['target'] in ('dynasty:seven_star_saber', 'dynasty:supreme_sword') and quest['kind'] == 'item':
            upgrade = sword_upgrades[quest['target']]
            quest['description'].append(jump('锻造路线 · ' + upgrade['title'], upgrade['id']))
    wheel = equipment['broken_waterwheel']
    cable = equipment['qimen_cable']
    workshop_materials = {q['target']: q for chapter in chapters for q in chapter['quests']
                          if q['role'] == 'main' and q['target'] in ('dynasty:refined_steel', 'dynasty:dragon_crystal')}
    steel = workshop_materials['dynasty:refined_steel']
    steel['description'].append(jump('精钢配线 · 做钢索', cable['id']))
    cable['description'].append(jump('精钢从哪里来', steel['id']))
    wheel['description'].append(jump('出发前备料 · 奇门钢索', cable['id']))
    cable['description'].append(jump('钢索用途 · 修复林间药庐水车', wheel['id']))
    supplies = next(q for chapter in chapters for q in chapter['quests'] if q['id'] == '1000000000072011')
    herbs = equipment['herb_spot']
    herbs['description'].append(jump('用茶制药 · 药庐备药', supplies['id']))
    supplies['description'].append(jump('准备茶叶 · 林间药庐药草点', herbs['id']))
    medicine_pages = {q['id']: q for chapter in chapters for q in chapter['quests']
                      if q['target'] in ('dynasty:healing_salve', 'dynasty:pill_longevity')}
    first_salve = medicine_pages['1000000000000015']
    first_salve['description'].append('受伤后按住右键约1.2秒，用掉一份金创药，获得瞬间治疗II。')
    first_salve['description'].append(jump('用茶一次做两份 · 药庐备药', supplies['id']))
    longevity = medicine_pages['100000000000002c']
    longevity['description'].append('已有养元龛时，可用主手右键依次投入两份玉、一枚蟠桃，每次一份。站直，主手空手右键领取一颗长生丹。')
    longevity['description'].append(jump('养元龛备料 · 蟠桃', '100000000000016d'))
    medicine_pages['1000000000030008']['description'].append(jump('金创药 · 用法与备药', first_salve['id']))
    medicine_pages['1000000000030308']['description'].append(jump('长生丹 · 用法与养元龛', longevity['id']))
    gear = equipment['qimen_gear']
    armory = equipment['abandoned_armory']
    armory['description'].append(jump('拆解所得 · 奇门机括', gear['id']))
    gear['description'].append(jump('探索取材 · 沙海商旅院废弃军械', armory['id']))
    # These are optional book links. Learning a use for a component should
    # never require turning it in or completing an extra save-dependent task.
    for item in ('repeating_crossbow', 'siege_crossbow', 'rope_dart', 'flying_claw',
                 'meteor_hammer', 'mandarin_duck_axe', 'repeating_bolt', 'heavy_bolt'):
        page = equipment[item]
        recipe = next(r for r in recipes['dynasty:' + item] if r['id'] == 'cod4/' + item)
        for ingredient in ('qimen_gear', 'qimen_cable', 'repeating_crossbow', 'crab_shell'):
            if 'dynasty:' + ingredient in recipe['ingredients']:
                page['description'].append(jump('备料 · ' + display_name('dynasty:' + ingredient), equipment[ingredient]['id']))
    for bow, ammo in [('repeating_crossbow', 'repeating_bolt'), ('siege_crossbow', 'heavy_bolt')]:
        equipment[bow]['description'].append(jump('可选专用弹 · ' + display_name('dynasty:' + ammo), equipment[ammo]['id']))
        equipment[ammo]['description'].append('可先做弩矢并放入背包登记，之后再用对应的弩装填。')
        equipment[ammo]['description'].append(jump('装填与射击 · ' + display_name('dynasty:' + bow), equipment[bow]['id']))
    for item in ('siege_crossbow', 'meteor_hammer'):
        equipment[item]['description'].append(jump('寻找龙晶矿', workshop_materials['dynasty:dragon_crystal']['id']))
    gear['description'].append(jump('先做连弩', equipment['repeating_crossbow']['id']))
    equipment['repeating_crossbow']['description'].append(jump('升级重弩', equipment['siege_crossbow']['id']))
    for supply, material in [('army_ration', 'kappa_scale'), ('antidote_pill', 'locust_dust')]:
        equipment[supply]['description'].append(jump('另一种配方 · ' + display_name('dynasty:' + material), equipment[material]['id']))
        equipment[material]['description'].append(jump('工作台配方 · ' + display_name('dynasty:' + supply), equipment[supply]['id']))
    c=byfile['dynasty_story_02']
    original=next(q for q in c['quests'] if q['id']=='100000000001000b')
    helpers=[]
    for key,target,title,description in [
      ('nature','naturescompass:naturescompass','自然指南针 · 找群系',[
        '工作台中央放指南针，上下左右各放一块原木，四角留空。',
        '合成后右键，选择群系并开始搜索；先进入目标维度。']),
      ('explorer','explorerscompass:explorerscompass','探险者指南针 · 找建筑',[
        '工作台中央放指南针，上下左右各放一块圆石，四角留空。',
        '合成后右键，选择建筑并开始搜索；找建筑不保证怪物立刻刷新。'])]:
        q=node('navigation:'+key,title,target,deps=list(original['deps']),description=[
            '&e取得并持有'+display_name(target)+'×1。',*description,
            f'{{image:{ASSET}compass_recipe.png width:220 height:110 align:center fit:true}}'])
        q['section']=c['file'];helpers.append(q)
    c['quests'].extend(helpers)
    original.update(title='两种罗盘 · 备齐导航',display_title='两种罗盘 · 备齐导航')
    original['description']=['&e同时持有自然指南针×1、探险者指南针×1。',
        '领取上一节点的两个指南针，按两种配方分别制作；不收走物品。',
        *[jump(q['title'],q['id']) for q in helpers],
        f'{{image:{ASSET}compasses.png width:220 height:110 align:center fit:true}}']
    workshop=byfile['dynasty_cod4_workshop']
    infusion=next(q for q in workshop['quests'] if q['target']=='dynasty:first_infusion')
    table=node('infusion:table','炼入入门 · 做一座炼入台','dynasty:infusion_table',
        deps=list(infusion['deps']),description=[
            '&e取得炼入台×1，背包持有即可。',
            '工作台上排：银锭、玉、银锭；中排：青铜锭、工作台、青铜锭；下排青铜锭×3。',
            '需要银锭×2、玉×1、青铜锭×5、工作台×1。放在营地，右键打开。',
            '要接着做首次炼入，另留两枚青铜锭。炉台上的三个炼入位属于左槽装备，悬停可看已有效果。',
            '手动选择已占用的位置再炼入会替换原效果。单独点「移除」消耗1级经验，材料不会返还。',
            jump('玉 · 采集与入门前置','1000000000000008'),
            jump('银锭 · 来源与制作','100000000000013b'),
            jump('青铜锭 · 基础合金','1000000000000005'),
            f'{{image:{ASSET}infusion_table.png width:220 height:110 align:center fit:true}}'])
    table['section']=workshop['file'];table['journey_operation']='infusion_station'
    table['subtitle']='制作工位 · 持有检测';workshop['quests'].append(table)
    infusion['description'].append(jump('炼入台 · 制作与摆放',table['id']))
    table['description'].append(jump('首次炼入 · 兵器与青铜示例',infusion['id']))
    # A small writing lane supports the old writable-book inventory achievement.
    # It neither replaces the real exam nor adds a gate to any saved objective.
    school=byfile['dynasty_c5'];previous=None;writing=[]
    for key,target,title,details in [
        ('book','minecraft:book','书写备料 · 一本书',[
            '纸×3＋皮革×1，无序合成书×1。甘蔗制纸，牛等动物掉皮革。']),
        ('ink','minecraft:ink_sac','书写备料 · 墨囊',[
            source_hint('minecraft:ink_sac'),'普通墨囊用于书与笔；荧光墨囊不能替代。']),
        ('quill','minecraft:writable_book','书写入门 · 书与笔',[
            '书×1＋墨囊×1＋羽毛×1，无序合成书与笔。羽毛来自鸡。',
            '右键写字；签名后变成成书。先让持有任务记录，再决定是否签名。'])]:
        q=node('writing:'+key,title,target,deps=[previous] if previous else [],
            description=['&e取得'+display_name(target)+'×1，背包持有即可。',*details])
        q['section']=school['file'];q['journey_operation']='writing';q['subtitle']='书写支线 · 持有检测'
        writing.append(q);previous=q['id']
    writing[-1]['description'].append(f'{{image:{ASSET}writing_recipe.png width:220 height:110 align:center fit:true}}')
    school['quests'].extend(writing)
    keju=next(q for q in school['quests'] if q['target']=='dynasty:keju')
    keju['description'].extend([jump('书写备料 · 纸、皮革与墨囊',writing[0]['id']),
        f'{{image:{ASSET}writing_recipe.png width:220 height:110 align:center fit:true}}'])
    # A normal-material lane is easier than waiting for the rare celestial event.
    # Keep the existing main detector and the saved rare-feather detector intact.
    c=byfile['dynasty_story_06']
    wind=next(q for q in c['quests'] if q['id']=='1000000000010026')
    previous=None;materials=[]
    for key,target,title,details in [
        ('feather','minecraft:feather','御风备料 · 普通羽毛',[
            source_hint('minecraft:feather')]),
        ('silk','dynasty:silk','御风备料 · 丝绸',[
            '线×3合成生丝×1，生丝×3合成丝绸×1；从头制作需要线×9。']),
        ('paper','dynasty:talisman_paper','御风备料 · 符纸',[
            source_hint('dynasty:talisman_paper'),source_hint('dynasty:cinnabar')])]:
        q=node('wind-material:'+key,title,target,
            deps=[previous] if previous else list(wind['deps']),
            description=['&e取得'+display_name(target)+'×1，背包持有即可。',*details])
        q['section']=c['file'];q['subtitle']='普通配方 · 备料';q['journey_operation']='wind_material'
        materials.append(q);previous=q['id']
    c['quests'].extend(materials)
    wind['description'].extend([jump('普通材料 · 羽毛、丝绸、符纸',materials[0]['id']),
        jump('可选事件配方 · 玄鸟神羽','10d388e6188a3f8e')])
    # Teach the working vanilla base process with real item/NBT objectives.
    # Do not substitute a vanilla bottle for the saved legacy dynasty_potion ID.
    c=byfile['dynasty_c2'];previous=None;brewing=[]
    for key,target,title,details,potion in [
        ('stand','minecraft:brewing_stand','酿造入门 · 酿造台',[
            '工作台下排圆石×3，中间一根烈焰棒，合成酿造台。烈焰棒来自下界要塞的烈焰人。'],None),
        ('fuel','minecraft:blaze_powder','酿造入门 · 燃料',[
            '烈焰棒×1可分解成烈焰粉×2。把一份烈焰粉放酿造台左侧燃料槽。'],None),
        ('wart','minecraft:nether_wart','酿造入门 · 下界疣',[
            '在下界要塞的灵魂沙上收集下界疣。它是上方酿造材料，不是燃料。'],None),
        ('water','minecraft:potion','酿造入门 · 水瓶',[
            '用玻璃瓶右键水源装水。下方三个瓶槽放1瓶也能酿造，不必放满。'],'minecraft:water'),
        ('awkward','minecraft:potion','酿造入门 · 粗制药水',[
            '下方放水瓶，上方放下界疣，左侧有烈焰粉；等酿造完成，取出一瓶粗制的药水。',
            '本步检测粗制的药水，普通水瓶或其他药水不算。'],'minecraft:awkward'),
        ('melon','minecraft:glistering_melon_slice','救人备料 · 闪烁的西瓜片',[
            '工作台中央放西瓜片，周围放金粒×8；金锭×1可分解成金粒×9。',
            '在丛林找西瓜，或种西瓜收获西瓜片；这份材料放酿造台上格。'],None),
        ('healing','minecraft:potion','救人准备 · 普通治疗药水',[
            '酿造台下格放粗制的药水，上格放闪烁的西瓜片，左侧有烈焰粉；酿好后取出。',
            '义庄救人使用普通治疗药水；不要加荧石粉升级，强效治疗药水不符合该现场条件。',
            jump('义庄 · 带药水救流民','1000000000c40029')],'minecraft:healing')]:
        label={'water':'水瓶','awkward':'粗制的药水','healing':'普通治疗药水'}.get(key,display_name(target))
        q=node('brewing:'+key,title,target,deps=[previous] if previous else [],
            description=['&e取得'+label+'×1，背包持有即可。',*details])
        q['subtitle']='酿造支线 · 持有检测';q['section']=c['file'];q['journey_operation']='brewing'
        if potion:
            stack='{ id: "minecraft:potion", Count: 1b, tag: { Potion: "'+potion+'" } }'
            q['icon']=stack;q['journey_potion']=potion
            q['tasks']='[{ id: "2'+q['id'][1:]+'", type: "item", item: '+stack+', count: 1L, consume_items: false, match_nbt: true, weak_nbt_match: true }]'
        if key=='awkward':q['description'].append(f'{{image:{ASSET}brewing.png width:220 height:110 align:center fit:true}}')
        brewing.append(q);previous=q['id']
    c['quests'].extend(brewing)
    dive = next(q for chapter in chapters for q in chapter['quests'] if q['id'] == '1000000000010007')
    dive['description'] = [
        '出发前选一种水下呼吸办法。把锦囊戴进腰带槽或万能饰品槽，等状态栏出现水下呼吸；也可在入水前喝水肺药水。',
        '酿造台下格放粗制的药水，上格放河豚，左侧用烈焰粉作燃料。水肺药水持续3分钟；再用红石粉酿一次可延长到8分钟。',
        '带好食物和归乡符再勾选本页。药效快结束时先上浮。',
        jump('锦囊 · 制作与佩戴', equipment['silk_pouch']['id']),
        jump('酿造入门 · 粗制药水', next(q['id'] for q in brewing if q.get('journey_potion') == 'minecraft:awkward')),
    ]
    encounters=byfile['dynasty_cod4_encounters']
    rescue=next(q for q in encounters['quests'] if q.get('cod4_item')=='mortuary_room')
    rescue['description'].append(jump('治疗药水 · 实际酿造方法',brewing[-1]['id']))
    # Small inventory steps support actual site payments without adding a new
    # prerequisite to any deployed interaction or changing its advancement.
    for item,target,title,details in [
        ('broken_stele','minecraft:paper','拓印备料 · 一张纸',[
            '甘蔗×3横排合成纸×3；带一张到官道驿站界碑，主手拿纸再交互。']),
        ('nameless_tomb','minecraft:poppy','祭扫备料 · 一朵花',[
            '在平原等地采一朵虞美人，带到林间药庐的无名墓。现场也接受其他鲜花。']),
        ('old_bellows','minecraft:charcoal','风箱备料 · 木炭',[
            '熔炉上格放可烧的原木，下格放燃料，烧出木炭。现场要求木炭，煤炭不能替代。'])]:
        site=next(q for q in encounters['quests'] if q.get('cod4_item')==item)
        q=node('site-prep:'+item,title,target,deps=list(site['deps']),description=[
            '&e取得'+display_name(target)+'×1，背包持有即可；不收走物品。',
            *details,jump('现场 · '+site['title'],site['id'])])
        q['section']=encounters['file'];q['journey_operation']='site_preparation'
        q['subtitle']='现场备料 · 持有检测';q['journey_site']=item
        q['journey_site_parent']=site['id']
        encounters['quests'].append(q)
        site['description'].append(jump('备料 · '+display_name(target),q['id']))
    # Optional supporting lanes; saved water/target quests do not acquire new
    # gates. Every addition detects an actual inventory item and is rewardless.
    bottles=[];previous=None
    for key,target,title,details in [
        ('glass','minecraft:glass','制瓶备料 · 烧出玻璃',[
            '把沙子放熔炉上格，木炭等燃料放下格，等烧出玻璃。制作玻璃瓶总共需要玻璃×3。']),
        ('bottle','minecraft:glass_bottle','制瓶入门 · 空瓶',[
            '工作台上一行左右各放一块玻璃，下一行中央放一块，合成玻璃瓶×3。留一瓶装水即可。'])]:
        q=node('bottle-material:'+key,title,target,deps=[previous] if previous else [],
            description=['&e取得'+display_name(target)+'×1，背包持有即可。',*details])
        q['section']=c['file'];q['journey_operation']='bottle_material';q['subtitle']='酿造备料 · 持有检测'
        bottles.append(q);previous=q['id']
    bottles[-1]['description'].append(f'{{image:{ASSET}glass_bottle.png width:220 height:110 align:center fit:true}}')
    c['quests'].extend(bottles)
    water=next(q for q in brewing if q.get('journey_potion')=='minecraft:water')
    water['description'].extend([jump('玻璃瓶 · 熔炉与合成摆法',bottles[0]['id']),
        f'{{image:{ASSET}glass_bottle.png width:220 height:110 align:center fit:true}}'])
    archer=byfile['dynasty_build_archer']
    target_materials={}
    for key,target,title,details in [
        ('wheat','minecraft:wheat','靶场备料 · 收第一束小麦',[
            '锄耕水边泥土，播小麦种子，成熟后收获。干草块需要小麦×9。']),
        ('hay','minecraft:hay_block','靶场备料 · 干草块',[
            '直接采集村庄里的干草块，或在工作台的九格各放一份小麦，合成干草块×1。']),
        ('redstone','minecraft:redstone','靶场备料 · 红石粉',[
            '用铁镐或更好的镐采地下红石矿。制作一个标靶需要红石粉×4，不必先造红石机器。'])]:
        q=node('target-material:'+key,title,target,deps=[],
            description=['&e取得'+display_name(target)+'×1，背包持有即可。',*details])
        q['section']=archer['file'];q['journey_operation']='target_material';q['subtitle']='靶场支线 · 采料练习'
        target_materials[key]=q
    target_materials['hay']['description'].append(jump('自己种小麦',target_materials['wheat']['id']))
    archer['quests'].extend(target_materials.values())
    target=next(q for q in archer['quests'] if q['id']=='1000000000030208')
    target['description']=['&e取得标靶×1，背包持有即可；不检测搭建或命中。',
        '工作台中央放干草块，上下左右各放红石粉，合成标靶×1。',
        '放在营地的安全位置练射，留出后方挡箭墙。此节点不要求击杀怪物。',
        jump('备干草块 · 村庄采集或用小麦合成',target_materials['hay']['id']),
        jump('采红石粉 · 每个标靶用四份',target_materials['redstone']['id']),
        f'{{image:{ASSET}target_recipe.png width:220 height:110 align:center fit:true}}']
    for material in target_materials.values():
        material['description'].append(jump('用材料合成标靶',target['id']))
    legacy=next(q for q in c['quests'] if q['target']=='dynasty:dynasty_potion')
    legacy['description'].append(jump('酿造入门 · 实际制作路线',brewing[0]['id']))
    for route in ('guard','sword','archer','talisman'):
        c=byfile['dynasty_build_'+route]
        q=node('refining:'+route,'饰品淬炼 · 铁砧操作','guide:refining:'+route,kind='checkmark',description=[
            '左槽放单件饰品，右槽放材料。每次取出结果升一级。',
            '当前0–9级用玉；10–24用龙晶；25–49用玄天玉；50级起用天将令。',
            '每次材料：1＋当前等级÷4向下取整，上限64；经验：2＋当前等级，上限39级。',
            '本页是阅读教程；各淬炼目标检测本流派饰品。佩戴才生效，锻造进化保留淬炼。',
            f'{{image:{ASSET}refining.png width:220 height:110 align:center fit:true}}'])
        q['icon']='{ id: "minecraft:anvil" }';q['section']=c['file']
        c['quests'].append(q)
        for old in c['quests']:
            if old['target'].startswith('dynasty:refine_'+route+'_'):
                old['description'].append(jump('铁砧操作与逐级材料',q['id']))

def quiet_long_connections(chapters):
    """Hover-reveal distant/obscured prerequisites with exact clickable links.

    FTB 1.20.1 QuestPanel.drawConnections preserves the real dependency graph
    while hide_dependency_lines limits default drawing. Main spine stays visible.
    """
    from quest_journey import clean
    from boss_quest_guides import jump
    from quest_layout_geometry import penetrates, visible_edges, crossings
    import math
    for c in chapters:
        local={q['id']:q for q in c['quests']}
        def reveal_on_hover(q, prerequisites, reason):
            q['hide_dependency_lines']=True
            existing={json.loads(s).get('clickEvent',{}).get('value')
                      for s in q['description'] if s.startswith('{"')}
            q['description'].extend(jump('前置 · '+clean(local[d]['title']),d)
                                    for d in q['deps'] if d in local and d not in existing)
            q['journey_distant_dependencies']=sorted(set(
                q.get('journey_distant_dependencies',[])+prerequisites))
            if reason:q[reason]=prerequisites
        for q in c['quests']:
            if q['role']=='main':continue
            distant=[d for d in q['deps'] if d in local and (
                local[d].get('section')!=q.get('section') or
                math.dist((local[d]['x'],local[d]['y']),(q['x'],q['y']))>12)]
            obscured=[d for d in q['deps'] if d in local and any(
                p['id'] not in (d,q['id']) and penetrates(local[d],q,p)
                for p in c['quests'])]
            if not distant and not obscured:continue
            reveal_on_hover(q,sorted(set(distant+obscured)),None)
            if obscured:q['journey_obscured_dependencies']=obscured
        # Keep short material lanes visible. Only the longer crossing connector
        # becomes contextual; all actual conditions and clickable targets survive.
        while crossed:=crossings(visible_edges(c)):
            a,b,d,e=crossed[0]
            candidates=[(local[x],local[y]) for x,y in ((a,b),(d,e))
                        if local[y]['role']!='main']
            if not candidates:break
            parent,child=max(candidates,key=lambda pair:math.dist(
                (pair[0]['x'],pair[0]['y']),(pair[1]['x'],pair[1]['y'])))
            reveal_on_hover(child,[parent['id']],'journey_crossed_dependencies')
