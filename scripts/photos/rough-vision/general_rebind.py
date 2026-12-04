"""Rebind saved responses with explicit successor guards; never rerun inference."""
import argparse,importlib.util,json
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();code=Path(__file__).with_name('general_contract.py');out=a.root/'rebindings'/pin(code);out.mkdir(parents=True,exist_ok=True)
 seal(out/'binding.py',code.read_bytes());module=importlib.util.spec_from_file_location('successor_binding',out/'binding.py');binding=importlib.util.module_from_spec(module);module.loader.exec_module(binding)
 inp=json.loads((a.root/'input.json').read_bytes());answer=json.loads((a.root/'answer.json').read_bytes());projection=binding.project(answer,inp)
 seal(out/'projection.json',encoded(projection));receipt={'original_binding_sha256':pin(a.root/'binding.py'),'successor_binding_sha256':pin(out/'binding.py'),'input_sha256':pin(a.root/'input.json'),'answer_sha256':pin(a.root/'answer.json'),'projection_sha256':pin(out/'projection.json'),'reason':'Retain raw out-of-scope audio citations but mask affected usable claims; user-provided guide context is not an independent model score.','model_calls':0}
 seal(out/'receipt.json',encoded(receipt));print(json.dumps({'root':str(out),**receipt},indent=2))
