import os
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
API_KEY = os.getenv("BOT_KEY") or os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://lumintudigital.id").rstrip("/")

OPENAPI_CANDIDATES = ["/openapi.json","/api/openapi.json","/api/v1/openapi.json","/docs/openapi.json","/api/docs/openapi.json"]
def get_products():
    lines=[]
    for ep in OPENAPI_CANDIDATES:
        try:
            r=requests.get(f"{BASE_URL}{ep}",timeout=15)
        except Exception as e:
            lines.append(f"ERROR {ep} {e}"); continue
        print(f"OPENAPI {ep} -> {r.status_code} {r.text[:200]}",flush=True)
        lines.append(f"{r.status_code} {ep}")
        if r.status_code==200:
            try: spec=r.json()
            except: continue
            paths=spec.get("paths",{})
            if not paths: continue
            all_paths=[]
            for path,methods in sorted(paths.items()):
                for method in methods.keys():
                    if method.lower() in ("get","post","put","patch","delete"):
                        all_paths.append(f"{method.upper()} {path}")
            print("\n".join(all_paths),flush=True)
            non_admin=[p for p in all_paths if "/admin/" not in p and not p.endswith("/admin") and not p.endswith("/admin/")]
            print("NON ADMIN:\n"+"\n".join(non_admin),flush=True)
            return None,200,("ENDPOINT NON-ADMIN ("+str(len(non_admin))+"):\n"+"\n".join(non_admin))[:3800]
    return None,0,"OpenAPI tidak ketemu:\n"+"\n".join(lines)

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
        await query.edit_message_text(f"❌ Belum ketemu endpoint reseller.\n\nHasil diagnosa:\n{err}")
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
