import sqlite3, threading, time, json, math, urllib.request, urllib.error, re, os
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

DB=os.environ.get('MAWJA_DB','market.sqlite3')
LOCK=threading.Lock()
GATE=threading.Lock()
NEXT=0.0
BLOCKED=0.0
STATE={'status':'idle','total':0,'done':0,'failed':0,'results':[]}
CANCEL=threading.Event()
def connect():
 db=sqlite3.connect(DB,timeout=15)
 db.execute('CREATE TABLE IF NOT EXISTS history (symbol TEXT, interval TEXT, fetched REAL, payload TEXT, PRIMARY KEY(symbol,interval))')
 return db
def cached(s,interval):
 with closing(connect()) as db:
  row=db.execute('SELECT fetched,payload FROM history WHERE symbol=? AND interval=?',(s,interval)).fetchone()
 return (row[0],json.loads(row[1])) if row else (0,None)
def store(s,interval,data):
 with closing(connect()) as db:
  with db:
   db.execute('INSERT OR REPLACE INTO history VALUES (?,?,?,?)',(s,interval,time.time(),json.dumps(data,separators=(',',':'))))
def request(url):
 global NEXT,BLOCKED
 with GATE:
  if time.monotonic()<BLOCKED: raise RuntimeError('Provider cooldown')
  time.sleep(max(0,NEXT-time.monotonic()))
  NEXT=time.monotonic()+0.65
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=12) as f:
   return json.load(f)
 except urllib.error.HTTPError as exc:
  if exc.code==429:
   with GATE: BLOCKED=time.monotonic()+120
  raise
def history(s,interval='1d'):
 if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',s) or interval not in ('1d','5m'): raise ValueError('Invalid history request')
 fetched,old=cached(s,interval)
 if old and time.time()-fetched<(21600 if interval=='1d' else 60): return old
 try:
  d=request('https://query1.finance.yahoo.com/v8/finance/chart/'+s+'?range='+('2y' if interval=='1d' else '5d')+'&interval='+interval)['chart']['result'][0]
  q=d['indicators']['quote'][0]
  rows=[]
  for t,o,h,l,c in zip(d['timestamp'],q['open'],q['high'],q['low'],q['close']):
   if all(isinstance(v,(int,float)) and math.isfinite(v) and v>0 for v in (o,h,l,c)) and l<=min(o,c)<=max(o,c)<=h:
    rows.append(dict(t=t,o=o,h=h,l=l,c=c))
  rows=sorted({r['t']:r for r in rows}.values(),key=lambda r:r['t'])
  if not rows: raise ValueError('Empty or invalid prices')
  data=dict(symbol=s,interval=interval,source='Yahoo Finance',rows=rows,fetched_at=time.time(),stale=False)
  store(s,interval,data)
  return data
 except Exception:
  if old: return dict(old,stale=True)
  raise
def analyze(data):
 a=[r['c'] for r in data['rows']]
 if len(a)<50: raise ValueError('Insufficient history')
 p=a[-1]; m20=sum(a[-20:])/20; m50=sum(a[-50:])/50
 changes=[b-a for a,b in zip(a[-15:-1],a[-14:])]
 up=sum(max(0,x) for x in changes); down=sum(max(0,-x) for x in changes)
 rsi=100*up/(up+down) if up+down else 50
 z=[]
 for i in range(3,len(a)-3):
  w=a[i-3:i+4]; v=a[i]; t=1 if v==max(w) else -1 if v==min(w) else 0
  if not t or max(w)==min(w): continue
  if z and z[-1][1]==t:
   if t*(v-z[-1][0])>0:z[-1]=(v,t)
  else:z.append((v,t))
 wave=False
 if len(z)>=6:
  x0,x1,x2,x3,x4,x5=[v for v,t in z[-6:]]
  wave=z[-6][1]==-1 and x2>x0 and x3>x1 and x4>x1 and x5>x3 and x3-x2>=min(x1-x0,x5-x4)
 score=25*(p>m20)+25*(m20>m50)+20*(45<=rsi<=70)+30*wave
 return dict(s=data['symbol'],p=p,score=score,rsi=round(rsi,1),wave=wave,t=data['rows'][-1]['t'],stale=data.get('stale',False),sma20=round(m20,4),sma50=round(m50,4))
def snapshot():
 with LOCK:return dict(STATE,results=list(STATE['results']))
def start(symbols):
 syms=list(dict.fromkeys(s for s in symbols if re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',s)))[:10000]
 if not syms: raise ValueError('No valid symbols')
 with LOCK:
  if STATE['status']=='running':return False
  CANCEL.clear()
  STATE.update(status='running',total=len(syms),done=0,failed=0,results=[],stale=0)
 threading.Thread(target=run,args=(syms,),daemon=True).start()
 return True
def run(syms):
 try:
  with ThreadPoolExecutor(max_workers=4) as pool:
   for i in range(0,len(syms),4):
    if CANCEL.is_set():break
    if time.monotonic()<BLOCKED:
     with LOCK:STATE['status']='rate_limited'
     return
    futures=[pool.submit(lambda s:analyze(history(s)),s) for s in syms[i:i+4]]
    for f in futures:
     try:
      result=f.result()
      with LOCK:
       STATE['results'].append(result)
       STATE['results']=sorted(STATE['results'],key=lambda x:(not x['stale'],x['score']),reverse=True)[:200]
       STATE['stale']+=int(result['stale'])
     except Exception:
      with LOCK:STATE['failed']+=1
     finally:
      with LOCK:STATE['done']+=1
  with LOCK:STATE['status']='cancelled' if CANCEL.is_set() else 'complete'
 except Exception:
  with LOCK:STATE['status']='error'
