import os
import json
import random
import logging
import datetime
import pytz
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from hijridate import Hijri, Gregorian

from config import (
    BOT_TOKEN, TARGET_CHATS, 
    TIME_DHIKR, TIME_DUA, TIME_HADITH,
    TIME_FRIDAY_REMINDER_EVE, TIME_FRIDAY_REMINDER_MORN,
    TIME_FASTING_REMINDER
)

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# توقيت السعودية
SAUDI_TZ = pytz.timezone('Asia/Riyadh')

# تحميل قاعدة البيانات
def load_data():
    try:
        with open('data.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error loading data: {e}")
        return {"athkar": [], "duas": [], "hadiths_bukhari": []}

db = load_data()

# ================= الوظائف المجدولة اليومية =================

async def send_dhikr(context: ContextTypes.DEFAULT_TYPE):
    if not db["athkar"]: return
    dhikr = random.choice(db["athkar"])
    message = f"📿 **ذكر اليوم:**\n\n{dhikr}"
    await broadcast_message(context, message)

async def send_dua(context: ContextTypes.DEFAULT_TYPE):
    if not db["duas"]: return
    dua = random.choice(db["duas"])
    message = f"🤲 **دعاء اليوم:**\n\n{dua}"
    await broadcast_message(context, message)

async def send_hadith(context: ContextTypes.DEFAULT_TYPE):
    if not db["hadiths_bukhari"]: return
    item = random.choice(db["hadiths_bukhari"])
    message = f"📜 **حديث اليوم:**\n\n{item['text']}\n\n📚 المصدر: {item['source']}\n💡 {item['explanation']}"
    await broadcast_message(context, message)

# ================= التذكيرات (أيام فضيلة وصيام) =================

async def check_fasting_reminders(context: ContextTypes.DEFAULT_TYPE):
    """يشتغل كل يوم بالليل عشان يشوف إذا بكرة فيه صيام (إثنين، خميس، أيام بيض)"""
    # التاريخ الحالي في السعودية
    now = datetime.datetime.now(SAUDI_TZ)
    # تاريخ الغد
    tomorrow = now + datetime.timedelta(days=1)
    
    # 1. صيام الإثنين والخميس
    # weekday(): 0=الاثنين، 1=الثلاثاء، 2=الأربعاء، 3=الخميس ... 6=الأحد
    tomorrow_weekday = tomorrow.weekday()
    
    # 2. التاريخ الهجري للغد
    hijri_tomorrow = Gregorian.fromdate(tomorrow.date()).to_hijri()
    
    reminders = []
    
    if tomorrow_weekday == 0:
        reminders.append("يوم الإثنين")
    elif tomorrow_weekday == 3:
        reminders.append("يوم الخميس")
        
    if hijri_tomorrow.day in [13, 14, 15]:
        reminders.append(f"من الأيام البيض ({hijri_tomorrow.day} {hijri_tomorrow.month_name()})")
        
    # عاشوراء، عرفة، إلخ (أمثلة)
    if hijri_tomorrow.month == 1 and hijri_tomorrow.day == 10:
        reminders.append("يوم عاشوراء")
    if hijri_tomorrow.month == 12 and hijri_tomorrow.day == 9:
        reminders.append("يوم عرفة")
        
    if reminders:
        reasons = " و".join(reminders)
        message = f"🌙 **تذكير بصيام غدٍ**\n\nغداً {reasons}، لا تفوت أجر الصيام، وذكّر به غيرك."
        await broadcast_message(context, message)

async def friday_reminder_eve(context: ContextTypes.DEFAULT_TYPE):
    message = "✨ **ليلة الجمعة:**\n\nلا تنسوا الإكثار من الصلاة على النبي ﷺ وقراءة سورة الكهف."
    await broadcast_message(context, message)

async def friday_reminder_morn(context: ContextTypes.DEFAULT_TYPE):
    message = "🕌 **يوم الجمعة:**\n\nفيه ساعة استجابة، وسنة التبكير للمسجد، وقراءة سورة الكهف."
    await broadcast_message(context, message)

# ================= دالة النشر في القروبات =================

async def broadcast_message(context: ContextTypes.DEFAULT_TYPE, text: str):
    # إرسال للقروبات المحددة في الإعدادات
    for chat_id in TARGET_CHATS:
        try:
            await context.bot.send_message(chat_id=chat_id, text=text, parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Failed to send to {chat_id}: {e}")
            
    # إرسال للقروبات المسجلة ديناميكياً (نحتفظ بها في jobs data)
    dynamic_chats = context.job_queue.scheduler.bot_data.get('dynamic_chats', set())
    for chat_id in dynamic_chats:
        if str(chat_id) not in TARGET_CHATS:
            try:
                await context.bot.send_message(chat_id=chat_id, text=text, parse_mode='Markdown')
            except Exception as e:
                logger.error(f"Failed to send to dynamic chat {chat_id}: {e}")

# ================= الأوامر =================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    
    # تسجيل القروب تلقائياً عند إضافة البوت أو كتابة /start
    if 'dynamic_chats' not in context.bot_data:
        context.bot_data['dynamic_chats'] = set()
    
    context.bot_data['dynamic_chats'].add(chat_id)
    
    msg = (
        "🕌 **تم تفعيل الرفيق الإسلامي!**\n\n"
        "سأقوم بإرسال:\n"
        "- ذكر يومي الصباح.\n"
        "- دعاء جامع الظهر.\n"
        "- حديث من صحيح البخاري المساء.\n"
        "- تذكيرات بالصيام ويوم الجمعة.\n\n"
        "لا تنسوني من صالح دعائكم."
    )
    await update.message.reply_text(msg, parse_mode='Markdown')

# ================= الإعداد والتشغيل =================

def parse_time(time_str: str) -> datetime.time:
    hour, minute = map(int, time_str.split(':'))
    return datetime.time(hour=hour, minute=minute, tzinfo=SAUDI_TZ)

def main():
    if BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN":
        logger.error("Please set your BOT_TOKEN in config.py")
        return

    app = Application.builder().token(BOT_TOKEN).build()
    
    # حفظ dynamic_chats في الـ bot_data
    app.bot_data['dynamic_chats'] = set()

    # Commands
    app.add_handler(CommandHandler("start", start_command))

    # JobQueue Setup
    jq = app.job_queue
    
    # 1. الرسائل اليومية
    jq.run_daily(send_dhikr, time=parse_time(TIME_DHIKR), name="daily_dhikr")
    jq.run_daily(send_dua, time=parse_time(TIME_DUA), name="daily_dua")
    jq.run_daily(send_hadith, time=parse_time(TIME_HADITH), name="daily_hadith")
    
    # 2. تذكير الصيام (كل يوم مساءً يتحقق من غداً)
    jq.run_daily(check_fasting_reminders, time=parse_time(TIME_FASTING_REMINDER), name="fasting_check")
    
    # 3. تذكيرات الجمعة (أيام الأسبوع في بايثون: 0=الاثنين، 3=الخميس، 4=الجمعة)
    jq.run_daily(friday_reminder_eve, time=parse_time(TIME_FRIDAY_REMINDER_EVE), days=(3,), name="friday_eve")
    jq.run_daily(friday_reminder_morn, time=parse_time(TIME_FRIDAY_REMINDER_MORN), days=(4,), name="friday_morn")

    logger.info("Bot started and schedules are set.")
    app.run_polling()

if __name__ == '__main__':
    main()
