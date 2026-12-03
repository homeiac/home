"""Prepare existing MediaPipe pose/time records; never read media or infer identity."""
import hashlib
import json
import math
import statistics
from fractions import Fraction

VERSION='indexed-pose-context-v1'
# Documented MediaPipe anatomical landmarks; six auxiliary output rows are unused.
JOINTS={'nose':0,'left_eye':2,'right_eye':5,'left_ear':7,'right_ear':8,
        'left_shoulder':11,'right_shoulder':12,'left_elbow':13,'right_elbow':14,
        'left_wrist':15,'right_wrist':16,'left_hip':23,'right_hip':24,
        'left_knee':25,'right_knee':26,'left_ankle':27,'right_ankle':28}
MODES=('pose_time','context_only','pose_context')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def prepare(rows, *, source_sha256, track, center, before=2.0, after=2.0, visibility=.5):
    """Build one fixed motion-proposal window with original observation/time mapping."""
    selected=sorted((r for r in rows if r['track']==track and center-before<=r['time']<=center+after),key=lambda r:(r['time'],r['occurrence']))
    if not selected:raise ValueError('no_observations_in_window')
    if len({r['time'] for r in selected})!=len(selected):raise ValueError('duplicate_track_times')
    usable=[];missing=0
    for row in selected:
        if not math.isfinite(row['time']):raise ValueError('nonfinite_time')
        expected=float((row['pts']-row['origin_pts'])*Fraction(row['time_base']))
        if abs(expected-row['time'])>1e-5:raise ValueError('source_time_mapping')
        if row['binding']!='unique_parent' or row['landmarks'] is None:
            missing+=1;continue
        points=json.loads(row['landmarks']) if isinstance(row['landmarks'],str) else row['landmarks']
        if len(points)!=39 or any(len(p)!=5 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in p) for p in points):
            raise ValueError('unsupported_pose_contract')
        if any(not 0<=p[i]<=1 for p in points for i in (3,4)):raise ValueError('invalid_confidence')
        if any(min(points[i][3:5])<visibility for i in (11,12,23,24)):
            missing+=1;continue
        # Original producer uses oriented evidence-image pixel coordinates.
        hip=[(points[23][i]+points[24][i])/2 for i in (0,1)]
        shoulder=[(points[11][i]+points[12][i])/2 for i in (0,1)]
        scale=math.dist(hip,shoulder)
        if scale<=0:missing+=1;continue
        xy=[];mask=[];scores=[]
        for index in JOINTS.values():
            p=points[index];score=min(p[3],p[4]);visible=score>=visibility
            mask.append(int(visible));scores.append(round(score,3))
            xy.append([round((p[i]-hip[i])/scale,2) for i in (0,1)] if visible else None)
        usable.append({'occurrence':row['occurrence'],'sample':row['sample'],'time':row['time'],
                       'pts':row['pts'],'time_base':row['time_base'],'origin_pts':row['origin_pts'],
                       'xy':xy,'mask':mask,'scores':scores,'original_landmarks_sha256':digest(points)})
    times=[r['time'] for r in usable]
    gaps=[b-a for a,b in zip(times,times[1:])]
    all_usable_count=len(usable)
    if len(usable)>16:
        usable=[usable[round(i*(len(usable)-1)/15)] for i in range(16)]
    prepared_gaps=[b['time']-a['time'] for a,b in zip(usable,usable[1:])]
    result={'version':VERSION,'source_sha256':source_sha256,'track':track,
            'window':{'proposal_center':center,'before_seconds':before,'after_seconds':after,
                      'start':selected[0]['time'],'end':selected[-1]['time']},
            'coordinate_system':'hip-centered; torso-length units; original image x-right/y-down; no rotation or mirroring',
            'joint_order':list(JOINTS),'observations':usable,
            'quality':{'indexed_observations':len(selected),'usable_observations':all_usable_count,
                       'prepared_observations':len(usable),'sampling':'at most 16 real observations, uniformly selected; no interpolation',
                       'missing_or_unusable_observations':missing,
                       'median_step_seconds':statistics.median(gaps) if gaps else None,
                       'largest_step_seconds':max(gaps) if gaps else None,
                       'largest_prepared_step_seconds':max(prepared_gaps) if prepared_gaps else None,
                       'visible_joint_fraction':sum(sum(r['mask']) for r in usable)/(len(usable)*len(JOINTS)) if usable else 0},
            'identity':{'person_id':None,'face_id':None,'status':'no_verified_face_body_time_join'},
            'frame_reads':0,'video_decodes':0,'pose_extraction_calls':0}
    result['sha256']=digest(result)
    return result


def package(case,mode):
    """Keep labels/references and person names outside the classifier features."""
    if mode not in MODES:raise ValueError('unknown_input_mode')
    p=case['prepared']
    value={'mode':mode,'actor':'target_track','source_window_seconds':[p['window']['start'],p['window']['end']],
           'quality':{k:p['quality'][k] for k in ('prepared_observations','largest_prepared_step_seconds','visible_joint_fraction')},'identity_status':p['identity']['status'],
           'context_scope':'whole_video_not_time_or_track_verified'}
    if mode!='context_only':
        value.update(joint_order=p['joint_order'],coordinate_system=p['coordinate_system'],
                     sequence=[{'index':i,'t':round(r['time'],6),'xy':r['xy']} for i,r in enumerate(p['observations'])])
    else:value['sequence_times']=[r['time'] for r in p['observations']]
    if mode!='pose_time':
        value['indexed_context']={'summary':case['context']['summary'],
                                  'provenance':case['context']['model'],
                                  'person_role_binding':'unverified','bat_ball_contact':'unverified'}
    return value
