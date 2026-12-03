"""Decoder handoff rejects live work, stale observations and unrelated changes."""
import unittest
from select_geometry import validate_profiles,validate_drained,validate_rpc
class Selection(unittest.TestCase):
 def test_clock_upgrade_changes_only_qualified_assembly(self):
  old={'code_sha256':{'cricket.display_geometry':'geometry'},'assembly_sha256':'old','sample_hz':8}
  new={**old,'assembly_sha256':'a'*64}
  validate_profiles(old,new,'geometry','a'*64)
  for changed in ({**new,'sample_hz':4},{**new,'assembly_sha256':'b'*64},
                  {**new,'code_sha256':{'cricket.display_geometry':'other'}}):
   with self.assertRaises(ValueError):validate_profiles(old,changed,'geometry','a'*64)
  with self.assertRaises(ValueError):validate_profiles(old,new,'geometry','not-a-pin')
  with self.assertRaises(ValueError):validate_profiles(old,new,'other','a'*64)
 def test_rpc_refresh_requires_exact_selected_immutable_server(self):
  pin='a'*64;path='/var/lib/household-video/coordinator-v1/mac-slave/releases/'+pin+'/server.py';ref={'path':path,'sha256':pin}
  validate_rpc(ref,path,pin)
  for selected,actual in ((path,'b'*64),('/other/server.py',pin)):
   with self.assertRaises(ValueError):validate_rpc(ref,selected,actual)
  with self.assertRaises(ValueError):validate_rpc({**ref,'sha256':'../escape'},path,pin)
 def test_only_geometry_changes(self):
  old={'code_sha256':{'cricket.display_geometry':'old','model':'fixed'},'sample_hz':8};new={'code_sha256':{'cricket.display_geometry':'new','model':'fixed'},'sample_hz':8}
  validate_profiles(old,new,'new');new['sample_hz']=4
  with self.assertRaises(ValueError):validate_profiles(old,new,'new')
 def test_positive_reap_and_reconciled_result_required(self):
  child={'state':'released','compute_reaped':True};state={'parents':[{'children':[child]}]};worker={'received':95,'running':[]}
  validate_drained(state,worker,100)
  child['compute_reaped']=False
  with self.assertRaises(ValueError):validate_drained(state,worker,100)
  child.update(compute_reaped=True,state='returned')
  with self.assertRaises(ValueError):validate_drained(state,worker,100)
  child['accepted']=True;validate_drained(state,worker,100)
 def test_missing_or_stale_worker_never_proves_idle(self):
  state={'parents':[]}
  for worker in ({'received':50,'running':[]},{'received':101,'running':[]},{'received':99,'running':['owned']}):
   with self.assertRaises(ValueError):validate_drained(state,worker,100)
if __name__=='__main__':unittest.main()
