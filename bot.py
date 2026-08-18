import asyncio, logging
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from config import BOT_TOKEN, ADMIN_ID
from database import DB

logging.basicConfig(level=logging.INFO)
bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
db = DB()

def is_admin(uid): return uid == ADMIN_ID

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Create Giveaway", callback_data="create")],
        [InlineKeyboardButton(text="📢 Manage Channels", callback_data="channels")],
        [InlineKeyboardButton(text="📣 Broadcast", callback_data="broadcast")],
        [InlineKeyboardButton(text="📊 Statistics", callback_data="stats")]
    ])

async def register(m):
    u=m.from_user
    db.add_user(u.id,u.username,u.first_name)

def parse_start(text):
    gid=ref=None
    parts=text.split(maxsplit=1)
    if len(parts)<2: return None,None
    token=parts[1]
    if not token.startswith("gw_"): return None,None
    p=token[3:].split("_ref_")
    if p[0].isdigit(): gid=int(p[0])
    if len(p)>1 and p[1].isdigit(): ref=int(p[1])
    return gid,ref

async def channels_ok(uid):
    for row in db.channels():
        try:
            member=await bot.get_chat_member(row["username"],uid)
            if member.status in ("left","kicked"): return False
        except Exception:
            return False
    return True

def channel_keyboard(gid):
    rows=[]
    chans=db.channels()
    for i in range(0,len(chans),2):
        pair=chans[i:i+2]
        rows.append([InlineKeyboardButton(text=x["button_name"],url=x["join_url"]) for x in pair])
    rows.append([InlineKeyboardButton(text="✅ Verify Channels",callback_data=f"verify:{gid}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def show_giveaway(m,gid,ref=None):
    g=db.get_giveaway(gid)
    if not g: return
    me=await bot.get_me()
    link=f"https://t.me/{me.username}?start=gw_{gid}_ref_{m.from_user.id}"
    text=f"🎁 <b>{g['name']}</b>\n\n🎁 Prize: <b>{g['prize']}</b>\n📝 {g['description']}\n🏆 Winners: {g['winners']}\n👥 Participants: {db.participants_count(gid)}"
    if db.channels():
        text += "\n\n📢 <b>Join all required channels, then verify.</b>"
        await m.answer(text,reply_markup=channel_keyboard(gid))
    else:
        await m.answer(text,reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎁 JOIN GIVEAWAY",callback_data=f"join:{gid}")]
        ]))

@dp.message(CommandStart())
async def start(m):
    await register(m)
    gid,ref=parse_start(m.text)
    if not gid:
        return await m.answer("🎁 <b>Giveaway Bot</b>\nOpen a giveaway link to participate.")
    g=db.get_giveaway(gid)
    if not g or g["status"]!="active":
        return await m.answer("❌ This giveaway is no longer active.")
    db.set_pending(m.from_user.id,gid,ref)
    if not await channels_ok(m.from_user.id):
        return await show_giveaway(m,gid,ref)
    await show_join_button(m,gid)

async def show_join_button(m,gid):
    await m.answer("✅ All required channels verified.\n\nNow tap <b>JOIN GIVEAWAY</b> to confirm your entry.",
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                       [InlineKeyboardButton(text="🎁 JOIN GIVEAWAY",callback_data=f"join:{gid}")]
                   ]))

@dp.callback_query(F.data.startswith("verify:"))
async def verify(c):
    gid=int(c.data.split(":")[1])
    if not await channels_ok(c.from_user.id):
        return await c.answer("❌ Join all required channels first.",show_alert=True)
    pending=db.pending(c.from_user.id,gid)
    ref=pending["referrer_id"] if pending else None
    await c.answer("✅ Channels verified!")
    try: await c.message.delete()
    except: pass
    await c.message.answer("✅ All required channels verified.\n\nTap <b>JOIN GIVEAWAY</b> to confirm your entry.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎁 JOIN GIVEAWAY",callback_data=f"join:{gid}")]
        ]))

@dp.callback_query(F.data.startswith("join:"))
async def join(c):
    gid=int(c.data.split(":")[1])
    if not await channels_ok(c.from_user.id):
        return await c.answer("❌ Verify all required channels first.",show_alert=True)
    pending=db.pending(c.from_user.id,gid)
    ref=pending["referrer_id"] if pending else None
    result=db.join(gid,c.from_user.id,ref,c.from_user.username,c.from_user.first_name)
    if not result["joined"]:
        return await c.answer("ℹ️ You are already in this giveaway.",show_alert=True)
    if result["referral_added"] and ref:
        new_name=c.from_user.username or c.from_user.first_name or str(c.from_user.id)
        await bot.send_message(ref,
            f"🎉 <b>Referral Added!</b>\n\n👤 {new_name} joined your giveaway.\n🎁 {result['giveaway_name']}\n➕ <b>+1 Referral</b>\n🏆 Your total referrals: <b>{result['referral_count']}</b>")
        await c.message.answer(
            f"🎉 <b>Referral Added!</b>\n\n"
            f"🎁 You successfully joined <b>{result['giveaway_name']}</b>.\n"
            f"👤 Referred by: <b>{result['referrer_name'] or ref}</b>\n"
            f"✅ Your giveaway entry is confirmed!")
    else:
        await c.message.answer(f"🎉 <b>You're entered!</b>\n\n🎁 {result['giveaway_name']}\n👥 Participants: {db.participants_count(gid)}")
    db.clear_pending(c.from_user.id,gid)
    me=await bot.get_me()
    link=f"https://t.me/{me.username}?start=gw_{gid}_ref_{c.from_user.id}"
    await c.message.answer(f"🔗 <b>Your referral link:</b>\n{link}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏆 Leaderboard",callback_data=f"lb:{gid}")]
        ]))
    await c.answer("Entry confirmed!")

@dp.callback_query(F.data.startswith("lb:"))
async def leaderboard(c):
    gid=int(c.data.split(":")[1])
    rows=db.leaderboard(gid,10)
    text="🏆 <b>Referral Leaderboard</b>\n\n"
    text += "\n".join(f"{i}. {r['name'] or r['user_id']} — <b>{r['c']}</b>" for i,r in enumerate(rows,1)) or "No referrals yet."
    await c.message.answer(text)
    await c.answer()

@dp.message(Command("admin"))
async def admin(m):
    if is_admin(m.from_user.id): await m.answer("👑 <b>Admin Panel</b>",reply_markup=admin_kb())

@dp.callback_query(F.data=="channels")
async def channels(c):
    if not is_admin(c.from_user.id): return await c.answer("Admin only",show_alert=True)
    rows=[[InlineKeyboardButton(text="➕ Add Channel",callback_data="add_channel")]]
    for x in db.channels():
        rows.append([InlineKeyboardButton(text=f"🗑 {x['button_name']}",callback_data=f"remove:{x['id']}")])
    rows.append([InlineKeyboardButton(text="⬅️ Back",callback_data="back")])
    await c.message.edit_text("📢 <b>Mandatory Channels</b>\n\nEach channel has a custom button name.",reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await c.answer()

@dp.callback_query(F.data=="add_channel")
async def add_channel(c):
    if not is_admin(c.from_user.id): return
    db.state(c.from_user.id,"channel_username",{})
    await c.message.answer("📢 Send channel username, e.g. <code>@MyChannel</code>")
    await c.answer()

@dp.callback_query(F.data.startswith("remove:"))
async def remove(c):
    if not is_admin(c.from_user.id): return
    db.remove_channel(int(c.data.split(":")[1]))
    await c.answer("Channel removed.")
    await channels(c)

@dp.callback_query(F.data=="broadcast")
async def broadcast(c):
    if not is_admin(c.from_user.id): return await c.answer("Admin only",show_alert=True)
    db.state(c.from_user.id,"broadcast",{})
    await c.message.answer("📣 Send text/photo/video/document to broadcast to all registered users.")
    await c.answer()

@dp.callback_query(F.data=="stats")
async def stats(c):
    if not is_admin(c.from_user.id): return
    u,g,p,r=db.stats()
    await c.message.edit_text(f"📊 <b>Statistics</b>\n\nUsers: {u}\nGiveaways: {g}\nParticipants: {p}\nReferrals: {r}",reply_markup=admin_kb())
    await c.answer()

@dp.callback_query(F.data=="back")
async def back(c):
    if is_admin(c.from_user.id):
        await c.message.edit_text("👑 <b>Admin Panel</b>",reply_markup=admin_kb())
    await c.answer()

@dp.callback_query(F.data=="create")
async def create(c):
    if not is_admin(c.from_user.id): return
    db.state(c.from_user.id,"g_name",{})
    await c.message.answer("🎁 Giveaway name?")
    await c.answer()

@dp.message()
async def admin_input(m):
    if not is_admin(m.from_user.id): return
    st=db.get_state(m.from_user.id)
    if not st: return
    val=m.text or ""
    if st=="channel_username":
        if not val.startswith("@"): return await m.answer("Use @ChannelUsername.")
        db.state(m.from_user.id,"channel_button",{"username":val})
        return await m.answer("🏷️ Send the button name users should see (e.g. 🔥 Join Official Channel).")
    if st=="channel_button":
        d=db.get_state_data(m.from_user.id)
        db.add_channel(d["username"],val.strip())
        db.clear_state(m.from_user.id)
        return await m.answer("✅ Channel added.",reply_markup=admin_kb())
    if st=="broadcast":
        db.clear_state(m.from_user.id)
        users=db.users(); sent=failed=0
        status=await m.answer(f"📣 Broadcasting to {len(users)} users...")
        for uid in users:
            try:
                await bot.copy_message(uid,m.chat.id,m.message_id); sent+=1
            except: failed+=1
            await asyncio.sleep(0.06)
        return await status.edit_text(f"📣 <b>Broadcast complete</b>\n\n✅ Sent: {sent}\n❌ Failed: {failed}\n👥 Total: {len(users)}",reply_markup=admin_kb())
    d=db.get_state_data(m.from_user.id)
    if st=="g_name":
        d["name"]=val; db.state(m.from_user.id,"g_prize",d); return await m.answer("🎁 Prize?")
    if st=="g_prize":
        d["prize"]=val; db.state(m.from_user.id,"g_desc",d); return await m.answer("📝 Description?")
    if st=="g_desc":
        d["description"]=val; db.state(m.from_user.id,"g_winners",d); return await m.answer("🏆 Number of winners?")
    if st=="g_winners":
        try: d["winners"]=int(val); assert d["winners"]>0
        except: return await m.answer("Enter a positive number.")
        db.state(m.from_user.id,"g_duration",d); return await m.answer("⏰ Duration in minutes?")
    if st=="g_duration":
        try: mins=int(val); assert mins>0
        except: return await m.answer("Enter a positive number.")
        gid=db.create_giveaway(d["name"],d["prize"],d["description"],d["winners"],mins)
        db.clear_state(m.from_user.id); me=await bot.get_me()
        return await m.answer(f"✅ <b>Giveaway created!</b>\n\n🎁 {d['name']}\n🏆 Winners: {d['winners']}\n⏰ {mins} minutes\n🔗 https://t.me/{me.username}?start=gw_{gid}",reply_markup=admin_kb())

async def worker():
    while True:
        for g in db.expired():
            winners=db.pick_winners(g["id"],g["winners"]); db.finish(g["id"])
            text=f"🎉 <b>{g['name']} ended!</b>\n\n🏆 Winners:\n"+("\n".join(f"• <a href='tg://user?id={u}'>{u}</a>" for u in winners) or "No participants.")
            for uid in winners:
                try: await bot.send_message(uid,f"🎉 Congratulations! You won <b>{g['prize']}</b> in {g['name']}!")
                except: pass
            try: await bot.send_message(ADMIN_ID,text)
            except: pass
        await asyncio.sleep(10)

async def main():
    asyncio.create_task(worker())
    await dp.start_polling(bot)

if __name__=="__main__": asyncio.run(main())
