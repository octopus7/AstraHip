"""Overlay the measured surface displacement on the 30 Hz pressure study."""
import csv
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
source = root / 'Saved' / 'PressFrames'
films = root / 'Saved' / 'Films'
samples = list(csv.DictReader((source/'Motion.csv').open(encoding='utf-8-sig')))
assert [int(s['frame']) for s in samples] == list(range(270))
depth = [float(s['depth_cm'])*10 for s in samples]
assert max(depth) < 30 and min(depth) > -5
lines = ["""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Segoe UI,30,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]


def time(i):
    # libass quantizes to centiseconds. Never round a cue past its frame.
    t = i * 100 // 30
    return f"0:00:{t//100:02d}.{t%100:02d}"


def draw(start, stop, x, y, content, color='FFFFFF', size=28, anchor=7, font='Segoe UI', vector=False, alpha=0):
    bgr = color[4:]+color[2:4]+color[:2]
    opts = rf'\an{anchor}\pos({x},{y})\1c&H{bgr}&\alpha&H{alpha:02X}&'
    opts += r'\p1' if vector else rf'\fn{font}\fs{size}'
    lines.append(f'Dialogue: {int(not vector)},{time(start)},{time(stop)},Default,,0,0,0,,{{{opts}}}{content}')


def block(l,t,w,h,color,alpha=0):
    draw(0,270,l,t,f'm 0 0 l {w} 0 {w} {h} 0 {h} 0 0',color,vector=True,alpha=alpha)


aqua='75F0CF'
soft='B9CDCF'
kr='Malgun Gothic'
bold='Segoe UI Semibold'
draw(0,270,1306,317,'m 24 0 l 508 0 b 524 0 532 8 532 24 l 532 420 b 532 436 524 444 508 444 l 24 444 b 8 444 0 436 0 420 l 0 24 b 0 8 8 0 24 0','0A202B',vector=True,alpha=17)
draw(0,270,1344,350,'TIDELINE    /    CHAOS FLESH',aqua,25,font=bold)
draw(0,270,1344,405,'눌림 깊이',soft,30,font=kr)
draw(0,270,1800,551,'mm',soft,36,3)
block(1344,567,456,2,'45616A')
# Every view shows its own three-second trace. A negative value after
# release is a small overshoot past the unpressed equilibrium.
x0=1395
for value in (30,15,0):
    y=693-3*value
    block(x0,y,405,2 if value==0 else 1,'668889' if value==0 else '37545B')
    draw(0,270,x0-17,y,str(value),soft,21,6)
draw(0,270,x0,715,'0 s',soft,20)
draw(0,270,x0+405,715,'3 s',soft,20,9)
for k in range(3):
    begin = k*90
    draw(begin,begin+90,1800,348,f'0{k+1}  /  03',soft,26,9,bold)
    xy = []
    for j in range(90):
        i = begin+j
        mm = depth[i]
        x,y = round(405*j/89), round(90-3*mm)
        xy.append((x,y))
        state = float(samples[i]['stroke'])
        before = float(samples[i-1]['stroke']) if j else 0.
        if state < before or (state==0. and abs(mm)>.05):
            label = '복원'
        elif state >= 1.:
            label = '유지'
        elif state > .25:
            label = '누름'
        elif state > 0.:
            label = '접근'
        else:
            label = '정지'
        draw(i,i+1,1800,403,label,aqua,29,9,kr)
        draw(i,i+1,1340,448,'0.0' if abs(mm)<.05 else f'{mm:.1f}','F3FBF8',107,7,bold)
        if j:
            upper = [(u,v-2) for u,v in xy]
            lower = [(u,v+2) for u,v in reversed(xy)]
            path = 'm 0 88 l '+' '.join(f'{u} {v}' for u,v in upper[1:]+lower)
            draw(i,i+1,x0,603,path,aqua,vector=True)
        draw(i,i+1,x0+x-6,603+y-6,'m 6 0 b 14 0 14 12 6 12 b -2 12 -2 0 6 0',aqua,vector=True)

(source/'Trace.ass').write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
out = films/'PressureMeasured.mp4'
subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-framerate','30','-i','Frame_%04d.png',
                '-vf','ass=Trace.ass','-frames:v','270','-an','-c:v','libx264','-threads','6',
                '-crf','16','-preset','medium','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],
               cwd=source,check=True)
info = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames',
                                '-show_entries','stream=nb_read_frames,width,height,avg_frame_rate,duration',
                                '-of','json',str(out)])
track = json.loads(info)['streams'][0]
assert (track['width'],track['height'],track['nb_read_frames'],track['avg_frame_rate'])==(1920,1080,'270','30/1')
print(out,track)
