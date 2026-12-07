#!/usr/bin/env python3
"""Render a 24-second private teaser using retained frames and saved coordinates.

The saved samples are held, never interpolated. No models or remote calls.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import logging
import textwrap

from PIL import Image, ImageDraw, ImageFont, ImageFilter

COCO=[(0,1),(0,2),(1,3),(2,4),(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12),(11,13),(13,15),(12,14),(14,16)]
MP=[(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28),(27,29),(29,31),(28,30),(30,32)]
INK='#e9f3f6';MUTED='#8ca4b1';CYAN='#8cf6e5';GOLD='#ffdc99';LINE='#223b48'

def font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in (os.environ.get('VIDEO_HIGHLIGHT_FONT',''), '/System/Library/Fonts/Supplemental/Arial.ttf',
                      '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if candidate and Path(candidate).is_file():return ImageFont.truetype(candidate,size)
    return ImageFont.load_default(size=size)

def render(root: Path) -> None:
    os.umask(0o077)
    clips=json.loads((root/'data.js').read_text().removeprefix('window.SHOWCASE=').strip().removesuffix(';'))['clips']
    originals={f['image']:Image.open(root/f['image']).convert('RGB') for c in clips for f in c['frames']}
    fps=24
    seconds=8*len(clips)
    process=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r',str(fps),'-i','-','-an','-c:v','libx264','-threads','2','-crf','19','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart',str(root/'highlight.mp4')],stdin=subprocess.PIPE)
    deadline=threading.Timer(120,lambda: process.kill() if process.poll() is None else None)
    deadline.daemon=True;deadline.start()
    try:
        for tick in range(seconds*fps):
            ci=tick//(8*fps);c=clips[ci];progress=(tick%(8*fps))/(8*fps-1);clock=progress*c['frames'][-1]['time'];f=next((f for f in reversed(c['frames']) if f['time']<=clock),c['frames'][0])
            im=Image.new('RGB',(1280,720),'#070e16');d=ImageDraw.Draw(im)
            for x in range(0,1280,50):d.line((x,90,x,655),fill='#0b1c26')
            for y in range(90,655,50):d.line((0,y,1280,y),fill='#0b1c26')
            d.text((42,30),'R E C A L L',font=font(25),fill=INK);d.text((935,38),'PRIVATE MOTION ARCHIVE',font=font(13),fill=MUTED)
            d.line((40,79,1240,79),fill=LINE);d.text((42,124),f'MEMORY / 0{ci+1}',font=font(13),fill=CYAN)
            # A short title entrance animates typography; frame geometry never moves independently.
            offset=int(20*(1-min(progress*8,1))**2)
            title=c['title'].split();lines=[];line=''
            for word in title:
                if d.textlength((line+' '+word).strip(),font=font(53))>400:
                    lines.append(line);line=word
                else:line=(line+' '+word).strip()
            lines.append(line)
            for i,line in enumerate(lines):d.text((40,180+offset+i*61),line,font=font(53),fill=INK)
            d.text((42,355),c['subtitle'].split(' · ')[0],font=font(24),fill=CYAN)
            d.text((42,405),'RECORDED LOCATION',font=font(11),fill=MUTED)
            loc=c['location'].split(', ')
            for i,line in enumerate(loc):d.text((42,429+i*24),line,font=font(17),fill=INK)
            if c.get('user_context') or c.get('activity'):
                supplied = c.get('user_context')
                d.text((42,530),'USER-PROVIDED CONTEXT' if supplied else 'SAVED ACTION',font=font(11),fill=CYAN)
                caption=supplied['statement'].split('. ')[0] if supplied else c['activity']['value']
                action=textwrap.shorten(caption,width=185,placeholder='…')
                for i,line in enumerate(textwrap.wrap(action,width=47)[:5]):
                    d.text((42,552+i*17),line,font=font(14),fill=INK)
            else:
                d.text((42,560),'Real moments. Remembered.',font=font(20),fill=INK)
                d.text((42,592),'Saved frames + linked evidence',font=font(12),fill=MUTED)
            src=originals[f['image']];scale=min(400/src.width,540/src.height);size=(round(src.width*scale),round(src.height*scale));x=500+(400-size[0])//2;y=105+(540-size[1])//2
            im.paste(src.resize(size,Image.Resampling.LANCZOS),(x,y));d=ImageDraw.Draw(im)
            d.rectangle((x-1,y-1,x+size[0],y+size[1]),outline=LINE)
            def bracket(box, color, label):
                l,t,r,b=[v*scale+(y if i%2 else x) for i,v in enumerate(box)]
                a=min(16,(r-l)/3,(b-t)/3)
                for px,py,sx,sy in [(l,t,1,1),(r,t,-1,1),(l,b,1,-1),(r,b,-1,-1)]:d.line((px,py+sy*a,px,py,px+sx*a,py),fill=color,width=2)
                ly=max(y,t-21);w=d.textlength(label,font=font(11))+12;d.rectangle((l,ly,l+w,ly+19),fill='#07131e');d.text((l+6,ly+3),label,font=font(11),fill=color)
            for oi,o in enumerate(f['observations']):
                if o['box']:bracket(o['box'],CYAN,f'TRACK {oi+1:02d}')
                if o['xy']:
                    xy=o['xy'];scores=o['scores'];point=lambda i:(x+xy[i][0]*scale,y+xy[i][1]*scale)
                    valid=lambda i:i<len(xy) and scores[i]>=.5 and 0<=xy[i][0]<=f['width'] and 0<=xy[i][1]<=f['height']
                    for a,b in MP if o['kind']=='mediapipe33' else COCO:
                        if valid(a) and valid(b):d.line((*point(a),*point(b)),fill=CYAN,width=2)
                    for i in range(len(xy)):
                        if valid(i):px,py=point(i);d.ellipse((px-2,py-2,px+2,py+2),fill=INK)
            for face in f['faces']:bracket(face['box'],GOLD,face['name'].upper())
            d.text((945,124),'SOURCE TIME',font=font(11),fill=MUTED);d.text((945,150),f'{f["time"]:05.2f}s',font=font(28),fill=CYAN)
            d.line((945,209,1230,209),fill=LINE);d.text((945,232),'LINKED FACES',font=font(11),fill=MUTED)
            for i,name in enumerate([x['name'] for x in f['faces']] or ['None in this sample']):d.text((945,259+i*28),name,font=font(17),fill=GOLD if f['faces'] else MUTED)
            d.text((945,365),'SAVED POSES',font=font(11),fill=MUTED);d.text((945,391),str(sum(bool(o['xy']) for o in f['observations'])),font=font(30),fill=INK)
            d.text((945,544),'RECORDED SAMPLES',font=font(11),fill=CYAN);d.text((945,568),'Held between timestamps.',font=font(12),fill=MUTED);d.text((945,590),'No inferred identities.',font=font(12),fill=MUTED)
            for i in range(len(clips)):
                step=1200/len(clips);left=40+i*step;d.rectangle((left,662,left+step-15,664),fill=LINE)
                if i<=ci:d.rectangle((left,662,left+(step-15)*(progress if i==ci else 1),664),fill=CYAN)
            d.text((40,685),'YOUR LIFE, IN MOTION.',font=font(11),fill=MUTED);d.text((1000,685),f'ARCHIVE EDIT / {tick/fps:05.2f}',font=font(11),fill=MUTED)
            if tick==48:im.save(root/'preview.jpg',quality=92)
            process.stdin.write(im.tobytes())
        process.stdin.close()
        status=process.wait()
        if status:raise RuntimeError('ffmpeg render failed')

    finally:
        if process.poll() is None:
            process.kill()
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
        process.wait(timeout=5)
        deadline.cancel()
    logging.getLogger(__name__).info('Rendered %s seconds',seconds)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('directory',type=Path);render(parser.parse_args().directory)
