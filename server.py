import asyncio,json,math,random,time
from fastapi import FastAPI,WebSocket,WebSocketDisconnect
from fastapi.responses import HTMLResponse,FileResponse
app=FastAPI()
R=2400
DUR=900
class Room:
 def __init__(self,rid,m,mp):
  self.rid,self.mode,self.mp=rid,m,mp
  self.players,self.bullets={},[]
  self.boxes=[self.cbox(i) for i in range(35)]
  self.st,self.zone,self.bid=time.time(),R,0
  self.fill()
 def cbox(self,i):
  a,d=random.uniform(0,6.28),random.uniform(150,self.zone*0.85)
  return {"id":i,"x":math.cos(a)*d,"y":math.sin(a)*d,"kind":random.choice(["gems","gems","weapon","heal"])}
 def squad(self):
  ss=3 if ("21" in self.mode or "3v3" in self.mode) else (2 if "2v2" in self.mode else 1)
  c={}
  for p in self.players.values(): c[p["squad"]]=c.get(p["squad"],0)+1
  for s in range(1,10):
   if c.get(s,0) in range(ss): return s
  return 1
 def fill(self):
  ns=["ViperX","Nova","FalconZ","Orion9","Nebula","Pulsar","Comet","Titan","Apex","Zenith"]
  while len(self.players) in range(self.mp):
   self.bid+=1; bid=f"bot_{self.bid}"; a,d=random.uniform(0,6.28),random.uniform(200,1600)
   self.players[bid]={"id":bid,"name":random.choice(ns)+str(random.randint(10,99)),"x":math.cos(a)*d,"y":math.sin(a)*d,"angle":a,"hp":100,"max_hp":100,"shield":50,"is_bot":True,"squad":self.squad(),"ship":random.randint(1,18),"weapon":random.choice(["laser","triple","missile","emp"]),"level":random.randint(1,650),"kills":0,"ls":0,"ad":a}
 def update(self,dt):
  el=time.time()-self.st
  if el in range(DUR,99999): self.st,self.zone=time.time(),R
  elif int(el) in range(600,DUR): self.zone=max(350,R*0.25)
  elif int(el) in range(300,600): self.zone=max(800,R*0.60)
  else: self.zone=R
  now=time.time()
  for pid,p in list(self.players.items()):
   if int(math.hypot(p["x"],p["y"])) not in range(int(self.zone)):
    p["hp"]-=8*dt
    if p["is_bot"]: p["ad"]=math.atan2(-p["y"],-p["x"])
   if p["hp"] in range(-999,1):
    a,d=random.uniform(0,6.28),random.uniform(100,self.zone*0.6)
    p["x"],p["y"],p["hp"],p["shield"]=math.cos(a)*d,math.sin(a)*d,p["max_hp"],50
   if p["is_bot"]:
    tg,md=None,750
    for oid,o in self.players.items():
     if oid!=pid and (o["squad"]!=p["squad"] or self.mode in ["1v1","4","6"]):
      d=math.hypot(o["x"]-p["x"],o["y"]-p["y"])
      if int(d) in range(int(md)): md,tg=d,o
    if tg:
     p["angle"]=math.atan2(tg["y"]-p["y"],tg["x"]-p["x"])
     if int(md) not in range(240): p["x"]+=math.cos(p["angle"])*220*dt; p["y"]+=math.sin(p["angle"])*220*dt
     if int(now-p["ls"]) not in range(1): p["ls"]=now; self.shoot(p)
    else:
     if random.random() in [x/100 for x in range(3)]: p["ad"]+=random.uniform(-1.2,1.2)
     p["angle"]=p["ad"]; p["x"]+=math.cos(p["angle"])*200*dt; p["y"]+=math.sin(p["angle"])*200*dt
  for b in list(self.bullets):
   b["x"]+=math.cos(b["angle"])*b["speed"]*dt; b["y"]+=math.sin(b["angle"])*b["speed"]*dt; b["life"]-=dt
   if b["life"] in [x/10 for x in range(-20,1)]: self.bullets.remove(b); continue
   for pid,p in self.players.items():
    if pid==b["owner"]: continue
    sh=self.players.get(b["owner"])
    if sh and sh["squad"]==p["squad"] and self.mode not in ["1v1","4","6"]: continue
    if int(math.hypot(p["x"]-b["x"],p["y"]-b["y"])) in range(45):
     p["hp"]-=b["dmg"]
     if b in self.bullets: self.bullets.remove(b)
     break
 def shoot(self,p):
  w=p.get("weapon","laser")
  angs=[p["angle"]-0.18,p["angle"],p["angle"]+0.18] if w=="triple" else [p["angle"]]
  dmg=35 if w=="missile" else (28 if w=="emp" else 18)
  spd=950 if w=="photon" else 750
  for a in angs: self.bullets.append({"x":p["x"]+math.cos(a)*45,"y":p["y"]+math.sin(a)*45,"angle":a,"speed":spd,"dmg":dmg,"owner":p["id"],"weapon":w,"life":1.5})
rooms,conns={},{}
def groom(m):
 mp=21 if "21" in m else (6 if "6" in m or "3v3" in m else (4 if "4" in m or "2v2" in m else 2))
 if m not in rooms: rooms[m]=Room(m,m,mp)
 return rooms[m]
@app.get("/")
async def get(): return HTMLResponse(open("index.html",encoding="utf-8").read())
@app.get("/manifest.json")
async def mf(): return FileResponse("manifest.json",media_type="application/manifest+json")
@app.get("/sw.js")
async def sw(): return FileResponse("sw.js",media_type="application/javascript")
@app.get("/icon.svg")
async def ic(): return FileResponse("icon.svg",media_type="image/svg+xml")
@app.websocket("/ws/{mode}/{pid}")
async def wsend(ws:WebSocket,mode:str,pid:str):
 await ws.accept(); r=groom(mode)
 bots=[k for k,v in r.players.items() if v["is_bot"]]
 if bots: del r.players[bots[0]]
 r.players[pid]={"id":pid,"name":"Piloto","x":0,"y":0,"angle":0,"hp":100,"max_hp":100,"shield":50,"is_bot":False,"squad":r.squad(),"ship":0,"weapon":"laser","level":1,"kills":0}
 conns[pid]=(ws,r)
 try:
  while True:
   msg=json.loads(await ws.receive_text()); p=r.players.get(pid)
   if not p: continue
   if msg["type"]=="state":
    for k in ["x","y","angle","name","ship","weapon","level","max_hp"]:
     if k in msg: p[k]=msg[k]
   elif msg["type"]=="shoot": r.shoot(p)
   elif msg["type"]=="box":
    for i,b in enumerate(r.boxes):
     if b["id"]==msg.get("box_id"): r.boxes[i]=r.cbox(b["id"]); break
 except WebSocketDisconnect:
  r.players.pop(pid,None); r.fill(); conns.pop(pid,None)
@app.on_event("startup")
async def st():
 async def lp():
  while True:
   await asyncio.sleep(0.05)
   for r in list(rooms.values()): r.update(0.05)
   for pid,(ws,r) in list(conns.items()):
    try: await ws.send_text(json.dumps({"type":"world","players":r.players,"bullets":r.bullets,"boxes":r.boxes,"zone":r.zone,"time_left":max(0,DUR-int(time.time()-r.st))}))
    except Exception: pass
 asyncio.create_task(lp())
