"""An observation race or different VM state cannot trigger the resume action."""
import copy
import unittest
from pathlib import Path
import tempfile
from resume_vm108 import validate,commit_intent

class Resume(unittest.TestCase):
    def test_lost_acknowledgment_cannot_repeat_same_qemu_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);first=commit_intent(root,'boot',2070,{'pid':2070})
            self.assertTrue(first.exists())
            with self.assertRaises(FileExistsError):commit_intent(root,'boot',2070,{'pid':2070})
            self.assertTrue(commit_intent(root,'new-boot',2070,{'pid':2070}).exists())
    def test_only_same_faulted_unlocked_instance_without_disk_failures(self):
        state={'vmid':108,'pid':2070,'qmpstatus':'internal-error','status':'running',
            'ha':{'managed':0},'blockstat':{'scsi0':{'failed_rd_operations':0,'failed_wr_operations':0}}}
        validate(state,2070,'agent: 1\n')
        for key,value in (('vmid',105),('pid',3000),('qmpstatus','running'),('status','stopped'),('ha',{'managed':1})):
            with self.subTest(key=key),self.assertRaises(ValueError):validate({**state,key:value},2070,'')
        with self.assertRaisesRegex(ValueError,'locked'):validate(state,2070,'lock: backup\n')
        bad=copy.deepcopy(state);bad['blockstat']['scsi0']['failed_wr_operations']=1
        with self.assertRaisesRegex(ValueError,'disk_error'):validate(bad,2070,'')

if __name__=='__main__':unittest.main()
