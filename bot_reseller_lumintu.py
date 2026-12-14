
"""
BOT RESELLER - LUMINTU DIGITAL
Base: https://lumintudigital.id/docs

Endpoint yang sudah dikonfirmasi dari docs:
- GET  /api/v1/bots/{bot_key}/products         -> List Bot Products
- POST /api/v1/checkout                        -> Create Checkout
- GET  /api/v1/bots/{bot_key}/orders/{order_code} -> Customer Order Status
- GET  /api/v1/orders/{order_code}/public-status
- GET  /api/v1/orders/{order_code}/qris-image
- POST /api/v1/orders/{order_code}/qris-proof
- POST /api/v1/webhooks/qris/{bot_key}         -> Webhook QRIS
- POST /api/v1/webhooks/velianpay
- POST /api/v1/webhooks/autogopay/{bot_key}

Cara pakai:
1. pip install python-telegram-bot==20.7 httpx fastapi uvicorn
2. Isi BOT_KEY, TELEGRAM_TOKEN di bawah / .env
3. python bot_reseller.py
4. Jalankan webhook server: uvicorn bot_reseller:webhook_app --port 8000
   (untuk terima webhook pembayaran otomatis)
"""

import os, json, logging, asyncio
import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

# ============ CONFIG ============
BASE_URL = "https://lumintudigital.id"
BOT_KEY = os.getenv("BOT_KEY", "ISI_BOT_KEY_KAMU_DISINI")  # dari /dashboard
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "ISI_TOKEN_BOTFATHER_DISINI")
# Markup keuntungan kamu, contoh 20% = 1.2, 10% = 1.1, 0% = 1.0
MARKUP = float(os.getenv("MARKUP", "1.2"))
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))  # id telegram kamu

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("reseller")

# ============ API CLIENT ============
async def api_get(path):
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(f"{BASE_URL}{path}")
        logger.info(f"GET {path} -> {r.status_code} {r.text[:500]}")
        try:
            return r.status_code, r.json()
        except:
            return r.status_code, {"raw": r.text}

async def api_post(path, payload):
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(f"{BASE_URL}{path}", json=payload)
        logger.info(f"POST {path} -> {r.status_code} {r.text[:800]}")
        try:
            return r.status_code, r.json()
        except:
            return r.status_code, {"raw": r.text}

def get_field(data, *keys):
    """Ambil field secara fleksibel, karena nama field di docs bisa beda-beda."""
    if isinstance(data, dict):
        # kalau dibungkus data: {...}
        if "data" in data and isinstance(data["data"], (dict, list)):
            data = data["data"]
        if isinstance(data, dict):
            for k in keys:
                if k in data and data[k] is not None:
                    return data[k]
    return None

def parse_products(payload):
    """Normalisasi list produk apapun bentuk JSON-nya."""
    items = []
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        for k in ["products", "data", "items", "result"]:
            if isinstance(payload.get(k), list):
                items = payload[k]
                break
    out = []
    for p in items:
        if not isinstance(p, dict):
            continue
        out.append({
            "id": get_field(p, "id", "product_id", "code", "slug"),
            "name": get_field(p, "name", "title", "product_name", "label"),
            "price": get_field(p, "price", "sell_price", "amount", "harga"),
            "stock": get_field(p, "stock", "stok", "available"),
            "desc": get_field(p, "description", "desc", "detail", "deskripsi"),
            "raw": p
        })
    return out

def format_rupiah(n):
    try:
        return f"Rp {int(float(n)):,}".replace(",", ".")
    except:
        return str(n)

# ============ BOT HANDLERS ============
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍️ Lihat Katalog", callback_data="catalog")],
        [InlineKeyboardButton("📦 Cek Pesanan", callback_data="check_order")],
        [InlineKeyboardButton("💬 Bantuan", callback_data="help")],
    ]
    await update.message.reply_text(
        "👋 Selamat datang di Toko Digital!\n\n"
        "Produk digital otomatis 24 jam, bayar pakai QRIS.\n"
        "Pilih menu di bawah:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("⏳ Mengambil katalog...")
    status, payload = await api_get(f"/api/v1/bots/{BOT_KEY}/products")
    products = parse_products(payload)
    if not products:
        await query.edit_message_text(
            "❌ Katalog kosong / gagal ambil produk.\n\n"
            f"Status API: {status}\nRespon: {str(payload)[:1000]}\n\n"
            "Cek BOT_KEY kamu di /dashboard sudah benar belum."
        )
        return
    context.user_data["products"] = products
    keyboard = []
    for p in products[:20]:
        harga_jual = float(p["price"] or 0) * MARKUP
        keyboard.append([InlineKeyboardButton(
            f"{p['name']} - {format_rupiah(harga_jual)}",
            callback_data=f"buy:{p['id']}"
        )])
    await query.edit_message_text(
        "🛍️ *Katalog Produk*\nPilih produk yang mau dibeli:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def buy_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pid = query.data.split(":", 1)[1]
    products = context.user_data.get("products", [])
    prod = next((x for x in products if str(x["id"]) == str(pid)), None)
    if not prod:
        await query.edit_message_text("Produk tidak ditemukan, buka katalog lagi.")
        return
    context.user_data["selected"] = prod
    harga_jual = float(prod["price"] or 0) * MARKUP
    keyboard = [
        [InlineKeyboardButton("✅ Beli Sekarang - QRIS", callback_data=f"checkout:{pid}")],
        [InlineKeyboardButton("⬅️ Kembali", callback_data="catalog")],
    ]
    await query.edit_message_text(
        f"📦 *{prod['name']}*\n\n"
        f"{prod['desc'] or ''}\n\n"
        f"Harga: *{format_rupiah(harga_jual)}*\n"
        f"Stok: {prod['stock'] if prod['stock'] is not None else 'Tersedia'}\n\n"
        "Klik Beli untuk dapat QR QRIS.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    prod = context.user_data.get("selected")
    user = query.from_user
    await query.edit_message_text("⏳ Membuat pesanan + QRIS...")
    # Payload dibuat lengkap, server biasanya akan ignore field yang tidak dikenal
    payload = {
        "bot_key": BOT_KEY,
        "product_id": prod["id"],
        "product_code": prod["id"],
        "quantity": 1,
        "qty": 1,
        "customer_name": user.full_name,
        "customer_telegram_id": user.id,
        "telegram_id": user.id,
        "username": user.username,
        "payment_method": "qris",
        "channel": "telegram",
    }
    status, resp = await api_post("/api/v1/checkout", payload)
    # Ambil order_code & payment info secara fleksibel
    order_code = get_field(resp, "order_code", "code", "invoice_code", "order_id", "id")
    if isinstance(resp, dict) and isinstance(resp.get("data"), dict):
        order_code = order_code or get_field(resp["data"], "order_code", "code", "order_id", "id")
    qris_url = get_field(resp, "qris_image", "qris_url", "qris_image_url", "payment_url", "qr_url", "qr_code_url")
    total = get_field(resp, "total", "total_price", "amount", "grand_total")
    if not order_code:
        await query.message.reply_text(
            f"❌ Gagal checkout.\nStatus: {status}\nRespon server:\n```{str(resp)[:2000]}```\n\n"
            "Copy respon ini dan kirim ke saya, saya sesuaikan field-nya.",
            parse_mode="Markdown"
        )
        return
    context.user_data["last_order"] = order_code
    text = (
        f"🧾 *Pesanan Dibuat!*\n\n"
        f"Order: `{order_code}`\n"
        f"Produk: {prod['name']}\n"
        f"Total: {format_rupiah(total) if total else '-'}\n\n"
        "Silakan scan QRIS di bawah / buka link bayar.\n"
        "Setelah bayar, klik tombol Cek Status."
    )
    keyboard = [[InlineKeyboardButton("🔄 Cek Status Pembayaran", callback_data=f"status:{order_code}")]]
    if qris_url and isinstance(qris_url, str) and qris_url.startswith("http"):
        try:
            await query.message.reply_photo(photo=qris_url, caption=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        except:
            await query.message.reply_text(text + f"\n\nQR: {qris_url}", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        # Coba ambil gambar QR dari endpoint khusus
        status2, img_resp = await api_get(f"/api/v1/orders/{order_code}/qris-image")
        img_url = get_field(img_resp, "url", "image", "qris_image", "qris_url") if isinstance(img_resp, dict) else None
        if img_url and isinstance(img_url, str) and img_url.startswith("http"):
            await query.message.reply_photo(photo=img_url, caption=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        else:
            await query.message.reply_text(text + f"\n\nQR: {qris_url or img_url or 'cek di panel'}", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def check_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    order_code = query.data.split(":", 1)[1]
    status, resp = await api_get(f"/api/v1/bots/{BOT_KEY}/orders/{order_code}")
    status_text = get_field(resp, "status", "payment_status", "order_status")
    if isinstance(resp, dict) and isinstance(resp.get("data"), dict):
        status_text = status_text or get_field(resp["data"], "status", "payment_status")
    await query.message.reply_text(
        f"📦 Order `{order_code}`\nStatus: *{status_text or resp}*\n\n"
        f"Detail: {str(resp)[:1000]}",
        parse_mode="Markdown"
    )

# ============ WEBHOOK SERVER (FastAPI) untuk pembayaran otomatis ============
try:
    from fastapi import FastAPI, Request
    webhook_app = FastAPI(title="Reseller Webhook")
    @webhook_app.post("/webhooks/qris/{bot_key}")
    @webhook_app.post("/webhooks/velianpay")
    @webhook_app.post("/webhooks/autogopay/{bot_key}")
    @webhook_app.post("/webhooks/payment")
    async def handle_webhook(request: Request):
        body = await request.json()
        logger.info(f"WEBHOOK MASUK: {body}")
        # TODO: kirim notif ke user via telegram bot api di sini
        # order_code = body.get("order_code") ...
        return {"ok": True, "received": body}
except Exception as e:
    webhook_app = None
    logger.warning(f"FastAPI tidak tersedia: {e}")

def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(show_catalog, pattern="^catalog$"))
    app.add_handler(CallbackQueryHandler(buy_product, pattern="^buy:"))
    app.add_handler(CallbackQueryHandler(checkout, pattern="^checkout:"))
    app.add_handler(CallbackQueryHandler(check_status, pattern="^status:"))
    print("Bot reseller jalan... /start untuk test")
    app.run_polling()

if __name__ == "__main__":
    main()
