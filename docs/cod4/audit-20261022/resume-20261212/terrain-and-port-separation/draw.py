"""Plot doorway model projections and the interval in which the first warm/cold mesh touches."""
from PIL import Image, ImageFont, ImageDraw
from audit import HERE, read

BG='#152127'
PANEL='#22343d'
LIGHT='#ebf0ea'
MUTE='#aec2bf'
AMBER='#f7ac66'
BLUE='#79ccdf'


def label(draw, xy, string, size=16, color=LIGHT):
    draw.text(xy,string,font=ImageFont.load_default(size=size),fill=color)


def main():
    door=read(HERE/'t35-door-and-slope.json')
    motion=read(HERE/'t36-separation.json')
    canvas=Image.new('RGB',(1160,620),BG)
    d=ImageDraw.Draw(canvas)
    label(d,(22,15),'T35  /  Doorway width: visible armor versus collision width',25)
    d.rounded_rectangle((18,55,1140,287),radius=8,fill=PANEL)
    d.line((240,90,1090,90),fill=MUTE)
    def width_x(value):return 240+(value-.5)*1500
    for w, name in ((.6,'0.60 hitbox'),(.8125,'0.8125 open door'),(1,'1.00')):
        x=width_x(w)
        d.line((x,86,x,271),fill='#59747a',width=1)
        label(d,(x-ImageFont.load_default(size=14).getlength(name)/2,65),name,14)
    for i,angle in enumerate((0,20,45,90)):
        group=[r for r in door['body_pose_openings'] if r['assumed_body_yaw_to_door']==angle]
        values=[row['minimum_centered_width_for_that_pose'] for row in group]
        y=115+i*42
        label(d,(37,y-9),f'{angle} deg body yaw',17)
        d.line((width_x(min(values)),y,width_x(max(values)),y),fill=BLUE,width=3)
        for value in values:
            x=width_x(value)
            d.ellipse((x-4,y-4,x+4,y+4),fill=BLUE)
        label(d,(1093,y-8),f'{max(values):.3f}',14)
    label(d,(22,309),'T36  /  Warm and cold orb mesh: time touching the port',25)
    for i,(rise,name) in enumerate(((-.1,'Body drops 0.10 block'),(0,'Body height unchanged'),(.2,'Body rises 0.20 block'))):
        x=18+i*379
        d.rounded_rectangle((x,351,x+365,561),radius=8,fill=PANEL)
        label(d,(x+10,363),name,18)
        for j,(side,color) in enumerate(((1,AMBER),(-1,BLUE))):
            y=432+j*52
            s=next(r for r in motion['first_tick_contacts']
                   if r['side']==side and r['mode']=='visible_mesh' and r['pitch']==0 and r['body_root_y_from_locked']==rise)
            label(d,(x+12,y-14),'Warm' if side>0 else 'Cold',16,color)
            d.line((x+93,y,x+327,y),fill='#61767b',width=2)
            if s['first_overlap_subtick'] is not None:
                ticks={row['subtick_after_release'] for row in motion['complete_interval_samples']
                       if row['side']==side and row['mode']=='visible_mesh' and row['pitch_degrees']==0
                       and any(lo-1e-10<=rise<=hi+1e-10 for lo,hi in row['body_y_over_lock_touch_intervals'])}
                for t in ticks:
                    xx=x+93+234*t
                    d.ellipse((xx-2,y-3,xx+2,y+3),fill=color)
            else:label(d,(x+137,y-24),'No overlap',14)
        for t in (0,.5,1):
            label(d,(x+86+t*234,518),f'{t:.1f}',13,MUTE)
    label(d,(21,581),'Time is in ticks after the calculated release. Chord interpolation; sampled pose and spin offsets.',16,MUTE)
    canvas.save(HERE/'door-and-separation.png',optimize=True)


if __name__=='__main__':
    main()
