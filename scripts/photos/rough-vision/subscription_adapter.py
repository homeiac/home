"""Shared finite image adapter extracted from the qualified video_chunk_probe.run.

Uses the existing signed-in CLI; never copies credentials or retries inference.
"""
import json,shutil,subprocess,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

def run(out:Path):
 inp=json.loads((out/'input.json').read_bytes());cli=shutil.which('codex')
 if not cli:raise ValueError('existing_codex_missing')
 login=subprocess.run([cli,'login','status'],capture_output=True,text=True,timeout=15)
 if login.returncode or 'Logged in using ChatGPT' not in login.stdout+login.stderr:raise ValueError('subscription_login_required')
 command=[cli,'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','--cd',str(out.resolve()),'--sandbox','read-only','--disable','shell_tool','--disable','plugins','-c','web_search="disabled"','-c','forced_login_method="chatgpt"','--json','--output-schema',str((out/'schema.json').resolve()),'--output-last-message',str((out/'answer.json').resolve()),'-m','gpt-6-luna','-c','model_reasoning_effort="high"']
 for item in inp['images']:
  if pin(out/item['file'])!=item['sha256']:raise ValueError('image_pin')
  command+=['--image',str((out/item['file']).resolve())]
 command+=['-'];request={'command':command,'model_requested':'gpt-6-luna','resolved_model_revision':None,'cli_sha256':pin(Path(cli)),'cli_version':subprocess.check_output([cli,'--version'],text=True).strip(),'files':{p.name:pin(p) for p in out.iterdir() if p.is_file()},'observed':time.time(),'automatic_retries':False,'scale':False}
 seal(out/'request.json',encoded(request));started=time.monotonic()
 try:r=subprocess.run(command,input=(out/'prompt.txt').read_text(),capture_output=True,text=True,timeout=900)
 except subprocess.TimeoutExpired as exc:
  seal(out/'partial-events.jsonl',exc.stdout or b'');seal(out/'partial-stderr.txt',exc.stderr or b'')
  seal(out/'error.json',encoded({'type':'timeout','request_sha256':pin(out/'request.json'),'observed':time.time()}));raise
 seal(out/'events.jsonl',r.stdout.encode());seal(out/'stderr.txt',r.stderr.encode())
 events=[json.loads(s) for s in r.stdout.splitlines() if s.startswith('{')]
 receipt={'exit':r.returncode,'request_sha256':pin(out/'request.json'),'answer_sha256':pin(out/'answer.json') if (out/'answer.json').exists() else None,'events_sha256':pin(out/'events.jsonl'),'stderr_sha256':pin(out/'stderr.txt'),'seconds':time.monotonic()-started,'usage':next((e.get('usage') for e in reversed(events) if e.get('type')=='turn.completed'),None),'semantic_status':'unreviewed','scale':False}
 seal(out/'result.json',encoded(receipt));print(json.dumps(receipt),flush=True)
 if r.returncode:raise RuntimeError('provider_request_failed')
