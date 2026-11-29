"""Exercise older/newer read contracts, then the existing full offline suite."""
from pathlib import Path
import os,subprocess,sys
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.build/candidates/cross-version-20261120-next'
OUT.mkdir(parents=True,exist_ok=True);(OUT/'tmp').mkdir(exist_ok=True)
env=dict(os.environ,MC_COMPAT_VALIDATION_OUT=str(OUT),TMPDIR=str(OUT/'tmp'))
jdk=Path('/Users/a15356015027/Library/Java/JavaVirtualMachines/ms-21.0.12.1/Contents/Home/bin')
fixture=(ROOT/'Tests/CompatAgent/CompatAgentTest.java').read_text()
versions=['1.14.4','1.15.2','1.16.5','1.17.1','1.20.5','1.21.5','1.21.11']
if '--dialect' in sys.argv:versions=[sys.argv[sys.argv.index('--dialect')+1]]
for version in versions:
    text=fixture
    if version in ['1.14.4','1.15.2','1.16.5']:
        text=text.replace('public Inv getInventory(){return inventory;}public Abilities getAbilities(){return new Abilities();}', 'public Abilities abilities=new Abilities();')
        text=text.replace('public float getYRot(){return 90;}public float getXRot(){return 45;}', 'public float yRot=90,xRot=45;')
    if version in ['1.14.4','1.15.2','1.16.5','1.17.1']:
        text=text.replace('public static class Registry {','public static class Registry { public static Registry ITEM=new Registry(),BLOCK=new Registry(),ENCHANTMENT=new Registry();')
        text=text.replace('{CompatAgent.REGISTRIES,Registries.class},','')
        text=text.replace('getComponentsPatch()', 'getTag()')
        text=text.replace('boolean onGround(){return true;}', 'boolean isOnGround(){return true;}')
    if version in ['1.14.4','1.15.2']:
        text=text.replace('public boolean isOnGround(){return true;}', 'public boolean onGround=true;')
        text=text.replace('blockPosition()', 'getCommandSenderBlockPosition()')
        text=text.replace('isCorrectToolForDrops(', 'canDestroySpecial(')
        text=text.replace('{CompatAgent.STATE,State.class},','')
        text=text.replace('public static class State {', 'public static class Material {final boolean free;Material(boolean f){free=f;}public boolean isAlwaysDestroyable(){return free;}}\n    public static class State {')
        text=text.replace('public boolean requiresCorrectToolForDrops()', 'public Material getMaterial(){return new Material(!block.id.equals("minecraft:obsidian"));}public boolean requiresCorrectToolForDrops()')
        text=text.replace('{CompatAgent.MC,Client.class},', '{CompatAgent.MC,Client.class},{"net.minecraft.world.level.material.Material",Material.class},')
    if version=='1.14.4':
        text=text.replace('public double getX(){return .5;}public double getY(){return 1;}public double getZ(){return .5;}', 'public double x=.5,y=1,z=.5;')
    if version=='1.20.5':
        text=text.replace('public Set<Map.Entry<Holder,Integer>> entrySet(){return Collections.singleton(new AbstractMap.SimpleEntry<Holder,Integer>(new Holder(),level));}', 'public Set<Map.Entry<Item,Integer>> entrySet(){return Collections.singleton(new AbstractMap.SimpleEntry<Item,Integer>(new Item("minecraft:efficiency",77),level));}')
        text=text.replace('return new CompatAgent.Access(n,', 'n.classes.put("net.minecraft.world.item.enchantment.ItemEnchantments",Entries.class.getName());n.methods.put("net.minecraft.world.item.enchantment.ItemEnchantments#getLevel(net.minecraft.world.item.enchantment.Enchantment)","getLevel");return new CompatAgent.Access(n,')
    if version in ['1.21.5','1.21.11']:
        text=text.replace('public float getFrameTime(){return .5f;}', 'public Tracker getDeltaTracker(){return new Tracker();}')
        text=text.replace('public static class Mouse {', 'public static class Tracker {public float getGameTimeDeltaPartialTick(boolean ignored){return .5f;}}\n    public static class Mouse {')
        text=text.replace('{CompatAgent.MC,Client.class},','{CompatAgent.MC,Client.class},{"net.minecraft.client.DeltaTracker",Tracker.class},')
        text=text.replace('public int selected=0;', 'public int selected=0;public int getSelectedSlot(){return selected;}')
    if version=='1.21.11':
        text=text.replace('public String location(){return identifier();}', '')
        text=text.replace('return new CompatAgent.Access(n,', 'n.classes.put("net.minecraft.world.item.enchantment.ItemEnchantments",Entries.class.getName());return new CompatAgent.Access(n,')
    text=text.replace('check(Boolean.TRUE.equals(world.get("active")),', 'check(Boolean.TRUE.equals(world.get("ground")),"actual ground API");check(((Number)world.get("partial")).floatValue()==.5f,"actual frame API");check(Boolean.TRUE.equals(world.get("active")),')
    out=OUT/('reader-'+version);out.mkdir(exist_ok=True)
    path=out/'CompatAgentTest.java';path.write_text(text)
    subprocess.run([str(jdk/'javac'),'--release','8','-d',str(out),str(ROOT/'compat/src/local/mcmacro/CompatAgent.java'),str(path)],env=env,check=True)
    result=subprocess.run([str(jdk/'java'),'-cp',str(out),'local.mcmacro.CompatAgentTest',str(out/'snapshot.json')],env=env,check=True,text=True,capture_output=True)
    (out/'result.log').write_text(result.stdout);print(version,result.stdout.strip(),flush=True)
if '--reader-only' not in sys.argv:
    subprocess.run([sys.executable,str(ROOT/'research/cross-version-20261120/validate.py')]+(['--full'] if '--full' in sys.argv else []),env=env,check=True)
