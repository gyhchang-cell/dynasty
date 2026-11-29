"""Inspect installed class files without loading classes, launching or attaching to Minecraft."""
from pathlib import Path
import json,re,struct,zipfile
ROOT=Path(__file__).resolve().parents[2]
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
fields.update((constants['REGISTRIES'],f) for f in ['ITEM','BLOCK'])
methods.add((constants['POS'],'<init>','int,int,int'))
optional_methods={(constants['INV'],'getSelectedSlot',''),(constants['STACK'],'getTag',''),(constants['STACK'],'getComponentsPatch','')}
# Fallback APIs vary at 1.20.5 and 1.21.5. Require at least one alternative.
methods-=optional_methods
methods.add((constants['PLAYER'],'isCreative',''))
methods.add(('net.minecraft.world.item.enchantment.ItemEnchantments','entrySet',''))
results=[]
for v in ['1.20.1','1.20.3','1.21.3','1.21.4','26.1','26.2','1.20.1-srg']:
 paths=list(BASE.glob(f'{v}*/*.jar'))
 if v=='1.20.1-srg':paths=[BASE.parent/'libraries/net/minecraft/client/1.20.1-20230612.114412/client-1.20.1-20230612.114412-srg.jar']
 p=next((p for p in paths if p.stem==v),paths[0])
 c,f,m=profile(ROOT/'compat/profiles'/(v+'.map' if v.startswith('1.') else '1.21.4.map'));named=v.startswith('26.')
 def mapped(name):return name if named else c.get(name,name)
 def desc(params):
  prim={'int':'I','float':'F','double':'D','boolean':'Z'}
  return '('+''.join(prim.get(n) or 'L'+mapped(n).replace('.','/')+';' for n in params.split(',') if n)+')'
 cache={};missing=[];checks=0
 with zipfile.ZipFile(p) as z:
  def members(owner):
   name=mapped(owner).replace('.','/')+'.class'
   if name not in cache:cache[name]=class_members(z.read(name))
   return cache[name]
  def hasmethod(owner,name,params):
   raw=name if named else m.get((owner,name,params),name)
   return any(n==raw and d.startswith(desc(params)) for n,d in members(owner)[1])
  for owner,name in sorted(fields):
   if owner==constants['INV'] and name=='selected':continue
   if owner==constants['MC'] and name in ['screen','gui']:continue
   raw=name if named else f.get((owner,name),name);checks+=1
   if not any(n==raw for n,d in members(owner)[0]):missing.append(['field',owner,name,raw])
  for owner,name,params in sorted(methods):
   if owner=='net.minecraft.client.gui.Gui' and v!='26.2':continue
   if v.startswith('1.20.') and owner==constants['STACK'] and name=='getEnchantments':continue
   if v.startswith('1.20.') and owner in ['net.minecraft.world.item.enchantment.ItemEnchantments','net.minecraft.core.Holder','net.minecraft.resources.ResourceKey']:continue
   if not v.startswith('1.20.') and owner=='net.minecraft.world.item.enchantment.EnchantmentHelper':continue
   if v.startswith('26.') and owner=='net.minecraft.resources.ResourceKey' and name=='location':
    name='identifier'
   if v.startswith('1.20.') and (name=='getDeltaTracker' or owner=='net.minecraft.client.DeltaTracker'):continue
   checks+=1
   if not hasmethod(owner,name,params):missing.append(['method',owner,name,params])
  screen_owner,screen_name=(constants['MC'],'gui' if v=='26.2' else 'screen')
  raw=screen_name if named else f.get((screen_owner,screen_name),screen_name)
  checks+=1
  if not any(n==raw for n,d in members(screen_owner)[0]):missing.append(['screen field',screen_name])
  for alternatives in [[(constants['INV'],'getSelectedSlot','')],[(constants['STACK'],'getTag',''),(constants['STACK'],'getComponentsPatch','')]]:
   ok=any(hasmethod(*row) for row in alternatives)
   if alternatives[0][0]==constants['INV']:ok|=any(n==('selected' if named else f.get((constants['INV'],'selected'),'selected')) for n,d in members(constants['INV'])[0])
   checks+=1
   if not ok:missing.append(['alternatives',alternatives])
 results.append({'version':v,'client_jar':str(p),'checks':checks,'missing':missing})
 print(v,checks,'missing',len(missing))
 for x in missing:print(' ',x)
out=ROOT/'.build/candidates/cross-version-20261117';out.mkdir(parents=True,exist_ok=True)
(out/'profile-verification.json').write_text(json.dumps({'live_game':False,'results':results},indent=2)+'\n')
raise SystemExit(any(r['missing'] for r in results))
