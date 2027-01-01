import os, json, time, urllib.request, re, csv, io, xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import engine
cache={}
class App(BaseHTTPRequestHandler):
 def do_GET(self):
  p=urlparse(self.path)
  if p.path=='/healthz': return self.send(200,'text/plain','ok')
  if p.path=='/api/universe':
   try:
    k='universe'
    if k not in cache or time.time()-cache[k][0]>86400:
     symbols={}
     for filename,field in [('nasdaqlisted.txt','Symbol'),('otherlisted.txt','ACT Symbol')]:
      req=urllib.request.Request('https://www.nasdaqtrader.com/dynamic/SymDir/'+filename,headers={'User-Agent':'Mozilla/5.0'})
      with urllib.request.urlopen(req,timeout=20) as f: raw=f.read(5000000).decode('utf-8-sig')
      for row in csv.DictReader(io.StringIO(raw),delimiter='|'):
       s=(row.get(field) or '').replace('.','-')
       if row.get('Test Issue')=='N' and re.fullmatch(r'[A-Z][A-Z0-9-]{0,9}',s):
        symbols[s]={'symbol':s,'name':row.get('Security Name',''),'etf':row.get('ETF')=='Y'}
     if not symbols: raise ValueError('Empty directory')
     cache[k]=(time.time(),json.dumps({'items':list(symbols.values()),'count':len(symbols),'source':'Nasdaq Trader symbol directories'}))
    return self.send(200,'application/json',cache[k][1])
   except Exception as exc:
    print('universe failure',repr(exc),flush=True)
    return self.send(503,'application/json','{"error":"Symbol directory unavailable"}')
  if p.path=='/api/news':
   s=parse_qs(p.query).get('symbol',['SPY'])[0].upper()
   if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',s): return self.send(400,'application/json','{"error":"Invalid symbol"}')
   try:
    k='news:'+s
    if k not in cache or time.time()-cache[k][0]>900:
     req=urllib.request.Request('https://feeds.finance.yahoo.com/rss/2.0/headline?s='+s+'&region=US&lang=en-US',headers={'User-Agent':'Mozilla/5.0'})
     with urllib.request.urlopen(req,timeout=12) as f: root=ET.fromstring(f.read(1000000))
     items=[{'title':x.findtext('title'),'url':x.findtext('link'),'date':x.findtext('pubDate')} for x in root.findall('./channel/item')[:12]]
     cache[k]=(time.time(),json.dumps({'items':items,'source':'Yahoo Finance RSS'}))
    return self.send(200,'application/json',cache[k][1])
   except Exception: return self.send(503,'application/json','{"error":"News unavailable"}')
  if p.path=='/api/history':
   s=parse_qs(p.query).get('symbol',['SPY'])[0].upper()
   if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',s): return self.send(400,'application/json','{"error":"Invalid symbol"}')
   interval=parse_qs(p.query).get('interval',['1d'])[0]
   if interval not in ('1d','5m'): return self.send(400,'application/json','{"error":"Invalid interval"}')
   try:
    return self.send(200,'application/json',json.dumps(engine.history(s,interval)))
   except Exception as exc:
    print('history failure',s,interval,repr(exc),flush=True)
    return self.send(503,'application/json','{"error":"Market data unavailable"}')
  if p.path=='/api/scan':
   return self.send(200,'application/json',json.dumps(engine.snapshot()))
  if p.path=='/': 
   with open('index.html',encoding='utf-8') as f: return self.send(200,'text/html; charset=utf-8',f.read())
  self.send(404,'text/plain','Not found')
 def do_HEAD(self):
  self.send_response(200 if urlparse(self.path).path in ('/','/healthz') else 404)
  self.end_headers()
 def do_POST(self):
  p=urlparse(self.path)
  try:
   if p.path=='/api/scan/start':
    size=int(self.headers.get('Content-Length','0'))
    if not 0<size<=180000: return self.send(400,'application/json','{"error":"Invalid request size"}')
    data=json.loads(self.rfile.read(size))
    symbols=data.get('symbols')
    if not isinstance(symbols,list) or len(symbols)>10000 or not all(isinstance(s,str) for s in symbols): raise ValueError('Invalid symbols')
    started=engine.start(symbols)
    return self.send(202 if started else 409,'application/json',json.dumps(engine.snapshot()))
   if p.path=='/api/scan/stop':
    engine.CANCEL.set()
    return self.send(200,'application/json','{"ok":true}')
   return self.send(404,'application/json','{"error":"Not found"}')
  except (ValueError,TypeError,AttributeError):
   return self.send(400,'application/json','{"error":"Invalid scan request"}')
 def send(self,status,kind,body):
  self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body.encode())
if __name__=='__main__':
 import unittest
 suite=unittest.defaultTestLoader.loadTestsFromName('test_app')
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 if not result.wasSuccessful(): raise SystemExit(1)
 print('MAWJA regression checks passed',flush=True)
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT',8000))),App).serve_forever()
