"""Original, additive boss atlas. Stable IDs; never replace legacy completions/rewards."""
import json
from pathlib import Path
from quest_routes import node, code, add_recipe

def add_boss_ascent(chapters, recipes, name):
    rows=[]
    def add(i,title,kind,target,x,y,deps=(),how='',icon=None,major=False):
        q=node(0x90000+i,title,kind,target,'从凡间动乱追索四象之力，最后进入龙口镇渊仪式。',how,xp=40 if kind=='kill' else 0)
        q.update(route='boss_ascent',x=float(x),y=float(y),deps=[code(1,0x90000+d) for d in deps],size=1.4 if major else 1.0,
                 subtitle='主 Boss · 实际击杀' if major else '实际进度 · 四象与探索')
        if icon:q['icon']='{ id: "'+icon+'" }'
        add_recipe(q,recipes,name);rows.append(q);return i
    add(0,'乱世初征 · 叛将','kill','dynasty:rebel_general',0,0,how='在主世界寻找叛将。先做好防具与恢复品，绕开冲锋预警。真实击杀计数，不消耗关键掉落。',icon='dynasty:bronze_chestplate',major=True)
    add(1,'入天朝 · 留下回程','dimension','dynasty:celestial_dynasty',2,0,(0,),how='沿原主线制作天朝传送门；随身携带回程门，建立据点。',icon='dynasty:blueprint')
    add(2,'宫阙暗影 · 宦官首脑','kill','dynasty:eunuch_mastermind',4,0,(1,),how='在天朝寻找宦官首脑，先清援兵并躲开毒雾。',icon='dynasty:talisman_pouch',major=True)
    add(3,'龙庭之巅 · 龙帝','kill','dynasty:dragon_emperor',6,0,(2,),how='天朝高阶挑战。准备抗火、恢复和高阶防具，观察龙焰与护盾阶段。保留龙族材料用于四象贡品。',icon='dynasty:dragon_crystal',major=True)
    branches=[
        (10,'青龙','dragon_palace','dragon_king','dragon_scale','qinglong_scale','ritual_qinglong',-6,
         '带好水下呼吸药水和回程门，再进入东海龙宫。','水下迎战东海龙王，躲开潮汐位移；留意氧气。',
         '帝陵宝箱、天朝的凤凰或东海龙王都能提供龙鳞。取得一片即可登记，做青龙鳞要留两片。'),
        (20,'白虎','jiuxiao','nine_heaven_general','dragon_crystal','baihu_fang','ritual_baihu',-2,
         '带缓降药水、搭路方块和回程门，进入九霄天界。','在九霄仙岛寻找天将。先离开平台边缘，再躲落雷。',
         '拾取天将掉落的龙晶，也可自行采矿。背包有一枚即可登记，做白虎牙需要两枚。'),
        (30,'朱雀','celestial_dynasty','phoenix','phoenix_feather','zhuque_feather','ritual_zhuque',2,
         '进入天朝后，用自然指南针找「碧海云海」，带好抗火补给。','在碧海云海寻找凤凰。若先去九霄天界，也可在「云海」寻找。',
         '凤凰有机会掉落一至三根凤凰羽。先登记一根，留下两根做朱雀羽。'),
        (40,'玄武','underworld','undead_first_emperor','emperor_bone','xuanwu_shell','ritual_xuanwu',6,
         '进入地府幽冥并安置回程门。已备好龙鳞、精钢和兵器图纸就可以做玄武壳；想收集帝骸骨可去讨伐亡故始皇。','遇到亡故始皇先清兵俑，再破盾输出。留好帝骸骨。',
         '一块帝骸骨配两块玉和一枚龙晶可做玄天玉。')]
    for base,theme,dimension,boss,material,offering,adv,y,travel,hunt,gather in branches:
        add(base,theme+' · 远行准备','dimension','dynasty:'+dimension,8,y,(3,),how=travel,icon='dynasty:'+offering)
        add(base+1,theme+' · '+{'dragon_king':'龙王','nine_heaven_general':'九霄天将','phoenix':'凤凰支线','undead_first_emperor':'不死始皇'}[boss],
            'kill','dynasty:'+boss,10,y,(base,),how=hunt,icon='dynasty:'+offering,major=boss!='phoenix')
        add(base+2,theme+' · 神话材料','item','dynasty:'+material,12,y,(base+1,),how=gather)
        add(base+3,theme+' · 备齐贡品','item','dynasty:'+offering,14,y,(base+2,),how='按下方配方做好'+name('dynasty:'+offering)+'，带到龙口祭坛。')
        add(base+4,theme+' · 真实归位','advancement','dynasty:'+adv,16,y,(base+3,),how='FTB 队伍可共享任务进度。',icon='dynasty:'+offering)
    add(50,'四象汇聚 · 天命玉','item','dynasty:tianming_jade',19,0,(14,24,34,44),how='等金球汇聚时补好食物与装备。',major=False)
    add(51,'天门开启 · 中央献祭','advancement','dynasty:ritual_final_offering',21,0,(50,),how='把天命玉交给准备带队的人，由他亲手献祭。',icon='dynasty:tianming_jade')
    add(52,'镇渊战场','dimension','dynasty:zhenyuan_arena',23,0,(51,),how='带队者进入战场后，其他没有进行中挑战的非旁观玩家可输入 /dynasty_ritual join 带队者的游戏名，加入同一场战斗。需要中途离开时用 /dynasty_ritual escape 暂停挑战，回来用 /dynasty_ritual resume 续战。',icon='dynasty:zhenyuan_node')
    add(53,'终章 · 镇渊帝君','kill','dynasty:zhenyuan_sovereign',25,0,(52,),how='击败帝君后回到龙口，按提示坐标开队伍共用的天命宝匣。宝箱位置受阻时，沿献上天命玉时面朝的方向，在中央前方3–10格留一处有实地、上方两格空、旁边没有箱子的位置，再用 /dynasty_ritual claim。每场只发一箱。',icon='dynasty:tianming_jade',major=True)
    add(60,'异兽支线 · 年兽','kill','dynasty:nian_beast',2,4,(0,),how='春节可用节令灯引来年兽。节期外可先推进四象与终章。',icon='dynasty:dragon_scale')
    add(61,'妖狐支线 · 九尾狐','kill','dynasty:nine_tailed_fox',4,4,(0,),how='带好返程门，去地府的幽冥荒原或忘川河畔搜寻九尾狐。已经到了天朝，也可以在玉林寻找。击败一只即可完成这项支线。',icon='dynasty:jade')
    for q in rows:q['x']=(q['x']-12.5)*.72;q['y']*=.72
    chapters.append(dict(file='dynasty_boss_ascent',id=code(4,0x590),title='四象镇渊 · Boss 征途',goal='主线在上，异兽支线独立；四象归位汇聚终章。',group=1,main=False,order=9,quests=rows,quest_links=[],layout='boss_ascent'))
    out=Path(__file__).resolve().parents[2]/'src/main/resources/data/dynasty/advancements'
    for key in ['ritual_qinglong','ritual_baihu','ritual_zhuque','ritual_xuanwu','ritual_final_offering']:
        path=out/(key+'.json')
        text=json.dumps({'criteria':{'performed':{'trigger':'minecraft:impossible'}}},indent=2)+'\n'
        if not path.is_file() or path.read_text()!=text:
            path.write_text(text)
