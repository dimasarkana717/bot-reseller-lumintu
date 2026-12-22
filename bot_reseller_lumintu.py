import os
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
API_KEY = os.getenv("BOT_KEY") or os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://lumintudigital.id").rstrip("/")

def get_products():
    url = f"{BASE_URL}/api/v1/admin/products"
    headers = {"X-API-Key": API_KEY, "Accept": "application/json"}
    r = requests.get(url, headers=headers, timeout=20)
    print(f"GET {url} -> {r.status_code}", flush=True)
    print(f"Respon: {r.text[:1000]}", flush=True)
    if r.status_code != 200:
        return None, r.status_code, r.text[:500]
    data = r.json()
    if isinstance(data, dict):
        products = data.get("data") or data.get("products") or data.get("items") or []
    else:
        products = data
    return products, r.status_code, ""

def format_price(v):
    try:
        return f"Rp{int(float(v)):,}".replace(",", ".")
    except:
        return str(v) if v is not None else "-"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[InlineKeyboardButton("🛍️ Lihat Katalog", callback_data="katalog")]]
    text = "Halo! Selamat datang di toko kami.\n\nKlik tombol di bawah untuk lihat katalog produk."
    if update.message:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def katalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("⏳ Mengambil katalog...")
    try:
        products, status, err = get_products()
    except Exception as e:
        await query.edit_message_text(f"❌ Gagal ambil produk.\n\nError: {e}")
        return
    if products is None:
        await query.edit_message_text(f"❌ Katalog kosong / gagal ambil produk.\n\nStatus API: {status}\nRespon: {err}\n\nCek BOT_KEY kamu di Railway sudah benar belum.")
        return
    if not products:
        await query.edit_message_text(f"❌ Katalog kosong / gagal ambil produk.\n\nStatus API: {status}\nRespon: []\n\nCek BOT_KEY kamu sudah benar belum.")
        return
    lines = ["🛍️ *KATALOG PRODUK*\n"]
    keyboard = []
    for i, p in enumerate(products[:30], 1):
        if not isinstance(p, dict):
            continue
        name = p.get("name") or p.get("title") or p.get("product_name") or f"Produk {i}"
        price = p.get("price") or p.get("harga") or p.get("sell_price") or p.get("price_sell")
        stock = p.get("stock", p.get("stok", p.get("stock_count", "-")))
        lines.append(f"{i}. *{name}*\n   Harga: {format_price(price)} | Stok: {stock}")
        pid = p.get("id") or p.get("product_id") or i
        keyboard.append([InlineKeyboardButton(f"{i}. {name} - {format_price(price)}", callback_data=f"produk_{pid}")])
    keyboard.append([InlineKeyboardButton("⬅️ Kembali", callback_data="start")])
    await query.edit_message_text("\n".join(lines), parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

async def produk_detail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pid = query.data.replace("produk_", "")
    products, status, err = get_products()
    found = None
    if products:
        for p in products:
            if isinstance(p, dict) and str(p.get("id") or p.get("product_id")) == str(pid):
                found = p
                break
    if not found:
        await query.edit_message_text("Produk tidak ditemukan.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Katalog", callback_data="katalog")]]))
        return
    name = found.get("name") or found.get("title") or "Produk"
    price = found.get("price") or found.get("harga") or found.get("sell_price")
    stock = found.get("stock", found.get("stok", "-"))
    desc = found.get("description") or found.get("deskripsi") or "-"
    text = f"*{name}*\n\nHarga: {format_price(price)}\nStok: {stock}\n\n{desc}"
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Katalog", callback_data="katalog")]]))

def main():
    if not TELEGRAM_TOKEN:
        raise SystemExit("TELEGRAM_TOKEN kosong. Isi di Railway Variables.")
    if not API_KEY:
        raise SystemExit("BOT_KEY / API_KEY kosong. Isi di Railway Variables pakai key baru dari bot Estoredigital.")
    print("Bot reseller jalan...", flush=True)
    print(f"BASE_URL={BASE_URL} endpoint=/api/v1/admin/products", flush=True)
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(start, pattern="^start$"))
    app.add_handler(CallbackQueryHandler(katalog, pattern="^katalog$"))
    app.add_handler(CallbackQueryHandler(produk_detail, pattern="^produk_"))
    app.run_polling()

if __name__ == "__main__":
    main()
