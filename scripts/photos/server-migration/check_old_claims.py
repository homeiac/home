"""Locate retained Mac source receipts for the server's exact remaining claims."""
import json
from pathlib import Path

def main():
    claims=json.loads(Path('/private/tmp/video-remaining-native-claims.json').read_bytes())['claims']
    runtime=Path(json.loads(Path('/private/tmp/video-historical-index-inventory.json').read_bytes())['catalog']['runtime'])
    path=runtime/'stage-feeder/preparation-pool.json'
    pool=json.loads(path.read_bytes()) if path.exists() else {'jobs':{}}
    by_asset={job['asset']:job for job in pool['jobs'].values()}
    rows=[]
    for row in claims:
        claim=row['claim'];job=by_asset.get(row['job']['asset'])
        result={'asset':row['job']['asset'],'claim':claim,'pool_job':job}
        if job:
            p=Path(job['root'])/'progress.json'
            if p.exists():
                v=json.loads(p.read_bytes());result['progress']={k:v[k] for k in ('observed','phase','stop','all_reaped','reader_pid','reader_attempt','supervisor_attempt','metadata_pid','owner_channel_pid','cleanup_errors') if k in v}
        rows.append(result)
    out={'pool_jobs':len(pool['jobs']),'matched':sum(bool(r['pool_job']) for r in rows),'rows':rows}
    Path('/private/tmp/video-old-claim-source-proofs.json').write_text(json.dumps(out))
    print(json.dumps({'pool_jobs':out['pool_jobs'],'matched':out['matched'],'examples':[{k:v for k,v in r.items() if k!='pool_job'} for r in rows[:3]]}))

if __name__=='__main__':main()
