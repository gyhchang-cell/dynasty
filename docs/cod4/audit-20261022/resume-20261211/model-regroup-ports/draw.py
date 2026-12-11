"""Illustrate calculated endpoints and release height controls, without simulating movement."""
from PIL import Image, ImageDraw, ImageFont

from recheck import HERE, ROOT, ID, read, slot


def text(draw, pos, value, size=16, fill='#edf1ee'):
    draw.text(pos, str(value), fill=fill, font=ImageFont.load_default(size=size))


def main():
    a=read(HERE/'t35-regroup.json')['cases']
    b=read(HERE/'t36-helix-ports.json')['rows']
    pic=Image.new('RGB',(1144,614),'#152127')
    d=ImageDraw.Draw(pic)
    text(d,(17,12),"T35  /  A vacancy and a new deployment are different events",25)
    for n,(mode,title) in enumerate((('same_deployment_after_casualty','Same deployment / vacancy'),
              ('quick_pack_then_deploy','Recall + quick pack / new bodies'),('preset_then_repair_and_deploy','Preset + repair / new bodies'))):
        x=18+n*377
        d.rounded_rectangle((x,56,x+352,263),radius=8,fill='#23333b')
        text(d,(x+15,67),title,17)
        row=next(r for r in a if r['mode']==mode and r['formation']==0
                 and r['wounded_fixture_index']==1 and r['reused_yaw']==0)
        incoming={int(j):i for i,j in row['active_slots_by_paid_fixture'].items()}
        for i in range(9):
            px,pz=slot(0,i,0)
            xx,zz=x+173+px*18,106+pz*16
            d.ellipse((xx-15,zz-15,xx+15,zz+15),fill='#304b54' if i in incoming else '#232d30',
                      outline='#9cbeac' if i in incoming else '#c18c67',width=2)
            text(d,(xx-5,zz-9),incoming.get(i,'-'))
        text(d,(x+15,238),'Numbers denote paid identity.',13,'#b8c5c0')
    text(d,(17,285),"T36  /  Two launches follow their own ports at a stable body height",24)
    colors={1:'#f1a968',-1:'#85d3e1'}
    for n,(dy,title) in enumerate(((-.2,'Body drops 0.20 blocks'),(0,'Body height unchanged'),(.2,'Body rises 0.20 blocks'))):
        x=18+n*377
        d.rounded_rectangle((x,324,x+352,566),radius=8,fill='#23333b')
        text(d,(x+15,337),title,17)
        for side in (1,-1):
            rows=[r for r in b if r['target_pitch_deg']==0 and r['body_y_change_since_lock']==dy and r['side']==side]
            def pixel(v):
                return x+173+v[0]*103,522-(v[1]-1.2)*105
            cx,cy=pixel(rows[0]['own_port_cap_center'])
            d.rectangle((cx-7,cy-7,cx+7,cy+7),outline='#eeeeee',width=2)
            for row in rows[:3]:
                px,py=pixel(row['orb_bottom_center_in_current_body_space'])
                d.ellipse((px-4,py-4,px+4,py+4),fill=colors[side])
                text(d,(px+7,py-9),row['orb_age'],13,colors[side])
        text(d,(x+15,545),'Front view / Z omitted.',13,'#b8c5c0')
    text(d,(18,582),'White squares indicate port faces. Colored points indicate projectile roots at ages 0, 1 and 2.',16,'#b8c5c0')
    pic.save(HERE/'regroup-and-port-controls.png',optimize=True)


def old_launch_frames():
    evidence=read(HERE/'t36-helix-ports.json')
    art=ROOT/'docs/art/creature-mc-v35'
    times=read(art/'native-checks.json')['entities'][ID]['sampledTicks']
    output=Image.new('RGB',(1160,655),'#152127')
    draw=ImageDraw.Draw(output)
    text(draw,(18,13),'Archived Forge capture / extracted frames of the same test sequence',25)
    text(draw,(18,52),'Grounded NoAI fixture / no projectile UUIDs, floor coordinates or render-time transforms saved',16,'#aabdb9')
    with Image.open(ROOT/evidence['old_exported_playback']['path']) as webp:
        for i,tick in enumerate((12,16,28,32)):
            webp.seek(times.index(tick))
            w,h=webp.size
            view=webp.crop((int(w*.31),int(h*.26),int(w*.69),int(h*.72))).convert('RGB')
            view.thumbnail((547,240),Image.Resampling.NEAREST)
            x,y=18+i%2*570,92+i//2*274
            draw.rectangle((x,y,x+548,y+239),fill='#23333b')
            output.paste(view,(x+(548-view.width)//2,y))
            text(draw,(x+8,y+245),f'Capture frame {tick}  /  entity client tick {tick+34}',17)
    output.save(HERE/'t36-v35-helix-retained-frames.jpg',quality=91,optimize=True)


if __name__=='__main__':
    main()
    old_launch_frames()
