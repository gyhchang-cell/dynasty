"""Chensha elite branches must use real, ownership-scoped kill detectors."""
import json
import re
import unittest
import zipfile
from pathlib import Path
import quest_cod2
import quest_story
import quest_journey

ROOT=Path(__file__).resolve().parents[2]


class ChenshaQuestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book=quest_story.build_book()
        cls.quests={q['id']:q for c in cls.book for q in c['quests']}

    def test_real_kills_are_scoped_to_the_authored_garrison(self):
        definitions=quest_cod2.garrison_advancements()
        for role,entity,flag in [('jinwu','pilin_zhijinwu','0b'),('hammer','juchui_jinjia_lishi','1b')]:
            name='defeat_chensha_'+role
            path=ROOT/f'src/main/resources/data/dynasty/advancements/dungeons/{name}.json'
            actual=json.loads(path.read_text());self.assertEqual(definitions[name],actual)
            criterion=actual['criteria']['kill']
            self.assertEqual('minecraft:player_killed_entity',criterion['trigger'])
            self.assertEqual({'type':'dynasty:'+entity,'nbt':'{ForgeData:{ChenshaGarrison:{Hammer:'+flag+'}}}'},criterion['conditions']['entity'])

    def test_optional_branches_do_not_gate_main_progression_or_invent_coffin_loot(self):
        guide=quest_journey.ident('cod2:chensha:route')
        ids={quest_journey.ident('cod2:chensha:'+role) for role in ('jinwu','hammer')}
        for key in ids:
            q=self.quests[key]
            self.assertEqual([guide],q['deps']);self.assertEqual('advancement',q['kind'])
            self.assertEqual('[]',q['rewards']);self.assertEqual('exploration_branch',q['role'])
        for q in self.quests.values():
            if q['role']=='main':self.assertTrue(ids.isdisjoint(q['deps']))

    def test_guide_links_resolve_to_both_guard_quests(self):
        guide=self.quests[quest_journey.ident('cod2:chensha:route')]
        links={json.loads(t)['clickEvent']['value'] for t in guide['description'] if t.startswith('{"')}
        self.assertTrue({quest_journey.ident('cod2:chensha:'+role) for role in ('jinwu','hammer')}<=links)

    def test_artisan_route_opens_the_existing_gear_objective(self):
        guide = self.quests[quest_journey.ident('cod2:chensha:route')]
        gear = next(q for q in self.quests.values() if q.get('cod4_item') == 'qimen_gear')
        links = [json.loads(line)['clickEvent']['value'] for line in guide['description'] if line.startswith('{"')]
        self.assertIn(gear['id'], links)
        self.assertEqual('dynasty:cod4_obtain_qimen_gear', gear['target'])
        self.assertNotIn(guide['id'], gear['deps'])

    def test_wheel_and_cable_guides_link_in_both_directions(self):
        site = next(q for q in self.quests.values() if q.get('cod4_item') == 'broken_waterwheel')
        cable = next(q for q in self.quests.values() if q.get('cod4_item') == 'qimen_cable')
        for source, destination in ((site, cable), (cable, site)):
            links = [json.loads(line)['clickEvent']['value'] for line in source['description'] if line.startswith('{"')]
            self.assertIn(destination['id'], links)
        self.assertEqual('dynasty:cod4_broken_waterwheel', site['target'])

    def test_both_rubbing_pages_point_to_the_mob_that_drops_the_item(self):
        mob = 'juli_bixi_kuilei'
        rubbing = 'dynasty:ancient_stele_rubbing'
        loot = json.loads((quest_story.DATA / f'loot_tables/entities/{mob}.json').read_text())
        drops = [e['name'] for pool in loot['pools'] for e in pool['entries']]
        self.assertIn(rubbing, drops)
        pages = [q for q in self.quests.values() if q['target'] == rubbing]
        self.assertEqual(2, len(pages))
        for page in pages:
            text = ' '.join(page['description'])
            self.assertIn(quest_story.LANG['entity.dynasty.' + mob], text)
            self.assertNotIn('结构罗盘', text)
            paper = next(q for q in self.quests.values() if q.get('for_quest') == page['for_quest'] and q['target'] == 'minecraft:paper')
            self.assertEqual(page['deps'], paper['deps'])
            self.assertNotIn(page['id'], self.quests[page['for_quest']]['deps'])
            self.assertIn('四张符纸', text)
            self.assertIn('朱砂', text)
            self.assertNotIn('界碑', text)

    def test_workshop_links_match_packaged_materials_and_compatible_bolts(self):
        pages = {q['cod4_item']: q for q in self.quests.values() if q.get('cod4_item')}
        ingredients = {'qimen_gear', 'qimen_cable', 'repeating_crossbow', 'crab_shell'}
        ammo_pairs = {'repeating_crossbow': 'repeating_bolt', 'siege_crossbow': 'heavy_bolt'}
        with zipfile.ZipFile(ROOT / 'modpack/mods/dynasty-1.4.0.jar') as jar:
            for item in (*ammo_pairs, *ammo_pairs.values(), 'rope_dart', 'flying_claw', 'meteor_hammer', 'mandarin_duck_axe'):
                recipe = json.loads(jar.read(f'data/dynasty/recipes/cod4/{item}.json'))
                links = [json.loads(s) for s in pages[item]['description'] if s.startswith('{"')]
                materials = {x['item'] for x in recipe['ingredients']}
                self.assertEqual(
                    {pages[k]['id'] for k in ingredients if 'dynasty:' + k in materials},
                    {l['clickEvent']['value'] for l in links if l['text'].startswith('备料 · ')}, item)
                for bow, bolt in ammo_pairs.items():
                    if item in (bow, bolt):
                        other = bolt if item == bow else bow
                        self.assertIn(pages[other]['id'], [l['clickEvent']['value'] for l in links])

    def test_workshop_navigation_reaches_steel_and_dragon_crystal_sources(self):
        by_item = {q['cod4_item']: q for q in self.quests.values() if q.get('cod4_item')}
        materials = {q['target']: q for q in self.quests.values() if q['role'] == 'main'}
        steel, crystal = [materials['dynasty:' + name] for name in ('refined_steel','dragon_crystal')]
        cable = by_item['qimen_cable']
        for page, target in ((steel, cable), (cable, steel), (by_item['siege_crossbow'], crystal),
                             (by_item['meteor_hammer'], crystal)):
            links = [json.loads(s)['clickEvent']['value'] for s in page['description'] if s.startswith('{"')]
            self.assertIn(target['id'], links)

    def test_optional_minister_shop_links_match_the_registered_offers(self):
        source = (ROOT / 'src/main/java/com/dynasty/expansion/ProgressionMerchant.java').read_text()
        gated = source.split('DynastySchoolProgression.rank(player,"guard")>=3)', 1)[1].split('}', 1)[0]
        prices = dict(re.findall(r'offer\("([a-z_]+)",(\d+)\)', gated))
        minister = self.quests['1000000000000137']
        observed = {}
        for quest in self.quests.values():
            links = [json.loads(s) for s in quest['description'] if s.startswith('{"')]
            for link in links:
                if link['text'].startswith('大臣处另购'):
                    self.assertEqual(link['clickEvent']['value'], minister['id'])
                    self.assertNotIn(minister['id'], quest['deps'])
                    observed[quest['cod4_item']] = re.search(r'(\d+)枚铜钱', link['text'])[1]
        self.assertEqual(prices, observed)
        self.assertIn('用主手右键大臣', re.sub(r'&[0-9a-fklmnor]', '', ''.join(minister['description'])))

    def test_minister_directions_match_biomes_in_the_packaged_dimensions(self):
        directions = ''.join(self.quests['1000000000000137']['description'])
        with zipfile.ZipFile(ROOT / 'modpack/mods/dynasty-1.4.0.jar') as jar:
            names = json.loads(jar.read('assets/dynasty/lang/zh_cn.json'))
            for dim, biomes in {'celestial_dynasty': ('celestial_plains', 'jade_forest'),
                                'dragon_palace': ('dragon_palace_hall',), 'jiuxiao': ('jiuxiao_skyland',)}.items():
                world = json.loads(jar.read(f'data/dynasty/dimension/{dim}.json'))
                palette = {r['biome'] for r in world['generator']['biome_source']['biomes']}
                for biome in biomes:
                    self.assertIn('dynasty:' + biome, palette)
                    data = json.loads(jar.read(f'data/dynasty/worldgen/biome/{biome}.json'))
                    self.assertTrue(any(r['type']=='dynasty:minister' and r['weight']>0 for r in data['spawners']['creature']))
                    self.assertIn(names['biome.dynasty.' + biome], directions)

    def test_silk_pouch_total_from_string_uses_the_three_packaged_recipes(self):
        from collections import Counter
        amounts = Counter({'dynasty:silk_pouch': 1})
        with zipfile.ZipFile(ROOT / 'modpack/mods/dynasty-1.4.0.jar') as jar:
            for item in ('silk_pouch', 'silk', 'raw_silk'):
                recipe = json.loads(jar.read(f'data/dynasty/recipes/{item}.json'))
                self.assertEqual('dynasty:' + item, recipe['result']['item'])
                batches, extra = divmod(amounts.pop('dynasty:' + item), recipe['result'].get('count', 1))
                self.assertEqual(0, extra)
                for ingredient in recipe['ingredients']:
                    amounts[ingredient['item']] += batches
        self.assertEqual({'minecraft:string': 28}, dict(amounts))
        pouch = self.quests['1000000000c4001e']
        self.assertEqual(['1000000000010001'], pouch['deps'])
        self.assertIn('28根', ''.join(pouch['description']))

    def test_named_recipe_results_are_shown_on_their_ingredient_pages(self):
        ordinary = quest_story.recipe_index()
        for material, variant in [('wolf_fang', 'gray_wolf_fang_charm'),
                                  ('crab_shell', 'crab_soldier_shell_charm'),
                                  ('python_gall', 'warm_wine'),
                                  ('locust_dust', 'poison_smoke_bomb')]:
            with self.subTest(variant=variant):
                recipe_id = 'cod4/' + variant
                recipe = json.loads((quest_story.DATA / 'recipes' / (recipe_id + '.json')).read_text())
                result = recipe['result']
                self.assertNotIn(recipe_id, [r['id'] for r in ordinary.get(result['item'], [])])
                name = quest_story.LANG[json.loads(result['nbt']['display']['Name'])['translate']]
                page = next(q for q in self.quests.values() if q.get('cod4_item') == material)
                self.assertTrue(any('→' in line and name in line for line in page['description']))

    def test_supply_alternatives_keep_their_own_inputs_and_yield(self):
        from quest_journey_help import display_name
        pages = {q['cod4_item']: q for q in self.quests.values() if q.get('cod4_item')}
        with zipfile.ZipFile(ROOT / 'modpack/mods/dynasty-1.4.0.jar') as jar:
            for supply, alternate, material in [('army_ration', 'kappa_ration', 'kappa_scale'),
                                               ('antidote_pill', 'locust_antidote', 'locust_dust')]:
                lines = [re.sub(r'&[0-9a-fklmnor]', '', s) for s in pages[supply]['description'] if '→' in s]
                self.assertEqual(2, len(lines))
                for key, line in zip((supply, alternate), lines):
                    recipe = json.loads(jar.read(f'data/dynasty/recipes/cod4/{key}.json'))
                    ingredients, result = line.split(' → ')
                    names = [display_name(entry['item']) + '×1' for entry in recipe['ingredients']]
                    self.assertCountEqual(names, ingredients.removeprefix('或：').split('＋'))
                    self.assertEqual(display_name(recipe['result']['item']) + '×' + str(recipe['result']['count']) + '。', result)
                for src, dest in [(supply, material), (material, supply)]:
                    self.assertIn(pages[dest]['id'], [json.loads(s)['clickEvent']['value'] for s in pages[src]['description'] if s.startswith('{"')])

    def test_exported_book_and_c9_chapter_match_the_generator(self):
        actual=json.loads((ROOT/'docs/quests-remaster/book.json').read_text())
        exported=next(c for c in actual if c['file']=='dynasty_c9')
        generated=next(c for c in self.book if c['file']=='dynasty_c9')
        self.assertEqual(generated,exported)
        self.assertEqual(quest_story.encode(generated),(ROOT/'modpack/config/ftbquests/quests/chapters/dynasty_c9.snbt').read_text())

    def test_wangsi_uses_registered_underworld_structure_without_unfinished_rewards(self):
        visit=self.quests[quest_journey.ident('cod2:wangsi:visit')]
        guide=self.quests[quest_journey.ident('cod2:wangsi:route')]
        self.assertEqual('dynasty:visit_yinsi_wangsi_cheng',visit['target'])
        self.assertEqual([visit['id']],guide['deps'])
        for q in (visit,guide):
            self.assertEqual('[]',q['rewards']);self.assertEqual('exploration_branch',q['role'])
        advancement=json.loads((ROOT/'src/main/resources/data/dynasty/advancements/visit_yinsi_wangsi_cheng.json').read_text())
        self.assertEqual({'dimension':'dynasty:underworld','structure':'dynasty:yinsi_wangsi_cheng'},
            advancement['criteria']['visit']['conditions']['player'][0]['predicate'])
        placement=json.loads((ROOT/'src/main/resources/data/dynasty/worldgen/structure_set/yinsi_wangsi_cheng.json').read_text())
        self.assertEqual('dynasty:yinsi_wangsi_cheng',placement['structures'][0]['structure'])
        self.assertIn('主河水位不变',''.join(guide['description']))
        for q in self.quests.values():
            if q['role']=='main':self.assertTrue({visit['id'],guide['id']}.isdisjoint(q['deps']))


if __name__=='__main__':unittest.main()
