"""Inspect installed class files without loading classes, launching or attaching to Minecraft."""
from pathlib import Path
import hashlib,json,re,struct,zipfile,os
ROOT=Path(__file__).resolve().parents[1]
BASE=Path('/Users/a15356015027/Public/.minecraft/versions')
SOURCE=(ROOT/'compat/src/local/mcmacro/CompatAgent.java').read_text()
constants=dict(re.findall(r'\b([A-Z]+)="([^"]+)"',SOURCE))
def expr(s):
 s=s.strip()
 return ''.join(json.loads(p) if p.startswith('"') else constants[p] for p in re.split(r'\s*\+\s*',s))
def class_members(data):
 i=8
 def u1():
  nonlocal i
  v=data[i];i+=1;return v
 def u2():
  nonlocal i
  v=struct.unpack_from('>H',data,i)[0];i+=2;return v
 def u4():
  nonlocal i
  v=struct.unpack_from('>I',data,i)[0];i+=4;return v
 count=u2();pool=[None]*count;k=1
 while k<count:
  tag=u1()
  if tag==1:
   n=u2();pool[k]=data[i:i+n].decode('utf-8',errors='replace');i+=n
  elif tag in (3,4):i+=4
  elif tag in (5,6):i+=8;k+=1
  elif tag in (7,8,16,19,20):i+=2
  elif tag in (9,10,11,12,17,18):i+=4
  elif tag==15:i+=3
  else:raise ValueError(tag)
  k+=1
 i+=6;interfaces=u2();i+=interfaces*2
 def members():
  nonlocal i
  rows=set()
  for _ in range(u2()):
   flags=u2();name=pool[u2()];desc=pool[u2()];rows.add((name,desc))
   for _ in range(u2()):u2();size=u4();i+=size
  return rows
 return members(),members()
def profile(path):
 c={};f={};m={}
 for l in path.read_text().splitlines():
  p=l.split('\t')
  if p[0]=='c':c[p[1]]=p[2]
  elif p[0]=='f':f[p[1],p[2]]=p[3]
  elif p[0]=='m':m[p[1],p[2],p[3]]=p[4]
 return c,f,m
def ancestors(data):
 # Read only class headers; do not load/initialize Minecraft or its superclass.
 i=8;count=struct.unpack_from('>H',data,i)[0];i+=2;pool=[None]*count;k=1
 while k<count:
  tag=data[i];i+=1
  if tag==1:
   size=struct.unpack_from('>H',data,i)[0];i+=2;pool[k]=data[i:i+size].decode('utf-8',errors='replace');i+=size
  elif tag==7:pool[k]=struct.unpack_from('>H',data,i)[0];i+=2
  elif tag in (3,4):i+=4
  elif tag in (5,6):i+=8;k+=1
  elif tag in (8,16,19,20):i+=2
  elif tag in (9,10,11,12,17,18):i+=4
  elif tag==15:i+=3
  else:raise ValueError(tag)
  k+=1
 parent=struct.unpack_from('>H',data,i+4)[0];n=struct.unpack_from('>H',data,i+6)[0];i+=8
 ids=([parent] if parent else [])+list(struct.unpack_from('>'+str(n)+'H',data,i))
 return [pool[pool[index]] for index in ids]
fields=set();methods=set()
# Constant owner and exact signature expressions used by Access calls.
for owner,name in re.findall(r'a\.(?:get|field)\(([^,\n]+),"([^"]+)"',SOURCE):
 try:fields.add((expr(owner),name))
 except KeyError:pass
for owner,name,params in re.findall(r'a\.(?:call|method)\(([^,\n]+),"([^"]+)",((?:"[^"\n]*"|[A-Z]+)(?:\s*\+\s*(?:"[^"\n]*"|[A-Z]+))*)',SOURCE):
 try:methods.add((expr(owner),name,expr(params)))
 except KeyError:pass
for owner,name in re.findall(r'(?<!\.)\bcall\(([^,\n]+),"([^"]+)"',SOURCE):
 try:methods.add((expr(owner),name,''))
 except KeyError:pass
# Constructor loops and wrappers with runtime field variables.
fields.update((constants['MC'],f) for f in ['player','level','screen','mouseHandler','options','hitResult','rightClickDelay'])
fields.update((constants['OPTIONS'],f) for f in ['keyUse','keyMappings','keyHotbarSlots'])
fields.update((constants['VEC'],f) for f in ['x','y','z'])
fields.update(('net.minecraft.world.phys.AABB',f) for f in ['minX','minY','minZ','maxX','maxY','maxZ'])
fields.update((constants['REGISTRIES'],f) for f in ['ITEM','BLOCK','ENCHANTMENT'])
methods.add((constants['POS'],'<init>','int,int,int'))

# Variant selection mirrors exact available interfaces, not a nearest-version guess.
methods.update({(constants['POS'],'<init>','int,int,int'),(constants['PLAYER'],'isCreative','')})
methods.update((constants['STATE'],name,params) for name,params in [
 ('getBlock',''),('getDestroySpeed','net.minecraft.world.level.BlockGetter,'+constants['POS']),
 ('isCollisionShapeFullBlock','net.minecraft.world.level.BlockGetter,'+constants['POS']),
 ('getCollisionShape','net.minecraft.world.level.BlockGetter,'+constants['POS']+',net.minecraft.world.phys.shapes.CollisionContext')])
methods.update((constants['ENTITY'],name,'') for name in ['onGround','blockPosition'])
methods.add((constants['STACK'],'isCorrectToolForDrops','net.minecraft.world.level.block.state.BlockState'))
methods.add((constants['MC'],'getDeltaTracker',''))
ENTRIES='net.minecraft.world.item.enchantment.ItemEnchantments'
HELPER='net.minecraft.world.item.enchantment.EnchantmentHelper'
MATERIAL='net.minecraft.world.level.material.Material'
BLOCKSTATE='net.minecraft.world.level.block.state.BlockState'
HOLDER='net.minecraft.core.Holder';RESOURCE='net.minecraft.resources.ResourceKey'

def requirements(c,f,m,v):
 fs=set(fields);ms=set(methods)
 def method(owner,name,params=''):return (owner,name,params) in m
 for owner,getter,field in [(constants['PLAYER'],'getInventory','inventory'),(constants['PLAYER'],'getAbilities','abilities'),(constants['ENTITY'],'getYRot','yRot'),(constants['ENTITY'],'getXRot','xRot'),(constants['ENTITY'],'getX','x'),(constants['ENTITY'],'getY','y'),(constants['ENTITY'],'getZ','z')]:
  fs.discard((owner,field))
  if not method(owner,getter):ms.discard((owner,getter,''));fs.add((owner,field))
 fs.discard((constants['ENTITY'],'onGround'))
 if not method(constants['ENTITY'],'onGround'):
  ms.discard((constants['ENTITY'],'onGround',''))
  if method(constants['ENTITY'],'isOnGround'):ms.add((constants['ENTITY'],'isOnGround',''))
  else:fs.add((constants['ENTITY'],'onGround'))
 if not method(constants['ENTITY'],'blockPosition'):
  ms.discard((constants['ENTITY'],'blockPosition',''));ms.add((constants['ENTITY'],'getCommandSenderBlockPosition',''))
 if not method(constants['STACK'],'isCorrectToolForDrops',BLOCKSTATE):
  ms.discard((constants['STACK'],'isCorrectToolForDrops',BLOCKSTATE));ms.add((constants['STACK'],'canDestroySpecial',BLOCKSTATE))
 if constants['STATE'] in c:
  ms={r for r in ms if r[0]!=MATERIAL}
  ms.add((constants['STATE'],'requiresCorrectToolForDrops',''))
 else:
  ms={(BLOCKSTATE if o==constants['STATE'] else o,n,p) for o,n,p in ms}
  ms.discard((BLOCKSTATE,'requiresCorrectToolForDrops',''))
  ms.update({(BLOCKSTATE,'getMaterial',''),(MATERIAL,'isAlwaysDestroyable','')})
 if ENTRIES in c:
  ms={r for r in ms if r[0]!=HELPER};ms.add((ENTRIES,'entrySet',''))
  if method(ENTRIES,'getLevel','net.minecraft.world.item.enchantment.Enchantment'):
   ms={r for r in ms if r[0] not in (HOLDER,RESOURCE)}
  else:
   fs.discard((constants['REGISTRIES'],'ENCHANTMENT'))
   ms.add((HOLDER,'unwrapKey',''))
   ms={r for r in ms if r[0]!=RESOURCE}
   ms.add((RESOURCE,'identifier' if v.startswith('26.') or method(RESOURCE,'identifier') else 'location',''))
 else:
  ms={r for r in ms if r[0] not in (ENTRIES,HOLDER,RESOURCE) and not (r[0]==constants['STACK'] and r[1]=='getEnchantments')}
 if constants['REGISTRIES'] not in c:fs={(constants['REG'] if o==constants['REGISTRIES'] else o,n) for o,n in fs}
 ms={r for r in ms if not (r[0]==constants['MC'] and r[1] in ('getFrameTime','getDeltaTracker','getTimer'))}
 if method(constants['MC'],'getFrameTime'):
  ms.add((constants['MC'],'getFrameTime',''));ms={r for r in ms if r[0]!='net.minecraft.client.DeltaTracker'}
 else:
  ms.add((constants['MC'],'getDeltaTracker' if method(constants['MC'],'getDeltaTracker') else 'getTimer',''))
  ms.add(('net.minecraft.client.DeltaTracker','getGameTimeDeltaPartialTick','boolean'))
 fs={r for r in fs if not (r[0]==constants['MC'] and r[1] in ('screen','gui'))}
 fs.add((constants['MC'],'gui' if v=='26.2' else 'screen'))
 if v!='26.2':ms={r for r in ms if r[0]!='net.minecraft.client.gui.Gui'}
 for n in ['getSelectedSlot'] :ms.discard((constants['INV'],n,''))
 for n in ['getTag','getComponentsPatch']:ms.discard((constants['STACK'],n,''))
 return fs,ms

results=[]
versions=['1.19.2','1.19.2-srg','1.20.1','1.20.3','1.21.1','1.21.1-srg','1.21.1-neoforge','1.21.3','1.21.4','26.1','26.2','1.20.1-srg']
cache_root=ROOT/'.build/compat-client-cache'
versions+=sorted(p.stem for p in cache_root.glob('*.jar') if p.stem not in versions)
for v in versions:
 paths=list(BASE.glob(f'{v}*/*.jar'))
 if v=='1.20.1-srg':paths=[BASE.parent/'libraries/net/minecraft/client/1.20.1-20230612.114412/client-1.20.1-20230612.114412-srg.jar']
 if v=='1.19.2':paths=[BASE/'【Abyss of Fear】恐惧深渊 v0.2.1/【Abyss of Fear】恐惧深渊 v0.2.1.jar']
 if v=='1.19.2-srg':paths=[BASE.parent/'libraries/net/minecraft/client/1.19.2-20220805.130853/client-1.19.2-20220805.130853-srg.jar']
 if v=='1.21.1':paths=[BASE/'kongbu/kongbu.jar']
 if v=='1.21.1-srg':paths=[BASE.parent/'libraries/net/minecraft/client/1.21.1-20240808.144430/client-1.21.1-20240808.144430-srg.jar']
 if v=='1.21.1-neoforge':paths=[BASE.parent/'libraries/net/neoforged/neoforge/21.1.193/neoforge-21.1.193-client.jar']
 if (cache_root/(v+'.jar')).exists():paths=[cache_root/(v+'.jar')]
 p=next((p for p in paths if p.stem==v),paths[0])
 label='1.21.1' if v in ['1.21.1-srg','1.21.1-neoforge'] else v
 c,f,m=profile(ROOT/'compat/profiles'/(label+'.map' if v.startswith('1.') else '1.21.4.map'))
 named=v.startswith('26.') or v in ['1.21.1-srg','1.21.1-neoforge']
 def mapped(name):return name if named else c.get(name,name)
 def desc(params):
  prim={'int':'I','float':'F','double':'D','boolean':'Z'}
  return '('+''.join(prim.get(n) or 'L'+mapped(n).replace('.','/')+';' for n in params.split(',') if n)+')'
 cache={};missing=[];checks=0
 from contextlib import ExitStack
 with ExitStack() as stack:
  z=stack.enter_context(zipfile.ZipFile(p));archives=[z]
  if v=='1.21.1-neoforge':archives.append(stack.enter_context(zipfile.ZipFile(BASE.parent/'libraries/net/minecraft/client/1.21.1-20240808.144430/client-1.21.1-20240808.144430-srg.jar')))
  archive_names=[set(z.namelist()) for z in archives]
  def classbytes(name):
   key=name+'.class'
   archive=next((z for z,names in zip(archives,archive_names) if key in names),None)
   return archive.read(key) if archive else None
  def executor(name,seen=None):
   if name=='java/util/concurrent/Executor':return True
   seen=set() if seen is None else seen
   if name in seen:return False
   seen.add(name);data=classbytes(name)
   return data is not None and any(executor(p,seen) for p in ancestors(data))
  checks+=1
  if not executor(mapped(constants['MC']).replace('.','/')):missing.append(['executor hierarchy',constants['MC']])
  def members(owner):
   name=mapped(owner).replace('.','/')+'.class'
   if name not in cache:
    archive=next((z for z,names in zip(archives,archive_names) if name in names),None)
    cache[name]=class_members(archive.read(name)) if archive else (set(),set())
   return cache[name]
  def hasmethod(owner,name,params):
   raw=name if named else m.get((owner,name,params),name)
   return any(n==raw and d.startswith(desc(params)) for n,d in members(owner)[1])
  fs,ms=requirements(c,f,m,v)
  if named and not any(n=='screen' for n,d in members(constants['MC'])[0]):
   fs.discard((constants['MC'],'screen'));fs.add((constants['MC'],'gui'))
   ms.add(('net.minecraft.client.gui.Gui','screen',''))
  for owner,name in sorted(fs):
   if owner==constants['INV'] and name=='selected':continue
   raw=name if named else f.get((owner,name),name);checks+=1
   if not any(n==raw for n,d in members(owner)[0]):missing.append(['field',owner,name,raw])
  for owner,name,params in sorted(ms):
   checks+=1
   if not hasmethod(owner,name,params):missing.append(['method',owner,name,params])
  for alternatives in [[(constants['INV'],'getSelectedSlot','')],[(constants['STACK'],'getTag',''),(constants['STACK'],'getComponentsPatch','')]]:
   ok=any(hasmethod(*row) for row in alternatives)
   if alternatives[0][0]==constants['INV']:ok|=any(n==('selected' if named else f.get((constants['INV'],'selected'),'selected')) for n,d in members(constants['INV'])[0])
   checks+=1
   if not ok:missing.append(['alternatives',alternatives])
 results.append({'version':v,'client_jar':str(p),'checks':checks,'missing':missing})
 print(v,checks,'missing',len(missing))
 for x in missing:print(' ',x)
out=Path(os.environ.get('MC_COMPAT_VALIDATION_OUT',str(ROOT/'.build/candidates/cross-version-20261120-next')));out.mkdir(parents=True,exist_ok=True)
(out/'profile-verification.json').write_text(json.dumps({'live_game':False,'reader_sha256':hashlib.sha256(SOURCE.encode()).hexdigest(),'profile_sha256':{p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'compat/profiles').glob('*.map')},'results':results},indent=2)+'\n')
raise SystemExit(any(r['missing'] for r in results))
