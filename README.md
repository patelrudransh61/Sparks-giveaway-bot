# Giveaway Bot v2

Features:
- Admin-only giveaway creation
- Unique giveaway links
- Admin-managed mandatory channels
- Custom channel button names
- Two-column channel buttons
- Verify channels -> JOIN GIVEAWAY flow
- Referral is stored through verification and counted only after JOIN GIVEAWAY
- Referrer gets +1 notification
- Referred user gets referral-added confirmation
- Referral leaderboard
- Duplicate/self-referral protection
- Automatic random winner selection
- Broadcast text/photo/video/document
- SQLite database

## Variables
BOT_TOKEN = Telegram BotFather token
ADMIN_ID = numeric Telegram user ID

## Run
pip install -r requirements.txt
python bot.py

The bot must have appropriate access/permissions to check membership in required channels.
