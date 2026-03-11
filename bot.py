import os
import logging
import tempfile
import subprocess
from io import BytesIO
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# =============================================
# SOZLAMALAR
# =============================================
TOKEN = os.environ.get("TOKEN")
LOGO_PATH = "logo.png"
LOGO_SCALE_HORIZONTAL = 0.12   # Gorizontal video uchun logo kattaligi
LOGO_SCALE_VERTICAL = 0.20     # Vertikal video uchun logo kattaligi
LOGO_POSITION = "bottom-left"  # bottom-left | bottom-right | top-left | top-right
LOGO_MARGIN = 15               # Chekkadan masofa (pixel)
LOGO_OPACITY = 0.90            # Shaffoflik: 0.0 - 1.0
# =============================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# HTTP server (Render uchun)
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot ishlayapti!")
    def log_message(self, *args):
        pass

def run_server():
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


def get_video_dimensions(video_path):
    """Video o'lchamini aniqlaydi."""
    result = subprocess.run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0",
        video_path
    ], capture_output=True, text=True)
    w, h = map(int, result.stdout.strip().split(","))
    return w, h


def add_logo_to_video(video_path: str, output_path: str):
    """Videoga logo qo'shadi."""
    width, height = get_video_dimensions(video_path)
    is_horizontal = width >= height

    # Logo kattaligini hisoblash
    scale = LOGO_SCALE_HORIZONTAL if is_horizontal else LOGO_SCALE_VERTICAL
    logo_w = int(width * scale)

    # Logo joylashuvini hisoblash
    m = LOGO_MARGIN
    positions = {
        "bottom-left":  f"{m}:H-h-{m}",
        "bottom-right": f"W-w-{m}:H-h-{m}",
        "top-left":     f"{m}:{m}",
        "top-right":    f"W-w-{m}:{m}",
    }
    pos = positions.get(LOGO_POSITION, positions["bottom-left"])

    # FFmpeg buyrug'i
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", LOGO_PATH,
        "-filter_complex",
        f"[1:v]scale={logo_w}:-1,format=rgba,colorchannelmixer=aa={LOGO_OPACITY}[logo];"
        f"[0:v][logo]overlay={pos}",
        "-codec:a", "copy",
        "-preset", "fast",
        output_path
    ]
    subprocess.run(cmd, check=True, capture_output=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salom! 👋\n\n"
        "Menga video yuboring — men unga avtomatik logo qo'shib qaytaraman. 🎬✅\n\n"
        "Gorizontal yoki vertikal — farqi yo'q, o'zim aniqlayman!"
    )


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Video qabul qiladi va logo qo'shib qaytaradi."""
    await update.message.reply_text("⏳ Video qayta ishlanmoqda... biroz kuting.")

    input_file = None
    output_file = None

    try:
        # Videoni yuklab olish
        video = update.message.video or update.message.document
        file = await video.get_file()

        # Vaqtinchalik fayllar
        input_file = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        output_file = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        input_file.close()
        output_file.close()

        await file.download_to_drive(input_file.name)

        # Logo qo'shish
        add_logo_to_video(input_file.name, output_file.name)

        # Natijani yuborish
        with open(output_file.name, "rb") as f:
            await update.message.reply_video(
                video=f,
                caption="✅ Tayyor! Logo qo'shildi."
            )

    except FileNotFoundError:
        await update.message.reply_text("❌ Xato: logo.png fayli topilmadi!")
    except subprocess.CalledProcessError as e:
        logging.error(f"FFmpeg xato: {e.stderr.decode()}")
        await update.message.reply_text("❌ Video qayta ishlashda xatolik yuz berdi.")
    except Exception as e:
        logging.error(f"Xato: {e}")
        await update.message.reply_text("❌ Xatolik yuz berdi.")
    finally:
        # Vaqtinchalik fayllarni o'chirish
        if input_file and os.path.exists(input_file.name):
            os.unlink(input_file.name)
        if output_file and os.path.exists(output_file.name):
            os.unlink(output_file.name)


def main():
    Thread(target=run_server, daemon=True).start()

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VIDEO, handle_video))
    app.add_handler(MessageHandler(filters.Document.VIDEO, handle_video))

    print("✅ Video bot ishlamoqda...")
    app.run_polling()


if __name__ == "__main__":
    main()
