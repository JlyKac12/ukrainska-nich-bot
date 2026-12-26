import aiosqlite
import json
from pathlib import Path

DB_PATH = Path("ukrainska_nich.sqlite3")

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''CREATE TABLE IF NOT EXISTS games (
            code TEXT PRIMARY KEY,
            chat_id INTEGER NOT NULL,
            creator_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            phase TEXT NOT NULL,
            round_no INTEGER NOT NULL DEFAULT 0,
            data TEXT NOT NULL
        )''')
        await db.commit()

async def save_game(game):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO games(code,chat_id,creator_id,status,phase,round_no,data) VALUES(?,?,?,?,?,?,?)",
            (game["code"], game["chat_id"], game["creator_id"], game["status"],
             game["phase"], game.get("round", 0), json.dumps(game, ensure_ascii=False))
        )
        await db.commit()

async def get_game(code):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT data FROM games WHERE code=?", (code.upper(),))
        row = await cur.fetchone()
        return json.loads(row[0]) if row else None

async def get_game_by_chat(chat_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT data FROM games WHERE chat_id=? AND status IN ('lobby','active') ORDER BY rowid DESC LIMIT 1",
            (chat_id,)
        )
        row = await cur.fetchone()
        return json.loads(row[0]) if row else None
