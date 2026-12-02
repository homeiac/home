"""Decoder handoff rejects live work, stale observations and unrelated changes."""
import unittest
from select_geometry import validate_profiles,validate_drained
class Selection(unittest.TestCase):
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
