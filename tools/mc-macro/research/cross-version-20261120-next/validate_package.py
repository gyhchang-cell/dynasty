"""Verify candidate packaging and exact Swift routing; no app/game launch."""
from pathlib import Path
import hashlib,importlib.util,json,os,plistlib,zipfile
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.build/candidates/cross-version-20261120-next'
resources=OUT/'app/mcPvPmax.app/Contents/Resources'
manifest=json.loads((resources/'compat/runtime.json').read_text())
coverage=json.loads((ROOT/'compat/coverage.json').read_text())
assert manifest['versions']==coverage['versions']
assert len(manifest['versions'])==44
with zipfile.ZipFile(resources/'compat'/manifest['agentJar']) as z:
    profiles={p.name:p for p in (ROOT/'compat/profiles').glob('*.map')}
    agent=next(l.split(': ',1)[1] for l in z.read('META-INF/MANIFEST.MF').decode().splitlines() if l.startswith('Agent-Class: '))
    prefix=agent.rsplit('.',1)[0].replace('.','/')+'/profiles/'
    assert set(z.read(prefix+'index.txt').decode().splitlines())=={p.stem for p in profiles.values()}
    assert z.read(prefix+'versions.txt').decode().splitlines()==manifest['versions']
    assert not any(n.startswith('profiles/') for n in z.namelist()),'global resource name collision'
    for name,p in profiles.items():assert z.read(prefix+name)==p.read_bytes(),name
old=json.loads((ROOT/'.build/candidates/cross-version-20261120/receipt.json').read_text())
for f,h in old['source_sha256'].items():
    if f.startswith('Sources/') or f.startswith('compat/profiles/'):
        assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h,f
info=plistlib.loads((resources.parent/'Info.plist').read_bytes())
assert (info['CFBundleShortVersionString'],info['CFBundleVersion'])==('1.10.10','40')
spec=importlib.util.spec_from_file_location('baseline',ROOT/'research/native-right-1104/validate.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
b.OUT=OUT/'package-tests';b.OUT.mkdir(exist_ok=True)
b.SWIFTC+=['-vfsoverlay',str(ROOT/'.build/sdk-overlay.json'),'-module-cache-path',str(ROOT/'.build/module-cache')]
os.environ.update(TMPDIR=str(OUT/'tmp'),CLANG_MODULE_CACHE_PATH=str(ROOT/'.build/module-cache'),SWIFT_MODULECACHE_PATH=str(ROOT/'.build/module-cache'))
b.run('CompatRuntime',[ROOT/'Sources/F3Model.swift',ROOT/'Sources/InventoryPolicy.swift',ROOT/'Sources/GameTelemetry.swift',ROOT/'Tests/CompatRuntime/main.swift'],[resources])
(OUT/'package-validation.json').write_text(json.dumps({'pass':True,'profiles':len(profiles),'live_game':False,'versions':manifest['versions']},indent=2)+'\n')
print('PASS candidate bundle/profile hashes, prior Swift/profile preservation and runtime routing; no game/input')
