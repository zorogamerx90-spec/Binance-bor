import os
import logging
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler
from binance.client import Client
from binance.exceptions import BinanceAPIException
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# ==========================================
# 🌐 سيرفر وهمي لتشغيل البوت مجاناً على Render
# ==========================================
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive!")

def run_health_check_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(('0.0.0.0', port), HealthCheckHandler)
    server.serve_forever()

# ==========================================
# ⚙️ المفاتيح والبيانات المحدثة
# ==========================================
TELEGRAM_BOT_TOKEN = "8716851908:AAGCJcReDs3YVeEVI6yksFfRvfJq0eroMeQ"
ALLOWED_CHAT_ID = 1744593779
BINANCE_API_KEY = "lu1gibvDJfvXAQqjSQTpJu0tSSzlHQkmpDipKfonc5TgmMvWmiomg7qHy44PRDQI"
BINANCE_SECRET_KEY = "3O6j7JH6wcC7llWOLmtGronUQgcCcBKIT3nXisdcwRj7ZdK8OY8L2UoJiaLWZ7fc"

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
client = Client(BINANCE_API_KEY, BINANCE_SECRET_KEY)

grid_active = False
grid_config = {}

def is_authorized(update: Update) -> bool:
    return update.effective_chat.id == ALLOWED_CHAT_ID

# ==========================================
# 📱 أوامر التليجرام
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update): return
    msg = (
        "🚀 **بوت تداول العقود الآجلة جاهز للعمل!**\n\n"
        "**الأوامر المتاحة:**\n"
        "🔹 `/balance` - عرض رصيد USDT المتاح\n"
        "🔹 `/status` - المراكز والصفقات المفتوحة\n"
        "🔹 `/start_grid SYMBOL LOWER UPPER GRIDS LEVERAGE QTY` - تشغيل الشبكة\n"
        "مثال: `/start_grid AKEUSDT 0.0038 0.0050 10 3 1000`\n"
        "🔹 `/stop_grid` - إيقاف الشبكة وإلغاء الطلبات\n"
        "🛑 `/close_all` - **زر الطوارئ** (إغلاق كل الصفقات فوراً)"
    )
    await update.message.reply_markdown(msg)

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update): return
    try:
        acc = client.futures_account()
        usdt = next(item for item in acc['assets'] if item['asset'] == 'USDT')
        msg = (
            f"💰 **رصيد محفظة العقود الآجلة:**\n"
            f"• الرصيد الكلي: `{float(usdt['walletBalance']):.2f}` USDT\n"
            f"• الرصيد المتاح: `{float(usdt['availableBalance']):.2f}` USDT\n"
            f"• أرباح/خسائر غير محققة: `{float(usdt['unrealizedProfit']):.2f}` USDT"
        )
        await update.message.reply_markdown(msg)
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {e}")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update): return
    try:
        positions = client.futures_position_information()
        active = [p for p in positions if float(p['positionAmt']) != 0]
        if not active:
            await update.message.reply_text("ℹ️ لا توجد مراكز مفتوحة حالياً.")
            return
        msg = "📊 **المراكز المفتوحة:**\n\n"
        for p in active:
            msg += (
                f"🔹 **{p['symbol']}** | الرافعة: {p['leverage']}x\n"
                f"• الحجم: `{p['positionAmt']}`\n"
                f"• سعر الدخول: `{float(p['entryPrice']):.5f}`\n"
                f"• الربح/الخسارة: `{float(p['unRealizedProfit']):.2f}` USDT\n\n"
            )
        await update.message.reply_markdown(msg)
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {e}")

async def start_grid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global grid_active, grid_config
    if not is_authorized(update): return
    try:
        args = context.args
        symbol = args[0].upper()
        lower_price = float(args[1])
        upper_price = float(args[2])
        grids_count = int(args[3])
        leverage = int(args[4])
        qty_per_grid = float(args[5])

        await update.message.reply_text(f"⏳ جاري إنشاء شبكة التداول لـ {symbol}...")

        try:
            client.futures_change_margin_type(symbol=symbol, marginType='ISOLATED')
        except BinanceAPIException:
            pass
            
        client.futures_change_leverage(symbol=symbol, leverage=leverage)

        step = (upper_price - lower_price) / grids_count
        current_price = float(client.futures_symbol_ticker(symbol=symbol)['price'])

        orders_created = 0
        for i in range(grids_count + 1):
            price = round(lower_price + (i * step), 5)
            if price < current_price:
                client.futures_create_order(symbol=symbol, side='BUY', type='LIMIT', timeInForce='GTC', quantity=qty_per_grid, price=price)
                orders_created += 1
            elif price > current_price:
                client.futures_create_order(symbol=symbol, side='SELL', type='LIMIT', timeInForce='GTC', quantity=qty_per_grid, price=price)
                orders_created += 1

        grid_active = True
        grid_config = {'symbol': symbol}
        await update.message.reply_markdown(
            f"✅ **تم تشغيل شبكة التداول بنجاح!**\n"
            f"• الزوج: `{symbol}`\n"
            f"• النطاق: `{lower_price}` - `{upper_price}`\n"
            f"• عدد الأوامر النشطة: `{orders_created}`\n"
            f"• الرافعة: `{leverage}x`"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ في الإدخال: {e}")

async def stop_grid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global grid_active
    if not is_authorized(update): return
    try:
        symbol = grid_config.get('symbol')
        if symbol:
            client.futures_cancel_all_open_orders(symbol=symbol)
            grid_active = False
            await update.message.reply_text(f"🛑 تم إلغاء كافة أوامر {symbol}.")
        else:
            await update.message.reply_text("ℹ️ لا توجد شبكة نشطة.")
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {e}")

async def close_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update): return
    try:
        positions = client.futures_position_information()
        for p in positions:
            symbol = p['symbol']
            client.futures_cancel_all_open_orders(symbol=symbol)
            amt = float(p['positionAmt'])
            if amt != 0:
                side = 'SELL' if amt > 0 else 'BUY'
                client.futures_create_order(symbol=symbol, side=side, type='MARKET', quantity=abs(amt), reduceOnly=True)
        global grid_active
        grid_active = False
        await update.message.reply_markdown("🚨 **تم تنفيذ زر الطوارئ!** تم إغلاق كافة الصفقات والطلبات.")
    except Exception as e:
        await update.message.reply_text(f"❌ خطأ: {e}")

if __name__ == '__main__':
    Thread(target=run_health_check_server, daemon=True).start()

    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("start_grid", start_grid))
    app.add_handler(CommandHandler("stop_grid", stop_grid))
    app.add_handler(CommandHandler("close_all", close_all))

    print("🤖 البوت يعمل ومستعد...")
    app.run_polling()
