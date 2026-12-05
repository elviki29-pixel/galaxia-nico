from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
import json, random

app = FastAPI()

class ArenaManager:
    def __init__(self):
        self.lobby = {}  # ws -> {name, color, room, squad}
        # modos: "2" (1v1), "4" (FFA4), "6" (FFA6), "2v2" (4 en equipos), "3v3" (6 en equipos)
        self.queues = {"2": [], "4": [], "6": [], "2v2": [], "3v3": []}
        self.rooms = {}

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.lobby[ws] = {"name": "Jugador", "color": "#00f3ff", "room": None, "squad": ""}

    def disconnect(self, ws: WebSocket):
        info = self.lobby.pop(ws, None)
        for m in self.queues:
            if ws in self.queues[m]:
                self.queues[m].remove(ws)
        if info and info.get("room") in self.rooms:
            room = self.rooms[info["room"]]
            room["players"].pop(ws, None)

    async def broadcast_lobby(self, msg: dict):
        data = json.dumps(msg)
        for ws in list(self.lobby.keys()):
            try:
                await ws.send_text(data)
            except:
                self.disconnect(ws)

    async def broadcast_room(self, room_id: str, msg: dict):
        room = self.rooms.get(room_id)
        if not room:
            return
        data = json.dumps(msg)
        for ws in list(room["players"].keys()):
            try:
                await ws.send_text(data)
            except:
                pass

    def queue_status(self):
        return {k: len(v) for k, v in self.queues.items()}

    async def join_queue(self, ws: WebSocket, mode: str, squad: str = ""):
        for k in self.queues:
            if ws in self.queues[k]:
                self.queues[k].remove(ws)
        if mode not in self.queues:
            await self.broadcast_lobby({"type": "queues", "counts": self.queue_status()})
            return

        if ws in self.lobby:
            self.lobby[ws]["squad"] = squad.upper().strip()[:6]

        self.queues[mode].append(ws)
        await self.broadcast_lobby({"type": "queues", "counts": self.queue_status()})

        needed = {"2": 2, "4": 4, "6": 6, "2v2": 4, "3v3": 6}[mode]
        if len(self.queues[mode]) >= needed:
            group = self.queues[mode][:needed]
            self.queues[mode] = self.queues[mode][needed:]
            await self.broadcast_lobby({"type": "queues", "counts": self.queue_status()})
            await self.start_room(group, mode)

    async def start_room(self, group: list, mode: str):
        room_id = f"sala_{random.randint(1000,9999)}"
        seed = random.randint(1, 999999)
        is_team = mode in ("2v2", "3v3")
        team_size = 2 if mode == "2v2" else (3 if mode == "3v3" else 0)

        # Agrupar amigos con el mismo codigo de escuadron primero
        ordered = list(group)
        if is_team:
            ordered.sort(key=lambda w: self.lobby.get(w, {}).get("squad", "") or "ZZZ")

        players = {}
        for idx, ws in enumerate(ordered):
            pinfo = self.lobby.get(ws, {"name": f"P{idx+1}", "color": "#00f3ff"})
            pinfo["room"] = room_id
            team = "NONE"
            if is_team:
                team = "AZUL" if idx < team_size else "ROJO"
            players[ws] = {
                "id": f"p{idx}",
                "name": pinfo["name"],
                "color": pinfo["color"],
                "team": team,
                "lane": 1,
                "alive": True,
                "score": 0
            }

        self.rooms[room_id] = {"mode": mode, "is_team": is_team, "players": players, "seed": seed, "active": True}
        roster = list(players.values())
        for ws, pdata in players.items():
            await ws.send_text(json.dumps({
                "type": "match_start",
                "room": room_id,
                "mode": mode,
                "is_team": is_team,
                "my_team": pdata["team"],
                "seed": seed,
                "my_id": pdata["id"],
                "players": roster
            }))

    async def handle_state(self, ws: WebSocket, data: dict):
        info = self.lobby.get(ws)
        if not info or not info.get("room"):
            return
        room_id = info["room"]
        room = self.rooms.get(room_id)
        if not room or ws not in room["players"]:
            return
        p = room["players"][ws]
        p["lane"] = data.get("lane", p["lane"])
        p["score"] = data.get("score", p["score"])

        if data.get("dead") and p["alive"]:
            p["alive"] = False
            alive_list = [x for x in room["players"].values() if x["alive"]]
            await self.broadcast_room(room_id, {
                "type": "player_dead",
                "id": p["id"],
                "name": p["name"],
                "team": p["team"],
                "remaining": len(alive_list)
            })

            if room["is_team"]:
                azul_alive = [x for x in alive_list if x["team"] == "AZUL"]
                rojo_alive = [x for x in alive_list if x["team"] == "ROJO"]
                if (len(azul_alive) == 0 or len(rojo_alive) == 0) and room["active"]:
                    room["active"] = False
                    win_team = "AZUL" if len(azul_alive) > 0 else "ROJO"
                    prize = 20 if room["mode"] == "2v2" else 35
                    await self.broadcast_room(room_id, {
                        "type": "match_end",
                        "is_team": True,
                        "winner_team": win_team,
                        "winner_name": f"EQUIPO {win_team}",
                        "prize": prize
                    })
                    self._cleanup_room(room_id)
                    return
            else:
                if len(alive_list) <= 1 and room["active"]:
                    room["active"] = False
                    winner = alive_list[0] if alive_list else p
                    prize = {"2": 10, "4": 25, "6": 50}.get(room["mode"], 10)
                    await self.broadcast_room(room_id, {
                        "type": "match_end",
                        "is_team": False,
                        "winner_id": winner["id"],
                        "winner_name": winner["name"],
                        "prize": prize
                    })
                    self._cleanup_room(room_id)
                    return

        await self.broadcast_room(room_id, {
            "type": "sync",
            "id": p["id"],
            "lane": p["lane"],
            "score": p["score"],
            "alive": p["alive"]
        })

    def _cleanup_room(self, room_id: str):
        room = self.rooms.pop(room_id, None)
        if room:
            for mws in room["players"]:
                if mws in self.lobby:
                    self.lobby[mws]["room"] = None

manager = ArenaManager()

@app.get("/")
async def get():
    with open("index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            t = msg.get("type")
            if t == "join":
                manager.lobby[ws]["name"] = msg.get("name", "User")[:12]
                manager.lobby[ws]["color"] = msg.get("color", "#00f3ff")
                await ws.send_text(json.dumps({"type": "queues", "counts": manager.queue_status()}))
                await manager.broadcast_lobby({"type": "chat", "sender": "SALA", "text": f"{manager.lobby[ws]['name']} entro.", "color": "#00f3ff"})
            elif t == "chat":
                txt = msg.get("text", "")[:80].strip()
                if txt:
                    p = manager.lobby[ws]
                    await manager.broadcast_lobby({"type": "chat", "sender": p["name"], "text": txt, "color": p["color"]})
            elif t == "queue":
                await manager.join_queue(ws, str(msg.get("mode", "")), str(msg.get("squad", "")))
            elif t == "state":
                await manager.handle_state(ws, msg)
    except WebSocketDisconnect:
        name = manager.lobby.get(ws, {}).get("name", "Alguien")
        manager.disconnect(ws)
        await manager.broadcast_lobby({"type": "queues", "counts": manager.queue_status()})
        await manager.broadcast_lobby({"type": "chat", "sender": "SALA", "text": f"{name} salio.", "color": "#888"})
