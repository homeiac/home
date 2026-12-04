"""Check the actual served operator row without confusing claims with processes."""
import argparse
import json
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('readback',type=Path);a=p.parse_args();data=json.loads(a.readback.read_bytes())
 rows=[s for panel in data['panels'] for target in panel['targets'] for s in target['series'] if s.get('metric',{}).get('workload')=='Cricket rough enrichment']
 if len(rows)!=1:raise ValueError('one_live_rough_operator_row_required')
 row=rows[0]['metric']
 if row.get('occupancy') in (None,'Unknown'):raise ValueError('owned_task_observation_missing')
 if 'owned' not in row.get('worker_unit','').lower():raise ValueError('owned_tasks_not_process_occupancy')
 for field in ('owner','executor','service','remaining_unit','rate_unit'):
  if not row.get(field):raise ValueError('missing_operator_field:'+field)
 result={'input_sha256':pin(a.readback),'cutoff_seconds':data['cutoff_seconds'],'dashboard_version':data['version'],'row':row,'passed':True}
 seal(a.readback.with_suffix('.checked.json'),encoded(result));print(json.dumps(result,indent=2))
