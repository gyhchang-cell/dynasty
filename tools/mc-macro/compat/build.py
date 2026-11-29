"""Build the reflection-only reader. Uses committed profiles; never downloads clients."""
from pathlib import Path
import hashlib,json,os,re,subprocess

ROOT=Path(__file__).resolve().parents[1]
HOME=Path(os.environ.get('MC_TELEMETRY_JDK','/Users/a15356015027/Library/Java/JavaVirtualMachines/ms-21.0.12.1/Contents/Home'))
source=ROOT/'compat/src/local/mcmacro/CompatAgent.java'
coverage=json.loads((ROOT/'compat/coverage.json').read_text())
assert coverage['schema']==1
assert hashlib.sha256(source.read_bytes()).hexdigest()==coverage['reader_sha256'], 'Reader changed: repeat interface checks before packaging'
profiles=[]
for label,digest in sorted(coverage['profile_sha256'].items()):
    assert re.fullmatch(r'[0-9.]+(?:-srg|-intermediary)?',label),label
    p=ROOT/'compat/profiles'/(label+'.map')
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest, 'Profile changed: '+label
    profiles.append(p)
versions=coverage['versions']
assert versions and len(versions)==len(set(versions))
assert all(re.fullmatch(r'(?:1\.[0-9]+(?:\.[0-9]+)?|26\.[0-9]+(?:\.[0-9]+)?)',v) for v in versions)
assert all(v in coverage['profile_sha256'] or v in coverage['named_versions'] for v in versions)
fingerprint=hashlib.sha256(source.read_bytes()+b''.join(p.name.encode()+p.read_bytes() for p in profiles)+json.dumps(versions).encode()).hexdigest()[:12]
version='v'+fingerprint
out=ROOT/'.build/compat'/version
(out/'src').mkdir(parents=True,exist_ok=True)
resource_directory=out/'classes/local/mcmacro'/version/'profiles'
resource_directory.mkdir(parents=True,exist_ok=True)
(out/'src/CompatAgent.java').write_text(source.read_text().replace('package local.mcmacro;',f'package local.mcmacro.{version};'))
for p in profiles:(resource_directory/p.name).write_bytes(p.read_bytes())
(resource_directory/'index.txt').write_text('\n'.join(p.stem for p in profiles)+'\n')
(resource_directory/'versions.txt').write_text('\n'.join(versions)+'\n')
subprocess.run([str(HOME/'bin/javac'),'--release','8','-d',str(out/'classes'),str(out/'src/CompatAgent.java')],check=True)
manifest=out/'MANIFEST.MF'
manifest.write_text(f'Manifest-Version: 1.0\nAgent-Class: local.mcmacro.{version}.CompatAgent\nCan-Redefine-Classes: false\nCan-Retransform-Classes: false\n\n')
jar=out/f'compat-agent-{version}.jar'
subprocess.run([str(HOME/'bin/jar'),'cfm',str(jar),str(manifest),'-C',str(out/'classes'),'.'],check=True)
(ROOT/'.build/compat/runtime.json').write_text(json.dumps({'agentJar':jar.name,'versions':versions,'schema':1},indent=2)+'\n')
print(jar)
