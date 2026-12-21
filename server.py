from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json, secrets, random, threading, itertools, collections, os
from urllib.parse import urlparse
rooms={}; lock=threading.RLock()
def evaluate(cards):
 def five(cs):
  vals=sorted((c[0] for c in cs),reverse=True); cnt=collections.Counter(vals); groups=sorted(((n,v) for v,n in cnt.items()),reverse=True); unique=sorted(set(vals),reverse=True); straight=5 if unique==[14,5,4,3,2] else (unique[0] if len(unique)==5 and unique[0]-unique[-1]==4 else 0); flush=len({c[1] for c in cs})==1
  if flush and straight:return (8,straight)
  if groups[0][0]==4:return (7,groups[0][1],groups[1][1])
  if groups[0][0]==3 and groups[1][0]==2:return (6,groups[0][1],groups[1][1])
  if flush:return (5,*vals)
  if straight:return (4,straight)
  if groups[0][0]==3:return (3,groups[0][1],*sorted((v for v in vals if v!=groups[0][1]),reverse=True))
  if groups[0][0]==2 and groups[1][0]==2:
   pairs=sorted((groups[0][1],groups[1][1]),reverse=True);return (2,*pairs,groups[2][1])
  if groups[0][0]==2:return (1,groups[0][1],*sorted((v for v in vals if v!=groups[0][1]),reverse=True))
  return (0,*vals)
 return max(map(five,itertools.combinations(cards,5)))
def nxt(r,i,pred):
 for n in range(1,len(r['players'])+1):
  j=(i+n)%len(r['players'])
  if pred(r['players'][j]):return j
 return None
def active(p):return p['in'] and not p['fold']
def canact(p):return active(p) and p['chips']>0
def start(r):
 ps=r['players']; eligible=[p for p in ps if p['chips']>=r['big']]
 if len(eligible)<2:raise ValueError('צריך לפחות שני שחקנים עם מספיק ז׳יטונים לבליינד הגדול.')
 r['dealer']=nxt(r,r['dealer'],lambda p:p['chips']>=r['big']);r['deck']=[(v,s) for v in range(2,15) for s in 'SHDC'];random.SystemRandom().shuffle(r['deck']);r['board']=[];r['pot']=0;r['bet']=0;r['phase']='preflop';r['message']='היד התחילה!';r['reveal']=False
 for p in ps:p.update({'in':p['chips']>=r['big'],'fold':False,'cards':[],'round':0,'total':0,'acted':False})
 for p in ps:
  if p['in']:p['cards']=[r['deck'].pop(),r['deck'].pop()]
 d=r['dealer'];sb=d if len(eligible)==2 else nxt(r,d,lambda p:p['in']);bb=nxt(r,sb,lambda p:p['in'])
 def pay(p,n):p['chips']-=n;p['round']+=n;p['total']+=n;r['pot']+=n
 pay(ps[sb],r['small']);pay(ps[bb],r['big']);r['bet']=r['big'];r['turn']=nxt(r,bb,canact);advance(r)
def finish(r):
 ps=r['players']; contenders=[p for p in ps if active(p)];r['reveal']=len(contenders)>1
 # Side pots are distributed by contribution level.
 levels=sorted(set(p['total'] for p in ps if p['total']));prev=0;wins=collections.Counter()
 for level in levels:
  amount=(level-prev)*sum(p['total']>=level for p in ps);eligible=[p for p in contenders if p['total']>=level];prev=level
  if not eligible:continue
  if len(contenders)==1: winners=eligible
  else:
   ranks=[evaluate(p['cards']+r['board']) for p in eligible];top=max(ranks);winners=[p for p,v in zip(eligible,ranks) if v==top]
  share,rem=divmod(amount,len(winners))
  for i,p in enumerate(winners):p['chips']+=share+(i<rem);wins[p['name']]+=share+(i<rem)
 r['message']=' · '.join(f'{name} זוכה ב־{n}' for name,n in wins.items());r['phase']='done';r['turn']=None;r['pot']=0
def advance(r):
 ps=r['players'];cont=[p for p in ps if active(p)]
 if len(cont)==1:finish(r);return
 able=[p for p in cont if p['chips']>0]
 # A lone player with chips still must respond to an outstanding bet.
 complete=all(p['acted'] and p['round']==r['bet'] for p in able) or (len(able)<=1 and all(p['round']==r['bet'] for p in able))
 if complete:
  if r['phase']=='river':finish(r);return
  phase={'preflop':'flop','flop':'turn','turn':'river'}[r['phase']];r['phase']=phase
  for _ in range(3 if phase=='flop' else 1):r['board'].append(r['deck'].pop())
  r['bet']=0
  for p in ps:p['round']=0;p['acted']=False
  r['turn']=nxt(r,r['dealer'],canact)
  advance(r);return
 if r['turn'] is None or not canact(ps[r['turn']]):r['turn']=nxt(r,r['turn'] if r['turn'] is not None else r['dealer'],canact)
def act(r,token,action,amount):
 if r['phase'] in ('waiting','done'):raise ValueError('אין יד פעילה.')
 p=r['players'][r['turn']]
 if p['token']!=token:raise ValueError('זה לא התור שלך.')
 need=max(0,r['bet']-p['round'])
 if action=='fold':p['fold']=True;p['acted']=True
 elif action=='call':
  n=min(need,p['chips']);p['chips']-=n;p['round']+=n;p['total']+=n;r['pot']+=n;p['acted']=True
 elif action=='raise':
  target=int(amount);maxbet=p['round']+p['chips']
  if target>maxbet or target<=r['bet'] or (target<r['bet']+r['big'] and target!=maxbet):raise ValueError('ההעלאה חייבת להיות לפחות בגובה הבליינד הגדול, אלא אם זה אול־אין.')
  n=target-p['round'];p['chips']-=n;p['round']+=n;p['total']+=n;r['pot']+=n;r['bet']=target
  for q in r['players']:
   if canact(q):q['acted']=False
  p['acted']=True
 else:raise ValueError('פעולה לא מוכרת')
 r['turn']=nxt(r,r['turn'],canact);advance(r)
def view(r,token):
 me=next((i for i,p in enumerate(r['players']) if p['token']==token),None)
 if me is None:raise ValueError('השחקן לא נמצא בחדר')
 return {'code':r['code'],'me':me,'players':[{'name':p['name'],'chips':p['chips'],'round':p.get('round',0),'fold':p.get('fold',False),'in':p.get('in',False),'cards':p.get('cards',[]) if i==me or (r.get('reveal') and active(p)) else ([None]*len(p.get('cards',[])))} for i,p in enumerate(r['players'])],'board':r.get('board',[]),'pot':r.get('pot',0),'bet':r.get('bet',0),'phase':r['phase'],'turn':r.get('turn'),'dealer':r.get('dealer'),'message':r.get('message',''),'small':r['small'],'big':r['big'],'starting':r['starting']}
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  if urlparse(self.path).path=='/':
   b=open('index.html','rb').read();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
  else:self.send_error(404)
 def do_POST(self):
  try:
   data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));path=urlparse(self.path).path
   with lock:
    if path=='/api/create':
     code=secrets.token_hex(3).upper();r={'code':code,'players':[],'phase':'waiting','dealer':-1,'small':10,'big':20,'starting':1000};rooms[code]=r
    else:
     r=rooms.get(str(data.get('code','')).upper());
     if not r:raise ValueError('החדר לא נמצא.')
    if path in ('/api/create','/api/join'):
     name=str(data.get('name','')).strip()[:20]
     if not name:raise ValueError('צריך להכניס שם.')
     if r['phase'] not in ('waiting','done'):raise ValueError('כבר מתנהלת יד. נסו להצטרף בסיומה.')
     if len(r['players'])>=6:raise ValueError('החדר מלא.')
     if any(p['name']==name for p in r['players']):raise ValueError('השם כבר תפוס בחדר.')
     token=secrets.token_urlsafe(24);r['players'].append({'name':name,'token':token,'chips':r['starting']});result={'token':token,'code':r['code'],'state':view(r,token)}
    else:
     token=data.get('token');view(r,token)
     if path=='/api/admin':
      if r['players'][0]['token']!=token:raise ValueError('רק יוצר החדר יכול לנהל אותו.')
      if r['phase'] not in ('waiting','done'):raise ValueError('אפשר לשנות הגדרות או להסיר שחקן רק בין ידיים.')
      operation=data.get('operation')
      if operation=='settings':
       small=int(data.get('small',0));big=int(data.get('big',0));starting=int(data.get('starting',0))
       if not (1<=small<=big<=starting<=1000000):raise ValueError('נדרשים מספרים חיוביים: בליינד קטן עד גדול, והגדול עד כמות הז׳יטונים ההתחלתית.')
       r.update(small=small,big=big,starting=starting)
      elif operation=='reset':
       for p in r['players']:
        p.update(chips=r['starting'],cards=[],fold=False,round=0,total=0,**{'in':False})
       r.update(phase='waiting',dealer=-1,board=[],pot=0,bet=0,turn=None,reveal=False,message='המשחק אופס')
      elif operation=='kick':
       idx=int(data.get('index',-1))
       if idx<=0 or idx>=len(r['players']):raise ValueError('אי אפשר להסיר שחקן זה.')
       r['players'].pop(idx);r['dealer']=min(r.get('dealer',-1),len(r['players'])-1)
      else:raise ValueError('פעולת ניהול לא מוכרת.')
     elif path=='/api/leave':
      if r['phase'] not in ('waiting','done'):raise ValueError('אפשר לצאת מהחדר רק בין ידיים. בזמן יד אפשר לפרוש ולהמתין לסיומה.')
      idx=next(i for i,p in enumerate(r['players']) if p['token']==token)
      r['players'].pop(idx)
      if r['players']:r['dealer']=min(r.get('dealer',-1),len(r['players'])-1)
      else:rooms.pop(r['code'],None)
      result={'left':True}
     elif path=='/api/start':
      if r['players'][0]['token']!=token:raise ValueError('רק יוצר החדר יכול להתחיל יד.')
      if r['phase'] not in ('waiting','done'):raise ValueError('כבר מתנהלת יד.')
      start(r)
     elif path=='/api/action':act(r,token,data.get('action'),data.get('amount',0))
     elif path!='/api/state':raise ValueError('בקשה לא מוכרת')
     if path!='/api/leave':result={'state':view(r,token)}
   out=json.dumps(result,ensure_ascii=False).encode();self.send_response(200)
  except Exception as e:
   out=json.dumps({'error':str(e)},ensure_ascii=False).encode();self.send_response(400)
  self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(out)
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
