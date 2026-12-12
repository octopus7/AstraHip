"""Add a small Korean chapter marker to the four-pour recording."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1] / 'Saved'
frames = root / 'PourFrames'
output = root / 'Films' / 'FourPours_KO.mp4'
if not all((frames/f'Pour_{i:04d}.png').is_file() for i in range(360)):
    raise RuntimeError('Record the full FourPours sequence first.')
events = ["""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Malgun Gothic,44,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]


def mark(start, end, x, y, colour, content, style=r'\p1'):
    bgr = colour[4:] + colour[2:4] + colour[:2]
    tags = rf'\pos({x},{y})\1c&H{bgr}&{style}'
    events.append(f'Dialogue: 0,0:00:{start:02d}.00,0:00:{end:02d}.00,Default,,0,0,0,,{{{tags}}}{content}')


chapters = [('진흙', 'DDA784'), ('연유', 'FFE6B6'), ('노란 과일 주스', 'FFDA46'), ('물', '76DEF5')]
mark(0, 12, 68, 862, '0D2833',
     'm 20 0 l 336 0 b 350 0 356 7 356 20 l 356 132 b 356 145 350 152 336 152 l 20 152 b 6 152 0 145 0 132 l 0 20 b 0 7 6 0 20 0',
     r'\p1\alpha&H18&')
for i, (name, accent) in enumerate(chapters):
    start, end = 3*i, 3*i+3
    mark(start, end, 98, 882, accent, f'0{i+1}    /    04', r'\fnSegoe UI Semibold\fs25')
    mark(start, end, 96, 920, 'FFFFFF', name, r'\b1\fs43')
    for j in range(4):
        mark(start, end, 98+j*76, 985, accent if i == j else '526E76', 'm 0 0 l 68 0 68 5 0 5 0 0')

(frames/'Chapters.ass').write_text('\n'.join(events)+'\n', encoding='utf-8-sig')
subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-framerate', '30', '-i', 'Pour_%04d.png',
                '-vf', 'ass=Chapters.ass', '-frames:v', '360', '-an', '-c:v', 'libx264', '-threads', '6',
                '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output)],
               cwd=frames, check=True)
probe = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames',
                                 '-show_entries', 'stream=width,height,nb_read_frames,avg_frame_rate',
                                 '-of', 'json', str(output)])
video = json.loads(probe)['streams'][0]
if (video['width'], video['height'], video['nb_read_frames'], video['avg_frame_rate']) != (1920, 1080, '360', '30/1'):
    raise RuntimeError('Unexpected video duration or resolution.')
print(output, video)
