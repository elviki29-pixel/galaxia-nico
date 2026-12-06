import asyncio, json, math, random, time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse

app = FastAPI()
R = 2400
DUR = 900

class Room:
    def __init__(self, rid, m, mp):
        self.rid, self.mode, self.mp = rid, m, mp
        self.players, self.bullets = {}, []
        self.boxes = [self.cbox(i) for i in range(35)]
        self.st, self.zone, self.bid = time.time(), R, 0
        self.fill()

    def cbox(self, i):
        a, d = random.uniform(0, 6.28), random.uniform(150, self.zone * 0.85)
        return {"id": i, "x": math.cos(a) * d, "y": math.sin(a) * d, "kind": random.choice(["gems", "gems", "weapon", "heal"])}

    def squad(self):
        ss = 3 if ("21" in self.mode or "3v3" in self.mode) else (2 if "2v2" in self.mode else 1)
        c = {}
        for p in self.players.values():
            c[p["squad"]] = c.get(p["squad"], 0) + 1
        for s in range(1, 10):
            if c.get(s, 0) < ss:
                return s
        return 1

    def fill(self):
        ns = ["Carlos_RD", "SantiGamer", "Valeria99", "AlexPro", "MateoX", "Elena_Star", "Diego_21", "SofiPlay", "Lucas_77", "Camila_V", "Javi_88", "Andres_GT", "Lucia_PR", "Kevin_05", "Nata_X", "SebasPro", "Dani_94", "Majo_Star", "Cris_RD", "Tomy_23"]
        while len(self.players) < self.mp:
            self.bid += 1
            bid = f"u_{self.bid}"
            a, d = random.uniform(0, 6.28), random.uniform(200, 1700)
            self.players[bid] = {
                "id": bid,
                "name": ns[(self.bid - 1) % len(ns)],
                "x": math.cos(a) * d,
                "y": math.sin(a) * d,
                "angle": a,
                "hp": 100,
                "max_hp": 100,
                "shield": 50,
                "is_bot": True,
                "squad": self.squad(),
                "ship": random.randint(0, 14),
                "weapon": random.choice(["laser", "triple", "missile", "emp"]),
                "level": random.randint(12, 890),
                "kills": random.randint(0, 9),
                "ls": 0,
                "ad": a
            }

    def update(self, dt):
        el = time.time() - self.st
        if el >= DUR:
            self.st, self.zone = time.time(), R
        elif el >= 600:
            self.zone = max(350, R * 0.25)
        elif el >= 300:
            self.zone = max(800, R * 0.60)
        else:
            self.zone = R

        now = time.time()
        for pid, p in list(self.players.items()):
            if math.hypot(p["x"], p["y"]) > self.zone:
                p["hp"] -= 8 * dt
                if p["is_bot"]:
                    p["ad"] = math.atan2(-p["y"], -p["x"])
            if p["hp"] <= 0:
                a, d = random.uniform(0, 6.28), random.uniform(100, self.zone * 0.6)
                p["x"], p["y"], p["hp"], p["shield"] = math.cos(a) * d, math.sin(a) * d, p["max_hp"], 50
            if p["is_bot"]:
                tg, md = None, 950
                for oid, o in self.players.items():
                    if oid != pid and (o["squad"] != p["squad"] or self.mode in ["1v1", "4", "6"]):
                        d = math.hypot(o["x"] - p["x"], o["y"] - p["y"])
                        if d < md:
                            md, tg = d, o
                if tg:
                    desired = math.atan2(tg["y"] - p["y"], tg["x"] - p["x"])
                    if md < 320:
                        p["strafe"] = p.get("strafe", random.choice([-1, 1]))
                        desired += p["strafe"] * 1.15
                    elif random.random() < 0.02:
                        p["strafe"] = random.choice([-1, 1])

                    diff = (desired - p["angle"] + math.pi) % (2 * math.pi) - math.pi
                    max_turn = 2.6 * dt
                    p["angle"] += max(-max_turn, min(max_turn, diff))

                    spd = 340 if md > 320 else 280
                    p["x"] += math.cos(p["angle"]) * spd * dt
                    p["y"] += math.sin(p["angle"]) * spd * dt

                    if abs(diff) < 0.45 and now - p["ls"] > 0.65:
                        p["ls"] = now
                        self.shoot(p)
                else:
                    if random.random() < 0.04:
                        p["ad"] += random.uniform(-0.8, 0.8)
                    diff = (p["ad"] - p["angle"] + math.pi) % (2 * math.pi) - math.pi
                    p["angle"] += max(-2.0 * dt, min(2.0 * dt, diff))
                    p["x"] += math.cos(p["angle"]) * 280 * dt
                    p["y"] += math.sin(p["angle"]) * 280 * dt

        for b in list(self.bullets):
            b["x"] += math.cos(b["angle"]) * b["speed"] * dt
            b["y"] += math.sin(b["angle"]) * b["speed"] * dt
            b["life"] -= dt
            if b["life"] <= 0:
                self.bullets.remove(b)
                continue
            for pid, p in self.players.items():
                if pid == b["owner"]:
                    continue
                sh = self.players.get(b["owner"])
                if sh and sh["squad"] == p["squad"] and self.mode not in ["1v1", "4", "6"]:
                    continue
                if math.hypot(p["x"] - b["x"], p["y"] - b["y"]) < 45:
                    p["hp"] -= b["dmg"]
                    if b in self.bullets:
                        self.bullets.remove(b)
                    break

    def shoot(self, p):
        w = p.get("weapon", "laser")
        angs = [p["angle"] - 0.18, p["angle"], p["angle"] + 0.18] if w == "triple" else [p["angle"]]
        dmg = 35 if w == "missile" else (28 if w == "emp" else 18)
        spd = 1050 if w == "photon" else 850
        for a in angs:
            self.bullets.append({
                "x": p["x"] + math.cos(a) * 45,
                "y": p["y"] + math.sin(a) * 45,
                "angle": a,
                "speed": spd,
                "dmg": dmg,
                "owner": p["id"],
                "weapon": w,
                "life": 1.5
            })

rooms, conns = {}, {}

def groom(m):
    mp = 21 if "21" in m else (6 if "6" in m or "3v3" in m else (4 if "4" in m or "2v2" in m else 2))
    if m not in rooms:
        rooms[m] = Room(m, m, mp)
    return rooms[m]

@app.get("/")
async def get():
    return HTMLResponse(open("index.html", encoding="utf-8").read())

@app.get("/manifest.json")
async def mf():
    return FileResponse("manifest.json", media_type="application/manifest+json")

@app.get("/sw.js")
async def sw():
    return FileResponse("sw.js", media_type="application/javascript")

@app.get("/icon.svg")
async def ic():
    return FileResponse("icon.svg", media_type="image/svg+xml")

@app.websocket("/ws/{mode}/{pid}")
async def wsend(ws: WebSocket, mode: str, pid: str):
    await ws.accept()
    r = groom(mode)
    bots = [k for k, v in r.players.items() if v["is_bot"]]
    if bots:
        del r.players[bots[0]]
    r.players[pid] = {
        "id": pid,
        "name": "Piloto",
        "x": 0,
        "y": 0,
        "angle": 0,
        "hp": 100,
        "max_hp": 100,
        "shield": 50,
        "is_bot": False,
        "squad": r.squad(),
        "ship": 0,
        "weapon": "laser",
        "level": 1,
        "kills": 0
    }
    conns[pid] = (ws, r)
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            p = r.players.get(pid)
            if not p:
                continue
            if msg["type"] == "state":
                for k in ["x", "y", "angle", "name", "ship", "weapon", "level", "max_hp"]:
                    if k in msg:
                        p[k] = msg[k]
            elif msg["type"] == "shoot":
                r.shoot(p)
            elif msg["type"] == "box":
                for i, b in enumerate(r.boxes):
                    if b["id"] == msg.get("box_id"):
                        r.boxes[i] = r.cbox(b["id"])
                        break
    except WebSocketDisconnect:
        r.players.pop(pid, None)
        r.fill()
        conns.pop(pid, None)

@app.on_event("startup")
async def st():
    async def lp():
        while True:
            await asyncio.sleep(0.05)
            for r in list(rooms.values()):
                r.update(0.05)
            for pid, (ws, r) in list(conns.items()):
                try:
                    await ws.send_text(json.dumps({
                        "type": "world",
                        "players": r.players,
                        "bullets": r.bullets,
                        "boxes": r.boxes,
                        "zone": r.zone,
                        "time_left": max(0, DUR - int(time.time() - r.st))
                    }))
                except Exception:
                    pass
    asyncio.create_task(lp())
