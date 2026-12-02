"""Persistent, independently resumed implementation and orchestration sessions."""
import hashlib, json, os, pathlib, subprocess, time
role=os.environ['AGENT_ROLE']; base=pathlib.Path('/state')
state=base/role; os.environ['CODEX_HOME']=str(state/'.codex')
os.environ['MISE_DATA_DIR']='/state/mise'
os.environ['MISE_CONFIG_FILE']='/config/mise.toml'
os.environ['HOME']='/state/home'; os.environ['PATH']='/state/bin:'+os.environ['PATH']
os.environ['GH_TOKEN']=pathlib.Path('/github/gh_token').read_text().strip()
os.chdir(state/'home')
mission=pathlib.Path('/config/mission.md').read_text()
if role=='orchestrator':
    instruction='You are the server-side ORCHESTRATOR, a separate agent from the implementation agent. Own the playbook gate ledger, independent review, integration decisions, progress and final verification. Read /state/logs/implementer-last.md and its live JSONL; write concise directives atomically to /state/control/implementer.md. Do not edit implementation files or actuate the same services concurrently. Review immutable diffs in the implementer checkout and record exact-head decisions. You may run read-only production checks and your own isolated tests. Never mark done based only on the implementer claim; independently verify all 78 assets and the queryable index, then write /state/control/VERIFIED_COMPLETE.json with receipt paths. Keep orchestrating until that evidence exists. No further chat approval is needed for already-authorized work; respect actual safety fences.'
else:
    instruction='You are the implementation agent. Own code, tests, safe normal deployment and completion of this task. Read /state/control/implementer.md before production changes and each continuation. Submit exact candidates to the orchestrator through /state/control/review-request.md with paths/hashes/tests, then continue independent useful work while it reviews. The orchestrator is running concurrently in a separate container. Do not stop after installation or a partial result. Persist status, current operation identity and receipts in /state/control/implementation-status.json; protect against repeating an in-flight action after restart.'
def input_revision():
    names = ['review-request.md', 'implementation-status.json'] if role == 'orchestrator' else ['implementer.md']
    return tuple(hashlib.sha256((base/'control'/name).read_bytes()).hexdigest()
                 if (base/'control'/name).exists() else None for name in names)

while True:
    if (base/'control/VERIFIED_COMPLETE.json').exists() or (base/'control/STOP').exists():
        time.sleep(30); continue
    before=input_revision()
    operator_note=(base/'control/operator-note.md').read_text() if (base/'control/operator-note.md').exists() else ''
    prompt=mission+'\n'+operator_note+'\n\n'+instruction+'\nContinue the authorized work now. Preserve production, work efficiently, and leave a concise durable progress receipt.'
    command=['/state/bin/mise','exec','--','codex','exec','--add-dir','/state/control','--add-dir','/state/logs','--json','--skip-git-repo-check','-o',str(base/'logs'/f'{role}-last.md')]
    if (state/'session-started').exists(): command+=['resume','--last']
    # Resume has its own permission arguments; apply the approved mode there too.
    command+=['--dangerously-bypass-approvals-and-sandbox','-']
    with (base/'logs'/f'{role}.jsonl').open('a') as log:
        result=subprocess.run(command,input=prompt,text=True,stdout=log,stderr=log)
    if result.returncode==0: (state/'session-started').touch()
    (state/'runner-status.json').write_text(json.dumps({'observed':time.time(),'exit':result.returncode,'role':role}))
    # Poll files deterministically; don't spend inference tokens repeatedly checking idle work.
    delay = 300 if role == 'orchestrator' or result.returncode else 60
    until = time.monotonic() + delay
    while time.monotonic() < until and input_revision() == before:
        time.sleep(5)
