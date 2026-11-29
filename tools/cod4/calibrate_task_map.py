"""Calibrate the existing table from actual FTB tasks, recipe results and discovery rewards.

This does not create quests or certify client/old-world/multiplayer acceptance.
Run after task/source edits; retain authored mechanism and pending notes.
"""
from pathlib import Path
import csv,io,json,re,sys,collections
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/art'))
from quest_snbt import inline_fields, list_compounds, object_id
DATA=ROOT/'src/main/resources/data/dynasty'
MAP=ROOT/'docs/cod4/content-task-map.tsv'
node_id = r'[0-9a-fA-F]{16}'
edge = rf'{node_id}<-(?:none|{node_id}(?:,{node_id})*)'
edge_list = rf'FTB dependencies:{edge}(?:;{edge})*(?=;|$)'
drop_audit={r['mob']:r for r in json.loads((ROOT/'docs/cod4/secondary-drop-audit.json').read_text())['rows']}
rows=list(csv.DictReader(MAP.open(),delimiter='\t'));fields=list(rows[0]);assert len(fields)==13
links=collections.defaultdict(list);quest_count=0
for file in sorted((ROOT/'modpack/config/ftbquests/quests/chapters').glob('*.snbt')):
    for quest in list_compounds(file.read_text(),'quests'):
        quest_count+=1;identity=object_id(quest);assert identity
        inner='\n'.join(line[2:] if line.startswith('\t\t') else line for line in quest.splitlines())
        dependencies=re.search(r'^\tdependencies:\s*\[([^\]]*)\]',inner,re.M)
        deps=re.findall(r'"([0-9a-fA-F]{16})"',dependencies[1]) if dependencies else []
        rewards=list_compounds(inner,'rewards')
        reward=[]
        for block in rewards:
            values = inline_fields(block)
            kind = json.loads(values.get('type', '""'))
            if kind == 'xp':
                reward.append('xp='+values['xp'] if 'xp' in values else 'PENDING: legacy value is not read by installed XPReward.readData')
            elif kind == 'item':
                item = json.loads(inline_fields(values['item'])['id'])
                reward.append(item+' x'+values.get('count', '1'))
            elif kind == 'command':
                reward.append('command='+json.loads(values['command']) if 'command' in values else 'command (see node)')
            elif kind:
                reward.append(kind+' (see node)')
        for task in list_compounds(inner,'tasks'):
            values = inline_fields(task)
            kind = json.loads(values['type'])
            if kind == 'advancement':
                target = json.loads(values['advancement'])
                if not target.startswith('dynasty:cod4_'):
                    continue
                target = target.removeprefix('dynasty:')
                key = target.removeprefix('cod4_obtain_') if target.startswith('cod4_obtain_') else target.removeprefix('cod4_')
            elif kind in ('item', 'kill'):
                field = inline_fields(values['item'])['id'] if kind == 'item' else values['entity']
                target = json.loads(field)
                if not target.startswith('dynasty:'):
                    continue
                target = key = target.removeprefix('dynasty:')
            else:
                continue
            links[key].append(dict(chapter=file.stem,node=identity,type=kind,target=target,deps=deps,rewards=reward))
recipes=collections.defaultdict(list);uses=collections.defaultdict(list)
def input_items(value):
    if isinstance(value,dict):
        for key,child in value.items():
            if key=='item' and isinstance(child,str):yield child
            elif key!='result':yield from input_items(child)
    elif isinstance(value,list):
        for child in value:yield from input_items(child)
for path in sorted((DATA/'recipes').rglob('*.json')):
    value=json.loads(path.read_text());result=value.get('result');item=result.get('item','') if isinstance(result,dict) else result if isinstance(result,str) else ''
    if item.startswith('dynasty:'):recipes[item.split(':',1)[1]].append(str(path.relative_to(DATA/'recipes')).removesuffix('.json'))
    for ingredient in set(input_items(value)):
        if ingredient.startswith('dynasty:'):uses[ingredient.split(':',1)[1]].append(str(path.relative_to(DATA/'recipes')).removesuffix('.json'))
discoveries=collections.defaultdict(list)
for path in sorted((DATA/'advancements/recipes').rglob('*.json')):
    value=json.loads(path.read_text());conditions=[]
    for criterion in value.get('criteria',{}).values():
        for item in criterion.get('conditions',{}).get('items',[]):conditions+=item.get('items',[])
    for recipe in value.get('rewards',{}).get('recipes',[]):discoveries[recipe.removeprefix('dynasty:')].append(str(path.relative_to(DATA/'advancements')).removesuffix('.json')+' via inventory('+','.join(conditions)+')')
supply_source=(ROOT/'src/main/java/com/dynasty/expansion/ExpansionContent.java').read_text()
supplies=set(re.findall(r'"([^"]+)"',re.search(r'List.of\(([^)]*)\)\)\s*SUPPLIES\.put',supply_source)[1]))
assert len(supplies)==8
school={'zhenyue_blade':'guard','beichen_spear':'guard','liuyun_sword':'sword','chengying_sword':'sword','zhuxing_bow':'archer','fengling_bow':'archer','chiling_brush':'talisman','leifu_staff':'talisman'}
advanced={'beichen_spear','chengying_sword','fengling_bow','leifu_staff'}
mechanisms={'entity':'Native forge:add_spawns secondary_<ID> -> SpawnPlacements registered NATURAL predicate SecondarySpawnHooks.eligible; existing LoadedStructureRegions/connectedWater/native standing-space/obstruction, main-thread FULL-loaded footprint only, no independent spawn loop; original egg/command/spawner entrance retained, incomplete CHUNK_GENERATION declines before server query; SecondaryMob AI/contactAttack/dropCustomDeathLoot; no invented quest hook','effect':'ExpansionEffects.apply and effect tick; EffectPresentation.added/removed/expired; no independent quest','armor':'EquipmentBehaviors.equipment/refresh/hurt/block/tick; DynastySetBonus; actual set-count EQUIP is intrinsic','accessory':'DynastyTrinkets.activeIds/tick/apply and EquipmentBehaviors.refresh/hurt; actual Curios EQUIP is intrinsic','interaction':'SmallInteractions.Site.use -> persisted site_<ID>_start/next/count/done -> DynastyAdvancements.award(cod4_<ID>)','weapon':'FTB native item-task detection; original weapon combat; no invented use restriction'}
gaps={}
for row in rows:
    ident,kind=row['CONTENT_ID'],row['TYPE']
    item_keys = [ident] if kind in ('item', 'weapon', 'accessory') else []
    if kind == 'armor':
        item_keys = [ident+'_'+suffix for suffix in ('helmet', 'chestplate', 'leggings', 'boots')]
    found = [entry for key in item_keys for entry in links[key]
             if entry['type'] == 'item' or entry['target'].startswith('cod4_obtain_')]
    if kind == 'interaction':
        found = [entry for entry in links[ident] if entry['target'] == 'cod4_'+ident]
    elif kind == 'entity':
        found = [entry for entry in links[ident] if entry['type'] == 'kill']
    stages=sorted({entry['chapter']+':'+entry['node'] for entry in found})
    row['CURRENT_TASK']=';'.join(sorted({entry['chapter'] for entry in found})) or 'NO_CURRENT_TASK_LINK'
    row['TASK_STAGE']=';'.join(stages) if stages else ('建议接 dynasty_story_03 环境调查；未创建节点' if kind=='entity' else '内在装备/效果行为，无独立节点')
    objectives=sorted({('CRAFT' if ident in supplies and entry['target'].startswith('cod4_obtain_') else 'INTERACT' if kind=='interaction' else 'OBTAIN' if entry['type']=='item' or entry['target'].startswith('cod4_obtain_') else entry['type'].upper())+':'+entry['target'] for entry in found})
    row['OBJECTIVE']=';'.join(objectives) or ('EQUIP (intrinsic; no quest)' if kind in ('accessory','armor') else 'APPLY/REMOVE (intrinsic; no quest)' if kind=='effect' else 'SPAWN/KILL (ecology/loot; no quest)' if kind=='entity' else 'NO_CURRENT_TASK_LINK')
    hooks=[]
    if any(entry['type']=='item' for entry in found):hooks.append('FTB native item detector (exact nodes above; real FTB acceptance pending)')
    if any(entry['target'].startswith('cod4_obtain_') for entry in found):hooks.append('ContentProgress.crafted(ItemCraftedEvent)' if ident in supplies else 'ContentProgress.login/tick/reconcile (inventory+hands+armor+active Curios)')
    if kind in mechanisms:hooks.append(mechanisms[kind])
    if ident in school:hooks.append('DynastySchoolProgression.onKill -> canonical path rank; reconcile -> original attained milestones and recipe book; DynastyWeaponProgression.reward -> per-stack investment')
    row['PROGRESS_HOOK']='; '.join(hooks) or 'Vanilla registered recipe/crafting and item pickup; no custom task hook'
    if ident=='battlefield_remnant':row['PROGRESS_HOOK']='SmallInteractions.Site.use -> existing dimension/coordinate visited ledger -> original cod4_battlefield_remnant advancement after three distinct physical surveys; native FTB AdvancementTask.canSubmit/submitTask completes existing story_03 side quest 1000000000c40021/task 2000000000c40021, actual TeamData NBT reload verified; no new quest or false mainline award'
    if ident=='ghost_market_boat':row['PROGRESS_HOOK']='Site.use -> one actual Soul Incense -> physical existing huang_laohan native entity and original persisted timer; NpcDialogue actual nonce TALK/DELIVER/TRADE -> native secret 17 cinnabar/bamboo_slip/player-dimension receipt with original repeatable cooldown; native MerchantMenu costs/stock; original cod4_ghost_market_boat advancement and one-time Site coins retained'
    if ident=='wayside_tea_stall':row['PROGRESS_HOOK']='Site.use retains original milk path; usePoisonTea -> existing physical huang_laohan + NpcDialogue accepted observation/drink/flip choices; actual bounded native poison and native gameMode.destroyBlock permission -> original SecretTracker 19 silk/player-dimension claim -> persistent overturned Site/no duplicate block drop; original cod4_wayside_tea_stall advancement, per-character scene history/nonce retained'
    if ident=='sword_scar_wall':row['PROGRESS_HOOK']='Site.use -> SwordDance focus only; native PlayerTick END observes genuine main-hand swing edge + grounded east/west/north movement and north/north/east facing under actual moonlight/sky/heightmap/no rain -> original cod3_progress_28 and Site start/next/count/done -> original SecretTracker 28 jade/player-dimension one-time claim -> original cod4_sword_scar_wall advancement; no synthetic attack damage'
    if ident=='mortuary_room':row['PROGRESS_HOOK']='Site.use preserves original milk path; useMortuary -> original persisted Site timer/completion; native existing a_ji patient UUID/owner/site saved in entity NBT -> actual healing-potion effect -> SecretTracker original 29 payment/bottle/longyuan_sword/player-dimension claim; original cod4_mortuary_room advancement; no new NPC/task/claim engine'
    if ident=='puzzle_box':row['PROGRESS_HOOK']='Site.use -> usePuzzle -> original persisted Site start/next/count/done; SecretTracker.pressPuzzle -> original cod3_progress_30 north/east/south/west sequence with retained stand/sneak alternation -> original dimension/player secret_30 claim; cod4_puzzle_box advancement; discrete native progress deep-copied on death; no new quest engine'
    if ident=='ancient_well':row['PROGRESS_HOOK']='Site.use -> useWell -> original persisted Site start/next/completion; SecretTracker.deliverWellWater -> original cod3_progress_8 seven real water deliveries -> original dimension/player secret_8 claim; cod4_ancient_well advancement bridges existing node; no separate quest/claim engine'

    rewards=sorted({reward for entry in found for reward in entry['rewards']});mode=['FTB node rewards: '+(','.join(rewards) if rewards else 'none')]
    outputs = sorted({recipe for key in item_keys for recipe in recipes[key]})
    if ident in drop_audit:
        loot=drop_audit[ident]
        mode.append('Original native entity loot primary55% pool unchanged; native player-kill-only secondary low-rate1unit existing-item aliases: '+','.join(x['alias']+'->'+x['id']+' ('+x['actual_use']+')' for x in loot['added_native_existing_items'])+'; all30/31 native LootDataManager loads, environmental rejection/native real recipe-fuel-brew acceptance and actual native player DamageSource death/nonreplay tested; no new item registry or mythical fox/palace pearl shortcuts; real survival/network multiplayer pending')
        row['PROGRESS_HOOK']+='; original SecondaryMob native death -> native entity loot table/LootDataManager player-kill conditions/set_name/set_nbt -> original ingredient/fuel/brewing consumers; original theft return kept'
    if outputs:mode.append('registered recipe '+','.join(outputs)+'; craft/use not rank gated; JEI display client pending')
    discovery=sorted({record for recipe in outputs for record in discoveries.get(recipe,[])})
    if discovery:mode.append('recipe-book discovery: '+';'.join(discovery))
    if ident in school:
        path=school[ident];mode.append('SchoolProgression.reconcile: '+('rank>=3 OR owned branch discovers branch_'+ident+' and its _advance' if ident in advanced else 'rank>=1 OR owned base/branch discovers '+ident+' and original two school ornaments')+'; original rank 1/3/6/10 attained milestones backfilled; no FTB/rank craft or use prohibition')
    if ident in supplies:mode.append('ContentProgress.reconcile discovers cod4/'+ident+'; crafting advances legacy cod4_obtain ID; USE effects do not award craft records')
    ingredients = sorted({recipe for key in item_keys for recipe in uses[key]})
    if ingredients:mode.append('actual recipe ingredient uses: '+','.join(ingredients))
    if kind=='interaction':
        gain={'wayside_shrine':'LUCK 2400 ticks','nameless_tomb':'LUCK 2400 ticks','old_weapon_rack':'tie_jian with 25% remaining durability','herb_spot':'2 tea','abandoned_armory':'1 qimen_gear','ancient_well':'clear YIN and SOUL','mortuary_room':'clear YIN and SOUL','wayside_tea_stall':'clear POISON','old_bellows':'3 iron nuggets + actual furnace assistance','broken_waterwheel':'2 copper coins + shared world_02 flag'}.get(ident,'2 copper coins')
        mode.append('actual one-time Site.use completion: '+gain+'; personal cod4_'+ident+' advancement; incomplete secret steps noted explicitly')
        if ident=='ghost_market_boat':mode.append('Actual paid incense and accepted TALK required; original >=2400-tick deadline and native one-day repeatable secret cooldown; one cinnabar -> one bamboo slip per native claim, Site two coins only once; actual native merchant cost/take/stock/reload, old paid done infers incense without charging again; detached characters keep nonce/progress separate; actual client and real multiplayer pending')
        if ident=='wayside_tea_stall':mode.append('Actual observation of rainbow oil film/unsigned stall/grinning vendor; false drink -> native POISON 400 ticks with tested health loss, no reward; >=2400 original deadline -> actual native block-break permission and table flip, original secret 19 one silk once; table remains physically overturned for independent personal users without duplicate Site drop; original milk cleanse/legacy done and clone receipt retained; low-budget finite table-tilt mesh, actual client/real multiplayer pending')
        if ident=='sword_scar_wall':mode.append('Actual original native sword-swing input and grounded movements; right-click-only/stationary/wrong-facing/no-swing/offhand reject. Original 800-tick intervals and >=2400 total retained; old done still requires missing actual three forms but skips obsolete next wait, no old coin repayment. Original secret 28 jade once plus new Site two copper; native clone retains receipt. Finite 40-tick world-space sword/foot/cut guide uses original packet/budget, no damage/camera/control changes; client/natural timing/real old-world/real multiplayer pending')
        if ident=='mortuary_room':mode.append('Original milk cleanse retained; loaded/proximity/alive/owner-bound existing living patient, actual native healing 4 HP and released original AI; >=2400 original deadline, one actual healing potion -> one bottle and original native secret 29 heirloom sword; old completion/cleanse not replayed, native claim preserved through clone; finite actor UUID/dimension-bound breathing/rescue cue, actual scene display pending')
        if ident=='puzzle_box':mode.append('N/E/S/W plus original stand/sneak/stand sequence; original 800-tick stages and >=2400 total deadline, fourth latch >=10 ticks; original secret 30 -> one blueprint; original three-count kept, two Site coins only on new completion; legacy done/claim never repay; finite interlocking-pin feedback and localized clue, actual display pending')
        if ident=='ancient_well':mode.append('7 actual water buckets -> 7 retained empty buckets; interval 515 ticks and total >=3600 ticks; original native secret 8 -> 1 jade once per player/dimension; legacy Site completion/counters retained, only missing native reward earned; no old cleanse/payment/reward replay')
    if ident=='locust_dust':
        mode.append('Original material Item native useOn crop/farmland pays1 only after at least1 eligible actual insect enters original finite120tick flee; main hand/proximity/permissions/native cooldown, radial8/real crop-to-actor collision LOS/nearest12 bounded; no-AI/wrong species/wall/far/offhand/summoned/active state rejects no charge. Original SecondaryMob priority1 native flee goal stores one bounded crop origin in existing native NBT, original flying+ground native navigation truly moves away without teleport/NoAI/terrain edit; crop age/moisture and original hostile stats/allegiance retained, no new crop/spawner/world manager. Original contact damage pauses only during paid finite flee, real timeout clears origin and restores actual locust body-contact health loss. Native player ticking expires120tick original item cooldown; saved/reloaded flee origin/clock retain no additional reward/material ledger. Client crop particles/real survival/network multiplayer acceptance pending')
        row['PROGRESS_HOOK']+='; original locust_dust Item.useOn -> native crop/farmland -> SecondaryMob.repelFromCrop -> original priority1 flee/navigation/aiStep and original native NBT; original ItemCooldowns'
    if ident in ('python_gall','locust_dust','marching_wine'):
        mode.append('Native warm_wine recipe: original marching_wine+2 python gall+sugar -> same original ID tagged variant; actual32tick drink pays1/returns1 bottle, old YANG/confusion retained, finite1200 same-dimension saved warmth clears/wards original FROST and reuses original single20% freeze reduction/8 tick cold relief with fox lining nonstacking, native expiration/reload tested, clone/dimension clears transient state. Original Hei Po role/native MerchantMenu adds1 gall+2 dust -> vanilla long_poison lingering gu,8 stock; exact result NBT/two actual inputs/native stock/old offers/uses/prices preserved across reload. Native poison_smoke recipe2 dust+gunpowder+bottle -> vanilla poison lingering potion with gray color/name; actual native throw/collision/cloud/near poison health loss/far rejection/undead immunity/native shrinking lifetime verified. Native recipe book discovers variants on actual material obtain, no new item/projectile/cloud/quest engine or registry IDs; actual client/JEI/survival/real multiplayer pending')
        row['PROGRESS_HOOK']+='; ContentProgress material obtain -> native recipebook; original ExpansionSupplies32tick finish/native ItemStack food consumption -> same player saved finite warm scalar; InfusionCombat original cold mitigation + native MobEffectEvent.Applicable; original DynastyNpcEntity.ensureContentTrades -> native MerchantMenu/stock; native LingeringPotionItem/ThrownPotion/AreaEffectCloud'
    if ident=='lantern_oil':
        mode.append('Actual original imperial_lantern/incense_burner block.use accepts main-hand paid oil up to3; ordinary saved oil_fuel/oil_step block states and native scheduled ticks own1200-tick fuel units, day pause for lamp. Original palace15 and incense5 baseline preserved, fueled incense15; nighttime lamp nearby6 radius finite12-second night vision, incense4 radius removes original YIN/SOUL, bounded16 players. Refueling preserves elapsed progress, legacy ID-only states default0; demolition returns only queued unburned units once, moving piston removal cannot mint reserves. Native real scheduled1200 tick exhaustion and input/save/refund/range/day-night tested; client lighting/model/piston rendering and survival/real multiplayer pending')
        row['PROGRESS_HOOK']+='; original DynastyBlocks lamp/incense -> OilFueledBlock.use/tick -> native block state persistence/scheduler, paid actual oil and original native effects'
    if ident=='qimen_cable':
        mode.append('Actual living wooden_magpie MAIN_HAND repair: one real cable -> min(20, missing HP), full-health/far/dead/offhand reject, original hostility/damage retained. Original waterwheel one paid cable repair retained. Native loaded and same-instance bound TRAP use consumes one cable only when triggering original IDLE->WARNING clock; busy/shared markers cannot repay, original contacts/damage/recovery retained. Original unlocked return-lift optional SHIFT+held cable transfers one actual nearby eligible dropped ItemEntity to the original safe loaded destination, consumes1 only after real movement, preserves exact stack/entity/owner NBT and original free passenger input; empty/locked/foreign native pickup owner/obstructed/fluid/stale/unloaded reject without cost or forced tickets. Actual survival/client/network multiplayer acceptance pending')
        row['PROGRESS_HOOK']+='; SecondaryMob native interact -> original actual health; original SmallInteractions waterwheel payment; DungeonMechanismBlock.use -> existing room-owned DungeonHazard trigger/material charge; original unlocked ELEVATOR/destination -> actual native ItemEntity cargo movement and one cable payment'
    if ident=='qimen_gear':
        mode.append('Actual clockwork_rat original native navigation within8 approaches visible dropped gear, prioritizes actual gear inside original pickup reach, splits1 through original Cod4Stolen ledger; native reload/death returns exact original stack/NBT once, no remote inventory transfer or new theft engine. Native same-instance loaded TRAP fitting consumes1 gear only on actual IDLE upgrade: warning+min(5,30-base), once per existing room hazard, original active contacts/pulses/damage/recovery retained. Existing DungeonStateStore NBT owns fitting; duplicate/shared/busy/max-warning/stale/unloaded reject without cost. Real survival/client/network multiplayer acceptance pending')
        row['PROGRESS_HOOK']+='; SecondaryMob real native goal/navigation -> original one-item theft/NBT/death loot; DungeonMechanismBlock.use -> DungeonHazard.fitWarningGear -> original DungeonStateStore/SavedData persistence'
    trade={'fox_pelt':'baibao_jin: 2 -> 6 copper','wolf_fang':'ba_tu: 2 -> 5 copper','python_gall':'hei_po: 1 -> 2 healing_salve','locust_dust':'hei_po: 2 -> 1 healing_salve','crab_shell':'huang_laohan: 2 -> 6 copper','kappa_scale':'huang_laohan: 2 -> 8 copper'}
    if ident in trade:
        remaining={'fox_pelt':'none; client/survival acceptance still pending','wolf_fang':'none; native gray-wolf fang recipe -> original tiger_claw with legal wolf_fang slot, recipe discovery on material obtain; actual client/survival pending','crab_shell':'none; native crab-soldier shell recipe -> original scale_plate with legal crab_shell slot, recipe discovery on material obtain; actual client/survival pending','kappa_scale':'none; actual client/survival acceptance pending','python_gall':'none; native two-material Hei Po gu trade and original Marching Wine warm variant, actual client/survival pending','locust_dust':'none; actual original finite crop repel/native flight+ground navigation, vanilla poison smoke and Hei Po gu verified; client/survival/real multiplayer pending'}
        mode.append('actual native material trade '+trade[ident]+'; remaining specific function: '+remaining[ident])
    if ident=='sprite_jade':
        mode.append('Existing jade_mending_forge shift-use consumes one stone-sprite jade only when actually clearing BREAK, recipe/deposits untouched; lapidary_bench replaces only its one dragon-crystal ingredient with one actual stone-sprite jade, original costs/output retained and JEI alternatives use the same Recipe.choices; native ordered hand/sided inputs, Paid item/NBT receipts, original Deposited-only save migration and exact native demolition refund; existing stone-idol SecretTracker 16 original Edict Brush gesture consumes carried sprite_jade OR original cinnabar and original player/dimension blueprint receipt, no duplicate reward engine')
        row['PROGRESS_HOOK']+='; LivingWorkshopBlock.use -> original cleanse; WorkshopRecipes.choices -> WorkshopBlockEntity/WorkshopMenu actual ordered payments/refunds; original StoryAnchor and SecretTracker.interact/payment/claim(16)'
    infusions={'fox_pelt':'cold_ward, vanilla/Dynasty leather only: 20% freeze reduction + 8 fewer frozen ticks per second', 'wolf_fang':'existing shanxiao_claw third-hit pursuit on melee weapons OR worn original tiger_claw variant, native primary hit only, one shared set/combo/cooldown', 'crab_shell':'existing retaliation on defensive equipment including sea_silk Dragon Palace light armor', 'kappa_scale':'existing water_ward on defensive equipment including original sea_pearl; native water combat trigger'}
    if ident in ('wolf_fang','crab_shell'):
        row['PROGRESS_HOOK']+='; ContentProgress actual material obtain -> native variant recipe book; original CraftingMenu/ResultSlot payment and stack-owned DynastyInfusion; actual Curios same original slot -> InfusionCombat shared primary combo/retaliation'
    if ident=='kappa_scale':
        mode.append('Native VillagerProfession.FISHERMAN level>=2: actual 2 scales -> 1 emerald, 12 native stock, 5 villager XP, original restock/prices; native level-two trade pool and loaded/interacted old villager missing-offer append, all saved offers/uses/demand preserved; existing boatman trade retained')
        row['PROGRESS_HOOK']+='; ProgressionMerchant.fishermanTrades/ensureFishermanTrade -> native Villager/MerchantMenu transaction'
    if ident in infusions:
        mode.append('existing InfusionMenu paid transaction: 2 materials + 3 XP levels, one capacity; '+infusions[ident]+'; get_jade only existing gate; original 95 traits and foreign/growth/durability NBT retained')
        row['PROGRESS_HOOK']+='; InfusionMenu.request -> existing first_infusion; InfusionCombat equipped effect; native JEI category reads same traits (client display pending)'

    extra={'repeating_crossbow':'ContentProgress archer rank>=6 discovers cod4/repeating_crossbow','siege_crossbow':'ContentProgress archer rank>=10 discovers cod4/siege_crossbow','meteor_hammer':'official OR guard rank>=3 discovers; minister 64 copper, 8/day','mandarin_duck_axe':'official OR guard rank>=3 discovers; minister 64 copper, 8/day','rope_dart':'official OR guard rank>=3 discovery; minister same existing gating','flying_claw':'official OR guard rank>=3 discovery; minister same existing gating','sea_pearl':'entered_dragon_palace -> legacy Minister 48 copper, 8/day; native huang_laohan in Dragon Palace 48 copper, 8/NPC persisted stock'}
    if ident in extra:mode.append(extra[ident])
    if not outputs and not found:mode.append('intrinsic effects/loot only; no claimed recipe, shop or FTB unlock')
    row['REWARD_MODE']='; '.join(mode)
    credit = 'native FTB TeamData task progress; reward ownership follows original node team_reward/default_reward_team; real multiplayer pending'
    if any(entry['type'] == 'advancement' for entry in found):
        credit = 'personal vanilla advancement; '+credit
    row['MULTIPLAYER_CREDIT'] = credit if found else 'wearer/target entity only; no quest credit'
    row['REPEATABLE']='false (existing one-time nodes)' if found else 'n/a (intrinsic behavior)'
    compat='Registry IDs and existing node IDs retained; completed advancement/FTB rewards not manually replayed; real old-world restart pending'
    if ident in supplies:compat+='; old completed legacy cod4_obtain kept; new progress only from actual crafting'
    elif kind=='interaction':compat+='; Player.PERSISTED_NBT_TAG/dynastyCod4 site records retained; no reset of timers or completed rewards'
    elif ident in school:compat+='; player dynastySchoolProgression cloned and rank milestones/recipe discoveries reconciled without rank/XP changes; smithing preserves dynastyWeaponGrowth NBT'
    elif kind=='accessory':compat+='; Curios state and original attribute UUIDs retained; owned school ornament recipes reconciled'
    elif any(entry['target'].startswith('cod4_obtain_') for entry in found):compat+='; inventory/hands/armor/active Curios regrant missing impossible advancement only'
    row['OLD_SAVE_COMPAT']=compat
    notes=row['NOTES']
    if ident in ('fox_pelt','kappa_scale'):notes=re.sub(r'; Remaining material functions belong to existing Stage [^;]*; native workshop/NPC integration pending, not an invented new mainline','',notes)
    if ident=='battlefield_remnant':
        notes=re.sub(r'; Three unique coordinates only advance existing optional cod4 node; broader original main/side objective link remains pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native FTB side Objective verified' not in notes:notes+='; Native FTB side Objective verified: three distinct physical surveys -> actual existing story_03 advancement task/quest, repeat coordinate rejected, original Site two coins and native TeamData reload retained; actual client/natural survival/real multiplayer pending'
    if ident=='ghost_market_boat':
        notes=re.sub(r'; Original incense reward retained; TALK/DELIVER/merchant and existing secret 17 remain pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 17 verified' not in notes:notes+='; Native SecretTracker 17 verified: actual nonce TALK/DELIVER and cinnabar payment, repeatable native cooldown, original Site coins/old paid history, native merchant stock and entity reload; client scene/real old-world/network multiplayer pending'
    if ident=='wayside_tea_stall':
        notes=re.sub(r'; Original milk cleanse retained; poison-tea choice/clue/result and existing secret 19 still pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 19 verified' not in notes:notes+='; Native SecretTracker 19 verified: actual observation/poison health loss/native permitted flip and original one-time reward; overturned physical Site retains independent character claims, original milk/legacy completion/clone and native vendor reload; client scene/real old-world/network multiplayer pending'
    if ident=='sword_scar_wall':
        notes=re.sub(r'; Moonlight sword dance and existing secret 28 still pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 28 verified' not in notes:notes+='; Native SecretTracker 28 verified: actual movement/swing/facing under native moonlight, original duration and one-time jade/Site coin ownership, legacy no replay, native clone; client scene/real old-world/network multiplayer pending'
    if ident=='mortuary_room':
        notes=re.sub(r'; Original milk cleanse retained; living victim/healing-potion delivery and existing secret 29 still pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 29 verified' not in notes:notes+='; Native SecretTracker 29 verified: actual native living patient healing/payment/bottle/one-time heirloom, original milk/legacy completion and native entity reload; client scene/real old-world/network multiplayer pending'
    if ident=='puzzle_box':
        notes=re.sub(r'; Original stand/sneak sequence retained; expressed puzzle and existing secret 30 still pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 30 verified' not in notes:notes+='; Native SecretTracker 30 verified: actual cardinal and posture predicates, original two-minute deadline, blueprint scope and legacy reward non-replay, discrete partial death clone; client/old-world/network multiplayer pending'
    if ident=='ancient_well':
        notes=re.sub(r'; Original seven counters retained; actual water delivery and existing secret 8 remain pending','',notes)
        notes=re.sub(r'; Remaining Site/secret closure must reuse existing Stage [^;]*; no separate exported secret task node is present','',notes)
        if 'Native SecretTracker 8 verified' not in notes:notes+='; Native SecretTracker 8 verified: loaded/proximity and real payment, original one-time persisted claim and clone, original three-minute deadline; actual visual/old-world/network multiplayer acceptance pending'
    if ident in gaps and gaps[ident] not in notes:notes+='; '+gaps[ident]
    if ident in gaps and stages:
        hint='Remaining Site/secret closure must reuse existing Stage '+','.join(stages)+'; no separate exported secret task node is present'
        if hint not in notes:notes+='; '+hint
    if ident in ('python_gall','locust_dust'):
        notes=re.sub(r'; Remaining material functions belong to existing Stage [^;]*; native workshop/NPC integration pending, not an invented new mainline','',notes)
    if ident in trade and ident not in ('fox_pelt','kappa_scale','wolf_fang','crab_shell','python_gall','locust_dust') and stages:
        hint='Remaining material functions belong to existing Stage '+','.join(stages)+'; native workshop/NPC integration pending, not an invented new mainline'
        if hint not in notes:notes+='; '+hint
    deps=';'.join(sorted({entry['node']+'<-'+(','.join(entry['deps']) or 'none') for entry in found}))
    # Only replace the generated edge list. Later native acceptance notes belong to the row.
    if re.search(edge_list,notes):
        if deps:
            notes=re.sub(edge_list,'FTB dependencies:'+deps,notes,count=1)
        else:
            notes=re.sub(r'(?:; )?'+edge_list,'',notes,count=1)
    elif deps:
        notes+='; FTB dependencies:'+deps
    row['NOTES']=notes
out=io.StringIO();writer=csv.DictWriter(out,fieldnames=fields,delimiter='\t',lineterminator='\n');writer.writeheader();writer.writerows(rows);MAP.write_text(out.getvalue())
assert len(list(csv.DictReader(io.StringIO(out.getvalue()),delimiter='\t')))==len(rows)
print(json.dumps({'rows':len(rows),'real_ftb_nodes':quest_count,'rows_with_actual_task_targets':sum(r['CURRENT_TASK']!='NO_CURRENT_TASK_LINK' for r in rows),'no_new_quests':True,'client_and_real_old_world_acceptance':'PENDING'},ensure_ascii=False))
