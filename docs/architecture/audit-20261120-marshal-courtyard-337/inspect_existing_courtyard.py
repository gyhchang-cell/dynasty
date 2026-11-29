"""Read-only source-space projection of an existing asset. Not Java execution, new building, or runtime acceptance."""
from pathlib import Path
import hashlib,json,math,sys,collections
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent
assert not (OUT/'RECEIPT.json').exists()
sys.path.insert(0,str(ROOT/'tools/architecture'))
from whole_building_candidates import iso
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def save(name,obj):(OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
source=ROOT/'src/main/java/com/dynasty/blueprint/boss/MarshalCourtyardPiece.java';text=source.read_text()
required=['origin.getX()+32,origin.getY()+16,origin.getZ()+32','fill(w,clip,0,0,0,32,0,32,Blocks.SANDSTONE.defaultBlockState())','fill(w,clip,3,1,3,29,16,29,Blocks.AIR.defaultBlockState())','int height=15-((x*7+z*11)%7==0?2:0)','fill(w,clip,13,1,0,19,7,2,Blocks.AIR.defaultBlockState())','set(w,clip,16,0,16,BlindMarshalContent.SOCKET.get().defaultBlockState())']
assert all(s in text for s in required),'Source no longer matches the manually read projection; stop rather than reuse old geometry.'
# Explicit transcription of the complete manually inspected27line existing piece, preserving write order.
# This is a review visualization, not an alternate generator or replacement production implementation.
cells={};ops=[]
def put(x,y,z,name):cells[x,y,z]=name
def fill(x0,y0,z0,x1,y1,z1,name):
 ops.append({'from':[x0,y0,z0],'through':[x1,y1,z1],'state':name})
 for x in range(x0,x1+1):
  for y in range(y0,y1+1):
   for z in range(z0,z1+1):put(x,y,z,name)
fill(0,0,0,32,0,32,'minecraft:sandstone');fill(3,1,3,29,16,29,'minecraft:air')
for x in range(33):
 for z in range(33):
  if x<=2 or x>=30 or z<=2 or z>=30:
   h=15-(2 if (x*7+z*11)%7==0 else 0)
   fill(x,1,z,x,h,z,'minecraft:cut_sandstone' if (x+z)%5==0 else 'minecraft:sandstone')
  elif (x*13+z*3)%31==0:put(x,0,z,'minecraft:bone_block')
fill(13,1,0,19,7,2,'minecraft:air')
for i in range(8):
 a=i*math.pi/4;x=16+math.floor(math.cos(a)*12+.5);z=16+math.floor(math.sin(a)*12+.5);put(x,0,z,'minecraft:cracked_stone_bricks')
put(16,0,16,'dynasty:marshal_oath_socket')
counts=collections.Counter(cells.values());unknown=33*17*33-len(cells)
rows=[]
for y in range(17):
 for z in range(33):
  runs=[]
  for x in range(33):
   n=cells.get((x,y,z))
   if runs and runs[-1][0]==n:runs[-1][1]+=1
   else:runs.append([n,1])
  rows.append({'y':y,'z':z,'runs_x':runs})
save('source-space.json',{'dimensions':[33,17,33],'units':'inclusive source cell coordinates;32 between extrema,33occupied footprint cells','source_sha256':sha(source),'source_guards':required,'states':dict(counts),'unwritten_unknown_cells':unknown,'rows':rows,'world_unknown':'Unwritten cells preserve preexisting world state. source-space projection does not replace them withair.','local_axes':'x/z source axes; no claim of native world orientation without StructurePiece implementation/runtime.'})
solid={p:n for p,n in cells.items() if n!='minecraft:air'}
im=Image.new('RGB',(1520,680),'#edf0f2')
for i in range(2):im.paste(iso(solid,[33,17,33],i,'Existing MarshalCourtyardPiece source projection; NOT native terrain'),(760*i,0))
im.save(OUT/'whole-source.png')
# Plan and sections show unknown magenta, explicit air lightgray; categorical, not original textures.
colors={'minecraft:air':'#edf0f2','minecraft:sandstone':'#d8bf75','minecraft:cut_sandstone':'#bca45d','minecraft:bone_block':'#fff9d8','minecraft:cracked_stone_bricks':'#666870','dynasty:marshal_oath_socket':'#c53d67',None:'#db83dc'}
im=Image.new('RGB',(1300,730),'#f7f7f7');d=ImageDraw.Draw(im)
for i,y in enumerate([0,1]):
 l=40+650*i;t=60;u=17;d.text((l,20),f'Local layer y={y}; +X right/+Z down; magenta=unwritten',fill='black')
 for x in range(33):
  for z in range(33):d.rectangle((l+x*u,t+z*u,l+(x+1)*u,t+(z+1)*u),fill=colors[cells.get((x,y,z))],outline='#aaaaaa')
 for n in range(0,33,4):d.text((l+n*u,t-16),str(n),fill='black');d.text((l-24,t+n*u),str(n),fill='black')
im.save(OUT/'ground-and-walk-plan.png')
im=Image.new('RGB',(1300,520),'#f7f7f7');d=ImageDraw.Draw(im)
for i,(axis,fixed) in enumerate([('x',16),('z',0)]):
 l=40+650*i;t=65;u=17;d.text((l,20),f'Local {axis}={fixed}; y up; magenta=unwritten world',fill='black')
 for y in range(17):
  d.text((l-24,t+(16-y)*u),str(y),fill='black')
  for a in range(33):
   p=(fixed,y,a) if axis=='x' else (a,y,fixed)
   d.rectangle((l+a*u,t+(16-y)*u,l+(a+1)*u,t+(17-y)*u),fill=colors[cells.get(p)],outline='#aaaaaa')
 for a in range(0,33,4):d.text((l+a*u,t+17*u+7),str(a),fill='black')
im.save(OUT/'gate-and-centre-sections.png')
summary={'source_space_materials':dict(counts),'unwritten_unknown_cells':unknown,'footprint_cells':[33,33],'extrema_distance':[32,32],'inner_open_cells':[27,27],'gate_open_cells':[7,7,3],'maximum_wall_top_y':15,'reduced_wall_top_y':13,'not_runtime':'Source-only review projection; collision/native placement,water,terrain,chunking,actors andCompassGUI not executed.'}
save('geometry-observations.json',summary)
print(json.dumps(summary,ensure_ascii=False))
