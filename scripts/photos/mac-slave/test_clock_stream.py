"""Bad packet clocks and incomplete/erroring decodes cannot produce an extent."""
from fractions import Fraction
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from clock_stream import stream_clock


class StreamClock(unittest.TestCase):
    def probe(self,value,stderr='',returncode=0):
        return SimpleNamespace(stdout=json.dumps(value),stderr=stderr,returncode=returncode)
    def test_positive_header_never_redecodes(self):
        header={'streams':[{'start_pts':2,'duration_ts':30,'time_base':'1/25'}]}
        with patch('clock_stream.subprocess.run',return_value=self.probe(header)) as call:
            self.assertEqual(stream_clock(Path('/source'),Path('/probe')),(2,Fraction(1,25),Fraction(6,5)))
        self.assertEqual(call.call_count,1)
    def test_zero_header_requires_complete_monotonic_pts_and_durations(self):
        header={'streams':[{'start_pts':0,'duration_ts':0,'time_base':'1001/30000'}]}
        frames={'frames':[{'pts':i,'duration':1} for i in range(2,454)]}
        with patch('clock_stream.subprocess.run',side_effect=[self.probe(header),self.probe(frames)]) as call:
            self.assertEqual(stream_clock(Path('/source'),Path('/probe')),(0,Fraction(1001,30000),Fraction(227227,15000)))
        self.assertIn('+genpts',call.call_args_list[1].args[0])
        for rows in ([],[{'pts':None,'duration':1}],[{'pts':2,'duration':0}],
                     [{'pts':2,'duration':1},{'pts':1,'duration':1}],
                     [{'pts':2,'duration':1},{'pts':2,'duration':1}],[{'pts':-1,'duration':1}]):
            with self.subTest(rows=rows),patch('clock_stream.subprocess.run',side_effect=[self.probe(header),self.probe({'frames':rows})]),self.assertRaises(ValueError):stream_clock(Path('/source'),Path('/probe'))
        for result in (self.probe(frames,stderr='corrupt input'),self.probe(frames,returncode=1)):
            with patch('clock_stream.subprocess.run',side_effect=[self.probe(header),result]),self.assertRaisesRegex(ValueError,'decode_error'):stream_clock(Path('/source'),Path('/probe'))


if __name__=='__main__':unittest.main()
