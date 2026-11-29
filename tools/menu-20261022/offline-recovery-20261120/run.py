#!/usr/bin/env python3
"""Bounded JDK-only recovery checks; no Gradle, Minecraft, GLFW or game instance.

Generated stand-ins exercise the restored methods, but cannot certify Forge API
compatibility, registry contents, rendered appearance, callbacks or live gameplay.
All generated files, logs and Java temporary data stay inside this project.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / 'build/menu-recovery-offline-20261120'
EVIDENCE = ROOT / 'docs/menu-20261022/recovery-offline-20261120'
CLIENT = ROOT / 'src/main/java/com/dynasty/client'
RECEIPT = json.loads((EVIDENCE / 'recovery.json').read_text())
SOURCES = [CLIENT / (n + '.java') for n in (
    'DynastyItemInfo', 'DynastyTitleScreen', 'RoundedUi', 'DynastyWorldMenus')]
BACKGROUND = ROOT / 'src/main/resources/assets/dynasty/textures/gui/title/imperial-dawn.png'
PROTECTED = SOURCES + [BACKGROUND]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

STUBS = {
    'net/minecraft/resources/ResourceLocation.java': '''package net.minecraft.resources;
public record ResourceLocation(String namespace, String path) {
 public String getNamespace(){return namespace;} public String getPath(){return path;}
}''',
    'net/minecraft/network/chat/Component.java': '''package net.minecraft.network.chat;
public record Component(String text) { public String getString(){return text;} }''',
    'net/minecraft/world/item/Item.java': 'package net.minecraft.world.item; public class Item {}',
    **{f'net/minecraft/world/item/{n}.java': f'package net.minecraft.world.item; public class {n} extends Item {{}}'
       for n in ['SpawnEggItem', 'BlockItem', 'PotionItem']},
    'net/minecraft/world/item/ItemStack.java': '''package net.minecraft.world.item;
public record ItemStack(Item item) {
 public Item getItem(){return item;}
 public net.minecraft.network.chat.Component getHoverName(){return new net.minecraft.network.chat.Component("QA item");}
}''',
    'net/minecraftforge/registries/ForgeRegistries.java': '''package net.minecraftforge.registries;
import net.minecraft.world.item.Item; import net.minecraft.resources.ResourceLocation;
public final class ForgeRegistries {
 public static final Registry ITEMS=new Registry();
 public static class Registry {
  public final java.util.Map<Item,ResourceLocation> keys=new java.util.IdentityHashMap<>();
  public ResourceLocation getKey(Item item){return keys.get(item);}
 }
}''',
    'net/minecraft/client/Minecraft.java': '''package net.minecraft.client;
public final class Minecraft {
 public static String language="zh_cn"; public static int languageReads;
 public static Minecraft getInstance(){return new Minecraft();}
 public Language getLanguageManager(){languageReads++;return new Language();}
 public static class Language { public String getSelected(){return language;} }
}''',
    'com/dynasty/Dynasty.java': 'package com.dynasty; public final class Dynasty { public static final String MODID="dynasty"; }',
    'com/dynasty/DynastyCodex.java': '''package com.dynasty;
public final class DynastyCodex {
 public record Entry(String zhUse,String enUse){} public static Entry find(String path){return null;}
}''',
    'com/dynasty/infusion/InfusionTraits.java': '''package com.dynasty.infusion;
public final class InfusionTraits { public static Object material(net.minecraft.world.item.ItemStack stack){return null;} }''',
    'com/dynasty/client/DynastyItemUsage.java': '''package com.dynasty.client;
public final class DynastyItemUsage {
 public static int calls;
 public static String[] special(String path){calls++;return path.endsWith("spawn_egg")?new String[]{"不该显示的刷怪蛋教程","Unwanted spawn egg tutorial"}:null;}
}''',
    'com/dynasty/client/DynastyBlockInfo.java': '''package com.dynasty.client;
public final class DynastyBlockInfo { public static String[] use(String path){return null;} }''',
    'com/dynasty/client/DynastyInfoKeys.java': '''package com.dynasty.client;
public final class DynastyInfoKeys { public static java.util.List<String> lines(String path,String first){return java.util.List.of();} }''',
    'net/minecraft/client/gui/GuiGraphics.java': '''package net.minecraft.client.gui;
/** Integer raster stand-in; normalizes fill endpoints and composites source alpha. */
public final class GuiGraphics {
 public final int[] pixels=new int[512*128];
 public void fill(int x1,int y1,int x2,int y2,int color){
  int l=Math.min(x1,x2),r=Math.max(x1,x2),t=Math.min(y1,y2),b=Math.max(y1,y2);
  if(l<0||t<0||r>512||b>128)throw new AssertionError("outside stand-in raster");
  for(int y=t;y<b;y++)for(int x=l;x<r;x++){
   int i=y*512+x,sa=color>>>24,da=pixels[i]>>>24;
   int alpha=sa+Math.round(da*(1-sa/255f));
   pixels[i]=(alpha<<24)|(color&0xFFFFFF);
  }
 }
 public int alpha(int x,int y){return pixels[y*512+x]>>>24;}
 public int maxAlpha(){int a=0;for(int p:pixels)a=Math.max(a,p>>>24);return a;}
 public boolean hasFractionalAlpha(){for(int p:pixels)if((p>>>24)>0&&(p>>>24)<255)return true;return false;}
 public boolean inside(int x,int y,int w,int h){
  for(int yy=0;yy<128;yy++)for(int xx=0;xx<512;xx++)
   if(alpha(xx,yy)>0&&(xx<x||xx>=x+w||yy<y||yy>=y+h))return false;
  return true;
 }
 public boolean symmetric(int x,int y,int w,int h){
  for(int yy=0;yy<h;yy++)for(int xx=0;xx<w;xx++){
   int a=alpha(x+xx,y+yy);
   if(a!=alpha(x+w-1-xx,y+yy)||a!=alpha(x+xx,y+h-1-yy))return false;
  }
  return true;
 }
}''',
}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    tmp = WORK / 'tmp'
    tmp.mkdir(exist_ok=True)
    env = os.environ.copy()
    for key in ['JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS']:
        env.pop(key, None)
    javac = shutil.which('javac')
    if not javac:
        raise RuntimeError('A local JDK is required; no download attempted')
    java = str(Path(javac).resolve().with_name('java'))
    vm = ['-Djava.awt.headless=true', f'-Djava.io.tmpdir={tmp}', '-XX:-UsePerfData']
    commands = []

    def run(name, command, expected=0):
        p = subprocess.run(command, cwd=ROOT, env=env, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        (WORK / (name + '.log')).write_text(p.stdout)
        commands.append({'name': name, 'exit': p.returncode, 'expected_exit': expected,
                         'log': str((WORK / (name + '.log')).relative_to(ROOT))})
        if p.returncode != expected:
            raise AssertionError(f'{name}: exit {p.returncode}; see {WORK / (name + ".log")}')
        return p.stdout

    before = {str(p.relative_to(ROOT)): sha(p) for p in PROTECTED}
    for item in RECEIPT['files']:
        assert before[item['path']] == item['after_sha256']
    assert before[str(BACKGROUND.relative_to(ROOT))] == RECEIPT['background_sha256']
    classes = WORK / 'classes'
    classes.mkdir(exist_ok=True)
    common = [javac, *['-J' + option for option in vm], '-proc:none', '--release', '17',
              '-encoding', 'UTF-8', '-d', str(classes)]
    run('compile-parser', common + [str(HERE / 'ParseJava.java')])
    prefiles = []
    for item in RECEIPT['files']:
        content = subprocess.check_output(['git', 'show', RECEIPT['head_before'] + ':' + item['path']], cwd=ROOT)
        assert hashlib.sha256(content).hexdigest() == item['before_sha256']
        target = WORK / 'before' / Path(item['path']).name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(content)
        prefiles.append(str(target))
    broken = run('parse-before', [java, *vm, '-cp', str(classes), 'ParseJava', *prefiles], expected=1)
    assert 'premature.eof' in broken, 'Must reproduce truncated-source parser failure'
    run('parse-restored', [java, *vm, '-cp', str(classes), 'ParseJava', *map(str, SOURCES)])
    generated = WORK / 'standins'
    stubfiles = []
    for path, body in STUBS.items():
        target = generated / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body + '\n')
        stubfiles.append(str(target))
    run('compile-behavior', common + ['-sourcepath', str(generated), *stubfiles,
                                    str(CLIENT / 'DynastyItemInfo.java'), str(CLIENT / 'RoundedUi.java'),
                                    str(HERE / 'BehaviorChecks.java')])
    output = run('behavior', [java, *vm, '-cp', str(classes), 'com.dynasty.client.BehaviorChecks'])
    after = {str(p.relative_to(ROOT)): sha(p) for p in PROTECTED}
    assert before == after, 'Production source or background changed during offline checks'
    report = {'status': 'PASS_OFFLINE_ONLY', 'commands': commands, 'source_sha256': after,
              'truncated_baseline_reproduced': True, 'restored_four_sources_parse': True,
              'behavior_output': output.strip(), 'game_launched': False, 'shared_jar_written': False,
              'limits': ['Syntax parsing does not resolve TitleScreen/WorldMenus API types.',
                         'Behavior compilation uses generated API stand-ins, not Minecraft/Forge binaries.',
                         'Synthetic eggs do not certify all live registered eggs.',
                         'Raster checks do not replace visual or live GUI acceptance.',
                         'Four existing SettingsHub followups remain open; new production reference gate unmet.']}
    (EVIDENCE / 'offline-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(output.strip())
    print('PASS: reproduced truncated syntax, restored 4-file parse, bounded behavior checks, protected hashes unchanged')


if __name__ == '__main__':
    main()
