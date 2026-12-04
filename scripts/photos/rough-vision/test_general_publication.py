"""Execute actual final-ACK code against disposable storage; no network or DB."""
import ast,contextlib,io,json,tempfile,unittest
from pathlib import Path
from rollout_io import seal
from rollout_contract import encoded

class AckReplay(unittest.TestCase):
 def test_exact_replay_and_mismatch(self):
  tree=ast.parse(Path(__file__).with_name('general_publish.py').read_text());payload=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PUBLISH' for t in n.targets));tail=payload[payload.index("ack={'run':"):]
  class Clock:
   count=0
   @classmethod
   def time(cls):cls.count+=1;return cls.count
  with tempfile.TemporaryDirectory() as directory:
   env={'run':'run','model':'model','root':Path(directory),'p':{'digest':'a'*64},'sha':'b'*64,'projection':{'scopes':[],'native_face_links':[]},'time':Clock,'seal':seal,'encoded':encoded,'json':json}
   with contextlib.redirect_stdout(io.StringIO()):exec(tail,env)
   first=(Path(directory)/'pg-ack.json').read_bytes()
   with contextlib.redirect_stdout(io.StringIO()):exec(tail,env)
   self.assertEqual(first,(Path(directory)/'pg-ack.json').read_bytes());self.assertEqual(Clock.count,1)
   env['sha']='c'*64
   with self.assertRaisesRegex(ValueError,'ack_identity_conflict'):exec(tail,env)

if __name__=='__main__':unittest.main()
