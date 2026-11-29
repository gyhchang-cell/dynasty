"""Validate the real build admission checks in a small project-local fixture."""
from pathlib import Path
from unittest.mock import patch
import copy,json,runpy,shutil
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.build/candidates/cross-version-20261120-next'
stage=OUT/'packaging-guard-fixture'
(stage/'compat/src/local/mcmacro').mkdir(parents=True,exist_ok=True)
(stage/'compat/profiles').mkdir(exist_ok=True)
for relative in ['compat/build.py','compat/src/local/mcmacro/CompatAgent.java']:
    shutil.copy2(ROOT/relative,stage/relative)
for p in (ROOT/'compat/profiles').glob('*.map'):shutil.copy2(p,stage/'compat/profiles'/p.name)
valid=json.loads((ROOT/'compat/coverage.json').read_text())
results={}
class ReachedCompiler(Exception):pass
def run(name,coverage,accepted=False):
    (stage/'compat/coverage.json').write_text(json.dumps(coverage))
    try:
        # No compiler or game is executed: reaching this call proves admission.
        with patch('subprocess.run',side_effect=ReachedCompiler):runpy.run_path(str(stage/'compat/build.py'))
    except ReachedCompiler:actual=True
    except (AssertionError,FileNotFoundError):actual=False
    else:raise AssertionError('compiler boundary not reached')
    assert actual==accepted,(name,actual)
    results[name]=True
run('current verified coverage reaches compiler',valid,True)
bad=copy.deepcopy(valid);bad['versions'].append('1.21.12');run('unknown release rejected',bad)
bad=copy.deepcopy(valid);bad['versions'].append(bad['versions'][0]);run('duplicate release rejected',bad)
bad=copy.deepcopy(valid);bad['versions'].append('1.20.1-srg');run('namespace label cannot be a game release',bad)
bad=copy.deepcopy(valid);bad['profile_sha256']['../../outside']='0'*64;run('profile traversal rejected',bad)
bad=copy.deepcopy(valid);bad['profile_sha256']['1.19.2']='0'*64;run('changed mapping rejected',bad)
reader=stage/'compat/src/local/mcmacro/CompatAgent.java';original=reader.read_bytes()
reader.write_bytes(original+b'\n// changed after verification\n')
run('changed reader requires fresh evidence',valid);reader.write_bytes(original)
(stage/'compat/profiles/1.99.map').write_text('unverified candidate mapping')
run('unlisted map does not invalidate existing approved coverage',valid,True)
(OUT/'packaging-guards.json').write_text(json.dumps({'pass':True,'checks':len(results),'results':results,'native_input':False,'game_launch':False},indent=2)+'\n')
print('PASS',len(results),'real build admission checks; compiler/game execution mocked out')
