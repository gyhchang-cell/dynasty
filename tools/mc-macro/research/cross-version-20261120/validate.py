"""Run exact-version read branches and the existing regression suite; no native input."""
from pathlib import Path
import os,subprocess,sys
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(os.environ.get('MC_COMPAT_VALIDATION_OUT',str(ROOT/'.build/candidates/cross-version-20261120')))
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'tmp').mkdir(exist_ok=True)
env=dict(os.environ,MC_COMPAT_VALIDATION_OUT=str(OUT),TMPDIR=str(OUT/'tmp'))
jdk=Path('/Users/a15356015027/Library/Java/JavaVirtualMachines/ms-21.0.12.1/Contents/Home/bin')
fixture=(ROOT/'Tests/CompatAgent/CompatAgentTest.java').read_text()
for version in ['1.19.2','1.21.1','1.21.4']:
    text=fixture
    if version=='1.19.2':
        text=text.replace('boolean onGround()', 'boolean isOnGround()')
        text=text.replace('public static class Registry {','public static class Registry { public static Registry ITEM=new Registry(),BLOCK=new Registry(),ENCHANTMENT=new Registry();')
        text=text.replace('{CompatAgent.REGISTRIES,Registries.class},','')
    else:
        method='getTimer' if version=='1.21.1' else 'getDeltaTracker'
        text=text.replace('public float getFrameTime(){return .5f;}',f'public Tracker {method}(){{return new Tracker();}}')
        text=text.replace('public static class Mouse {','public static class Tracker {public float getGameTimeDeltaPartialTick(boolean ignored){return .5f;}}\n    public static class Mouse {')
        text=text.replace('{CompatAgent.MC,Client.class},','{CompatAgent.MC,Client.class},{"net.minecraft.client.DeltaTracker",Tracker.class},')
    # All variants must still produce valid pose, ground state and interpolation.
    text=text.replace('check(Boolean.TRUE.equals(world.get("active")),', 'check(Boolean.TRUE.equals(world.get("ground")),"actual ground API");check(((Number)world.get("partial")).floatValue()==.5f,"actual frame API");check(Boolean.TRUE.equals(world.get("active")),')
    out=OUT/('reader-'+version);out.mkdir(exist_ok=True)
    path=out/'CompatAgentTest.java';path.write_text(text)
    subprocess.run([str(jdk/'javac'),'--release','8','-d',str(out),str(ROOT/'compat/src/local/mcmacro/CompatAgent.java'),str(path)],env=env,check=True)
    result=subprocess.run([str(jdk/'java'),'-cp',str(out),'local.mcmacro.CompatAgentTest',str(out/'snapshot.json')],env=env,check=True,text=True,capture_output=True)
    (out/'result.log').write_text(result.stdout)
    print(version,result.stdout.strip(),flush=True)
subprocess.run([sys.executable,str(ROOT/'research/cross-version-20261117/validate.py')]+sys.argv[1:],env=env,check=True)
