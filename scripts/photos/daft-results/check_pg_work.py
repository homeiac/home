"""Read actual Daft PG output and connection waits, never infer completion from pods."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

SQL="""SELECT json_build_object('frames',(SELECT count(*) FROM household_video_daft.frames),'assets',(SELECT count(DISTINCT asset) FROM household_video_daft.frames),'sessions',(SELECT coalesce(json_agg(json_build_object('state',state,'wait_type',wait_event_type,'wait',wait_event,'seconds',extract(epoch FROM now()-query_start),'query',left(query,300))),'[]') FROM pg_stat_activity WHERE usename='household_video_daft'));"""

if __name__=='__main__':
    p=subprocess.run(kubectl_command()+['--request-timeout=15s','-n','database','exec','-i','postgres-postgresql-0','--',
        'psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1'],
        env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')},input=SQL,text=True,capture_output=True,timeout=25)
    p.check_returncode();data=json.loads(p.stdout)
    (Path(__file__).parent/'private/pg-work.json').write_text(json.dumps(data,indent=2));print(json.dumps(data))
