# Українська ніч 🇺🇦 — Telegram game bot

Starter MVP for a serious social-deduction game for 5–12 players.

## Features in this starter
- Private lobby creation and join-by-code
- Random secret role assignment
- One Occupant, one Police Officer, one Doctor; remaining players are Civilians
- Night actions in private chats
- Doctor can save one target; cannot save the same target on consecutive nights
- Police gets a private result
- Day discussion and voting
- Tie = no elimination
- Win checks and basic game state persistence in SQLite
- Restart recovery for stored lobbies/games (active phase timers are restarted conservatively)

## Setup
1. Install Python 3.11+.
2. Create a bot with Telegram's @BotFather and copy its token.
3. Copy `.env.example` to `.env`, then paste the token.
4. Install dependencies: `pip install -r requirements.txt`
5. Run: `python main.py`

## How to play
- Add the bot to a group and send `/newgame`.
- Players press Join in the bot's private chat (or use `/join CODE` in the group).
- The creator starts the game with `/startgame` once 5–12 players have joined.
- Players must have opened a private chat with the bot before the bot can DM them.
- Night actions are sent by the bot in private messages.
- The group chat is used for phase announcements and voting.

## Important
This is a working foundation, not a production deployment. Before public release:
- Add PostgreSQL, migrations, structured logging and monitoring.
- Add admin tools, anti-spam/rate limits, and robust recovery of in-flight actions.
- Configure a persistent server and keep the bot process running.
- Test with several Telegram accounts in a private group.

The bot does not send real alerts or represent real-world emergency information. All events are fictional game narration.
