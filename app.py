import os, json, time, urllib.request, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
cache={}
class App(BaseHTTPRequestHandler):
 def do_GET(self):
  p=urlparse(self.path)
  if p.path=='/healthz': return self.send(200,'text/plain','ok')
  if p.path=='/api/history':
   s=parse_qs(p.query).get('symbol',['SPY'])[0].upper()
   if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',s): return self.send(400,'application/json','{"error":"Invalid symbol"}')
   try:
    if s not in cache or time.time()-cache[s][0]>300:
     req=urllib.request.Request('https://query1.finance.yahoo.com/v8/finance/chart/'+s+'?range=2y&interval=1d',headers={'User-Agent':'Mozilla/5.0'})
     with urllib.request.urlopen(req,timeout=15) as f: d=json.load(f)['chart']['result'][0]
     q=d['indicators']['quote'][0]; rows=[{'t':t,'o':o,'h':h,'l':l,'c':c} for t,o,h,l,c in zip(d['timestamp'],q['open'],q['high'],q['low'],q['close']) if None not in (o,h,l,c)]
     cache[s]=(time.time(),json.dumps({'symbol':s,'rows':rows,'source':'Yahoo Finance','interval':'1d'}))
    return self.send(200,'application/json',cache[s][1])
   except Exception: return self.send(503,'application/json','{"error":"Market data unavailable"}')
  if p.path=='/': 
   with open('index.html',encoding='utf-8') as f: return self.send(200,'text/html; charset=utf-8',f.read())
  self.send(404,'text/plain','Not found')
 def send(self,status,kind,body):
  self.send_response(status); self.send_header('Content-Type',kind); self.end_headers(); self.wfile.write(body.encode())
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT',8000))),App).serve_forever()
