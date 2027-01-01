import unittest, tempfile, os, time
from unittest.mock import patch
import engine

class EngineTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.old=engine.DB
  engine.DB=os.path.join(self.tmp.name,'test.db')
 def tearDown(self):
  engine.DB=self.old
  self.tmp.cleanup()
 def test_cache_and_invalid_rows(self):
  payload={'chart':{'result':[{'timestamp':[1,2,3],'indicators':{'quote':[{'open':[10,None,10],'high':[12,12,8],'low':[9,9,9],'close':[11,11,11]}]}}]}}
  with patch('engine.request',return_value=payload) as request:
   for _ in range(2):
    data=engine.history('SPY')
    self.assertEqual(len(data['rows']),1)
    self.assertEqual(data['rows'][0]['c'],11)
   request.assert_called_once()
 def test_analysis(self):
  data={'symbol':'SPY','rows':[{'c':100+i,'t':i} for i in range(100)]}
  result=engine.analyze(data)
  self.assertEqual(result['score'],50)
  self.assertEqual(result['rsi'],100)
 def test_capacity(self):
  symbols=['T'+str(i) for i in range(10000)]
  data=lambda s: {'symbol':s,'rows':[{'c':100+i,'t':i} for i in range(60)]}
  with patch('engine.history',side_effect=data):
   self.assertTrue(engine.start(symbols))
   deadline=time.monotonic()+30
   while engine.snapshot()['status']=='running' and time.monotonic()<deadline:time.sleep(.05)
   result=engine.snapshot()
   self.assertEqual(result['status'],'complete')
   self.assertEqual(result['done'],10000)
   self.assertEqual(result['failed'],0)
   self.assertEqual(len(result['results']),200)
if __name__=='__main__':unittest.main()
