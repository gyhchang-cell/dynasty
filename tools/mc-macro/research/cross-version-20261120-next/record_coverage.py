"""Admit only exact versions with current passing descriptor evidence; not live approval."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[2]
out=ROOT/'.build/candidates/cross-version-20261120-next'
report=json.loads((out/'profile-verification.json').read_text())
assert report['results'] and all(not r['missing'] for r in report['results'])
reader=ROOT/'compat/src/local/mcmacro/CompatAgent.java'
assert hashlib.sha256(reader.read_bytes()).hexdigest()==report['reader_sha256']
profiles={p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'compat/profiles').glob('*.map')}
assert profiles==report['profile_sha256']
versions=sorted({r['version'] for r in report['results'] if '-' not in r['version']},key=lambda v:tuple(map(int,v.split('.'))))
named=[v for v in versions if v.startswith('26.')]
assert set(versions)==({p.split('-')[0] for p in profiles}|set(named))
(ROOT/'compat/coverage.json').write_text(json.dumps({'schema':1,'reader_sha256':report['reader_sha256'],'versions':versions,'named_versions':named,'profile_sha256':profiles,'live_game_validated':False,'evidence':'research/cross-version-20261120-next/README.md'},indent=2)+'\n')
print('Recorded',len(versions),'exact interface-checked versions; game acceptance still pending')
