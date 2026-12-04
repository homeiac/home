"""Find exact completed legacy claims with locally retained original receipts."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,sqlite3
state=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
 rows=[dict(r) for r in db.execute("""SELECT j.asset,j.source_version,j.evidence_manifest,c.attempt,c.state AS claim_state,a.state AS attempt_state,a.cleanup_json,s.digest
 FROM jobs j JOIN temporal_claims c ON c.asset=j.asset AND c.source_version=j.source_version
 JOIN temporal_attempts a ON a.attempt=c.attempt
 JOIN temporal_stages s ON s.asset=j.asset AND s.source_version=j.source_version AND s.stage='joints' AND s.reference=j.evidence_manifest
 LEFT JOIN temporal_index_outbox o ON o.asset=j.asset AND o.source_version=j.source_version AND o.profile=s.profile
 WHERE j.state='complete' AND o.event IS NULL ORDER BY j.asset""")]
print(json.dumps({'runtime':str(runtime),'rows':rows}))'''

if __name__=='__main__':
    value=remote('pumped-piglet',READ,{})
    root=Path(value['runtime'])
    files=subprocess.run(['rg','--files','--hidden','--no-ignore',str(root),'-g','receipt.json'],capture_output=True,text=True,check=True).stdout.splitlines()
    by_attempt={}
    for name in files:by_attempt.setdefault(Path(name).parent.name,[]).append(Path(name).parent)
    counts=Counter();candidates=[];blocked=[]
    for row in value['rows']:
        cleanup=json.loads(row['cleanup_json'] or '{}')
        reason=None
        if row['claim_state']!='completed' or row['attempt_state']!='released' or cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids')!=[]:
            reason='claim_or_cleanup_not_qualified'
        elif len(by_attempt.get(row['attempt'],[]))!=1:reason='original_attempt_receipt_missing_or_ambiguous'
        elif not Path(row['evidence_manifest']).is_file():reason='manifest_not_on_mac'
        if reason:
            counts[reason]+=1;blocked.append({'asset':row['asset'],'reason':reason});continue
        attempt=by_attempt[row['attempt']][0]
        result=json.loads((attempt/'receipt.json').read_bytes())
        selected=[r for r in result.get('completed',[]) if r.get('asset')==row['asset'] and r.get('joints',{}).get('manifest')==row['evidence_manifest']]
        if len(selected)!=1 or result.get('all_reaped') is not True:
            counts['original_receipt_binding_missing']+=1;blocked.append({'asset':row['asset'],'reason':'original_receipt_binding_missing'});continue
        candidates.append({'asset':row['asset'],'attempt':str(attempt),'manifest':row['evidence_manifest']})
    output={'native_bound_without_outbox':len(value['rows']),'candidates':candidates,'blocked':blocked,
            'candidate_status':'discovered; full frame/hash/authority qualification still required','blocked_counts':dict(counts)}
    path=Path('/private/tmp/mmaction2-evidence/legacy-custody-inventory.json');path.write_text(json.dumps(output,indent=2))
    print(json.dumps({'native_bound_without_outbox':len(value['rows']),'candidate_count':len(candidates),'blocked_counts':dict(counts),
        'receipt_roots':dict(Counter(Path(c['attempt']).relative_to(root).parts[0] for c in candidates)),'saved':str(path)}))
