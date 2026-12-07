"""Finite Daft composition reusing native frames/poses and optional saved tracking."""
import argparse,json,statistics,sys,time
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace
import cv2,numpy as np,yaml,ultralytics,daft
from PIL import Image,ImageDraw
from ultralytics.trackers.bot_sort import BOTSORT
from scenedetect.detectors import ContentDetector
from scenedetect.scene_detector import FlashFilter
from rollout_contract import encoded,digest,clip_plan
from rollout_io import pin,seal
from general_contract import PROMPT,schema
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mmaction2-library'))
from contracts import validate_samples,retained_pose

def prepare(path):
    root=Path(path);native=json.loads((root/'input.json').read_bytes());spec=native['spec'];samples=spec['samples'];validate_samples(samples,spec['source_sha256'])
    saved=[a for a in native['actions'] if all(a[k]==spec[k] for k in ('source_version','source_sha256','binding_digest'))]
    rows=[];frames=[];reused=0;scene=0
    if saved:
        source=saved[0]['evidence'];lookup={s['id']:(i,s) for i,s in enumerate(samples)}
        for r in source['observations']:
            if r['sample_id'] not in lookup:raise ValueError('old_track_sample')
            i,s=lookup[r['sample_id']]
            if any(r[k]!=s[k] for k in ('source_sha256','pts','time_base','origin_pts','time','geometry')) or r['frame_sha256']!=s['sha256']:raise ValueError('old_track_binding')
            rows.append({**r,'frame_index':i});reused+=1
        scene_by={r['frame_index']:r['scene'] for r in rows}
        frames=[{**s,'frame_index':i,'scene':scene_by.get(i,0)} for i,s in enumerate(samples)]
        track_basis={'method':'reused_current_action_observations','digest':saved[0]['digest'],'no_new_pose_calls':True}
    else:
        cfg=yaml.safe_load((Path(ultralytics.__file__).parent/'cfg/trackers/botsort.yaml').read_bytes());cfg['track_buffer']=0
        fps=1/statistics.median(b['time']-a['time'] for a,b in zip(samples,samples[1:])) if len(samples)>1 else 1
        tracker=BOTSORT(SimpleNamespace(**cfg),frame_rate=fps);cut=ContentDetector(threshold=27,min_scene_len=1,filter_mode=FlashFilter.Mode.SUPPRESS)
        by=defaultdict(list)
        for r in spec['observations']:by[r['sample_id']].append(r)
        for i,s in enumerate(samples):
            if pin(root/s['file'])!=s['sha256']:raise ValueError('frame_bytes')
            image=cv2.imread(str(root/s['file']));boundary=bool(cut.process_frame(i,image))
            if i and (boundary or s['time']-samples[i-1]['time']>.75 or s['geometry']!=samples[i-1]['geometry']):tracker.reset();scene+=1
            detections=by[s['id']];boxes=np.asarray([r['box'] for r in detections],dtype=np.float32).reshape(-1,4);xywh=boxes.copy();xywh[:,:2]=(boxes[:,:2]+boxes[:,2:])/2;xywh[:,2:]=boxes[:,2:]-boxes[:,:2]
            matches=tracker.update(SimpleNamespace(xywh=xywh,conf=np.asarray([r['confidence'] for r in detections],dtype=np.float32),cls=np.zeros(len(detections),dtype=np.float32)),image)
            ids={int(x[-1]):int(x[4]) for x in matches}
            for j,r in enumerate(detections):
                pose=retained_pose(r)
                rows.append({**r,'track':f's{scene}-t{ids[j]}' if j in ids else f's{scene}-u{i}-{j}','frame_index':i,'scene':scene,'xy':pose['xy'] if pose else None,'scores':pose['scores'] if pose else None,'pose_origin':'reused_native_pose' if pose else 'unknown_no_extra_pose_call'})
            frames.append({**s,'frame_index':i,'scene':scene})
        track_basis={'method':'upstream_BoT_SORT_on_reused_detections','fps':fps,'cfg':cfg,'no_new_pose_calls':True}
    clips=clip_plan(frames);witnesses=sorted({f for c in clips for f in c['witnesses']});labels={t:f'T{i+1}' for i,t in enumerate(sorted({r['track'] for r in rows}))}
    panels=[{'frame_index':i,'sample':frames[i],'observations':[{**r,'source_track':r['track'],'track':labels[r['track']]} for r in rows if r['frame_index']==i]} for i in witnesses]
    faces=[];unlinked=[]
    for face,receipt,observed in native['faces']:
        matches=[]
        for p in panels:
            s=p['sample']
            if face['sample_id']!=s['id']:continue
            if face['frame_sha256']!=s['sha256'] or face['source_sha256']!=spec['source_sha256'] or face['geometry']!=s['geometry'] or face['pts']!=s['pts'] or face['time_base']!=s['time_base'] or face['origin_pts']!=s['origin_pts']:raise ValueError('face_source_binding')
            l,t,r,b=face['box'];w,h=s['geometry']['output']
            if not (0<=l<r<=w and 0<=t<b<=h):continue
            for row in p['observations']:
                a,c,d,e=row['box']
                if a<=l<r<=d and c<=t<b<=e:matches.append(row)
        if len(matches)==1:
            row=matches[0];faces.append({'observation_id':row['id'],'track':row['track'],'frame_index':row['frame_index'],'sample_id':face['sample_id'],'face_id':face['face_id'],'person_id':face['person_id'],'frame_asset':face['frame_asset'],'native_receipt_sha256':receipt,'native_observed':observed,'association':'candidate_unique_same_frame_containment','association_confidence':None,'identity_confidence':None,'native_identity_state':face['identity_status'],'face_box':face['box'],'frame_sha256':face['frame_sha256'],'geometry':face['geometry']})
        else:unlinked.append({'face_id':face['face_id'],'candidate_count':len(matches),'reason':'not_unique_or_outside_selected_witnesses'})
    out=root/'generic-v1';out.mkdir(exist_ok=True);images=[]
    # Deterministic full-frame contact pages; no new image content or crop.
    for n in range(0,len(panels),4):
        tiles=[]
        for p in panels[n:n+4]:
            s=p['sample']
            if pin(root/s['file'])!=s['sha256']:raise ValueError('frame_bytes')
            img=Image.open(root/s['file']).convert('RGB');draw=ImageDraw.Draw(img)
            for r in p['observations']:
                draw.rectangle(r['box'],outline='yellow',width=2);draw.text((r['box'][0],max(0,r['box'][1]-12)),r['track'],fill='yellow',stroke_width=1,stroke_fill='black')
            tile=Image.new('RGB',(img.width,img.height+35),'white');tile.paste(img,(0,35));ImageDraw.Draw(tile).text((8,8),f'F{p["frame_index"]} | {s["time"]:.3f}s',fill='black');tiles.append(tile)
        width=max(t.width for t in tiles);height=max(t.height for t in tiles);page=Image.new('RGB',(width*2,height*2),'#dddddd')
        for j,t in enumerate(tiles):page.paste(t,((j%2)*width,(j//2)*height))
        name=f'page-{n//4:02d}.png';page.save(out/name);images.append({'file':name,'sha256':pin(out/name),'frames':[p['frame_index'] for p in panels[n:n+4]],'transform':'full retained frame, unscaled, header35px; grid2x2'})
    scopes=[{'id':'video','start':frames[0]['time'],'end':frames[-1]['time'],'frame_indices':witnesses,'kind':'contains_sampled_evidence'}]+[{'id':c['scope'],'start':c['start'],'end':c['end'],'frame_indices':c['witnesses'],'retained_frame_indices':c['frame_indices'],'kind':'baseline_chunk'} for c in clips]
    inp={**{k:spec[k] for k in ('asset','source_version','source_sha256','binding_digest')},'native_input_sha256':pin(root/'input.json'),'scopes':scopes,'panels':panels,'images':images,'track_map':{v:k for k,v in labels.items()},'tracking':track_basis,'face_links':faces,'unlinked_faces':unlinked,
      'face_link_policy':'Native Immich IDs only; same source/sample/hash/PTS/geometry; unique containment is a candidate association, never verified person identity or cross-frame propagation.',
      'previous_ingest':{**native['previous_ingest'],'keyframes':{'reused_retained_samples':len(samples),'caption_original_image_set':'not established from caption ledger; no regenerated frames represented as originals'}},
      'specialist_enrichment':{'mode':'additive_reuse','results':native['existing_specialist_results'],'no_generic_overwrite':True},
      'reuse':{'retained_frames':len(samples),'observations':len(rows),'saved_action_observations':reused,'supported_pose_observations':sum(r.get('xy') is not None for r in rows),'new_pose_calls':0,'new_face_calls':0,'role_only_calls':0},'coverage':spec['coverage']}
    seal(out/'input.json',encoded(inp));seal(out/'schema.json',encoded(schema()));seal(out/'prepare.py',Path(__file__).read_bytes());seal(out/'binding.py',Path(__file__).with_name('general_contract.py').read_bytes())
    context={k:inp[k] for k in ('asset','scopes','previous_ingest','coverage')};context['observations']=[{'frame':p['frame_index'],'tracks':[r['track'] for r in p['observations']]} for p in panels]
    seal(out/'prompt.txt',(PROMPT+'\nScope metadata: '+json.dumps(context,sort_keys=True)).encode())
    return {'root':str(out),'input_sha256':pin(out/'input.json'),'scopes':len(scopes),'pages':len(images),'face_links':len(faces),'reuse':inp['reuse']}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('roots',nargs='+');a=p.parse_args()
    @daft.func(return_dtype=daft.DataType.string())
    def run(path:str)->str:return json.dumps(prepare(path))
    frame=daft.from_pylist([{'root':r} for r in a.roots]);print(json.dumps(frame.select(run(frame['root']).alias('result')).to_arrow().to_pylist(),indent=2))
