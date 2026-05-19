import os
import logging
import asyncio
from yt_dlp import YoutubeDL
from mutagen.mp3 import MP3
from mutagen.oggopus import OggOpus
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# إعدادات المراقبة وتتبع الأخطاء
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)

# تعديل أمني: يقرأ التوكن من إعدادات Railway (Variables) باسم BOT_TOKEN
# إذا كنت تجربه محلياً، يمكنك وضع التوكن مباشرة مكان الجملة بين علامتي التنصيص
BOT_TOKEN = os.environ.get("BOT_TOKEN", "5164311350:AAFmLD5sMsvFR9epBzQHbCcWxhyCukiwg5o")

# مجلد مؤقت لحفظ وتحويل الملفات الصوتية
DOWNLOAD_DIR = "temp_audio"
if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

# أمر البدء /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "🎶 مرحباً بك في بوت الموسيقى العربية المتصل بـ YouTube! 🎶\n\n"
        "أرسل اسم الأغنية أو الفنان الآن، وسأقوم بالبحث عنها في اليوتيوب "
        "وجلبها لك كبصمة صوتية فورية تفصيلية! 🎤"
    )

# دالة حساب مدة الملف الصوتي بالدقائق والثواني
def get_audio_duration(file_path):
    try:
        if file_path.endswith('.mp3'):
            audio = MP3(file_path)
            total_seconds = int(audio.info.length)
        else:
            audio = OggOpus(file_path)
            total_seconds = int(audio.info.length)
        
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        return f"{minutes}:{seconds:02d}"
    except Exception as e:
        logger.error(f"Error reading duration: {e}")
        return "غير محدد"

# المعالج الرئيسي للبحث والتحميل والإرسال من يوتيوب
async def handle_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.message.text.strip()
    
    # رسالة انتظار للمستخدم
    status_message = await update.message.reply_text(f"🔍 جاري البحث عن '{query}' في YouTube... يرجى الانتظار ⏳")

    out_template = os.path.join(DOWNLOAD_DIR, '%(id)s.%(ext)s')
    
    # إعدادات متقدمة للتحميل من يوتيوب وتجنب الحظر على السيرفرات
    ydl_opts = {
        'format': 'bestaudio/best',
        'default_search': 'ytsearch1',  # البحث في يوتيوب وجلب النتيجة الأولى
        'outtmpl': out_template,
        'noplaylist': True,
        'quiet': True,
        # حيلة لتجاوز حظر الـ IP في سيرفرات الاستضافة (تظاهر كمتصفح حقيقي)
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-us,en;q=0.5',
        },
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'opus',  # ترميز التليجرام الرسمي للبصمات الصوتية
            'preferredquality': '192',
        }],
    }

    loop = asyncio.get_event_loop()
    try:
        with YoutubeDL(ydl_opts) as ydl:
            # البحث وجلب معلومات المقطع وتنزيله
            info = await loop.run_in_executor(None, lambda: ydl.extract_info(query, download=True))
            
            if not info or 'entries' not in info or len(info['entries']) == 0:
                await status_message.edit_text("❌ عذراً، لم أجد نتائج في يوتيوب. تأكد من كتابة الاسم بشكل صحيح.")
                return
            
            video_data = info['entries'][0]
            file_id = video_data['id']
            expected_file_path = os.path.join(DOWNLOAD_DIR, f"{file_id}.opus")
            
            # استخراج تفاصيل الأغنية من يوتيوب
            title = video_data.get('title', 'أغنية غير معروفة')
            uploader = video_data.get('uploader', 'فنان غير معروف').replace(' - Topic', '')
            
            # حساب المدة الحقيقية من الملف المحمل
            duration_str = get_audio_duration(expected_file_path)

            await status_message.edit_text("⚡ جاري إرسال البصمة الصوتية الآن...")

            # تحضير النص المصاحب للبصمة
            caption_text = f"🎤 الفنان/القناة: {uploader}\n🎵 الأغنية: {title}\n⏱ المدة: {duration_str} دقائق"

            # إرسال الملف كبصمة صوتية
            with open(expected_file_path, 'rb') as voice_file:
                await update.message.reply_voice(
                    voice=voice_file,
                    caption=caption_text
                )
            
            # حذف رسالة الانتظار والملف المؤقت للحفاظ على مساحة السيرفر
            await status_message.delete()
            if os.path.exists(expected_file_path):
                os.remove(expected_file_path)

    except Exception as e:
        logger.error(f"حدث خطأ أثناء معالجة الطلب: {e}")
        await status_message.edit_text("❌ واجهت مشكلة في تحميل ومعالجة الصوت من يوتيوب.\nتأكد من تفعيل FFmpeg على السيرفر.")
        
        # تنظيف مجلد التحميل في حال حدوث خطأ مفاجئ
        try:
            if 'expected_file_path' in locals() and os.path.exists(expected_file_path):
                os.remove(expected_file_path)
        except:
            pass

def main() -> None:
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_search))
    
    print("🚀 البوت يعمل الآن بنجاح ومربوط باليوتيوب كلياً...")
    application.run_polling()

if __name__ == '__main__':
    main()
