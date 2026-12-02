"""Use the local Proxmox control path when dispatcher and target share a host."""
import os
from pathlib import Path

def configure(transport, target, *, hostname=None, uid=None, proxmox=None):
    hostname=os.uname().nodename if hostname is None else hostname
    uid=os.geteuid() if uid is None else uid
    proxmox=Path('/etc/pve/local').exists() if proxmox is None else proxmox
    if hostname!='pumped-piglet' or uid!=0 or not proxmox:return
    if getattr(transport,'_piglet_local_control',False):return
    original=transport.__init__
    def initialize(self,*args,**kwargs):
        original(self,*args,**kwargs)
        if self.target==target.PUMPED_PIGLET:
            # Native execute still uses qm guest exec 105. Removing the self-SSH
            # client keeps the current observer inside its real ancestor tree.
            self.ssh=['/bin/sh','-c']
    transport.__init__=initialize
    transport._piglet_local_control=True
