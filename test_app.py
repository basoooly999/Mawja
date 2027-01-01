import unittest, threading, json, urllib.request, io
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from app import App, cache
class HistoryTest(unittest.TestCase):
 def test_history_cache(self):
  cache.clear()
  server=ThreadingHTTPServer(('127.0.0.1',0),App)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  original=urllib.request.urlopen
  payload={'chart':{'result':[{'timestamp':[1700000000],'indicators':{'quote':[{'open':[10],'high':[12],'low':[9],'close':[11]}]}}]}}
  calls=[]
  def fake(req,*a,**kw):
   if isinstance(req,urllib.request.Request) and 'finance.yahoo.com' in req.full_url:
    calls.append(req.full_url);return io.BytesIO(json.dumps(payload).encode())
   return original(req,*a,**kw)
  try:
   with patch('urllib.request.urlopen',side_effect=fake):
    for interval in ('1d','5m','1d'):
     with urllib.request.urlopen('http://127.0.0.1:'+str(server.server_port)+'/api/history?symbol=SPY&interval='+interval) as response:
      data=json.load(response);self.assertEqual(data['rows'][0]['c'],11);self.assertEqual(data['interval'],interval)
    self.assertEqual(len(calls),2)
  finally:
   server.shutdown();server.server_close();thread.join()
if __name__=='__main__': unittest.main()
