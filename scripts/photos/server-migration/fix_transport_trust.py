"""Bind existing verified public keys to the transport's inventory IP lookups."""
import json
from pathlib import Path
import subprocess
from start_handoff import INSTALL, address, remote

keys=[]
for host in ('chief-horse','fun-bedbug','pumped-piglet','still-fawn'):
    raw=subprocess.check_output(['ssh-keygen','-F',host+'.maas'],text=True)
    keys.extend(host+'.maas,'+address(host)+' '+' '.join(line.split()[1:3])
                for line in raw.splitlines() if line and not line.startswith('#'))
remote('pumped-piglet',INSTALL,{'bundle':'trusted-inventory-hostkeys','files':{},'keys':keys})
print(json.dumps({'public_host_keys_bound':len(keys),'host_verification_disabled':False}))
