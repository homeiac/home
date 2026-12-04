"""Reuse native poses and fill gaps on MPS; compose upstream tracking and clips."""
from collections import defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
from types import SimpleNamespace
import cv2
import numpy as np
import torch
import yaml
import ultralytics
from ultralytics import YOLO
from ultralytics.trackers.bot_sort import BOTSORT
from scenedetect.detectors import ContentDetector
from scenedetect.scene_detector import FlashFilter
from rollout_contract import clip_plan,digest,encoded
from rollout_telemetry import Telemetry
from rollout_io import pin,seal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mmaction2-library'))
from contracts import retained_pose,validate_samples,actor_windows,resample_indices

def iou(a,b):
    area=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return area/max(1e-9,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area)

def prepare(root:Path, runtime:Path, carrier=None):
    telemetry=Telemetry(root/'telemetry','mac-rough-prepare','mac/mps')
    with telemetry.span('pipeline.prepare',carrier=carrier) as parent:
        with telemetry.span('source.validate'):
            spec=json.loads((root/'input.json').read_bytes());samples=spec['samples']
            validate_samples(samples,spec['source_sha256'])
            weight=runtime/'artifacts/yolo11n-pose.pt'
            inventory=json.loads((runtime/'artifacts/slice-models.json').read_bytes())
            expected=next(x['sha256'] for x in inventory['files'] if x['name']=='yolo11n-pose.pt')
            if pin(weight)!=expected:raise ValueError('pose_weight_pin')
        if not torch.backends.mps.is_available() or os.environ.get('PYTORCH_ENABLE_MPS_FALLBACK')!='0':raise ValueError('mps_required')
        torch.set_num_threads(2);torch.manual_seed(0);torch.mps.set_per_process_memory_fraction(.25)
        cfg_path=Path(ultralytics.__file__).parent/'cfg/trackers/botsort.yaml';cfg=yaml.safe_load(cfg_path.read_bytes());cfg['track_buffer']=0
        fps=1/statistics.median(b['time']-a['time'] for a,b in zip(samples,samples[1:])) if len(samples)>1 else 1
        tracker=BOTSORT(SimpleNamespace(**cfg),frame_rate=fps)
        cutter=ContentDetector(threshold=27,min_scene_len=1,filter_mode=FlashFilter.Mode.SUPPRESS)
        lookup=defaultdict(list)
        for row in spec['observations']:lookup[row['sample_id']].append(row)
        model=None;hooks=[];devices={};observations=[];frames=[];scene=0;counts=defaultdict(int)
        def hook(module,args,result):
            key=f'{args[0].device}/{module.weight.device}/{result.device}';devices[key]=devices.get(key,0)+1
        for index,sample in enumerate(samples):
            with telemetry.span('frame.prepare',frame_index=index):
                with telemetry.span('frame.read_decode'):
                    path=root/sample['file']
                    if pin(path)!=sample['sha256']:raise ValueError('frame_sha256')
                    image=cv2.imread(str(path))
                    if image is None or list(image.shape[1::-1])!=sample['geometry']['output']:raise ValueError('frame_geometry')
                with telemetry.span('tracking.scene'):
                    cut=bool(cutter.process_frame(index,image))
                    if index and (cut or sample['time']-samples[index-1]['time']>.75 or sample['geometry']!=samples[index-1]['geometry']):tracker.reset();scene+=1
                rows=lookup[sample['id']];boxes=np.asarray([r['box'] for r in rows],dtype=np.float32).reshape(-1,4);xywh=boxes.copy()
                xywh[:,:2]=(boxes[:,:2]+boxes[:,2:])/2;xywh[:,2:]=boxes[:,2:]-boxes[:,:2]
                with telemetry.span('tracking.camera_motion_and_association',people=len(rows)):
                    matches=tracker.update(SimpleNamespace(xywh=xywh,conf=np.asarray([r['confidence'] for r in rows],dtype=np.float32),cls=np.zeros(len(rows),dtype=np.float32)),image)
                    identities={int(x[-1]):int(x[4]) for x in matches}
                for j,row in enumerate(rows):
                    pose=retained_pose(row);fallback=None
                    if pose:counts['reused_native_poses']+=1
                    else:
                        if model is None:
                            with telemetry.span('pose.load_model'):
                                model=YOLO(str(weight));model.model.fuse(verbose=False);model.model.to('mps')
                                hooks=[m.register_forward_hook(hook) for m in model.model.modules() if isinstance(m,torch.nn.Conv2d)]
                        with telemetry.span('pose.prepare_roi',frame_index=index):
                            h,w=image.shape[:2];box=row['box'];pad=.25*(box[3]-box[1])
                            crop=[max(0,math.floor(box[0]-pad)),max(0,math.floor(box[1]-pad)),min(w,math.ceil(box[2]+pad)),min(h,math.ceil(box[3]+pad))]
                            roi=image[crop[1]:crop[3],crop[0]:crop[2]]
                        candidates=[];chosen=[]
                        if roi.size:
                            with telemetry.span('pose.predict_and_gpu_sync',frame_index=index):
                                pred=model.predict(roi,device='mps',imgsz=640,conf=.25,verbose=False)[0];torch.mps.synchronize();counts['gap_fill_calls']+=1
                            with telemetry.span('pose.bind_roi_result'):
                                for k,pbox in enumerate(pred.boxes.xyxy.cpu().tolist()):
                                    full=[pbox[0]+crop[0],pbox[1]+crop[1],pbox[2]+crop[0],pbox[3]+crop[1]]
                                    candidates.append({'index':k,'box':full,'iou':iou(box,full),'confidence':float(pred.boxes.conf[k])})
                                chosen=[x for x in candidates if x['iou']>=.5]
                                if len(chosen)==1:
                                    k=chosen[0]['index'];xy=pred.keypoints.xy[k].cpu().numpy();xy+=np.array(crop[:2]);scores=pred.keypoints.conf[k].cpu().tolist()
                                    pose={'xy':xy.tolist(),'scores':scores,'pose_origin':'native_roi_yolo_gap_fill','confidence_basis':'native_detector_score'}
                        fallback={'roi':crop,'roi_to_frame':[[1,0,crop[0]],[0,1,crop[1]],[0,0,1]],'candidates':candidates,'state':'unique_overlap' if len(chosen)==1 else 'missing_or_ambiguous'}
                    # Untracked proposals remain individual frame-local candidates.
                    track=f's{scene}-t{identities[j]}' if j in identities else f's{scene}-u{index}-{j}'
                    item={'id':digest({'native':row['id'],'sample':sample['id'],'profile':spec['profile']}),'track':track,'scene':scene,
                        'native_observation_id':row['id'],'sample_id':sample['id'],'frame_index':index,'time':sample['time'],
                        'box':row['box'],'confidence':row['confidence'],'pose_fallback':fallback,'pose_state':'supported' if pose else 'unknown',
                        'xy':pose['xy'] if pose else [[0,0]]*17,'scores':pose['scores'] if pose else [0.]*17,
                        'pose_origin':pose.get('pose_origin') if pose else None,'person_id':None,'native_face_id':None}
                    observations.append(item)
                frames.append({**sample,'frame_index':index,'scene':scene,'cut':cut})
            if index%20==0:print(json.dumps({'stage':'prepare','frames':index+1,'total':len(samples),'asset':spec['asset']}),flush=True)
        for h in hooks:h.remove()
        if counts['gap_fill_calls'] and (not devices or any('cpu' in k for k in devices)):raise ValueError('mps_operator_receipt')
        with telemetry.span('clips.baseline_windows'):
            windows=actor_windows(observations)  # Existing six-second / three-second baseline contract.
            clips=clip_plan(frames)
            for clip in clips:
                clip['actor_window_ids']=[w['id'] for w in windows if w['start']<=clip['end'] and w['end']>=clip['start']]
                clip['tracks']=sorted({r['track'] for r in observations if r['frame_index'] in clip['witnesses']})
        result={'asset':spec['asset'],'source_version':spec['source_version'],'source_sha256':spec['source_sha256'],
            'binding_digest':spec['binding_digest'],'profile':spec['profile'],'input_sha256':pin(root/'input.json'),
            'samples':frames,'observations':observations,'actor_windows':windows,'clips':clips,
            'coverage':spec['coverage'],'counts':dict(counts),'model_sha256':expected,'conv2d_devices':devices,
            'tracker':{'name':'BoT-SORT','config':cfg,'fps_from_retained_pts':fps,'id_scope':'source/profile/scene'},
            'clip_contract':'existing MMAction2 composition:6-second windows,stride3; all retained observations, no dense frame claim',
            'model_execution':'pose gaps only; existing temporal scores are not an enrichment gate; no new action classifier calls',
            'producer_sha256':pin(Path(__file__)),'trace_id':format(parent.get_span_context().trace_id,'032x'),
            'trace_context':telemetry.carrier(),'observed':time.time(),'accepted_actions':0}
        with telemetry.span('preparation.persist'):
            seal(root/'prepared.json',encoded(result))
    telemetry.flush()
    return result

if __name__=='__main__':
    root=Path(sys.argv[1])
    try:prepare(root,Path(sys.argv[2]),json.loads(os.environ.get('ROUGH_TRACE_CONTEXT','{}')))
    finally:Telemetry(root/'telemetry','mac-rough-prepare','mac/mps').flush()
