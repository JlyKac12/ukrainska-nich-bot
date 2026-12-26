import random
import string

MIN_PLAYERS = 5
MAX_PLAYERS = 12

ROLE_NAMES = {
    "occupant": "☠️ Оккупант",
    "police": "👮 Полицейский",
    "doctor": "🚑 Врач",
    "civilian": "🏙️ Мирный житель",
}

def make_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

def create_game(chat_id, creator_id):
    return {
        "code": make_code(),
        "chat_id": chat_id,
        "creator_id": creator_id,
        "status": "lobby",
        "phase": "lobby",
        "round": 0,
        "players": {},
        "night_actions": {},
        "votes": {},
        "last_doctor_save": None,
        "day_task": None,
    }

def assign_roles(game):
    ids = list(game["players"].keys())
    if not MIN_PLAYERS <= len(ids) <= MAX_PLAYERS:
        raise ValueError("Для начала нужно от 5 до 12 игроков.")
    roles = ["occupant", "police", "doctor"] + ["civilian"] * (len(ids) - 3)
    random.shuffle(roles)
    for uid, role in zip(ids, roles):
        game["players"][uid]["role"] = role
        game["players"][uid]["alive"] = True
    game["status"] = "active"
    game["phase"] = "night"
    game["round"] = 1
    game["night_actions"] = {}
    game["votes"] = {}

def living_ids(game):
    return [uid for uid, p in game["players"].items() if p.get("alive")]

def check_winner(game):
    alive = [game["players"][uid]["role"] for uid in living_ids(game)]
    bad = alive.count("occupant")
    good = len(alive) - bad
    if bad == 0:
        return "town"
    if bad >= good:
        return "occupant"
    return None

def player_label(player):
    return player.get("name") or f"Игрок {player['id']}"
