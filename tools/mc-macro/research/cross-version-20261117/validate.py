"""Candidate-only offline validation. No app launch, game attach, GUI, or native input."""
from pathlib import Path
import importlib.util,json,os,subprocess
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(os.environ.get('MC_COMPAT_VALIDATION_OUT',str(ROOT/'.build/candidates/cross-version-20261117')))
OUT.mkdir(parents=True,exist_ok=True);(OUT/'tmp').mkdir(exist_ok=True)
env=dict(os.environ,TMPDIR=str(OUT/'tmp'),CLANG_MODULE_CACHE_PATH=str(ROOT/'.build/module-cache'),SWIFT_MODULECACHE_PATH=str(ROOT/'.build/module-cache'))
jdk=Path('/Users/a15356015027/Library/Java/JavaVirtualMachines/ms-21.0.12.1/Contents/Home/bin')
java=OUT/'java';java.mkdir(exist_ok=True)
subprocess.run([str(jdk/'javac'),'--release','8','-d',str(java),str(ROOT/'compat/src/local/mcmacro/CompatAgent.java'),str(ROOT/'Tests/CompatAgent/CompatAgentTest.java')],env=env,check=True)
r=subprocess.run([str(jdk/'java'),'-cp',str(java),'local.mcmacro.CompatAgentTest',str(OUT/'snapshot.json')],env=env,text=True,capture_output=True,check=True)
(OUT/'snapshot-tests.log').write_text(r.stdout);print(r.stdout,end='',flush=True)
subprocess.run(['python3',str(ROOT/'compat/verify_profiles.py')],env=env,check=True)
spec=importlib.util.spec_from_file_location('baseline',ROOT/'research/native-right-1104/validate.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
b.OUT=OUT/'regression';b.OUT.mkdir(exist_ok=True)
b.SWIFTC+=['-vfsoverlay',str(ROOT/'.build/sdk-overlay.json'),'-module-cache-path',str(ROOT/'.build/module-cache')]
os.environ.update({k:env[k] for k in ['TMPDIR','CLANG_MODULE_CACHE_PATH','SWIFT_MODULECACHE_PATH']})
wire=OUT/'wire';wire.mkdir(exist_ok=True)
(wire/'main.swift').write_text((ROOT/'Sources/GameTelemetry.swift').read_text()+'\n'+(ROOT/'Tests/Compat/body.swift').read_text())
b.run('CompatWire',[ROOT/'Sources/F3Model.swift',ROOT/'Sources/InventoryPolicy.swift',wire/'main.swift'],[OUT/'snapshot.json'])
b.run('GameTransport',[ROOT/'Sources/F3Model.swift',ROOT/'Sources/InventoryPolicy.swift',ROOT/'Sources/GameTelemetry.swift',ROOT/'Tests/GameTelemetry/main.swift'],[OUT/'snapshot.json'])
b.run('ProcessArguments',[ROOT/'Sources/ProcessArguments.swift',ROOT/'Tests/ProcessArguments/main.swift'])
b.run('ConfigVersions',[ROOT/'Sources/F3Model.swift',ROOT/'research/cross-version-20261117/config-tests.swift'])
entry=OUT/'bridge-entry';entry.mkdir(exist_ok=True)
marker='let app = NSApplication.shared\n'
main=(ROOT/'Sources/main.swift').read_text()
assert main.count(marker)==1
(entry/'main.swift').write_text(main.split(marker)[0]+(ROOT/'Tests/BridgeEntry/body.swift').read_text())
b.run('BridgeEntry',sorted(p for p in (ROOT/'Sources').glob('*.swift') if p.name!='main.swift')+[entry/'main.swift'],[],['AppKit','ApplicationServices','Carbon','IOKit','Vision','ScreenCaptureKit'])
if '--full' in __import__('sys').argv:
 b.main()
 b.run('CombatAdaptation',b.COMMON+[ROOT/'Tests/CombatAdaptation/main.swift'],[b.FIXTURE])
 b.run('SprintTransport',[ROOT/'Sources/SprintTelemetry.swift',ROOT/'Tests/SprintTelemetry/main.swift'])
(OUT/'validation.json').write_text(json.dumps({'pass':True,'live_game':False,'native_input':False,'full':'--full' in __import__('sys').argv},indent=2)+'\n')
