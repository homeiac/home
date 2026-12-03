"""Export real committed frame counts over OTLP/HTTP without extra packages."""
import json
import os
import time
import urllib.request

import psycopg
from pg_results import connection


def snapshot():
    """Count only Daft's committed supplemental evidence, grouped by producer."""
    with psycopg.connect(connection(True)) as db:
        rows=db.execute('''SELECT backend,executor,count(*),
            count(DISTINCT (asset,source_version)),count(*) FILTER (WHERE is_key_frame),
            GROUPING(backend,executor) FROM household_video_daft.frames
            GROUP BY GROUPING SETS ((backend,executor),())''').fetchall()
    return {'producers':[row[:5] for row in rows if row[5]==0],
            'assets':next(row[3] for row in rows if row[5]==3)}


def export_progress():
    """Send gauges from PG; never translate intermediate work to native credit."""
    counts=snapshot();rows=counts['producers'];now=time.time();stamp=str(int(now*1_000_000_000));metrics=[]
    for name,index in (('verified_frames',2),('codec_keyframes',4)):
        points=[{'attributes':[{'key':'backend','value':{'stringValue':row[0]}},
                              {'key':'executor','value':{'stringValue':row[1]}}],
                 'timeUnixNano':stamp,'asInt':str(row[index])} for row in rows]
        metrics.append({'name':'household_video_daft_'+name,'gauge':{'dataPoints':points}})
    metrics.append({'name':'household_video_daft_verified_assets',
        'gauge':{'dataPoints':[{'timeUnixNano':stamp,'asInt':str(counts['assets'])}]}})
    metrics.append({'name':'household_video_daft_observed_timestamp_seconds',
        'gauge':{'dataPoints':[{'timeUnixNano':stamp,'asDouble':now}]}})
    packet={'resourceMetrics':[{'resource':{'attributes':[
        {'key':'service.name','value':{'stringValue':'household-video-daft-progress'}}]},
        'scopeMetrics':[{'scope':{'name':'household_video_daft.pg_evidence'},'metrics':metrics}]}]}
    request=urllib.request.Request(os.environ['OTEL_EXPORTER_OTLP_METRICS_ENDPOINT'],
        data=json.dumps(packet).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=5) as response:
        if response.status!=200:raise RuntimeError('otel_progress_not_accepted')
    return {'frames':sum(r[2] for r in rows),'producer_groups':len(rows)}
