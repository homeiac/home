"""Render whole-video and chunk GIFs from saved evidence, without model calls.

Usage: python3 scripts/photos/rough-vision/render_saved_tracking.py --asset UUID --output /private/tmp/video-review
Requires Pillow locally and the repository's existing Piglet SSH access. Output
contains private media; keep it outside Git. Use --offline to rerender a saved
export without server access. No database writes, decoding, detection, tracking,
interpolation, or new face identity association is performed.
"""
import argparse
import base64
import hashlib
import html
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import UUID

from PIL import Image, ImageDraw, ImageFont
from query_video_example import BOOT, query, remote

EXPORT = BOOT + r'''
import hashlib,pathlib
from source_inputs import native_snapshot
from contracts import digest,validate_samples
jobs,stages=native_snapshot()
job=next(j for j in jobs if j['asset']==p['asset'])
path=pathlib.Path(job['evidence_manifest'])
raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
if len([s for s in stages[(job['asset'],job['source_version'])] if s['reference']==str(path) and s['digest']==sha])!=1:
 raise ValueError('native_stage_binding')
env=json.loads(raw);payload=env['payload']
if digest(payload)!=env['sha256']:raise ValueError('native_payload_digest')
validate_samples(payload['samples'],payload['source_sha256'])
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 binding=db.execute('SELECT n.source_version,n.payload_digest,b.binding_digest FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(p['asset'],)).fetchone()
 if binding!=(payload['source_sha256'],env['sha256'],p['binding_digest']) or binding[0]!=p['source_sha256']:
  raise ValueError('source_changed')
 actions=[r[0] for r in db.execute('SELECT to_jsonb(r) FROM household_video_current_actions r WHERE asset=%s',(p['asset'],)).fetchall()]
 actions=[a for a in actions if a['source_sha256']==binding[0] and a['binding_digest']==binding[2] and a['source_version']==job['source_version']]
 if len(actions)!=1:raise ValueError('unique_saved_tracking_required')
 faces=db.execute('SELECT evidence FROM household_video_native_faces WHERE asset=%s AND source_version=%s ORDER BY face_id',(p['asset'],job['source_version'])).fetchall()
 result={'asset':p['asset'],'source_sha256':binding[0],'binding_digest':binding[2],
  'manifest_sha256':sha,'duration_ms':job.get('duration_ms'),
  'samples':[{**s,'retained_path':str((path.parent/s['file']).resolve())} for s in payload['samples']],
  'observations':actions[0]['evidence']['observations'],'faces':[f[0] for f in faces],
  'action_digest':actions[0]['digest']}
 print(json.dumps(result))
'''

FRAMES = r'''
import base64,hashlib,json,pathlib,sys
p=json.load(sys.stdin);out=[]
for s in p['samples']:
 raw=pathlib.Path(s['retained_path']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=s['sha256']:raise ValueError('retained_frame_changed')
 out.append({'id':s['id'],'bytes':base64.b64encode(raw).decode()})
print(json.dumps(out))
'''

EDGES=((0,1),(0,2),(1,3),(2,4),(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12),(11,13),(13,15),(12,14),(14,16))
COLORS=('#ffcd55','#ff779a','#a8ef70','#bc9cff','#ff9c60')

def save_json(path: Path, value: dict) -> None:
    """Keep private exports local and readable only by the owner."""
    path.write_text(json.dumps(value,indent=2))
    path.chmod(0o600)

def scopes(value: dict) -> list[dict]:
    """Choose newest committed result per exact saved scope; preserve reviews."""
    selected={}
    for row in value['results']:
        scope=row['result']['scope']
        selected.setdefault(scope['id'],row)
    return sorted(selected.values(),key=lambda r:(r['kind']!='video',r['result']['scope']['start']))

def transcript_segments(result: dict) -> list[dict]:
    """Reuse verbatim ASR segments overlapping a scope, without speaker guesses."""
    scope=result['scope'];segments=[]
    for audio in (result.get('shared',{}).get('context') or {}).get('saved_audio',[]):
        raw=audio.get('transcript') or []
        rows=json.loads(raw) if isinstance(raw,str) else raw
        for index,row in enumerate(rows):
            segments.append({**row,'id':f'{audio["id"]}-s{index}',
                'source_job':audio['id'],'audio_hash':audio.get('audio_hash'),
                'binding':'saved_transcript_path_alias_size_hint','speaker_track':None})
    if not segments:
        segments=scope.get('audio_summary',{}).get('segments',[])
    unique={}
    for segment in segments:
        start,end=segment['start'],segment['end']
        if not all(isinstance(n,(int,float)) and math.isfinite(n) for n in (start,end)) or end<start:
            raise ValueError('transcript_time')
        # Keep original segment boundaries/text; overlapping chunks may repeat it.
        if end>scope['start'] and start<scope['end']:
            key=(segment.get('source_job'),segment.get('audio_hash'),start,end,segment['text'])
            unique.setdefault(key,segment)
    return sorted(unique.values(),key=lambda s:(s['start'],s['end']))

def transcript_html(segments: list[dict]) -> str:
    """Render stored text only as escaped data, never HTML or instructions."""
    if not segments:return '<h3>Saved audio transcript</h3><p>No saved transcript segments for this interval.</p>'
    rows=''.join(f'<tr><td>{s["start"]:.2f}–{s["end"]:.2f}s</td><td>{html.escape(s["text"])}</td></tr>' for s in segments)
    return '<h3>Saved audio transcript</h3><p>Automatic transcription, verbatim and uncorrected. Associated by path/alias and file size; exact audio binding and speaker identity are unverified. Segments may cross chunk boundaries.</p><table><tbody>'+rows+'</tbody></table>'

def validate(data: dict) -> None:
    """Refuse mismatched source, pixel coordinates, clocks, or frame hashes."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mmaction2-library'))
    from contracts import validate_samples
    validate_samples(data['samples'],data['source_sha256'])
    samples={s['id']:s for s in data['samples']}
    for row in data['observations']+data['faces']:
        sample=samples[row['sample_id']]
        for key in ('source_sha256','geometry','pts','time_base','origin_pts'):
            if row[key]!=sample[key]:raise ValueError('overlay_binding:'+key)
        if row['frame_sha256']!=sample['sha256']:raise ValueError('overlay_frame_hash')
        if not math.isclose(row['time'],sample['time'],abs_tol=1e-6):raise ValueError('overlay_time')

def face_identity_labels(data: dict, snapshot: dict | None) -> dict:
    """Number native person groups once per video, never per chunk or body track."""
    if snapshot is None:return {}
    if snapshot['asset']!=data['asset']:raise ValueError('face_identity_asset')
    links={r['face_id']:r for r in snapshot['links']}
    if len(links)!=len(snapshot['links']):raise ValueError('duplicate_live_face')
    people={};labels={}
    for face in sorted(data['faces'],key=lambda f:(f['time'],f['box'][0],f['face_id'])):
        live=links.get(face['face_id'])
        if live is None:continue
        # Legacy normalized boxes were rounded before conversion to pixels.
        same_box=len(live['box'])==len(face['box'])==4 and all(math.isclose(a,b,rel_tol=0,abs_tol=.001) for a,b in zip(live['box'],face['box']))
        if live['frame_asset']!=face['frame_asset'] or not same_box or live['image_extent']!=face['geometry']['output']:
            raise ValueError('live_face_geometry_binding')
        person=live.get('person_id')
        if person:
            people.setdefault(person,len(people)+1)
            labels[face['face_id']]={'label':f'Face {people[person]}','number':people[person],
                'person_id':person,'basis':'live_immich_person_group','observed':snapshot['observed']}
    return labels

def location_evidence(asset: str, snapshot: dict | None, context: dict | None) -> dict:
    """Separate asset-bound recorded GPS/place from saved derived enrichment."""
    metadata=(snapshot or {}).get('asset_metadata') or {}
    if metadata and metadata.get('asset')!=asset:raise ValueError('location_asset')
    if context and context.get('asset')!=asset:raise ValueError('location_context_asset')
    place=', '.join(dict.fromkeys(metadata[k] for k in ('city','state','country') if metadata.get(k)))
    gps={k:metadata.get(k) for k in ('latitude','longitude')}
    has_gps=all(type(gps[k]) in (int,float) and math.isfinite(gps[k]) for k in gps)
    if has_gps and not (-90<=gps['latitude']<=90 and -180<=gps['longitude']<=180):raise ValueError('location_coordinates')
    return {'place':place or None,'coordinates':gps if has_gps else None,
        'source':metadata.get('source'),'scope':'video-level metadata; not a per-chunk GPS track',
        'saved_enrichment':(context or {}).get('gps_enrichment',[]),
        'enrichment_binding':(context or {}).get('binding')}

def location_html(value: dict) -> str:
    """Display recorded metadata and model-derived enrichment separately."""
    text=html.escape(value['place'] or 'No saved place label')
    if value['coordinates']:
        gps=value['coordinates'];text+=f' · GPS {gps["latitude"]:.6f}, {gps["longitude"]:.6f}'
    completed=[r for r in value['saved_enrichment'] if r.get('status')=='done' and r.get('summary')]
    enrichment=''.join('<p>Saved GPS-context enrichment (model output): '+html.escape(r['summary'])+'</p>' for r in completed)
    if not enrichment:enrichment='<p>No completed saved GPS-context enrichment was found for this video.</p>'
    return '<h2>Location</h2><p>'+text+'</p><p>Source: '+html.escape(value['source'] or 'unavailable')+'. '+html.escape(value['scope'])+'</p>'+enrichment

def render_frame(sample: dict, observations: list, faces: list, path: Path,
                 labels: dict, width: int = 432, face_labels: dict | None = None,
                 location: str | None = None) -> Image.Image:
    """Draw only saved boxes and joints in the retained frame's pixel space."""
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sample['sha256']:raise ValueError('local_frame_hash')
    with Image.open(path) as source:
        if list(source.size)!=sample['geometry']['output']:raise ValueError('frame_extent')
        frame=source.convert('RGB')
    draw=ImageDraw.Draw(frame)
    font=ImageFont.load_default(size=16)
    for row in observations:
        label,color=labels[row['track']]
        draw.rectangle(row['box'],outline=color,width=3)
        x,y=row['box'][:2]
        draw.text((max(0,x),max(0,y-22)),label,fill=color,font=font,stroke_width=2,stroke_fill='black')
        xy,scores=row.get('xy'),row.get('scores')
        if xy is None or scores is None:continue
        if len(xy)!=17 or len(scores)!=17:raise ValueError('pose_shape')
        w,h=frame.size
        valid={i for i,(point,score) in enumerate(zip(xy,scores))
               if len(point)==2 and all(math.isfinite(v) for v in point)
               and 0<=point[0]<w and 0<=point[1]<h and score>=.5}
        for a,b in EDGES:
            if a in valid and b in valid:draw.line((*xy[a],*xy[b]),fill=color,width=4)
        for i in valid:
            x,y=xy[i];draw.ellipse((x-4,y-4,x+4,y+4),fill=color,outline='black')
    for row in faces:
        l,t,r,b=row['box'];w,h=frame.size
        if not 0<=l<r<=w or not 0<=t<b<=h:continue
        draw.rectangle((l,t,r,b),outline='#42eaff',width=4)
        label=(face_labels or {}).get(row['face_id'],{}).get('label','Face ?')
        draw.text((l,max(0,t-24)),label,fill='#42eaff',font=ImageFont.load_default(size=20),stroke_width=2,stroke_fill='black')
    height=2*round(frame.height*width/frame.width/2)
    frame=frame.resize((width,height),Image.Resampling.LANCZOS)
    output=Image.new('RGB',(width,height+72),'#101827');output.paste(frame,(0,72))
    draw=ImageDraw.Draw(output);font=ImageFont.load_default(size=14)
    draw.text((10,7),f"{sample['time']:.3f}s | saved sample",fill='white',font=font)
    draw.text((10,29),'Color: body + pose | Cyan: Immich face identity',fill='#cbd5e1',font=font)
    draw.text((10,50),'Sampled evidence; no interpolated motion',fill='#cbd5e1',font=font)
    if location:
        draw.rectangle((0,output.height-28,width,output.height),fill='#101827')
        draw.text((10,output.height-23),location,fill='white',font=ImageFont.load_default(size=12))
    return output

def write_gif(path: Path, images: list, times: list) -> None:
    """Hold samples for their source-time interval, with no invented motion."""
    # Round absolute relative timestamps, avoiding cumulative per-frame drift.
    ticks=[round((t-times[0])*100) for t in times]
    durations=[max(10,(b-a)*10) for a,b in zip(ticks,ticks[1:])]+[300]
    images[0].save(path,save_all=True,append_images=images[1:],duration=durations,loop=0,disposal=2,optimize=False)
    with Image.open(path) as saved:
        if saved.n_frames!=len(images):raise ValueError('animation_frame_count')
        for index,expected in enumerate(durations):
            saved.seek(index)
            if saved.info.get('duration')!=expected:raise ValueError('animation_duration')

def encode_video(path: Path) -> Path | None:
    """Optionally package the rendered animation as a compact browser video."""
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:return None
    output=path.with_suffix('.mp4')
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-i',str(path),
        '-an','-c:v','libx264','-pix_fmt','yuv420p','-crf','23','-movflags','+faststart',str(output)],
        check=True,capture_output=True,text=True)
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-i',str(output),'-f','null','-'],
        check=True,capture_output=True,text=True)
    return output

def main() -> None:
    """Export existing evidence, validate it, and render video plus every chunk."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',required=True,type=lambda s:str(UUID(s)))
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--description-kind',choices=['general','specialist','legacy'],default='general')
    parser.add_argument('--report-only',action='store_true',help='With --offline, refresh text without rendering animations again')
    parser.add_argument('--face-links',type=Path,help='Private live Immich snapshot from inspect_saved_face_identity.py')
    parser.add_argument('--context',type=Path,help='Existing GPS context export from inspect_saved_video_context.py')
    args=parser.parse_args();os.umask(0o077)
    if args.report_only and not args.offline:parser.error('--report-only requires --offline')
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=True,mode=0o700)
    frames=root/'frames';frames.mkdir(exist_ok=True,mode=0o700)
    if args.offline:
        descriptions=json.loads((root/'query.json').read_bytes())
        data=json.loads((root/'evidence.json').read_bytes())
    else:
        descriptions=query(args.asset,kind=args.description_kind)
        selected=scopes(descriptions)
        if not selected or selected[0]['kind']!='video':raise ValueError('saved_video_description_required')
        shared=selected[0]['result']['shared']
        data=remote('pumped-piglet',EXPORT,{'asset':args.asset,**{k:shared[k] for k in ('source_sha256','binding_digest')}})
        save_json(root/'query.json',descriptions);save_json(root/'evidence.json',data)
        for start in range(0,len(data['samples']),8):
            batch=data['samples'][start:start+8]
            for sample,value in zip(batch,remote('pumped-piglet',FRAMES,{'samples':batch})):
                if sample['id']!=value['id']:raise ValueError('frame_order')
                (frames/(sample['sha256']+'.jpg')).write_bytes(base64.b64decode(value['bytes']))
    if data['asset']!=args.asset or descriptions['asset']!=args.asset:raise ValueError('asset_mismatch')
    validate(data)
    identity_path=args.face_links or root/'face-identities.json'
    identity_snapshot=json.loads(identity_path.read_bytes()) if identity_path.is_file() else None
    face_labels=face_identity_labels(data,identity_snapshot)
    context_path=args.context or root/'context.json'
    context=next((r for r in json.loads(context_path.read_bytes()) if r['asset']==args.asset),None) if context_path.is_file() else None
    if context and context['source_version']!=descriptions['results'][0]['result']['shared']['source_version']:raise ValueError('context_source_version')
    location=location_evidence(args.asset,identity_snapshot,context)
    if args.report_only and json.loads((root/'report.json').read_bytes()).get('face_labels',{})!=face_labels:
        raise ValueError('face_labels_changed_rerender_required')
    selected=scopes(descriptions)
    for row in selected:
        shared=row['result']['shared']
        if any(shared[k]!=data[k] for k in ('asset','source_sha256','binding_digest')):raise ValueError('description_binding')
    labels={t:(f'T{i+1}',COLORS[i%len(COLORS)]) for i,t in enumerate(sorted({r['track'] for r in data['observations']}))}
    rendered=[]
    if not args.report_only:
        for sample in data['samples']:
            rendered.append(render_frame(sample,[r for r in data['observations'] if r['sample_id']==sample['id']],
                [r for r in data['faces'] if r['sample_id']==sample['id']],frames/(sample['sha256']+'.jpg'),labels,face_labels=face_labels,location=location['place']))
        rendered[0].save(root/'first-frame.png');rendered[len(rendered)//2].save(root/'middle-frame.png')
        # Quantize each saved sample once, then reuse it across overlapping chunks.
        rendered=[frame.quantize(colors=256) for frame in rendered]
    frame_count=len(data['samples'])
    entries=[]
    for index,row in enumerate(selected):
        scope=row['result']['scope'];indices=[i for i,s in enumerate(data['samples']) if scope['start']-1e-6<=s['time']<=scope['end']+1e-6]
        if not indices:raise ValueError('empty_scope')
        name='whole-video.gif' if row['kind']=='video' else f'chunk-{index:02d}.gif'
        if args.report_only:
            if not (root/name).is_file():raise ValueError('existing_animation_required')
            video=(root/name).with_suffix('.mp4')
            if not video.is_file():video=None
        else:
            write_gif(root/name,[rendered[i] for i in indices],[data['samples'][i]['time'] for i in indices])
            video=encode_video(root/name)
        entries.append({'id':scope['id'],'start':scope['start'],'end':scope['end'],
            'description':scope['description']['value'],'coverage_caveat':scope['coverage_caveat'],
            'samples':len(indices),'animation':name,'video':video.name if video else None,'run':row['run'],
            'transcript_segments':transcript_segments(row['result'])})
    reviews=[a for row in descriptions['results'] for a in row['result'].get('review_annotations',[])]
    report={'asset':args.asset,'immich_url':'https://immich.app.home.panderosystems.com/photos/'+args.asset,
        'search_coverage_videos':descriptions['coverage_videos'],'frames':frame_count,'faces':len(data['faces']),
        'observations':len(data['observations']),'anonymous_tracks':len(labels),
        'track_labels':labels,'scopes':entries,'saved_review_notes':sorted({a['reason'] for a in reviews}),
        'face_labels':face_labels,'distinct_face_people':len({r['person_id'] for r in face_labels.values()}),
        'location':location,'description_kind':descriptions.get('description_kind','general'),
        'saved_audio_states':sorted({a['audio_state'] for a in selected[0]['result']['shared'].get('context',{}).get('saved_audio',[]) if a.get('audio_state')}),
        'new_model_calls':0,'policy':'Saved samples at source-time intervals; no interpolation. Joints shown only with saved score >= 0.5. Numbered faces use native Immich person groups, consistently across all chunks; body tracks are separate. Face ? means no verified person link was supplied.'}
    save_json(root/'report.json',report)
    whole=next(e for e in entries if e['id']=='video')
    (root/'transcript.txt').write_text('Saved automatic transcript (verbatim, may contain recognition errors).\nAssociation: path/alias + file-size hint; speaker unverified.\nSaved audio status: '+', '.join(report['saved_audio_states'])+'\n\n'+
        '\n'.join(f'{s["start"]:.2f}–{s["end"]:.2f}s  {s["text"]}' for s in whole['transcript_segments'])+'\n')
    esc=html.escape
    cards=[]
    for entry in entries:
        title='Whole video' if entry['id']=='video' else entry['id']
        media=f'<video controls loop playsinline preload="metadata" src="{entry["video"]}"></video>' if entry['video'] else f'<img loading="lazy" src="{entry["animation"]}" alt="Saved tracking animation">'
        cards.append(f'<section><h2>{esc(title)} · {entry["start"]:.2f}–{entry["end"]:.2f}s</h2><p>{esc(entry["description"])}</p>{media}<p>{entry["samples"]} saved samples. {esc(entry["coverage_caveat"])}</p>{transcript_html(entry["transcript_segments"])}</section>')
    note=' '.join(report['saved_review_notes'])
    identity_note=(f'{report["distinct_face_people"]} Immich people; {len(face_labels)} linked face detections. Face numbers are shared by the whole video and every chunk.'
                   if face_labels else 'No person-link snapshot supplied; face identities remain unknown.')
    page='<!doctype html><meta charset="utf-8"><title>Saved video tracking review</title><style>body{background:#101827;color:#e5e7eb;font:17px system-ui;max-width:1100px;margin:40px auto;padding:20px}a{color:#67e8f9}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:24px}section{background:#1e293b;border-radius:16px;padding:20px}img,video{width:100%;max-width:432px}h2{font-size:20px}p{line-height:1.6}</style>'
    page+='<style>td{vertical-align:top;padding:7px;border-bottom:1px solid #475569}td:first-child{white-space:nowrap;font-size:13px}table{width:100%}</style>'
    page+='<p>Saved audio status: '+esc(', '.join(report['saved_audio_states']) or 'unavailable')+'</p>'
    coverage=descriptions.get('coverage_basis',f'{report["search_coverage_videos"]} videos with current {report["description_kind"]} whole-video descriptions')
    page+=f'<h1>Saved video + chunk tracking</h1><p><a href="{report["immich_url"]}">Open original video in Immich</a> · <a href="transcript.txt">Full timestamped transcript</a></p>'+location_html(location)+f'<p>{esc(report["policy"])}</p><p>{esc(identity_note)}</p><p>Descriptions below are saved model suggestions, not confirmed facts. Review note: {esc(note)}</p><p>{frame_count} retained frames; {len(entries)-1} overlapping chunks. Query coverage: {esc(coverage)}.</p><main>'+''.join(cards)+'</main>'
    (root/'index.html').write_text(page)
    print(json.dumps({'report':str(root/'index.html'),'animation':str(root/'whole-video.gif'),'chunks':len(entries)-1,'frames':frame_count,'transcript_segments':len(whole['transcript_segments']),'new_model_calls':0},indent=2))

if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
