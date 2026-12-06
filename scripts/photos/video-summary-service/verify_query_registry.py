#!/usr/bin/env python3
"""Verify durable registry revisions using synthetic entries and existing scoped roles.

No media requests or model calls. The append-only registry retains this tiny
synthetic qualification history intentionally; cleanup is a separate operator action.
"""
import argparse,json,os,socket,subprocess,tempfile,time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from provision_k8s import KUB
from video_summary_service import query_registry as q,native_search


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state',type=Path,required=True)
    args=parser.parse_args();state=json.loads((args.state/'state.json').read_text())
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    forward=subprocess.Popen(KUB+['port-forward','-n','database','svc/postgres-postgresql',f'{port}:5432'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2):break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('database_forward_unavailable')
        with tempfile.TemporaryDirectory(prefix='registry-check-',dir=args.state) as folder:
            root=Path(folder);config='';passwords=''
            for service,role,key in [('photo_pipeline','video_summary_reader','reader'),('query_library','video_summary_librarian','librarian')]:
                config+=f'[{service}]\nhost=127.0.0.1\nport={port}\ndbname=photo_enrichment\nuser={role}\n'
                passwords+=f'127.0.0.1:{port}:photo_enrichment:{role}:{state[key]}\n'
            for name,content in [('pg_service.conf',config),('pgpass',passwords)]:
                target=root/name;target.write_text(content);target.chmod(0o600)
            os.environ.update(PGSERVICEFILE=str(root/'pg_service.conf'),PGPASSFILE=str(root/'pgpass'))
            marker='synthetic-registry-qualification-'+str(uuid4())
            def compiled(text):
                return q.validate_definition({'status':'supported','provider':'immich_metadata',
                    'filter_json':json.dumps({'originalFileName':{'eq':text}}),'semantic_query':'',
                    'limitations':[],'explanation':'Synthetic registry qualification only'})
            with patch.object(q,'compile_query',side_effect=compiled) as compiler:
                first=q.register(marker);again=q.register(marker)
                assert again['query_id']==first['query_id'] and again['reused'] and compiler.call_count==1
                updated=q.register(marker+' revision two',first['query_id'],1)
                assert updated['revision']==2 and compiler.call_count==2
                assert q.get_definition(first['query_id'],1)['definition_sha256']==first['definition_sha256']
                assert q.register(marker)['revision']==1
                try:q.register(marker+' stale',first['query_id'],1)
                except q.RevisionConflict:pass
                else:raise AssertionError('stale_update_not_rejected')
                assert compiler.call_count==2
                with patch.object(native_search,'search',return_value={'results':[]}) as execute:
                    q.execute(q.get_definition(first['query_id'],1),{'originalfilename_eq':'synthetic-new-parameter'})
                    assert execute.call_args.args[1]=={'originalfilename_eq':'synthetic-new-parameter'}
                    assert compiler.call_count==2
            with q.connection(write=True) as db:
                writes=db.execute("SELECT coalesce(bool_or(has_table_privilege(current_user,c.oid,'INSERT,UPDATE,DELETE')),false) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='household_video_action_evaluation' AND c.relkind IN ('r','p')").fetchone()
                assert not any(writes)
            print(json.dumps({'passed':True,'query_id':first['query_id'],'head_revision':2,
                'exact_natural_language_reused':True,'historical_revision_readback':True,
                'stale_update_rejected':True,'changed_parameters_without_compilation':True,
                'librarian_media_mutation_grants':False,'media_requests':0,'model_requests':0},indent=2))
    finally:
        forward.terminate()
        try:forward.wait(timeout=5)
        except subprocess.TimeoutExpired:forward.kill();forward.wait()


if __name__=='__main__':main()
