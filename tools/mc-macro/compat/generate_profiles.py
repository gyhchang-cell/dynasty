"""Reproduce compact reader profiles from hash-verified official/local mappings.
No network, client download, game launch, or writes outside this project.
"""
from pathlib import Path
import hashlib,json,re,zipfile
ROOT=Path(__file__).resolve().parents[1]
SOURCES=[ROOT/'research'/name/'mappings' for name in ['cross-version-20261117','cross-version-20261120','cross-version-20261120-next']]
DEST=ROOT/'compat/profiles'
LIB=Path('/Users/a15356015027/Public/.minecraft/libraries')
owners={'net.minecraft.'+n for n in 'client.Minecraft client.DeltaTracker client.MouseHandler client.KeyMapping client.Options client.player.LocalPlayer world.entity.Entity world.entity.LivingEntity world.entity.player.Player world.entity.player.Inventory world.entity.player.Abilities client.multiplayer.ClientLevel world.level.Level world.level.BlockGetter world.level.block.state.BlockBehaviour$BlockStateBase world.level.block.state.BlockState world.level.block.Block world.item.Item world.item.ItemStack world.item.BlockItem world.item.enchantment.EnchantmentHelper world.item.enchantment.ItemEnchantments core.Holder resources.ResourceKey core.BlockPos core.Vec3i core.Registry core.registries.BuiltInRegistries world.phys.Vec3 world.phys.HitResult world.phys.BlockHitResult world.phys.EntityHitResult world.phys.AABB world.phys.shapes.VoxelShape world.phys.shapes.CollisionContext'.split()}
receipts=[]
inputs=sorted(p for source in SOURCES for p in source.glob('*.txt'))
assert len({p.stem for p in inputs})==len(inputs), 'Duplicate version mapping inputs'
for p in inputs:
 meta=json.loads(p.with_suffix('.source.json').read_text());assert hashlib.sha1(p.read_bytes()).hexdigest()==meta['sha1']
 wanted=owners|({'net.minecraft.world.level.material.Material'} if p.stem in ['1.14','1.14.1','1.14.2','1.14.3','1.14.4','1.15','1.15.1','1.15.2'] else set())
 rows=[];owner=None;classes={}
 for l in p.read_text().splitlines():
  if l.startswith('#'):continue
  if not l.startswith(' '):
   m=re.fullmatch(r'(\S+) -> (\S+):',l);owner=m[1] if m else None
   if m:classes[m[1]]=m[2]
   if owner in wanted:rows.append(['c',owner,m[2]])
   continue
  if owner not in wanted:continue
  m=re.fullmatch(r'\s+(?:\d+:\d+:)?(\S+) (\S+)\(([^)]*)\)(?::\d+:\d+)? -> (\S+)',l)
  if m:rows.append(['m',owner,m[2],m[3],m[4],m[1]]);continue
  m=re.fullmatch(r'\s+(\S+) (\S+) -> (\S+)',l)
  if m:rows.append(['f',owner,m[2],m[3],m[1]])
 def descriptor(t):
  if t.endswith('[]'):return '['+descriptor(t[:-2])
  prim={'void':'V','int':'I','long':'J','boolean':'Z','byte':'B','short':'S','float':'F','double':'D','char':'C'}
  return prim.get(t) or 'L'+classes.get(t,t).replace('.','/')+';'
 def write(label,records):
  lines=['\t'.join(r[:3] if r[0]=='c' else r[:4] if r[0]=='f' else r[:5]) for r in records]
  dest=DEST/(label+'.map');dest.write_text('\n'.join(dict.fromkeys(lines))+'\n')
  return {'profile':label,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'rows':len(set(lines))}
 receipts.append(write(p.stem,rows))
 layouts=[]
 tiny=LIB/'net/fabricmc/intermediary'/p.stem/('intermediary-'+p.stem+'.jar')
 if tiny.exists():
  with zipfile.ZipFile(tiny) as z:lines=z.read('mappings/mappings.tiny').decode().splitlines()
  assert lines[0]=='v1\tofficial\tintermediary'
  cs={};fs={};ms={}
  for l in lines[1:]:
   r=l.split('\t')
   if r[0]=='CLASS':cs[r[1]]=r[2]
   elif r[0]=='FIELD':fs[r[1],r[3]]=r[4]
   elif r[0]=='METHOD':ms[r[1],r[3],r[2]]=r[4]
  layouts.append(('intermediary',cs,fs,ms,tiny))
 versions={'1.19.2':'1.19.2-20220805.130853','1.20.1':'1.20.1-20230612.114412','1.21.3':'1.21.3-20241025.112443'}
 if p.stem in versions:
  v=versions[p.stem];archive=LIB/'de/oceanlabs/mcp/mcp_config'/v/('mcp_config-'+v+'.zip')
  if archive.exists():
   with zipfile.ZipFile(archive) as z:lines=z.read('config/joined.tsrg').decode().splitlines()
   assert lines[0].startswith('tsrg2 obf srg')
   cs={value.replace('.','/'):key.replace('.','/') for key,value in classes.items()};fs={};ms={};owner=None
   for l in lines[1:]:
    if not l.startswith('\t'):owner=l.split()[0]
    elif not l.startswith('\t\t'):
     r=l.split()
     if len(r)>=3 and r[1].startswith('('):ms[owner,r[0],r[1]]=r[2]
     elif len(r)>=2:fs[owner,r[0]]=r[1]
   layouts.append(('srg',cs,fs,ms,archive))
 for label,cs,fs,ms,path in layouts:
  translated=[]
  for r in rows:
   if r[0]=='c':translated.append(['c',r[1],cs.get(r[2].replace('.','/'),r[2]).replace('/','.')]);continue
   obf=classes[r[1]].replace('.','/')
   if r[0]=='f':translated.append(['f',r[1],r[2],fs.get((obf,r[3]),r[3])]);continue
   desc='('+''.join(descriptor(t) for t in r[3].split(',') if t)+')'+descriptor(r[5])
   translated.append(['m',r[1],r[2],r[3],ms.get((obf,r[4],desc),r[4])])
  receipt=write(p.stem+'-'+label,translated);receipt.update(source=str(path),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest());receipts.append(receipt)
(ROOT/'compat/profiles/sources.json').write_text(json.dumps({'official_sources':{p.stem:json.loads(p.with_suffix('.source.json').read_text()) for p in inputs},'profiles':receipts},indent=2)+'\n')
print('Generated',len(receipts),'offline profiles')
