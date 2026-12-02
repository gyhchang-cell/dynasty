"""Optional Chensha exploration and authored elite kills; no unfinished boss gate."""


def garrison_advancements():
    return {
        f'defeat_chensha_{role}': {
            'criteria': {'kill': {
                'trigger': 'minecraft:player_killed_entity',
                'conditions': {'entity': {
                    'type': 'dynasty:'+entity,
                    'nbt': '{ForgeData:{ChenshaGarrison:{Hammer:'+flag+'}}}',
                }},
            }},
        }
        for role,entity,flag in [('jinwu','pilin_zhijinwu','0b'),('hammer','juchui_jinjia_lishi','1b')]
    }


def add_chensha(chapters):
    from boss_quest_guides import jump
    from quest_journey import node

    chapter = next(c for c in chapters if c['file'] == 'dynasty_c9')
    compass_id = '100000000001000b'
    visit = node('cod2:chensha:visit', '沉沙玄宫 · 遗址勘察',
                 'dynasty:visit_chensha_xuangong', kind='advancement',
                 deps=[compass_id], description=[
        '&e进入主世界的沉沙玄宫遗址范围，自动记录到访。',
        '主世界手持探险者指南针，搜索“沉沙玄宫”；也可输入 /dynasty_find chensha_xuangong。',
        '在远离世界出生点的荒漠、恶地寻找；遗址稀少，旧区块不会补建。一次搜索未找到时，先向未探索的荒漠前进再试。',
        '出发前带好镐、弓箭、食物和照明，在入口留好返程标记。进入门厅后逐个右键三处封印。断龙石开启后再沿墓道下行。',
        '本任务只记录勘察。昭明帝挑战和帝王内棺奖励尚未开放，不计入主线通关条件。',
        jump('两种罗盘 · 备齐导航', compass_id),
    ])
    visit.update(role='exploration_branch', section=chapter['file'],
                 subtitle='到访记录 · 主世界', icon='{ id: "minecraft:chiseled_deepslate" }')
    guide = node('cod2:chensha:route', '玄宫探路 · 留好退路',
                 'guide:chensha:route', kind='checkmark', deps=[visit['id']], description=[
        '这是探路说明，阅读后可勾选；不发放通关奖励。',
        '断龙石后是约60度的陡降墓道，下行时逐级落脚，勿冲刺直冲。面对下行方向，右手侧墙是连续攀援梯；未开启底层吊篮前，也能贴梯逐段原路返回。坡底平廊通往上层神道。',
        '上层留意地板预警和墙面弩孔。翻板坑东侧有返回上层的梯道；跌落后先找梯道。',
        '殉马井西壁另有维修梯，只返回神道。中层沿青铜吊桥中央通行，两侧链索接在锚座上；两处水渠北端有三级出水台阶。',
        '在耳室外备好弓和至少三支箭。进门后水银闸闭锁，依次瞄准三枚不同的兽眼，争取在60秒内开门。超时后全队退出耳室，再进门补射尚未点亮的兽眼。',
        '从梯顶闸去工匠室，向南穿过水银房，在南部横桥左转进东南耳室。贴淡蓝玻璃外缘走到瀑布东端，用镐在裂砖上开出两格高的口子。补给箱是共享的，高阶机关图纸用后会消耗。',
        '在工作台放入高阶机关图纸×1、铁锭×4、铜锭×2、红石粉×1，取出奇门机括×8。留出背包空位，再去工坊查看机括用途。',
        '下到龙台时先标记来路。主手持镐敲击任意一座无字碑，即可解锁东北角井内的返程吊篮。井口被石英台阶挡住时沿来路撤回。能走到吊篮旁时，站直右键返回入口层。如果提示出口区块尚未加载，先走原路。',
        '从西北碑朝南贴着白石龙台西边走，到南缘转向中央。从西南碑或东南碑出发，直接踏上龙台南缘的低台阶，沿边走向中央。认准横过水银的短白石桥，向南过桥后，上两面石墙之间的宽阶梯。梯顶闸由中层三只兽眼控制。三眼全亮后等闸门升起再过；闸还关着就原路下阶。',
        jump('机巧工坊 · 奇门机括', '1000000000c40002'),
        jump('沉沙玄宫 · 遗址勘察', visit['id']),
    ])
    guide.update(role='exploration_branch', section=chapter['file'],
                 subtitle='可选阅读 · 机关与返程', icon='{ id: "minecraft:map" }')
    visit['description'].append(jump('玄宫探路 · 留好退路', guide['id']))
    jinwu=node('cod2:chensha:jinwu', '铜桥守卫 · 披鳞执金吾',
        'dynasty:dungeons/defeat_chensha_jinwu',kind='advancement',deps=[guide['id']],description=[
            '可选讨伐：击败沉沙玄宫中层北部、铜桥连接玄室内的披鳞执金吾。',
            '先完成入口三处破封。从梯顶闸出来向南走约六格，左转走东侧桥中央，进耳室后再向北转；过东北玄室的横桥向西，就到金吾所在的大房间。守卫出现在玄室内的固定位置，先在六格开外观察，交手时把狭桥留作退路。',
            '本陵此守卫清除后不再补刷。只记录遗迹实际生成的守卫；其他地点同名精英不计入这条任务。',
            '此任务不发放帝王内棺奖励，不作为主线前置。',jump('玄宫探路 · 留好退路',guide['id']),
        ])
    hammer=node('cod2:chensha:hammer', '棺前镇卫 · 巨锤金甲力士',
        'dynasty:dungeons/defeat_chensha_hammer',kind='advancement',deps=[guide['id']],description=[
            '可选讨伐：击败沉沙玄宫主地宫龙台西侧的巨锤金甲力士。',
            '先完成入口破封和水银兽眼机关。进入底层后，沿龙台西侧的干燥前殿寻找。和平难度或关闭生物生成时，本陵不会生成新守卫。',
            '本陵此守卫清除后不再补刷。只记录遗迹实际生成的守卫；其他地点同名精英不计入这条任务。',
            '此任务不发放帝王内棺奖励，不作为主线前置。',jump('玄宫探路 · 留好退路',guide['id']),
        ])
    for quest,entity in [(jinwu,'pilin_zhijinwu'),(hammer,'juchui_jinjia_lishi')]:
        quest.update(role='exploration_branch',section=chapter['file'],subtitle='可选讨伐 · 本陵守卫',
                     icon='{ id: "dynasty:'+entity+'_spawn_egg" }')
        guide['description'].append(jump(quest['title'],quest['id']))
    chapter['quests'].extend([visit, guide, jinwu, hammer])


def add_wangsi(chapters):
    from boss_quest_guides import jump
    from quest_journey import node
    chapter=next(c for c in chapters if c['file']=='dynasty_c9')
    visit=node('cod2:wangsi:visit','阴司枉死城 · 鬼市勘察','dynasty:visit_yinsi_wangsi_cheng',
        kind='advancement',deps=['100000000001000b'],description=[
            '玉块围一圈，中央放朱砂，可合成两座地府传送门。主世界放一座，右键进入地府；随身的第二座留作回程门。抵达后用探险者指南针搜索“阴司枉死城”。',
            '也可在幽冥地府手持指南针输入 /dynasty_find yinsi_wangsi_cheng。此目标不会跨维度搜索或传送。',
            '枉死城远离该维度出生点，位于地下；城门有“阴阳界”匾额。旧区块不会补建，未找到时前往未探索地区再试。',
            '到访仅记录勘察。彼岸冥舟、招魂锁战斗、黑市唯一奖励与最终神器尚未开放，本支线不作为主线通关条件。',
            jump('地府传送门 · 准备往返', '10000000000001ac'),
        ])
    guide=node('cod2:wangsi:route','枉死探路 · 屋脊与支渠','guide:wangsi:route',kind='checkmark',deps=[visit['id']],description=[
        '带镐、照明和食物。进「阴阳界」城门后沿石阶正中一路下到鬼市；回程沿同一段石阶上行即可回到城门。',
        '要上屋顶，选靠「阴阳界」城门的那排民居，走内梯上二楼，再走前廊外梯。另一排的直梯被瓦檐挡住，可借同侧屋脊木桥绕过去；要过中街先下到街面。',
        '西巷有阴风就退开，用镐敲墙角的引魂骨灯。原地停留约一秒会被送回巷口；熄灯能永久解除本城回环。',
        '从血河边三格宽的石阶上岸，直走到石道尽头。左转上挡水墙，再左转沿墙顶走到鬼市大街。',
        '到大街左转，走到奈何桥头再左转上桥，直走到「阎罗内衙」牌下。两道狗头铡亮起火线时退入侧龛，等刀抬起再过。',
        '河西泵房的抽水机只排空独立支渠蓄水室，主河水位不变。右键启动后留在泵房附近，等支渠积水退尽、前后两扇闸门开启，再沿干渠和维修石阶到内衙西侧。',
        '面向内衙大堂的石台，从任一侧门出堂，沿墙走到殿后，再拐向后墙正中的门洞。穿门就到两根灯柱之间的渡口，原路可返。渡口目前可勘察，没有彼岸冥舟首领或神器奖励。',
        jump('阴司枉死城 · 鬼市勘察',visit['id']),
    ])
    for q in (visit,guide):q.update(role='exploration_branch',section=chapter['file'],subtitle='可选探索 · 幽冥地府',icon='{ id: "minecraft:soul_lantern" }')
    visit['description'].append(jump('枉死探路 · 屋脊与支渠',guide['id']))
    chapter['quests'].extend([visit,guide])
