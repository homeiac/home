"""Test the executed JSONB comparison against numeric and boolean counterexamples."""
import ast,unittest
from pathlib import Path

class JsonbEquality(unittest.TestCase):
 def test_numeric_normalization_without_boolean_coercion(self):
  tree=ast.parse(Path(__file__).with_name('query_general.py').read_text())
  source=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='READ' for t in n.targets))
  function=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='json_equal')
  env={};exec(compile(ast.Module(body=[function],type_ignores=[]),'actual-query','exec'),env);same=env['json_equal']
  self.assertTrue(same({'v':[-0.0,1e5]},{'v':[0.0,100000]}))
  self.assertFalse(same({'calibrated':False},{'calibrated':0}))
  self.assertFalse(same({'v':[True]},{'v':[1]}))
  self.assertFalse(same({'value':'grass'},{'value':'water'}))

if __name__=='__main__':unittest.main()
