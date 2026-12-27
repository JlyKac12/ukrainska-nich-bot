import asyncio
import logging
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from .storage import save_game, get_game, get_game_by_chat
from .game import create_game, assign_roles, living_ids, check_winner, ROLE_NAMES, player_label, MIN_PLAYERS, MAX_PLAYERS

router = Router()
MESSAGE_IDS = {}

async def send_replacing(bot, chat_id, key, text, **kwargs):
    old_id = MESSAGE_IDS.get((chat_id, key))

    if old_id:
        try:
            await bot.delete_message(chat_id, old_id)
        except (TelegramBadRequest, TelegramForbiddenError):
            pass

    sent = await bot.send_message(chat_id, text, **kwargs)
    MESSAGE_IDS[(chat_id, key)] = sent.message_id
    return sent
    
LOCKS = {}

def lock_for(code):
    LOCKS.setdefault(code, asyncio.Lock())
    return LOCKS[code]

def join_keyboard(code):
    kb = InlineKeyboardBuilder()
    kb.button(text="🇺🇦 Присоединиться", callback_data=f"join:{code}")
    kb.adjust(1)
    return kb.as_markup()

def target_keyboard(game, action):
    kb = InlineKeyboardBuilder()
    for uid in living_ids(game):
        p = game["players"][uid]
        kb.button(text=p["name"][:30], callback_data=f"act:{game['code']}:{action}:{uid}")
    kb.adjust(2)
    return kb.as_markup()

def vote_keyboard(game):
    kb = InlineKeyboardBuilder()
    for uid in living_ids(game):
        p = game["players"][uid]
        kb.button(text=p["name"][:30], callback_data=f"vote:{game['code']}:{uid}")
    kb.adjust(2)
    return kb.as_markup()

async def safe_dm(bot, uid, text, reply_markup=None):
    try:
        await bot.send_message(int(uid), text, reply_markup=reply_markup)
        return True
    except (TelegramForbiddenError, TelegramBadRequest):
        return False

async def lobby_text(game):
    lines = [f"🏙️ <b>Лобби «Українська ніч»</b>", f"Код комнаты: <code>{game['code']}</code>",
             f"Игроки: {len(game['players'])}/{MAX_PLAYERS}", ""]
    for i, p in enumerate(game["players"].values(), 1):
        lines.append(f"{i}. {p['name']}")
    lines += ["", f"Для входа нажмите кнопку ниже или отправьте /join {game['code']} боту в личные сообщения.",
              "Минимум для старта — 4 игрока."]
    return "\n".join(lines)

def start_keyboard():
    kb = InlineKeyboardBuilder()
    kb.button(text="📖 Правила гри", callback_data="show_rules")
    return kb.as_markup()


RULES_TEXT = (
    "📖 <b>Правила гри «Українська ніч»</b>\n\n"
    "👥 Гравці: від 4 до 8 осіб.\n"
    "У грі є окупант, поліцейський, лікар та мирні жителі.\n\n"
    "🌙 Ніч: окупант обирає гравця для усунення, "
    "лікар — кого врятувати, а поліцейський — кого перевірити.\n\n"
    "☀️ День: гравці обговорюють події та голосують.\n\n"
    "🏆 Мирні перемагають, якщо окупанта усунуто. "
    "Окупант перемагає, якщо його кількість стає не меншою "
    "за кількість інших живих гравців.\n\n"
    "🎮 Для початку додайте бота до групи та надішліть /newgame. "
    "Кожен гравець має натиснути /start у приватному чаті з ботом."
)


@router.message(Command("start"))
async def start_cmd(message: Message):
    await message.answer_animation(
        animation=FSInputFile("ukrainska_nich.gif"),
        caption=(
            "🇺🇦 Українська ніч\n"
            "Гра на дедукцію, довіру та виживання!\n\n"
            "🏙️ Створіть кімнату в групі командою /newgame.\n"
            "🔐 Для отримання секретних ролей натисніть /start у приватному чаті."
        ),
        reply_markup=start_keyboard()
    )


@router.callback_query(F.data == "show_rules")
async def show_rules_callback(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(RULES_TEXT, parse_mode="HTML")
@router.message(Command("newgame"))
async def new_game_cmd(message: Message):
    if message.chat.type == "private":
        await message.answer("Создавать комнату нужно в групповом чате. Добавьте меня в группу и отправьте /newgame.")
        return
    existing = await get_game_by_chat(message.chat.id)
    if existing:
        await message.answer("В этом чате уже есть активная комната. Завершите её или используйте другую группу.")
        return
    game = create_game(message.chat.id, message.from_user.id)
    game["players"][str(message.from_user.id)] = {
        "id": message.from_user.id,
        "name": message.from_user.full_name,
        "username": message.from_user.username,
        "alive": True,
    }
                
    await save_game(game)
    await send_replacing(
        message.bot,
        message.chat.id,
        "lobby",
        await lobby_text(game),
        reply_markup=join_keyboard(game["code"]),
        parse_mode="HTML"
    )

@router.message(Command("endgame"))
async def end_game_cmd(message: Message):
    if message.chat.type == "private":
        await message.answer("Эту команду нужно использовать в игровом чате.")
        return

    game = await get_game_by_chat(message.chat.id)

    if not game:
        await message.answer("Активная комната не найдена.")
        return

    if message.from_user.id != game["creator_id"]:
        await message.answer("Завершить комнату может только её создатель.")
        return

    game["status"] = "finished"
    game["phase"] = "finished"
    await save_game(game)

    await message.answer("🏁 Комната завершена.")

@router.message(Command("join"))
async def join_cmd(message: Message):

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Укажите код: /join ABC123")
        return
    await add_player(message, parts[1].strip().upper())

async def add_player(message, code):
    game = await get_game(code)
    if not game or game["status"] != "lobby":
        await message.answer("Комната не найдена или игра уже началась.")
        return
    uid = str(message.from_user.id)
    if uid not in game["players"] and len(game["players"]) >= MAX_PLAYERS:
        await message.answer("Комната заполнена.")
        return
    game["players"][uid] = {
        "id": message.from_user.id, "name": message.from_user.full_name,
        "username": message.from_user.username, "alive": True
    }
    await save_game(game)
    await message.answer(f"Вы в игре! Комната <code>{code}</code>.", parse_mode="HTML")
    try:
        await send_replacing(
            message.bot,
            game["chat_id"],
            "lobby",
            await lobby_text(game),
            reply_markup=join_keyboard(code),
            parse_mode="HTML"
        )
    except Exception:
        pass

@router.callback_query(F.data.startswith("join:"))
async def join_callback(callback: CallbackQuery):
    code = callback.data.split(":")[1]
    game = await get_game(code)
    if not game or game["status"] != "lobby":
        await callback.answer("Комната уже закрыта.", show_alert=True)
        return
    uid = str(callback.from_user.id)
    if uid not in game["players"] and len(game["players"]) >= MAX_PLAYERS:
        await callback.answer("Комната заполнена.", show_alert=True)
        return
    game["players"][uid] = {
        "id": callback.from_user.id, "name": callback.from_user.full_name,
        "username": callback.from_user.username, "alive": True
    }
    await save_game(game)
    await callback.answer("Вы присоединились!")
    await safe_dm(callback.bot, uid, f"🇺🇦 Вы в комнате <b>{code}</b>. Дождитесь начала игры.", None)
    try:
        await send_replacing(
            callback.bot,
            game["chat_id"],
            "lobby",
            await lobby_text(game),
            reply_markup=join_keyboard(code),
            parse_mode="HTML"
        )
    except Exception:
        pass

@router.message(Command("startgame"))
async def start_game_cmd(message: Message):
    game = await get_game_by_chat(message.chat.id)
    if not game or game["status"] != "lobby":
        await message.answer("Сначала создайте комнату командой /newgame.")
        return
    if message.from_user.id != game["creator_id"]:
        await message.answer("Запустить игру может только создатель комнаты.")
        return
    if not MIN_PLAYERS <= len(game["players"]) <= MAX_PLAYERS:
        await message.answer(f"Для старта нужно от {MIN_PLAYERS} до {MAX_PLAYERS} игроков. Сейчас: {len(game['players'])}.")
        return
    assign_roles(game)
    await save_game(game)
    await message.answer("🌙 <b>Ночь опускается на город.</b> Роли распределены. Проверьте личные сообщения.", parse_mode="HTML")
    failed = []
    for uid, p in game["players"].items():
        role = p["role"]
        role_text = {
            "occupant": "☠️ <b>Ваша роль — ОККУПАНТ.</b>\nВы действуете ночью и выбираете цель. Ваша задача — остаться незамеченным.",
            "police": "👮 <b>Ваша роль — ПОЛИЦЕЙСКИЙ.</b>\nКаждую ночь проверяйте одного игрока. Вы узнаете, является ли он оккупантом.",
            "doctor": "🚑 <b>Ваша роль — ВРАЧ.</b>\nКаждую ночь выбирайте игрока, которого хотите спасти.",
            "civilian": "🏙️ <b>Ваша роль — МИРНЫЙ ЖИТЕЛЬ.</b>\nУ вас нет ночного действия. Вычислите оккупанта днём."
        }[role]
        ok = await safe_dm(message.bot, uid, role_text)
        if not ok:
            failed.append(p["name"])
    if failed:
        # Game is kept active; affected players can open the bot and use /myrole.
        await message.answer("⚠️ Не удалось отправить личное сообщение некоторым игрокам: " +
                             ", ".join(failed) + ". Им нужно открыть бота и отправить /myrole.")
    await begin_night(message.bot, game)

@router.message(Command("myrole"))
async def my_role_cmd(message: Message):
    game = await get_game_by_chat(message.chat.id) if message.chat.type != "private" else None
    if not game:
        # Search all games by participant is intentionally not exposed in this MVP.
        await message.answer("Откройте игру по её коду через /join CODE в личном чате. Если игра уже началась, попросите ведущего перезапустить выдачу роли.")
        return
    p = game["players"].get(str(message.from_user.id))
    if p and p.get("role"):
        await message.answer(f"Ваша роль: <b>{ROLE_NAMES[p['role']]}</b>", parse_mode="HTML")
    else:
        await message.answer("Вы не участвуете в активной игре.")

async def begin_night(bot: Bot, game):
    game["phase"] = "night"
    game["round"] = game.get("round", 0) or 1
    game["night_actions"] = {}
    await save_game(game)

    await send_replacing(
        bot,
        game["chat_id"],
        "night",
        f"🌙 <b>НОЧЬ {game['round']}</b>\nГород засыпает. У специальных ролей есть 45 секунд на действия.",
        parse_mode="HTML"
    )

    for uid, p in game["players"].items():
        if not p.get("alive"):
            continue
        role = p.get("role")
        action = {"occupant": "attack", "doctor": "save", "police": "check"}.get(role)
        if action:
            title = {"attack": "Выберите цель атаки:", "save": "Кого вы хотите спасти?", "check": "Кого проверить этой ночью?"}[action]
            await safe_dm(bot, uid, f"🌙 Ночь {game['round']}\n{title}", target_keyboard(game, action))

    await asyncio.sleep(45)
    await resolve_night(bot, game["code"])

async def resolve_night(bot: Bot, code):
    async with lock_for(code):
        game = await get_game(code)
        if not game or game["status"] != "active" or game["phase"] != "night":
            return
        actions = game.get("night_actions", {})
        attack = actions.get("attack")
        save = actions.get("save")
        checked = actions.get("check")
        if checked and str(checked) in game["players"]:
            target = game["players"][str(checked)]
            occupant = target.get("role") == "occupant"
            police_id = next((uid for uid,p in game["players"].items() if p.get("role") == "police" and p.get("alive")), None)
            if police_id:
                await safe_dm(bot, police_id, f"🔎 Проверка: <b>{target['name']}</b> — " +
                              ("☠️ оккупант." if occupant else "не оккупант."), None)
        died = None
        if attack and str(attack) in game["players"] and attack != save:
            victim = game["players"][str(attack)]
            if victim.get("alive"):
                victim["alive"] = False
                died = victim["name"]
        game["phase"] = "day"
        game["votes"] = {}
        await save_game(game)

        if died:
            morning_text = (
                f"🚨 <b>УТРО. НОЧЬ ЗАВЕРШИЛАСЬ.</b>\n"
                f"Атака достигла цели. Игрок <b>{died}</b> погиб и покидает игру."
            )
        else:
            morning_text = (
                "🛡️ <b>УТРО. ЖЕРТВ НЕТ.</b>\n"
                "Этой ночью никто не погиб. Город просыпается."
            )

        await send_replacing(
            bot,
            game["chat_id"],
            "morning",
            morning_text,
            parse_mode="HTML"
        )

        winner = check_winner(game)
        if winner:
            await finish_game(bot, game, winner)
            return

        await send_replacing(
            bot,
            game["chat_id"],
            "discussion",
            "🗣️ <b>ВРЕМЯ ОБСУЖДЕНИЯ — 90 СЕКУНД</b>\nОбсудите, кому можно доверять. После обсуждения начнётся голосование.",
            parse_mode="HTML"
        )

        await asyncio.sleep(90)
        await begin_voting(bot, code)

async def begin_voting(bot, code):
    game = await get_game(code)
    if not game or game["status"] != "active" or game["phase"] != "day":
        return
    game["phase"] = "voting"
    game["votes"] = {}
    await save_game(game)
    await send_replacing(
        bot,
        game["chat_id"],
        "voting",
        "🗳️ <b>ГОЛОСОВАНИЕ — 45 СЕКУНД</b>\nВыберите игрока, которого считаете оккупантом.",
        parse_mode="HTML"
    )
    for uid in living_ids(game):
        await safe_dm(bot, uid, "🗳️ Ваш голос:", vote_keyboard(game))
    await asyncio.sleep(45)
    await resolve_voting(bot, code)

@router.callback_query(F.data.startswith("act:"))
async def action_callback(callback: CallbackQuery):
    _, code, action, target = callback.data.split(":")
    game = await get_game(code)
    uid = str(callback.from_user.id)
    if not game or game["phase"] != "night" or uid not in game["players"]:
        await callback.answer("Сейчас действие недоступно.", show_alert=True)
        return
    expected = {"attack": "occupant", "save": "doctor", "check": "police"}.get(action)
    if game["players"][uid].get("role") != expected or not game["players"][uid].get("alive"):
        await callback.answer("У вас нет такого действия.", show_alert=True)
        return
    if target not in game["players"] or not game["players"][target].get("alive") or target == uid:
        await callback.answer("Нельзя выбрать эту цель.", show_alert=True)
        return
    if action == "save" and game.get("last_doctor_save") == target:
        await callback.answer("Нельзя спасать одного игрока две ночи подряд.", show_alert=True)
        return
    game["night_actions"][action] = target
    if action == "save":
        game["last_doctor_save"] = target
    await save_game(game)
    await callback.answer("Действие принято.")
    await callback.message.edit_text("✅ Ваш выбор принят. Ожидайте окончания ночи.")

@router.callback_query(F.data.startswith("vote:"))
async def vote_callback(callback: CallbackQuery):
    _, code, target = callback.data.split(":")
    game = await get_game(code)
    uid = str(callback.from_user.id)
    if not game or game["phase"] != "voting" or uid not in game["players"] or not game["players"][uid].get("alive"):
        await callback.answer("Голосование недоступно.", show_alert=True)
        return
    if target not in game["players"] or not game["players"][target].get("alive"):
        await callback.answer("Этот игрок уже не участвует.", show_alert=True)
        return
    game["votes"][uid] = target
    await save_game(game)
    await callback.answer("Голос учтён.")
    await callback.message.edit_text("✅ Ваш голос принят.")

async def resolve_voting(bot, code):
    game = await get_game(code)
    if not game or game["status"] != "active" or game["phase"] != "voting":
        return
    counts = {}
    for target in game.get("votes", {}).values():
        counts[target] = counts.get(target, 0) + 1
    if not counts:
        result = "Никто не был исключён: голосов не поступило."
    else:
        max_votes = max(counts.values())
        leaders = [uid for uid, n in counts.items() if n == max_votes]
        if len(leaders) != 1:
            result = "Ничья. Никто не исключён."
        else:
            eliminated = leaders[0]
            p = game["players"][eliminated]
            p["alive"] = False
            result = f"По итогам голосования игру покидает <b>{p['name']}</b>."
    game["phase"] = "day"
    await save_game(game)
    await send_replacing(
        bot,
        game["chat_id"],
        "results",
        "🗳️ <b>ИТОГИ ГОЛОСОВАНИЯ</b>\n" + result,
        parse_mode="HTML"
    )
    winner = check_winner(game)
    if winner:
        await finish_game(bot, game, winner)
        return
    game["round"] += 1
    await save_game(game)
    await begin_night(bot, game)

async def finish_game(bot, game, winner):
    game["status"] = "finished"
    game["phase"] = "finished"
    await save_game(game)
    title = "🏙️ ПОБЕДА ГОРОЖАН!" if winner == "town" else "☠️ ПОБЕДА ОККУПАНТА!"
    lines = [title, "", "<b>Роли игроков:</b>"]
    for p in game["players"].values():
        lines.append(f"{'💀' if not p.get('alive') else '🟢'} {p['name']} — {ROLE_NAMES.get(p.get('role'), 'неизвестно')}")
    await bot.send_message(game["chat_id"], "\n".join(lines), parse_mode="HTML")

@router.message(Command("rules"))
async def rules_cmd(message: Message):
    await message.answer(RULES_TEXT, parse_mode="HTML")
