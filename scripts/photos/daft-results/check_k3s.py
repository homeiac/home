"""Read the actual K3s termination cause without restarting any service."""
import json
from pathlib import Path
from check_gpus import CODE, remote

PROBE=r'''import json,re,subprocess
p=subprocess.run(['journalctl','-u','k3s','--since','-40min','--no-pager','-o','cat','--grep','fatal|panic|watchdog|terminat|Main process exited|Failed with|Scheduled restart|Stopping|Stopped|Started'],capture_output=True,text=True,timeout=10)
lines=[s for s in p.stdout.splitlines() if 'Found left-over' not in s and 'Ignoring' not in s]
state=subprocess.run(['systemctl','show','k3s','-p','NRestarts','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','WatchdogUSec','-p','TimeoutStartUSec'],capture_output=True,text=True,timeout=3)
print(json.dumps({'state':state.stdout,'errors':lines[-45:],'journal_exit':p.returncode}))'''

if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{'target':'PUMPED_PIGLET','guest':PROBE})
    (Path(__file__).parent/'private/k3s-failure.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
