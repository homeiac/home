"""Stage already retained witnesses and run binding counterexamples without inference."""
import argparse,copy,json,tempfile,shutil
from pathlib import Path
from rollout_contract import encoded
from rollout_io import seal,pin
from general_validation import validate

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('roots',nargs='+',type=Path);a=p.parse_args();results=[]
 for root in a.roots:
  inp=json.loads((root/'input.json').read_bytes())
  for panel in inp['panels']:seal(root/f'frame-{panel["frame_index"]:08d}.jpg',(root.parent/panel['sample']['file']).read_bytes())
  actual=validate(root);cases=[]
  with tempfile.TemporaryDirectory(prefix='general-guard-',dir=root.parent) as d:
   clone=Path(d)
   for file in root.iterdir():
    if file.is_file():shutil.copyfile(file,clone/file.name)
   for name,edit in [('sample_time',lambda v:v['panels'][0]['sample'].update(time=999)),('frame_index',lambda v:v['panels'][0].update(frame_index=999))]:
    changed=copy.deepcopy(inp);edit(changed);(clone/'input.json').write_bytes(encoded(changed))
    try:validate(clone)
    except ValueError as exc:cases.append({'case':name,'rejected':str(exc)})
    else:raise ValueError('mutation_accepted_'+name)
   if inp['face_links']:
    changed=copy.deepcopy(inp);changed['face_links'][0]['person_id']='invented';(clone/'input.json').write_bytes(encoded(changed))
    # Also change the saved prior input: native authority must still reject.
    prior=json.loads((clone/'prior-input.json').read_bytes());prior['face_links']=changed['face_links'];(clone/'prior-input.json').write_bytes(encoded(prior));changed['prior_input_sha256']=pin(clone/'prior-input.json');(clone/'input.json').write_bytes(encoded(changed))
    try:validate(clone)
    except ValueError as exc:cases.append({'case':'invented_person','rejected':str(exc)})
    else:raise ValueError('invented_person_accepted')
  result={'root':str(root),'input_sha256':pin(root/'input.json'),'positive':actual,'counterexamples':cases};seal(root/'input-check.json',encoded(result));results.append(result)
 print(json.dumps(results,indent=2))
