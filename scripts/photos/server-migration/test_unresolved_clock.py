"""A clock repair cannot authorize another source, partial clock or started work."""
import copy
import unittest
from retry_unresolved_clock import validate


class ClockRepair(unittest.TestCase):
    def setUp(self):
        self.proof={'asset':'asset','source_version':'version','native_sampling_equivalent':True,
            'metadata_clock':{'start_pts':0,'duration_ts':0,'time_base':'1/25'},
            'candidate_clock':{'origin_pts':0,'time_base':'1/25','duration':'1',
                'end_pts_exclusive':25,'decoded_frames':25,'basis':'ffprobe_genpts_complete_decode_to_eof'},
            'comparisons':[{'interval':['0','1'],'matches':True,'exit':0,'actual_times':['0','4/25'],'expected_times':['0','4/25']}]}
        self.intent={'asset':'asset','source_version':'version','enrollment_id':'enrollment'}
        self.record={'state':'enrolling','children':[],'enrollment_id':'enrollment','hold':True,
            'error':'ValueError:native_operation_held:ValueError:Unresolved video stream extent'}

    def test_equivalent_complete_clock_only(self):
        validate(self.proof,self.intent,self.record)
        for change in ({'native_sampling_equivalent':False},{'asset':'other'},{'source_version':'other'},
                       {'comparisons':[]}, {'comparisons':[dict(self.proof['comparisons'][0],interval=['0','1/2'])]},
                       {'comparisons':[dict(self.proof['comparisons'][0],actual_times=['0'])]}):
            with self.subTest(change=change),self.assertRaises(ValueError):validate(self.proof|change,self.intent,self.record)
        for field,value in (('duration','1/2'),('origin_pts',2),('time_base','0'),('decoded_frames',0),('basis','catalog')):
            proof=copy.deepcopy(self.proof);proof['candidate_clock'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate(proof,self.intent,self.record)

    def test_never_overwrite_started_or_unrelated_enrollment(self):
        for change in ({'enrollment_id':'other'},{'state':'active'},{'children':[{'accepted':True}]},
                       {'enrollment':{}},{'hold':False},{'error':'some other error'}):
            with self.subTest(change=change),self.assertRaises(ValueError):validate(self.proof,self.intent,self.record|change)


if __name__=='__main__':unittest.main()
