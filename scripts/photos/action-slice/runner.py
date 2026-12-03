"""Finite server-owned indexed-context evaluation; no native queues or media reads."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from prepare import MODES,digest
from dataset import freeze
from qualification import qualify
from classifier import request,infer,validate,MODEL,MODEL_DIGEST


def immutable(path,value):
    raw=json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('immutable_result_changed')
        return hashlib.sha256(raw).hexdigest()
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temporary=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
    try:
        try:os.link(temporary,path)
        except FileExistsError:
            if path.read_bytes()!=raw:raise ValueError('immutable_result_race')
    finally:temporary.unlink(missing_ok=True)
    directory=os.open(path.parent,os.O_DIRECTORY)
    try:os.fsync(directory)
    finally:os.close(directory)
    return hashlib.sha256(raw).hexdigest()


def connection():
    sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
    import psycopg
    os.environ.setdefault('PGSERVICEFILE','/etc/photo-enrichment/pg_service.conf')
    os.environ.setdefault('PGPASSFILE','/etc/photo-enrichment/pgpass')
    return psycopg.connect(service='photo_pipeline',connect_timeout=10)


def publish_dataset(data):
    sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
    from psycopg.types.json import Jsonb
    with connection() as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS household_video_action_evaluation')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_action_evaluation.datasets (
            digest text PRIMARY KEY, manifest jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())''')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_action_evaluation.predictions (
            request_digest text PRIMARY KEY, dataset_digest text NOT NULL REFERENCES household_video_action_evaluation.datasets(digest),
            case_id text NOT NULL, split text NOT NULL CHECK(split IN ('development','test')),
            mode text NOT NULL, result jsonb NOT NULL, receipt_sha256 text NOT NULL,
            purpose text NOT NULL DEFAULT 'evaluation' CHECK(purpose='evaluation'), created_at timestamptz NOT NULL DEFAULT now())''')
        db.execute('INSERT INTO household_video_action_evaluation.datasets(digest,manifest) VALUES(%s,%s) ON CONFLICT DO NOTHING',(data['sha256'],Jsonb(data)))
        if db.execute('SELECT manifest FROM household_video_action_evaluation.datasets WHERE digest=%s',(data['sha256'],)).fetchone()[0]!=data:
            raise ValueError('dataset_readback_drift')


def publish_result(data,case,mode,packet,result,receipt_sha):
    from psycopg.types.json import Jsonb
    with connection() as db:
        db.execute('''INSERT INTO household_video_action_evaluation.predictions
            (request_digest,dataset_digest,case_id,split,mode,result,receipt_sha256)
            VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                   (packet['sha256'],data['sha256'],case['case_id'],case['split'],mode,Jsonb(result),receipt_sha))
        row=db.execute('SELECT result,receipt_sha256 FROM household_video_action_evaluation.predictions WHERE request_digest=%s',(packet['sha256'],)).fetchone()
        if row!=(result,receipt_sha):raise ValueError('prediction_readback_drift')


def evaluate(data,results):
    metrics={}
    for split in ('development','test'):
        for mode in MODES:
            values=[r for r in results if r['split']==split and r['mode']==mode]
            known=[r for r in values if r['reference']['label']!='unknown']
            correct=sum(r['result'].get('action')==r['reference']['label'] for r in known)
            metrics[split+':'+mode]={'attempted':len(values),'reference_labelled':len(known),
                'successful_responses':sum(r['result'].get('status')=='experimental_candidate' for r in values),
                'caption_reference_agreement':correct/len(known) if known else None,
                'correct_vs_caption_proxy':correct,'abstentions':sum(r['result'].get('action')=='unknown' for r in values),
                'errors':sum(r['result'].get('status')=='error' for r in values),
                'confusion':dict(Counter(r['reference']['label']+'→'+r['result'].get('action','ERROR') for r in values))}
    return {'version':1,'observed':time.time(),'dataset_sha256':data['sha256'],'metrics':metrics,
            'true_action_accuracy':None,'reasonably_accurate':None,
            'execution_counts':dict(Counter(r.get('execution','unlabelled_original_attempt') for r in results)),
            'retry_policy':'frozen single attempt; cached errors reused; explicit new attempt identity required to retry',
            'accuracy_status':'not_established_without_independent_time_and_track_bound_ground_truth',
            'sufficiency':{'prepared_cases':len(data['cases']),
                'minimum_prepared_observations':min(c['prepared']['quality']['prepared_observations'] for c in data['cases']),
                'verified_face_body_time_links':0,'verified_track_time_scene_links':0,
                'fine_grained_action_or_contact_sufficiency':'not_established'},
            'training':data['training'],'model':MODEL,'model_digest':MODEL_DIGEST,
            'cases':results,'reindex_operations':0,'video_decodes':0,'new_pose_extractions':0}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--dataset',type=Path);parser.add_argument('--freeze-only',action='store_true');parser.add_argument('--qualify-only',action='store_true');parser.add_argument('--attempt',default='initial');args=parser.parse_args()
    state=Path('/var/lib/household-video/coordinator-v1');base=state/'action-slice';args.root.mkdir(parents=True,exist_ok=True)
    with (base/'writer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        source=json.loads((args.root/'source.json').read_bytes())
        executed={name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in source['files']}
        if executed!=source['files']:raise ValueError('executed_source_drift')
        if args.dataset:
            data=json.loads(args.dataset.read_bytes());unsigned={k:v for k,v in data.items() if k!='sha256'}
            if digest(unsigned)!=data['sha256']:raise ValueError('frozen_dataset_digest')
            dataset_path=args.dataset
        else:
            with connection() as db:
                db.execute('SET TRANSACTION READ ONLY');db.execute('SET LOCAL max_parallel_workers_per_gather=0')
                dataset_path,data=freeze(db,state,base/'datasets')
        if args.qualify_only:
            with connection() as db:
                db.execute('SET TRANSACTION READ ONLY')
                result=qualify(data,state,db)
            result['source']=source
            result['sha256']=digest({k:v for k,v in result.items() if k!='sha256'})
            publish_dataset(data)
            from psycopg.types.json import Jsonb
            with connection() as db:
                db.execute('CREATE TABLE IF NOT EXISTS household_video_action_evaluation.qualifications (digest text PRIMARY KEY, dataset_digest text NOT NULL REFERENCES household_video_action_evaluation.datasets(digest), report jsonb NOT NULL)')
                db.execute('INSERT INTO household_video_action_evaluation.qualifications VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',(result['sha256'],data['sha256'],Jsonb(result)))
                if db.execute('SELECT report FROM household_video_action_evaluation.qualifications WHERE digest=%s',(result['sha256'],)).fetchone()[0]!=result:raise ValueError('qualification_readback')
            immutable(args.root/'qualification.json',result);print(json.dumps(result),flush=True);return
        if args.freeze_only:
            result={'dataset':str(dataset_path),'sha256':data['sha256'],'case_count':len(data['cases']),
                    'split_counts':dict(Counter(c['split'] for c in data['cases'])),
                    'reference_counts':dict(Counter(c['reference']['label'] for c in data['cases']))}
            immutable(args.root/'result.json',result);print(json.dumps(result),flush=True);return
        publish_dataset(data);results=[]
        for case in data['cases']:
            for mode in MODES:
                packet=request(case,mode,data['sha256'],attempt=args.attempt);reused=False;path=base/'receipts'/(packet['sha256']+'.json')
                if path.exists():
                    reused=True;receipt=json.loads(path.read_bytes())
                    if receipt['request']!=packet:raise ValueError('cached_request_drift')
                    if receipt.get('source')!=source['files']:raise ValueError('cached_source_drift')
                    result=validate(case,mode,receipt['raw']) if receipt['result']['status']!='error' else receipt['result']
                    if result!=receipt['result']:raise ValueError('cached_result_drift')
                else:
                    raw=None
                    try:
                        raw=infer(packet);result=validate(case,mode,raw)
                    except Exception as error:
                        if raw is None:raw={'error':type(error).__name__,'detail':str(error)[-1500:]}
                        result={'status':'error','error':type(error).__name__,'detail':str(error)[-1500:]}
                    receipt={'request':packet,'raw':raw,'result':result,'observed':time.time(),'source':source['files']}
                pin=immutable(path,receipt);publish_result(data,case,mode,packet,result,pin)
                results.append({'case_id':case['case_id'],'asset':case['asset'],'split':case['split'],
                                'mode':mode,'execution':'replayed_receipt' if reused else 'new_inference','reference':case['reference'],'result':result,'receipt':str(path),'receipt_sha256':pin})
                (args.root/'progress.json').write_text(json.dumps({'observed':time.time(),'finished':len(results),'total':len(data['cases'])*len(MODES),'last':results[-1]}))
                print(json.dumps({'finished':len(results),'mode':mode,'status':result['status']}),flush=True)
        result=evaluate(data,results);immutable(args.root/'evaluation.json',result)
        print(json.dumps({k:v for k,v in result.items() if k!='cases'}),flush=True)


if __name__=='__main__':main()
