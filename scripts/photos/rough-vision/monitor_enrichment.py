"""Read-only health monitor for existing cricket and general video queues.

Runs independently of Codex. Publishes fresh Prometheus textfile metrics and an
operator JSON report; never retries, resets, or kills a job. Alert rules decide
when to notify using the existing Alertmanager route.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import tempfile
import time

from enrichment_server import connect
from enrichment_repository import SCHEMA
from library_pipeline import PROFILE, emit_topology


def video_totals(db) -> list:
    return db.execute(f'''SELECT profile,status,count(*) FROM {SCHEMA}.rough_campaign_sources
        GROUP BY profile,status''').fetchall()


def snapshot(db, now: float) -> dict:
    """Use one consistent read transaction; no media files or provider calls."""
    with db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='10s'")
        groups=db.execute(f'''SELECT t.profile,t.kind,t.status,count(*),min(t.queued),max(t.updated),
            count(*) FILTER(WHERE t.status='running' AND t.deadline<%s),
            count(*) FILTER(WHERE t.status='running' AND a.receipt ? 'last_error')
            FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            GROUP BY t.profile,t.kind,t.status''',(now,)).fetchall()
        sources=video_totals(db)
        attention=db.execute(f'''SELECT t.profile,t.id,t.asset,t.kind,t.payload->>'scope_id',t.status,t.owner,
            t.deadline,t.updated,t.reason,t.payload->'trace_context',a.receipt->>'physical_host',a.receipt->'last_error'
            FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            WHERE t.status IN ('failed','reconciliation_required','withheld')
               OR (t.status='running' AND t.deadline<%s)
               OR (t.status='running' AND a.receipt ? 'last_error')
            ORDER BY t.updated DESC LIMIT 200''',(now,)).fetchall()
        owners=db.execute(f'''SELECT t.profile,t.kind,t.owner,a.receipt->>'physical_host',count(*),max(t.updated)
            FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            WHERE t.status='running' AND t.deadline>=%s GROUP BY 1,2,3,4''',(now,)).fetchall()
        mac_reuse = db.execute(f'''
            SELECT t.profile, count(DISTINCT t.asset)
            FROM {SCHEMA}.rough_tasks t
            JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            JOIN {SCHEMA}.result_context rc
                ON rc.run=a.receipt->'publication'->>'run' AND rc.video_id=t.asset
                AND rc.model='linked_generic_v1'
            JOIN {SCHEMA}.context_references c
                ON (c.context_id,c.video_id,c.version_id)=(rc.context_id,rc.video_id,rc.version_id)
            JOIN household_video_index.partition_data p ON p.asset=t.asset
                 AND p.source_version=t.payload->>'source_sha256'
            JOIN household_video_index.provenance_data b ON b.asset=t.asset
                 AND b.binding_digest=t.payload->>'binding_digest'
            WHERE t.kind='general_chunk' AND t.status='complete'
                AND c.kind='tracking_profile'
                AND c.reference->>'method'='reused_committed_mac_preparation'
            GROUP BY t.profile
        ''').fetchall()
        host_work = db.execute(f'''
            SELECT a.receipt->>'physical_host', t.kind, count(*)
            FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            WHERE t.profile=%s AND t.kind IN ('general_chunk','general_video')
                AND t.status='complete' AND t.updated>%s
            GROUP BY 1,2
        ''',(PROFILE,now-900)).fetchall()
        queue_reasons = db.execute(f'''
            SELECT status,COALESCE(reason,'unspecified'),count(*)
            FROM {SCHEMA}.rough_campaign_sources
            WHERE profile=%s AND status NOT IN ('pending','running','complete')
            GROUP BY 1,2
        ''',(PROFILE,)).fetchall()
        mac_pose = db.execute(f'''
            SELECT count(*)
            FROM {SCHEMA}.rough_tasks t
            JOIN {SCHEMA}.rough_campaign_sources source ON source.profile=t.profile
                AND source.asset=t.asset
            JOIN {SCHEMA}.rough_campaign_sources library ON library.profile=%s
                AND library.asset=t.asset
                AND library.source_version=source.source_version
                AND library.source_sha256=source.source_sha256
                AND library.binding_digest=source.binding_digest
            WHERE t.profile<>%s AND t.kind='prepare' AND t.status='complete'
                AND t.updated>%s AND t.owner ~ '^rough-mac-prepare-[0-9]+$'
        ''',(PROFILE,PROFILE,now-900)).fetchone()[0]
        still_fawn_clips, still_fawn_recent = db.execute(f'''
            SELECT count(*),count(*) FILTER (WHERE t.updated>%s)
            FROM {SCHEMA}.rough_tasks t
            JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease AND a.status='complete'
            CROSS JOIN LATERAL jsonb_array_elements(a.receipt->'preparation'->'chunks') AS c
            WHERE t.profile=%s AND t.kind='general_prepare' AND t.status='complete'
                AND c->'payload'->>'render_host'='Still-Fawn'
                AND c->'payload'->>'render_engine'='Daft'
        ''',(now-900,PROFILE)).fetchone()
        video_hosts = db.execute(f'''
            WITH completed_sources AS MATERIALIZED (
                SELECT profile,asset,source_version,source_sha256,binding_digest
                FROM {SCHEMA}.rough_campaign_sources WHERE status='complete'
            ), current_saves AS (
                SELECT s.profile,s.asset,t.updated,t.id,a.receipt->>'physical_host' AS host
                FROM completed_sources s
                JOIN {SCHEMA}.rough_tasks t USING(profile,asset)
                JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease AND a.status='complete'
                WHERE t.kind='general_video' AND t.status='complete' AND a.receipt ? 'publication'
                  AND t.payload->>'source_version'=s.source_version
                  AND t.payload->>'source_sha256'=s.source_sha256
                  AND t.payload->>'binding_digest'=s.binding_digest
                UNION ALL
                SELECT s.profile,s.asset,t.updated,t.id,COALESCE(a.receipt->>'physical_host',
                    CASE WHEN t.owner ~ '^rough-mac-video-[0-9]+$' THEN 'Mac' END)
                FROM completed_sources s
                JOIN {SCHEMA}.rough_tasks t USING(profile,asset)
                JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease AND a.status='complete'
                JOIN {SCHEMA}.rough_outputs o ON o.digest=t.result_digest AND o.task=t.id
                WHERE t.kind='video' AND t.status='complete'
                  AND o.source_version=s.source_version AND o.source_sha256=s.source_sha256
                  AND o.binding_digest=s.binding_digest
            ), final AS (
                SELECT DISTINCT ON (profile,asset) profile,asset,host
                FROM current_saves ORDER BY profile,asset,updated DESC,id DESC
            )
            SELECT s.profile, COALESCE(final.host,'Unknown'), count(*)
            FROM completed_sources s LEFT JOIN final USING(profile,asset)
            GROUP BY 1,2
        ''').fetchall()
    return {'observed':now,'up':True,'groups':groups,'sources':sources,'owners':owners,
            'mac_reuse':mac_reuse,'host_work':host_work,'mac_pose_completed':mac_pose,
            'still_fawn_clips_rendered':still_fawn_clips,
            'still_fawn_recent_clips':still_fawn_recent,
            'queue_reasons':queue_reasons,
            'video_hosts':video_hosts,
            'attention':[dict(zip(('profile','task','asset','stage','scope','state','owner','deadline',
                                  'updated','reason','trace_context','physical_host','last_error'),r)) for r in attention],
            'attention_detail_limit':200,'attention_counts_are_not_limited':True}


def metrics(report: dict) -> str:
    lines=[]
    def emit(name,value,**labels):
        pairs=','.join(f'{k}={json.dumps(str(v))}' for k,v in sorted(labels.items()))
        lines.append(f'video_enrichment_health_{name}{{{pairs}}} {value}')
    emit('up',int(report['up']));emit('observed_timestamp_seconds',report['observed'])
    emit('queue_up',int('sources' in report))
    if 'sources' in report:
        emit('queue_observed_timestamp_seconds',report.get('queue_observed',report['observed']))
        for profile,state,count in report['sources']:emit('videos',count,profile=profile,state=state)
    if not report['up']:return '\n'.join(lines)+'\n'
    done={};first={};expired=Counter();errors=Counter()
    for profile,stage,state,count,queued,updated,late,reported in report['groups']:
        emit('tasks',count,profile=profile,stage=stage,state=state)
        first[profile]=min(first.get(profile,queued),queued)
        if state=='complete':done[profile]=max(done.get(profile,0),updated)
        expired[(profile,stage)]+=late
        errors[(profile,stage)]+=reported
    for (profile,stage),count in expired.items():emit('expired_claims',count,profile=profile,stage=stage)
    for (profile,stage),count in errors.items():emit('worker_errors',count,profile=profile,stage=stage)
    for profile,start in first.items():emit('last_progress_timestamp_seconds',done.get(profile,start),profile=profile)
    reused = dict(report.get('mac_reuse', []))
    saved_by_host = {(profile,host): count for profile,host,count in report.get('video_hosts', [])}
    for profile in {profile for profile, _, _ in report['sources']}:
        emit('videos_using_mac_pose', reused.get(profile, 0), profile=profile, physical_host='Mac')
        hosts = {'Mac','Piglet','Still-Fawn'} | {
            host for saved_profile, host in saved_by_host if saved_profile == profile}
        for host in sorted(hosts):
            emit('videos_saved_by_host', saved_by_host.get((profile,host), 0),
                 profile=profile, rough_profile=profile[:16], physical_host=host)
    if any(profile == PROFILE for profile, _, _ in report['sources']):
        def stage_state(kind: str, recent: bool = False, backlog: bool = False) -> str:
            observed = {state: count for profile, stage, state, count, *_ in report['groups']
                        if profile==PROFILE and stage==kind}
            if observed.get('running'):
                return 'Running'
            if observed.get('pending') or backlog:
                return 'Queued'
            if recent:
                return 'Recently saved'
            if observed.get('failed') or observed.get('reconciliation_required'):
                return 'Blocked'
            return 'Waiting'
        native_backlog=any(p==PROFILE and state=='pending' and count for p,state,count in report['sources'])
        recent_prepare=any(p==PROFILE and kind=='general_prepare' and state=='complete' and updated>report['observed']-900
                           for p,kind,state,_,_,updated,*_ in report['groups'])
        prepared=stage_state('general_prepare',recent_prepare,native_backlog)
        recent_chunk=any(kind=='general_chunk' and count for _,kind,count in report.get('host_work',[]))
        recent_summary=any(kind=='general_video' and count for _,kind,count in report.get('host_work',[]))
        described=stage_state('general_chunk',recent_chunk)
        summarized=stage_state('general_video',recent_summary)
        states={node:prepared for node in ('source','frames','clips','context')}
        states.update(pose='Recently saved' if report.get('mac_pose_completed') else 'Waiting',
                      tracking='Recently saved' if report.get('mac_pose_completed') else 'Waiting',
                      describe=described,decision='Recently saved' if recent_chunk else 'Waiting',
                      specialist='Optional',summary=summarized,
                      save='Recently saved' if recent_chunk or recent_summary else 'Waiting')
        emit_topology(emit,states)
        host_work = Counter({'Mac':0, 'Piglet':0, 'Still-Fawn':0})
        stages = Counter({
            ('Mac','Prepare poses and tracks'):report.get('mac_pose_completed',0),
            ('Still-Fawn','Render clip evidence'):report.get('still_fawn_recent_clips',0),
            ('Mac','Describe clips'):0,('Mac','Summarize videos'):0,
            ('Piglet','Describe clips'):0,('Piglet','Summarize videos'):0,
        })
        for host, kind, count in report.get('host_work', []):
            host_work[host or 'Unknown'] += count
            stage = {'general_chunk':'Describe clips','general_video':'Summarize videos'}[kind]
            stages[(host or 'Unknown',stage)] += count
        for (host, stage), count in stages.items():
            emit('library_stage_tasks_saved_per_minute', count/15,
                 profile=PROFILE, physical_host=host, work=stage)
        emit('library_whole_videos_saved_per_minute',
             sum(count for _,kind,count in report.get('host_work', []) if kind=='general_video')/15,
             profile=PROFILE)
        for status, reason, count in report.get('queue_reasons', []):
            emit('library_video_queue_reasons', count, profile=PROFILE, state=status, reason=reason)
        host_work['Mac'] += report.get('mac_pose_completed', 0)
        host_work['Still-Fawn'] += report.get('still_fawn_recent_clips', 0)
        emit('still_fawn_clips_rendered', report.get('still_fawn_clips_rendered', 0),
             profile=PROFILE, physical_host='Still-Fawn')
        for host, count in host_work.items():
            emit('library_host_tasks_saved_per_minute', count/15, profile=PROFILE, physical_host=host)
    for profile,stage,owner,host,count,updated in report['owners']:
        emit('owned_tasks',count,profile=profile,stage=stage,owner=owner or 'unknown',physical_host=host or 'unknown')
        emit('owner_updated_timestamp_seconds',updated,profile=profile,stage=stage,owner=owner or 'unknown',physical_host=host or 'unknown')
    return '\n'.join(lines)+'\n'


def atomic(path: Path, raw: bytes) -> None:
    """Replace only this monitor's report; fsync before collector visibility."""
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.health-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.chmod(name,0o644 if path.suffix=='.prom' else 0o600)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True);args=parser.parse_args()
    start=time.monotonic()
    try:
        with connect() as db:report=snapshot(db,time.time())
    except Exception as exc:
        report={'observed':time.time(),'up':False,'error_type':type(exc).__name__,'sqlstate':getattr(exc,'sqlstate',None)}
        try:
            with connect() as db, db.transaction():
                db.execute('SET TRANSACTION READ ONLY')
                db.execute("SET LOCAL statement_timeout='3s'")
                report['sources']=video_totals(db)
                report['queue_observed']=time.time()
        except Exception as queue_error:
            report['queue_error_type']=type(queue_error).__name__
    report['check_seconds']=time.monotonic()-start
    atomic(args.report,json.dumps(report,sort_keys=True).encode())
    atomic(args.output,metrics(report).encode())
    print(json.dumps({'up':report['up'],'attention_examples':len(report.get('attention',[])),
                      'check_seconds':report['check_seconds'],'report':str(args.report)}))


if __name__=='__main__':main()
