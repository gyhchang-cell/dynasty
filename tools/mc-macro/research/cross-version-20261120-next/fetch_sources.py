"""Fetch hash-verified official development artifacts; never launch/install a game."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import fcntl,hashlib,json,os,subprocess
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
lock=(HERE/'fetch.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
CACHE=ROOT/'.build/compat-client-cache'
VERSIONS=['1.15.2','1.16.5','1.17.1','1.18.2','1.19','1.19.1','1.19.3','1.19.4','1.20','1.20.2','1.20.4','1.20.5','1.20.6','1.21','1.21.2','1.21.5','1.21.6','1.21.7','1.21.8','1.21.9','1.21.10','1.21.11']
VERSIONS+=['1.15','1.15.1','1.16','1.16.1','1.16.2','1.16.3','1.16.4','1.17','1.18','1.18.1']
VERSIONS+=['1.14','1.14.1','1.14.2','1.14.3','1.14.4']
VERSIONS+=['26.1.1','26.1.2','26.3']
manifest=json.loads((HERE/'version-manifest.json').read_text())
def fetch(meta,path):
    if path.exists() and hashlib.sha1(path.read_bytes()).hexdigest()==meta['sha1']:return
    path.parent.mkdir(parents=True,exist_ok=True)
    partial=path.with_name(path.name+'.part-'+str(os.getpid()))
    subprocess.run(['curl','--fail','--silent','--show-error','--retry','2','--max-time','100',meta['url'],'-o',str(partial)],check=True)
    data=partial.read_bytes()
    assert hashlib.sha1(data).hexdigest()==meta['sha1'],str(path)
    if 'size' in meta:assert len(data)==meta['size'],str(path)
    partial.replace(path)
def version(v):
    entry=next(x for x in manifest['versions'] if x['id']==v and x['type']=='release')
    path=HERE/'metadata'/(v+'.json');fetch(entry,path)
    meta=json.loads(path.read_text())
    if v.startswith('26.'):
        fetch(meta['downloads']['client'],CACHE/(v+'.jar'))
        print(v,'named client SHA1 verified; no obfuscated mapping required',flush=True)
        return {'version':v,'available':True,'named':True}
    if 'client_mappings' not in meta['downloads']:
        print(v,'no official mappings; retained as unsupported, no client downloaded',flush=True)
        return {'version':v,'available':False,'reason':'official client_mappings absent'}
    mappings=meta['downloads']['client_mappings']
    fetch(mappings,HERE/'mappings'/(v+'.txt'))
    (HERE/'mappings'/(v+'.source.json')).write_text(json.dumps(mappings,indent=2)+'\n')
    fetch(meta['downloads']['client'],CACHE/(v+'.jar'))
    print(v,'official mapping + unexecuted client SHA1 verified',flush=True)
    return {'version':v,'available':True}
with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(version,VERSIONS))
(HERE/'downloads.json').write_text(json.dumps({'versions':[r['version'] for r in results if r['available']],'requested':VERSIONS,'unavailable':[r for r in results if not r['available']],'game_launch':False,'client_cache':str(CACHE)},indent=2)+'\n')
