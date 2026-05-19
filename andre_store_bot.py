#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════╗
║          ANDRÉ STORE BOT - BOT COMPLETO DE VENDAS    ║
║          Telegram Bot | Python 3.10+                 ║
║          Versão: 3.0 ULTRA COMPLETO                  ║
╚══════════════════════════════════════════════════════╝

INSTALAÇÃO:
  pip install python-telegram-bot==20.7 aiohttp aiosqlite qrcode[pil] Pillow requests

COMO USAR:
  1. Crie um bot no @BotFather e copie o TOKEN
  2. Configure BOT_TOKEN e ADMIN_IDS abaixo
  3. Configure as APIs de pagamento
  4. Execute: python andre_store_bot.py
"""

import asyncio
import logging
import sqlite3
import json
import os
import uuid
import base64
import re
import hashlib
from datetime import datetime, timedelta
from io import BytesIO
from typing import Optional, Dict, List, Any
import requests

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardRemove
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes
)
from telegram.constants import ParseMode
from telegram.error import TelegramError

# ═══════════════════════════════════════════════════
#                    CONFIGURAÇÕES
# ═══════════════════════════════════════════════════

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")          # Token do @BotFather
_admin_env = os.environ.get("ADMIN_IDS", "8373576765")
ADMIN_IDS = [int(x.strip()) for x in _admin_env.split(",") if x.strip()]
BOT_NAME  = "André Store"
DB_PATH   = "andre_store.db"

# ── Carteira / PIX Manual ────────────────────────────
WALLET_PIX_KEY     = "seupix@email.com"
WALLET_PIX_TYPE    = "email"          # cpf, cnpj, email, telefone, aleatoria
WALLET_OWNER_NAME  = "André Store"

# ── APIs de Pagamento PIX Automático ────────────────
# Asaas  → asaas.com
ASAAS_API_KEY   = os.environ.get("ASAAS_KEY", "")
ASAAS_URL       = "https://www.asaas.com/api/v3"

# Mercado Pago  → mercadopago.com.br
MP_TOKEN        = os.environ.get("MP_TOKEN", "")

# PagBank / PagSeguro  → pagbank.com.br
PAGBANK_TOKEN   = os.environ.get("PAGBANK_TOKEN", "")
PAGBANK_URL     = "https://api.pagseguro.com"

# EfiBank / Gerencianet  → sejaefi.com.br
EFIBANK_CLIENT_ID     = os.environ.get("EFIBANK_CLIENT_ID", "")
EFIBANK_CLIENT_SECRET = os.environ.get("EFIBANK_CLIENT_SECRET", "")
EFIBANK_URL           = "https://pix.api.efipay.com.br"

# SuitPay  → suitpay.app
SUITPAY_EMAIL   = os.environ.get("SUITPAY_EMAIL", "")
SUITPAY_TOKEN   = os.environ.get("SUITPAY_TOKEN", "")

# PrimePag  → primepag.com.br
PRIMEPAG_TOKEN  = os.environ.get("PRIMEPAG_TOKEN", "")

# Pushin Pay  → pushinpay.com.br
PUSHINPAY_TOKEN = os.environ.get("PUSHINPAY_TOKEN", "")

# ═══════════════════════════════════════════════════
#                     LOGGING
# ═══════════════════════════════════════════════════

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════
#                     BANCO DE DADOS
# ═══════════════════════════════════════════════════

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Usuários
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id         INTEGER PRIMARY KEY,
        username        TEXT,
        first_name      TEXT,
        balance         REAL    DEFAULT 0.0,
        total_spent     REAL    DEFAULT 0.0,
        total_recharge  REAL    DEFAULT 0.0,
        purchases       INTEGER DEFAULT 0,
        gifts_redeemed  INTEGER DEFAULT 0,
        ref_points      INTEGER DEFAULT 0,
        ref_count       INTEGER DEFAULT 0,
        referred_by     INTEGER,
        is_banned       INTEGER DEFAULT 0,
        is_vip          INTEGER DEFAULT 0,
        created_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
        last_activity   TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # Produtos
    c.execute("""CREATE TABLE IF NOT EXISTS products (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        name         TEXT    NOT NULL,
        description  TEXT    DEFAULT '',
        price        REAL    NOT NULL,
        category     TEXT    DEFAULT 'Geral',
        ptype        TEXT    DEFAULT 'login',
        duration     INTEGER DEFAULT 30,
        is_active    INTEGER DEFAULT 1,
        viewers      INTEGER DEFAULT 0,
        created_at   TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # Estoque (logins/senhas/links)
    c.execute("""CREATE TABLE IF NOT EXISTS stock (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        content    TEXT    NOT NULL,
        is_sold    INTEGER DEFAULT 0,
        sold_to    INTEGER,
        sold_at    TEXT,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )""")

    # Transações
    c.execute("""CREATE TABLE IF NOT EXISTS transactions (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER,
        ttype       TEXT,
        amount      REAL,
        description TEXT,
        status      TEXT    DEFAULT 'pending',
        ext_id      TEXT,
        created_at  TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # Compras
    c.execute("""CREATE TABLE IF NOT EXISTS purchases (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id    INTEGER,
        product_id INTEGER,
        stock_id   INTEGER,
        amount     REAL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # Gift Cards
    c.execute("""CREATE TABLE IF NOT EXISTS gift_cards (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        code       TEXT    UNIQUE,
        value      REAL,
        is_used    INTEGER DEFAULT 0,
        used_by    INTEGER,
        used_at    TEXT,
        created_at TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # PIX pendentes
    c.execute("""CREATE TABLE IF NOT EXISTS pix_pending (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id    INTEGER,
        ext_id     TEXT,
        amount     REAL,
        qr_text    TEXT,
        qr_image   TEXT,
        provider   TEXT,
        status     TEXT    DEFAULT 'pending',
        expires_at TEXT,
        created_at TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # Carteira do bot (entradas e saídas)
    c.execute("""CREATE TABLE IF NOT EXISTS wallet (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        wtype       TEXT,
        amount      REAL,
        description TEXT,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # Saques de usuários
    c.execute("""CREATE TABLE IF NOT EXISTS withdrawals (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER,
        amount      REAL,
        pix_key     TEXT,
        pix_type    TEXT,
        status      TEXT    DEFAULT 'pending',
        created_at  TEXT    DEFAULT CURRENT_TIMESTAMP
    )""")

    # Configurações do bot (editáveis pelo admin)
    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        key   TEXT PRIMARY KEY,
        value TEXT
    )""")

    # Botões customizados do menu
    c.execute("""CREATE TABLE IF NOT EXISTS custom_buttons (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        label     TEXT,
        action    TEXT,
        url       TEXT,
        position  INTEGER DEFAULT 99,
        is_active INTEGER DEFAULT 1
    )""")

    # ── Configurações padrão ────────────────────────
    defaults = {
        "start_msg": (
            "🏪 <b>André Store</b>\n\n"
            "✅ BOT 100% ABASTECIDO\n"
            "🔝 NÚMERO 1 EM QUALIDADE\n\n"
            "👤 <b>SEU PERFIL:</b>\n"
            "• Nome: {first_name}\n"
            "• User: @{username}\n"
            "• ID: {id}\n"
            "• Saldo: R$ {saldo}\n"
            "• Indicações: {indicacoes}\n\n"
            "✅ <b>BOT JÁ FOI ABASTECIDO</b>, aproveite o melhor bot de streamings."
        ),
        "purchase_msg": (
            "✅ <b>COMPRA REALIZADA</b>\n"
            "🛍️ •| Produto: {nome}\n"
            "💸 •| Valor pago: R$ {valor}\n"
            "💰 •| Saldo Atual: R$ {saldo}\n\n"
            "🔒 <b>DADOS DO PRODUTO:</b>\n"
            "📧 ┌Email: {email}\n"
            "🔑 └Senha: {senha}\n\n"
            "⏰ •| Duração: {duracao} Dias\n"
            "📅 •| Data da compra: {data_compra}\n"
            "ℹ️ <b>DESCRIÇÃO DO PRODUTO:</b>\n"
            "{descricao}"
        ),
        "pix_msg": (
            "💎 <b>RECARGA DE SALDO VIA PIX 💎</b>\n\n"
            "──────────────────────\n"
            "⚡ <b>PAGAMENTO INSTANTÂNEO</b>\n"
            "O seu saldo cai na conta em poucos segundos após a confirmação.\n\n"
            "💳 <b>COMO PROCEDER:</b>\n"
            "1. Selecione o valor desejado abaixo.\n"
            "2. Realize o pagamento via QR Code ou Copia e Cola.\n"
            "3. O sistema processará tudo automaticamente!\n\n"
            "✅ SEGURO • RÁPIDO • AUTOMÁTICO\n"
            "──────────────────────\n"
            "🔽 <b>ESCOLHA UM VALOR PARA CONTINUAR:</b>"
        ),
        "support_msg": (
            "🆘 <b>SUPORTE ANDRÉ STORE</b>\n\n"
            "Entre em contato com nossa equipe.\n"
            "Respondemos em até 24h.\n\n"
            "💬 Clique no botão abaixo para falar com o suporte."
        ),
        "info_msg": (
            "ℹ️ <b>INFORMAÇÕES - ANDRÉ STORE</b>\n\n"
            "⚡ Entrega automática após pagamento\n"
            "🔒 Garantia total em todos os produtos\n"
            "📱 Suporte em até 24 horas\n"
            "💎 Qualidade premium garantida"
        ),
        "terms_msg": (
            "📜 <b>TERMOS DE USO - ANDRÉ STORE</b>\n\n"
            "1. Todos os produtos são digitais.\n"
            "2. Entrega automática após pagamento confirmado.\n"
            "3. Sem reembolso após entrega do produto.\n"
            "4. Suporte disponível em até 24h.\n"
            "5. Não nos responsabilizamos pelo uso indevido."
        ),
        "min_pix":          "1.00",
        "min_withdraw":     "1.00",
        "referral_bonus":   "2.00",
        "ref_points_per":   "10",
        "active_payment":   "manual",
        "pix_key":          WALLET_PIX_KEY,
        "pix_key_type":     WALLET_PIX_TYPE,
        "asaas_key":        ASAAS_API_KEY,
        "mp_token":         MP_TOKEN,
        "pagbank_token":    PAGBANK_TOKEN,
        "efibank_client_id":     EFIBANK_CLIENT_ID,
        "efibank_client_secret": EFIBANK_CLIENT_SECRET,
        "suitpay_email":    SUITPAY_EMAIL,
        "suitpay_token":    SUITPAY_TOKEN,
        "primepag_token":   PRIMEPAG_TOKEN,
        "pushinpay_token":  PUSHINPAY_TOKEN,
        "support_link":     "https://t.me/seusuporte",
        "vip_link":         "https://t.me/+seuviplink",
        "web_link":         "https://sualojavirtual.com",
        "rent_bot_link":    "https://t.me/seucontato",
        "movies_msg": (
            "🍿 <b>FILMES EM ALTA</b>\n\n"
            "🎬 Meu Querido Assassino (2026)\n⭐ Nota: 6.5/10\n📺 Netflix, Prime Video, Max\n\n"
            "🎬 Vingança Brutal (2026)\n⭐ Nota: 7.1/10\n📺 Netflix, Prime Video, Disney+\n\n"
            "🎬 O Último Herói (2026)\n⭐ Nota: 7.8/10\n📺 Netflix, Globoplay\n\n"
            "🛒 <i>Assine nossas contas e acesse todos os lançamentos!</i>"
        ),
        "games_msg": (
            "🎮 <b>GUIA DE JOGOS • ANDRÉ STORE</b>\n\n"
            "Não perca nenhum lance do seu time! 🏆\n"
            "Selecione o período abaixo:\n\n"
            "📅 <b>PROGRAMAÇÃO DE RODADAS</b>\n\n"
            "👇 Escolha o dia desejado:"
        ),
        "carteira_fee":      "0.10",
        "carteira_fee_mode": "pix",
    }
    for k, v in defaults.items():
        c.execute("INSERT OR IGNORE INTO settings (key,value) VALUES (?,?)", (k, v))

    conn.commit()
    conn.close()


# ─── Helpers de DB ──────────────────────────────────

def db():
    return sqlite3.connect(DB_PATH)

def get_cfg(key: str, fallback: str = "") -> str:
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else fallback

def set_cfg(key: str, value: str):
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (key, value))

def get_user(uid: int) -> Optional[Dict]:
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    if not row:
        return None
    cols = ["user_id","username","first_name","balance","total_spent","total_recharge",
            "purchases","gifts_redeemed","ref_points","ref_count","referred_by",
            "is_banned","is_vip","created_at","last_activity"]
    return dict(zip(cols, row))

def upsert_user(uid: int, username: str, first_name: str, ref_by: int = None):
    with db() as conn:
        existing = conn.execute("SELECT user_id,referred_by FROM users WHERE user_id=?", (uid,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET username=?,first_name=?,last_activity=CURRENT_TIMESTAMP WHERE user_id=?",
                (username, first_name, uid)
            )
        else:
            conn.execute(
                "INSERT INTO users (user_id,username,first_name,referred_by) VALUES (?,?,?,?)",
                (uid, username, first_name, ref_by)
            )
            if ref_by and ref_by != uid:
                bonus = float(get_cfg("referral_bonus","2.00"))
                pts   = int(get_cfg("ref_points_per","10"))
                conn.execute(
                    "UPDATE users SET balance=balance+?,ref_points=ref_points+?,ref_count=ref_count+1 WHERE user_id=?",
                    (bonus, pts, ref_by)
                )
                conn.execute(
                    "INSERT INTO transactions (user_id,ttype,amount,description,status) VALUES (?,?,?,?,?)",
                    (ref_by,"bonus",bonus,f"Bônus indicação (user {uid})","completed")
                )

def add_balance(uid: int, amount: float):
    with db() as conn:
        conn.execute("UPDATE users SET balance=balance+?,total_recharge=total_recharge+? WHERE user_id=?",
                     (amount, amount, uid))

def sub_balance(uid: int, amount: float):
    with db() as conn:
        conn.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amount, uid))


# ═══════════════════════════════════════════════════
#                  FUNÇÕES DE PRODUTO
# ═══════════════════════════════════════════════════

def get_categories() -> List[str]:
    with db() as conn:
        rows = conn.execute(
            "SELECT DISTINCT category FROM products WHERE is_active=1 ORDER BY category"
        ).fetchall()
    return [r[0] for r in rows]

def get_products(category: str = None) -> List[Dict]:
    q = """SELECT p.id,p.name,p.description,p.price,p.category,p.ptype,p.duration,p.viewers,
                  COUNT(s.id) as stock
           FROM products p LEFT JOIN stock s ON s.product_id=p.id AND s.is_sold=0
           WHERE p.is_active=1"""
    args = []
    if category:
        q += " AND p.category=?"; args.append(category)
    q += " GROUP BY p.id ORDER BY p.name"
    with db() as conn:
        rows = conn.execute(q, args).fetchall()
    keys = ["id","name","description","price","category","ptype","duration","viewers","stock"]
    return [dict(zip(keys, r)) for r in rows]

def get_product(pid: int) -> Optional[Dict]:
    q = """SELECT p.id,p.name,p.description,p.price,p.category,p.ptype,p.duration,p.viewers,
                  COUNT(s.id) as stock
           FROM products p LEFT JOIN stock s ON s.product_id=p.id AND s.is_sold=0
           WHERE p.id=? GROUP BY p.id"""
    with db() as conn:
        row = conn.execute(q, (pid,)).fetchone()
    if not row: return None
    keys = ["id","name","description","price","category","ptype","duration","viewers","stock"]
    return dict(zip(keys, row))

def get_stock_item(pid: int) -> Optional[Dict]:
    with db() as conn:
        row = conn.execute(
            "SELECT id,content FROM stock WHERE product_id=? AND is_sold=0 LIMIT 1", (pid,)
        ).fetchone()
    return {"id": row[0], "content": row[1]} if row else None

def mark_sold(sid: int, uid: int):
    with db() as conn:
        conn.execute(
            "UPDATE stock SET is_sold=1,sold_to=?,sold_at=CURRENT_TIMESTAMP WHERE id=?", (uid, sid)
        )

def add_product(name,desc,price,cat,ptype,duration) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO products (name,description,price,category,ptype,duration) VALUES (?,?,?,?,?,?)",
            (name,desc,price,cat,ptype,duration)
        )
        return cur.lastrowid

def add_stock_item(pid: int, content: str):
    with db() as conn:
        conn.execute("INSERT INTO stock (product_id,content) VALUES (?,?)", (pid, content))

def delete_product(pid: int):
    with db() as conn:
        conn.execute("DELETE FROM stock WHERE product_id=? AND is_sold=0", (pid,))
        conn.execute("DELETE FROM products WHERE id=?", (pid,))

def update_price(pid: int, price: float):
    with db() as conn:
        conn.execute("UPDATE products SET price=? WHERE id=?", (price, pid))

def update_all_prices(price: float):
    with db() as conn:
        conn.execute("UPDATE products SET price=?", (price,))

def delete_stock_by_content(prod_name: str, email: str):
    with db() as conn:
        row = conn.execute("SELECT id FROM products WHERE name LIKE ?", (f"%{prod_name}%",)).fetchone()
        if row:
            conn.execute(
                "DELETE FROM stock WHERE product_id=? AND content LIKE ? AND is_sold=0",
                (row[0], f"%{email}%")
            )

def clear_all_products():
    with db() as conn:
        conn.execute("DELETE FROM stock WHERE is_sold=0")
        conn.execute("DELETE FROM products")

def get_stock_count() -> int:
    with db() as conn:
        row = conn.execute("SELECT COUNT(*) FROM stock WHERE is_sold=0").fetchone()
    return row[0]


# ═══════════════════════════════════════════════════
#            FUNÇÕES DA CARTEIRA COMPLETA
# ═══════════════════════════════════════════════════

def get_wallet_balance() -> Dict:
    """Retorna saldo detalhado e métricas da carteira do bot."""
    with db() as conn:
        entradas = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet WHERE wtype='in'"
        ).fetchone()[0]
        saidas = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet WHERE wtype='out'"
        ).fetchone()[0]
        hoje_in = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet WHERE wtype='in' AND DATE(created_at)=DATE('now')"
        ).fetchone()[0]
        hoje_out = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet WHERE wtype='out' AND DATE(created_at)=DATE('now')"
        ).fetchone()[0]
        semana_in = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet WHERE wtype='in' AND created_at>=datetime('now','-7 days')"
        ).fetchone()[0]
        mes_in = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM wallet "
            "WHERE wtype='in' AND strftime('%Y-%m',created_at)=strftime('%Y-%m','now')"
        ).fetchone()[0]
        pend_saques = conn.execute(
            "SELECT COUNT(*),COALESCE(SUM(amount),0) FROM withdrawals WHERE status='pending'"
        ).fetchone()
        total_pix = conn.execute(
            "SELECT COUNT(*),COALESCE(SUM(amount),0) FROM pix_pending WHERE status='completed'"
        ).fetchone()
    return {
        "entradas":   entradas,
        "saidas":     saidas,
        "saldo":      entradas - saidas,
        "hoje_in":    hoje_in,
        "hoje_out":   hoje_out,
        "semana_in":  semana_in,
        "mes_in":     mes_in,
        "pend_count": pend_saques[0],
        "pend_value": pend_saques[1],
        "pix_count":  total_pix[0],
        "pix_total":  total_pix[1],
    }

def get_wallet_history(period: str = "today", limit: int = 25) -> List[Dict]:
    """Retorna histórico da carteira filtrado por período."""
    conds = {
        "today": "DATE(created_at)=DATE('now')",
        "week":  "created_at>=datetime('now','-7 days')",
        "month": "strftime('%Y-%m',created_at)=strftime('%Y-%m','now')",
        "all":   "1=1",
    }
    cond = conds.get(period, "1=1")
    with db() as conn:
        rows = conn.execute(
            f"SELECT wtype,amount,description,created_at FROM wallet WHERE {cond} ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
    return [{"type": r[0], "amount": r[1], "desc": r[2] or "", "date": r[3] or ""} for r in rows]

def register_wallet_out(amount: float, desc: str):
    """Registra uma saída na carteira do bot."""
    with db() as conn:
        conn.execute(
            "INSERT INTO wallet (wtype,amount,description) VALUES (?,?,?)",
            ("out", amount, desc)
        )


# ═══════════════════════════════════════════════════
#               FUNÇÕES DE GIFT CARD
# ═══════════════════════════════════════════════════

def create_gift(value: float) -> str:
    code = uuid.uuid4().hex[:16].upper()
    with db() as conn:
        conn.execute("INSERT INTO gift_cards (code,value) VALUES (?,?)", (code, value))
    return code

def redeem_gift(code: str, uid: int) -> Optional[float]:
    code = code.upper().strip()
    with db() as conn:
        row = conn.execute(
            "SELECT id,value,is_used FROM gift_cards WHERE code=?", (code,)
        ).fetchone()
        if not row or row[2]:
            return None
        conn.execute(
            "UPDATE gift_cards SET is_used=1,used_by=?,used_at=CURRENT_TIMESTAMP WHERE id=?",
            (uid, row[0])
        )
        conn.execute(
            "UPDATE users SET balance=balance+?,gifts_redeemed=gifts_redeemed+1 WHERE user_id=?",
            (row[1], uid)
        )
        conn.execute(
            "INSERT INTO transactions (user_id,ttype,amount,description,status) VALUES (?,?,?,?,?)",
            (uid, "gift", row[1], f"Gift Card {code}", "completed")
        )
    return row[1]


# ═══════════════════════════════════════════════════
#             FUNÇÕES DE PAGAMENTO PIX
# ═══════════════════════════════════════════════════

def gerar_qr_ngcash(pix_key: str, amount: float, tx_id: str) -> Optional[str]:
    """Gera QR Code local em base64 com os dados do PIX manual (Ng Cash)."""
    try:
        import qrcode
        from io import BytesIO
        # Monta payload PIX BR Code simplificado (EMV)
        def tlv(tag: str, value: str) -> str:
            return f"{tag}{len(value):02d}{value}"

        merchant_info = tlv("00", "BR.GOV.BCB.PIX") + tlv("01", pix_key)
        payload = (
            tlv("00", "01") +
            tlv("26", merchant_info) +
            tlv("52", "0000") +
            tlv("53", "986") +
            tlv("54", f"{amount:.2f}") +
            tlv("58", "BR") +
            tlv("59", "Andre Store") +
            tlv("60", "SAO PAULO") +
            tlv("62", tlv("05", tx_id[:25]))
        )
        # CRC16 CCITT
        crc = 0xFFFF
        payload_crc = payload + "6304"
        for char in payload_crc:
            crc ^= ord(char) << 8
            for _ in range(8):
                crc = (crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
        payload_final = payload_crc + f"{crc:04X}"

        img = qrcode.make(payload_final)
        buf = BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        logger.error(f"gerar_qr_ngcash error: {e}")
        return None


def create_pix_ngcash(uid: int, amount: float) -> Dict:
    """Cria cobrança PIX manual com QR Code gerado localmente."""
    pix_key  = get_cfg("pix_key", WALLET_PIX_KEY)
    pix_type = get_cfg("pix_key_type", WALLET_PIX_TYPE)
    tx_id    = f"TX{uid}{int(datetime.now().timestamp())}"
    qr_img   = gerar_qr_ngcash(pix_key, amount, tx_id)
    with db() as conn:
        conn.execute(
            "INSERT INTO pix_pending (user_id,ext_id,amount,qr_text,qr_image,provider) VALUES (?,?,?,?,?,?)",
            (uid, tx_id, amount, pix_key, qr_img or "", "manual")
        )
        db_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    return {"db_id": db_id, "tx_id": tx_id, "pix_key": pix_key, "pix_type": pix_type, "qr_img": qr_img}


# ═══════════════════════════════════════════════════
#          APIs DE PIX AUTOMÁTICO — BRASIL
# ═══════════════════════════════════════════════════

def _save_pix_pending(uid: int, ext_id: str, amount: float, qr_text: str, qr_image: str, provider: str) -> int:
    with db() as conn:
        conn.execute(
            "INSERT INTO pix_pending (user_id,ext_id,amount,qr_text,qr_image,provider) VALUES (?,?,?,?,?,?)",
            (uid, ext_id, amount, qr_text, qr_image, provider)
        )
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


# ── ASAAS ────────────────────────────────────────────
def pix_asaas(uid: int, amount: float) -> Optional[Dict]:
    key = get_cfg("asaas_key", ASAAS_API_KEY)
    if not key: return None
    try:
        h = {"access_token": key, "Content-Type": "application/json"}
        ext_id = f"TX{uid}T{int(datetime.now().timestamp())}"
        payload = {
            "billingType": "PIX",
            "value": round(amount, 2),
            "dueDate": (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%d"),
            "description": f"Recarga {BOT_NAME}",
            "externalReference": ext_id,
        }
        r = requests.post(f"{ASAAS_URL}/payments", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        pay_id = r.json().get("id", "")
        r2 = requests.get(f"{ASAAS_URL}/payments/{pay_id}/pixQrCode", headers=h, timeout=15)
        if r2.status_code != 200: return None
        qr = r2.json()
        db_id = _save_pix_pending(uid, pay_id, amount, qr.get("payload",""), qr.get("encodedImage",""), "asaas")
        return {"db_id": db_id, "ext_id": pay_id, "qr_text": qr.get("payload",""), "qr_image": qr.get("encodedImage",""), "provider": "asaas"}
    except Exception as e:
        logger.error(f"pix_asaas error: {e}"); return None

def check_asaas(ext_id: str) -> bool:
    key = get_cfg("asaas_key", ASAAS_API_KEY)
    try:
        r = requests.get(f"{ASAAS_URL}/payments/{ext_id}", headers={"access_token": key}, timeout=10)
        return r.json().get("status") in ("CONFIRMED", "RECEIVED")
    except: return False


# ── MERCADO PAGO ─────────────────────────────────────
def pix_mercadopago(uid: int, amount: float) -> Optional[Dict]:
    token = get_cfg("mp_token", MP_TOKEN)
    if not token: return None
    try:
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
             "X-Idempotency-Key": str(uuid.uuid4())}
        payload = {
            "transaction_amount": float(round(amount, 2)),
            "description": f"Recarga {BOT_NAME}",
            "payment_method_id": "pix",
            "payer": {"email": f"user{uid}@andrestore.com"},
        }
        r = requests.post("https://api.mercadopago.com/v1/payments", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        poi = d.get("point_of_interaction", {}).get("transaction_data", {})
        pay_id = str(d.get("id", ""))
        db_id = _save_pix_pending(uid, pay_id, amount, poi.get("qr_code",""), poi.get("qr_code_base64",""), "mercadopago")
        return {"db_id": db_id, "ext_id": pay_id, "qr_text": poi.get("qr_code",""), "qr_image": poi.get("qr_code_base64",""), "provider": "mercadopago"}
    except Exception as e:
        logger.error(f"pix_mp error: {e}"); return None

def check_mercadopago(ext_id: str) -> bool:
    token = get_cfg("mp_token", MP_TOKEN)
    try:
        r = requests.get(f"https://api.mercadopago.com/v1/payments/{ext_id}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=10)
        return r.json().get("status") == "approved"
    except: return False


# ── PAGBANK ──────────────────────────────────────────
def pix_pagbank(uid: int, amount: float) -> Optional[Dict]:
    token = get_cfg("pagbank_token", PAGBANK_TOKEN)
    if not token: return None
    try:
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        ref_id = f"TX{uid}T{int(datetime.now().timestamp())}"
        exp = (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S-03:00")
        payload = {
            "reference_id": ref_id,
            "customer": {"name": "Cliente", "email": f"user{uid}@andrestore.com", "tax_id": "00000000000"},
            "items": [{"name": "Recarga", "quantity": 1, "unit_amount": int(amount * 100)}],
            "qr_codes": [{"amount": {"value": int(amount * 100)}, "expiration_date": exp}],
        }
        r = requests.post(f"{PAGBANK_URL}/orders", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        order_id = d.get("id", ref_id)
        qr = (d.get("qr_codes") or [{}])[0]
        db_id = _save_pix_pending(uid, order_id, amount, qr.get("text",""), "", "pagbank")
        return {"db_id": db_id, "ext_id": order_id, "qr_text": qr.get("text",""), "qr_image": "", "provider": "pagbank"}
    except Exception as e:
        logger.error(f"pix_pagbank error: {e}"); return None

def check_pagbank(ext_id: str) -> bool:
    token = get_cfg("pagbank_token", PAGBANK_TOKEN)
    try:
        r = requests.get(f"{PAGBANK_URL}/orders/{ext_id}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=10)
        charges = r.json().get("charges", [{}])
        return (charges[0].get("status") if charges else "") == "PAID"
    except: return False


# ── EFIBANK / GERENCIANET ────────────────────────────
def _efibank_token() -> Optional[str]:
    cid = get_cfg("efibank_client_id", EFIBANK_CLIENT_ID)
    sec = get_cfg("efibank_client_secret", EFIBANK_CLIENT_SECRET)
    if not cid or not sec: return None
    try:
        r = requests.post(
            f"{EFIBANK_URL}/oauth/token",
            json={"grant_type": "client_credentials"},
            auth=(cid, sec), timeout=10
        )
        return r.json().get("access_token")
    except: return None

def pix_efibank(uid: int, amount: float) -> Optional[Dict]:
    token = _efibank_token()
    if not token: return None
    try:
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        txid = f"TX{uid}{int(datetime.now().timestamp())}"
        exp = (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = {"calendario": {"expiracao": 1800}, "valor": {"original": f"{amount:.2f}"}, "chave": get_cfg("pix_key", WALLET_PIX_KEY)}
        r = requests.put(f"{EFIBANK_URL}/v2/cob/{txid}", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        loc_id = d.get("loc", {}).get("id", "")
        r2 = requests.get(f"{EFIBANK_URL}/v2/loc/{loc_id}/qrcode", headers=h, timeout=15)
        qr = r2.json() if r2.status_code == 200 else {}
        db_id = _save_pix_pending(uid, txid, amount, qr.get("qrcode",""), qr.get("imagemQrcode","").split(",")[-1], "efibank")
        return {"db_id": db_id, "ext_id": txid, "qr_text": qr.get("qrcode",""), "qr_image": qr.get("imagemQrcode","").split(",")[-1], "provider": "efibank"}
    except Exception as e:
        logger.error(f"pix_efibank error: {e}"); return None

def check_efibank(ext_id: str) -> bool:
    token = _efibank_token()
    if not token: return False
    try:
        r = requests.get(f"{EFIBANK_URL}/v2/cob/{ext_id}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=10)
        return r.json().get("status") == "CONCLUIDA"
    except: return False


# ── SUITPAY ──────────────────────────────────────────
def pix_suitpay(uid: int, amount: float) -> Optional[Dict]:
    email = get_cfg("suitpay_email", SUITPAY_EMAIL)
    token = get_cfg("suitpay_token", SUITPAY_TOKEN)
    if not email or not token: return None
    try:
        import base64 as _b64
        creds = _b64.b64encode(f"{email}:{token}".encode()).decode()
        h = {"Authorization": f"Basic {creds}", "Content-Type": "application/json"}
        ref = f"TX{uid}T{int(datetime.now().timestamp())}"
        payload = {"requestNumber": ref, "dueDate": (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%d"),
                   "amount": round(amount, 2), "shippingAmount": 0, "usernameCheckout": "cliente",
                   "callbackUrl": "", "billingType": "PIX", "detail": f"Recarga {BOT_NAME}",
                   "products": [{"productId": "1", "productDescription": "Recarga", "quantity": 1, "price": round(amount, 2)}]}
        r = requests.post("https://ws.suitpay.app/api/v1/gateway/request-qrcode", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        req_id = d.get("idTransaction", ref)
        qr_text = d.get("paymentCodeBase64", "") or d.get("qrCode", "")
        db_id = _save_pix_pending(uid, req_id, amount, qr_text, "", "suitpay")
        return {"db_id": db_id, "ext_id": req_id, "qr_text": qr_text, "qr_image": "", "provider": "suitpay"}
    except Exception as e:
        logger.error(f"pix_suitpay error: {e}"); return None

def check_suitpay(ext_id: str) -> bool:
    email = get_cfg("suitpay_email", SUITPAY_EMAIL)
    token = get_cfg("suitpay_token", SUITPAY_TOKEN)
    try:
        import base64 as _b64
        creds = _b64.b64encode(f"{email}:{token}".encode()).decode()
        r = requests.get(f"https://ws.suitpay.app/api/v1/gateway/check-payment/{ext_id}",
                         headers={"Authorization": f"Basic {creds}"}, timeout=10)
        return r.json().get("statusTransaction") == "PAID"
    except: return False


# ── PRIMEPAG ─────────────────────────────────────────
def pix_primepag(uid: int, amount: float) -> Optional[Dict]:
    token = get_cfg("primepag_token", PRIMEPAG_TOKEN)
    if not token: return None
    try:
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        ref = f"TX{uid}T{int(datetime.now().timestamp())}"
        payload = {"value": int(amount * 100), "expiration": 1800,
                   "description": f"Recarga {BOT_NAME}", "correlationID": ref}
        r = requests.post("https://api.primepag.com.br/v1/charges", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        ch = d.get("charge") or d
        ch_id  = ch.get("id", ref)
        qr_txt = ch.get("brCode", "") or ch.get("qrCode", "")
        qr_img = ch.get("qrCodeImage", "").split(",")[-1]
        db_id = _save_pix_pending(uid, ch_id, amount, qr_txt, qr_img, "primepag")
        return {"db_id": db_id, "ext_id": ch_id, "qr_text": qr_txt, "qr_image": qr_img, "provider": "primepag"}
    except Exception as e:
        logger.error(f"pix_primepag error: {e}"); return None

def check_primepag(ext_id: str) -> bool:
    token = get_cfg("primepag_token", PRIMEPAG_TOKEN)
    try:
        r = requests.get(f"https://api.primepag.com.br/v1/charges/{ext_id}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=10)
        d = r.json()
        ch = d.get("charge") or d
        return ch.get("status") in ("COMPLETED", "PAID", "paid", "completed")
    except: return False


# ── PUSHIN PAY ───────────────────────────────────────
def pix_pushinpay(uid: int, amount: float) -> Optional[Dict]:
    token = get_cfg("pushinpay_token", PUSHINPAY_TOKEN)
    if not token: return None
    try:
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        payload = {"value": int(amount * 100), "webhook_url": ""}
        r = requests.post("https://api.pushinpay.com.br/api/pix/cashIn", json=payload, headers=h, timeout=15)
        if r.status_code not in (200, 201): return None
        d = r.json()
        tx_id  = d.get("id", "")
        qr_txt = d.get("qr_code", "")
        qr_img = d.get("qr_code_base64", "")
        db_id = _save_pix_pending(uid, tx_id, amount, qr_txt, qr_img, "pushinpay")
        return {"db_id": db_id, "ext_id": tx_id, "qr_text": qr_txt, "qr_image": qr_img, "provider": "pushinpay"}
    except Exception as e:
        logger.error(f"pix_pushinpay error: {e}"); return None

def check_pushinpay(ext_id: str) -> bool:
    token = get_cfg("pushinpay_token", PUSHINPAY_TOKEN)
    try:
        r = requests.get(f"https://api.pushinpay.com.br/api/transactions/{ext_id}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=10)
        return r.json().get("status") in ("paid", "PAID", "completed", "COMPLETED")
    except: return False


# ── Roteador de criação e verificação ────────────────
_PIX_CREATE = {
    "asaas":       pix_asaas,
    "mercadopago": pix_mercadopago,
    "pagbank":     pix_pagbank,
    "efibank":     pix_efibank,
    "suitpay":     pix_suitpay,
    "primepag":    pix_primepag,
    "pushinpay":   pix_pushinpay,
}
_PIX_CHECK = {
    "asaas":       check_asaas,
    "mercadopago": check_mercadopago,
    "pagbank":     check_pagbank,
    "efibank":     check_efibank,
    "suitpay":     check_suitpay,
    "primepag":    check_primepag,
    "pushinpay":   check_pushinpay,
}

def create_pix_auto(uid: int, amount: float) -> Optional[Dict]:
    """Cria cobrança PIX no provider ativo. Retorna None se provider=manual."""
    provider = get_cfg("active_payment", "manual")
    fn = _PIX_CREATE.get(provider)
    if not fn: return None
    return fn(uid, amount)

def check_pix_status(ext_id: str, provider: str) -> bool:
    fn = _PIX_CHECK.get(provider)
    return fn(ext_id) if fn else False


# ── Polling automático de pagamento ──────────────────
async def poll_pix_payment(app, db_id: int, uid: int, amount: float,
                           ext_id: str, provider: str, chat_id: int):
    """Verifica o pagamento a cada 5s por até 15 min; confirma automaticamente."""
    interval  = 5        # segundos entre checks
    max_tries = 180      # 15 minutos
    for _ in range(max_tries):
        await asyncio.sleep(interval)
        with db() as conn:
            row = conn.execute("SELECT status FROM pix_pending WHERE id=?", (db_id,)).fetchone()
        if row and row[0] == "completed":
            return
        try:
            paid = check_pix_status(ext_id, provider)
        except Exception:
            paid = False
        if paid:
            confirm_pix_db(db_id, uid, amount)
            user = get_user(uid)
            try:
                await app.bot.send_message(
                    chat_id,
                    f"✅ <b>PAGAMENTO CONFIRMADO AUTOMATICAMENTE!</b>\n\n"
                    f"💰 R$ {amount:.2f} adicionado ao seu saldo!\n"
                    f"💎 Saldo atual: <b>R$ {user['balance']:.2f}</b>\n\n"
                    f"🛒 Agora você pode comprar seus produtos!",
                    parse_mode=ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛒 VER CATÁLOGO", callback_data="catalog")]])
                )
            except Exception: pass
            for aid in ADMIN_IDS:
                try:
                    await app.bot.send_message(
                        aid,
                        f"💰 <b>PIX RECEBIDO ({provider.upper()})</b>\n\n"
                        f"👤 User: {uid}\n💵 R$ {amount:.2f}\n✅ Saldo creditado automaticamente.",
                        parse_mode=ParseMode.HTML
                    )
                except Exception: pass
            return
    # Expirado após 15 min
    with db() as conn:
        row = conn.execute("SELECT status FROM pix_pending WHERE id=?", (db_id,)).fetchone()
        if row and row[0] not in ("completed",):
            conn.execute("UPDATE pix_pending SET status='expired' WHERE id=?", (db_id,))
    try:
        await app.bot.send_message(
            chat_id,
            f"⏰ <b>PIX EXPIRADO</b>\n\nSeu PIX de R$ {amount:.2f} expirou.\n"
            f"Gere um novo quando quiser recarregar.",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💎 NOVA RECARGA", callback_data="recharge")]])
        )
    except Exception: pass

def confirm_pix_db(db_id: int, uid: int, amount: float):
    with db() as conn:
        conn.execute("UPDATE pix_pending SET status='completed' WHERE id=?", (db_id,))
        conn.execute(
            "UPDATE users SET balance=balance+?,total_recharge=total_recharge+? WHERE user_id=?",
            (amount, amount, uid)
        )
        conn.execute(
            "INSERT INTO transactions (user_id,ttype,amount,description,status) VALUES (?,?,?,?,?)",
            (uid, "pix_in", amount, f"PIX R$ {amount:.2f}", "completed")
        )
        # Adicionar na carteira do bot
        conn.execute(
            "INSERT INTO wallet (wtype,amount,description) VALUES (?,?,?)",
            ("in", amount, f"PIX recebido user {uid}")
        )


# ═══════════════════════════════════════════════════
#                    TECLADOS
# ═══════════════════════════════════════════════════

def kb_main(is_admin: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📦 VER CATÁLOGO", callback_data="catalog"),
         InlineKeyboardButton("💎 RECARGA / PIX", callback_data="recharge")],
        [InlineKeyboardButton("👤 MEU PERFIL", callback_data="profile"),
         InlineKeyboardButton("🎁 INDICAR AMIGOS", callback_data="referral")],
        [InlineKeyboardButton("🎫 GIFT CARD", callback_data="giftcard")],
        [InlineKeyboardButton("🏆 RANKING VIP", callback_data="ranking"),
         InlineKeyboardButton("📺 JOGOS DE HOJE", callback_data="games")],
        [InlineKeyboardButton("🎬 FILMES EM ALTA", callback_data="movies")],
        [InlineKeyboardButton("📋 ESTOQUE DISPONÍVEL", callback_data="stock_view"),
         InlineKeyboardButton("👥 COMUNIDADE VIP", url=get_cfg("vip_link","https://t.me/+link"))],
        [InlineKeyboardButton("💬 SUPORTE", url=get_cfg("support_link","https://t.me/suporte")),
         InlineKeyboardButton("📜 TERMOS DE USO", callback_data="terms")],
        [InlineKeyboardButton("🤖 ALUGAR SEU BOT", url=get_cfg("rent_bot_link","https://t.me/contato")),
         InlineKeyboardButton("🌐 LOJA WEB", url=get_cfg("web_link","https://loja.com"))],
    ]
    return InlineKeyboardMarkup(rows)

def kb_back(to: str = "start") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("↩️ VOLTAR", callback_data=to)]])

def kb_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📦 ESTOQUE",       callback_data="adm_stock"),
         InlineKeyboardButton("👥 USUÁRIOS",       callback_data="adm_users")],
        [InlineKeyboardButton("✏️ EDITAR TEXTOS", callback_data="adm_texts"),
         InlineKeyboardButton("🔘 EDITAR BOTÕES",  callback_data="adm_buttons")],
        [InlineKeyboardButton("💰 FINANCEIRO",     callback_data="adm_finance"),
         InlineKeyboardButton("🎫 GIFT CARDS",     callback_data="adm_gifts")],
        [InlineKeyboardButton("📢 BROADCAST",      callback_data="adm_broadcast"),
         InlineKeyboardButton("📊 ESTATÍSTICAS",   callback_data="adm_stats")],
        [InlineKeyboardButton("💳 CARTEIRA BOT",   callback_data="adm_wallet"),
         InlineKeyboardButton("🔑 APIs/CONFIG",    callback_data="adm_apis")],
        [InlineKeyboardButton("🔗 EDITAR LINKS",   callback_data="adm_links")],
        [InlineKeyboardButton("↩️ VOLTAR AO MENU", callback_data="start")],
    ])

def kb_stock_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Adicionar Produto",    callback_data="adm_add_product")],
        [InlineKeyboardButton("📥 Adicionar Estoque",   callback_data="adm_add_stock")],
        [InlineKeyboardButton("🗑️ Excluir um Estoque",  callback_data="adm_del_stock")],
        [InlineKeyboardButton("❌ Remover Produto",     callback_data="adm_rem_product")],
        [InlineKeyboardButton("🗑️ Apagar tudo",         callback_data="adm_clear_all")],
        [InlineKeyboardButton("💲 Alterar Preço",       callback_data="adm_change_price")],
        [InlineKeyboardButton("📋 Alterar Todos",       callback_data="adm_change_all")],
        [InlineKeyboardButton("📋 Ver Estoque",         callback_data="adm_view_stock")],
        [InlineKeyboardButton("↩️ Voltar",              callback_data="admin")],
    ])

def kb_texts_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 TEXTO DO PIX MANUAL",  callback_data="edit_pix_msg")],
        [InlineKeyboardButton("📝 TEXTO DO MENU/START",  callback_data="edit_start_msg")],
        [InlineKeyboardButton("🛒 TEXTO DE COMPRA",      callback_data="edit_purchase_msg")],
        [InlineKeyboardButton("🆘 TEXTO DO SUPORTE",     callback_data="edit_support_msg")],
        [InlineKeyboardButton("⚠️ TEXTO INFORMAÇÕES",    callback_data="edit_info_msg")],
        [InlineKeyboardButton("📜 TERMOS DE USO",        callback_data="edit_terms_msg")],
        [InlineKeyboardButton("🎬 FILMES EM ALTA",       callback_data="edit_movies_msg")],
        [InlineKeyboardButton("🎮 JOGOS DE HOJE",        callback_data="edit_games_msg")],
        [InlineKeyboardButton("↩️ VOLTAR",               callback_data="admin")],
    ])

def kb_pix_values() -> InlineKeyboardMarkup:
    return kb_payment_type()

def kb_payment_type() -> InlineKeyboardMarkup:
    vals = [5,10,15,20,25,30,50,100,150,200,300,500]
    rows = []
    row  = []
    for v in vals:
        row.append(InlineKeyboardButton(f"R$ {v}", callback_data=f"pix_val_{v}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton("✏️ Valor personalizado", callback_data="pix_custom")])
    rows.append([InlineKeyboardButton("↩️ VOLTAR",              callback_data="start")])
    return InlineKeyboardMarkup(rows)

def kb_apis() -> InlineKeyboardMarkup:
    active = get_cfg("active_payment", "manual")
    def mark(p): return "✅ " if active == p else ""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("━━ SELECIONAR API ATIVA ━━",       callback_data="noop")],
        [InlineKeyboardButton(f"{mark('manual')}🔑 Manual (Ng Cash)",   callback_data="set_provider_manual")],
        [InlineKeyboardButton(f"{mark('asaas')}💳 Asaas",               callback_data="set_provider_asaas")],
        [InlineKeyboardButton(f"{mark('mercadopago')}💳 Mercado Pago",  callback_data="set_provider_mercadopago")],
        [InlineKeyboardButton(f"{mark('pagbank')}💳 PagBank",           callback_data="set_provider_pagbank")],
        [InlineKeyboardButton(f"{mark('efibank')}💳 EfiBank/Gerencianet", callback_data="set_provider_efibank")],
        [InlineKeyboardButton(f"{mark('suitpay')}💳 SuitPay",           callback_data="set_provider_suitpay")],
        [InlineKeyboardButton(f"{mark('primepag')}💳 PrimePag",         callback_data="set_provider_primepag")],
        [InlineKeyboardButton(f"{mark('pushinpay')}💳 Pushin Pay",      callback_data="set_provider_pushinpay")],
        [InlineKeyboardButton("━━ CONFIGURAR CHAVES ━━",           callback_data="noop")],
        [InlineKeyboardButton("✏️ Chave PIX (Manual)",             callback_data="api_edit_pix_key")],
        [InlineKeyboardButton("✏️ Tipo chave PIX",                 callback_data="api_edit_pix_type")],
        [InlineKeyboardButton("✏️ Asaas API Key",                  callback_data="api_edit_asaas_key")],
        [InlineKeyboardButton("✏️ Mercado Pago Token",             callback_data="api_edit_mp_token")],
        [InlineKeyboardButton("✏️ PagBank Token",                  callback_data="api_edit_pagbank_token")],
        [InlineKeyboardButton("✏️ EfiBank Client ID",              callback_data="api_edit_efibank_id")],
        [InlineKeyboardButton("✏️ EfiBank Client Secret",          callback_data="api_edit_efibank_secret")],
        [InlineKeyboardButton("✏️ SuitPay Email",                  callback_data="api_edit_suitpay_email")],
        [InlineKeyboardButton("✏️ SuitPay Token",                  callback_data="api_edit_suitpay_token")],
        [InlineKeyboardButton("✏️ PrimePag Token",                 callback_data="api_edit_primepag_token")],
        [InlineKeyboardButton("✏️ Pushin Pay Token",               callback_data="api_edit_pushinpay_token")],
        [InlineKeyboardButton("↩️ VOLTAR",                         callback_data="admin")],
    ])

def kb_links_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 SUPORTE",        callback_data="edit_support_link")],
        [InlineKeyboardButton("👥 COMUNIDADE VIP", callback_data="edit_vip_link")],
        [InlineKeyboardButton("🤖 ALUGAR BOT",     callback_data="edit_rent_link")],
        [InlineKeyboardButton("🌐 LOJA WEB",        callback_data="edit_web_link")],
        [InlineKeyboardButton("↩️ VOLTAR",          callback_data="admin")],
    ])


# ═══════════════════════════════════════════════════
#                    HANDLERS
# ═══════════════════════════════════════════════════

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u    = update.effective_user
    args = ctx.args or []
    ref  = int(args[0]) if args and args[0].isdigit() else None
    upsert_user(u.id, u.username or "", u.first_name or "", ref)
    user = get_user(u.id)
    if user and user["is_banned"]:
        await update.message.reply_text("🚫 Você foi banido.")
        return
    await _send_start(update, ctx, u.id, edit=False)

async def cmd_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Acesso negado.")
        return
    await update.message.reply_text(
        f"⚙️ <b>PAINEL ADM — {BOT_NAME}</b>\n\nEscolha uma opção:",
        reply_markup=kb_admin(), parse_mode=ParseMode.HTML
    )

async def cmd_pix(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    user = get_user(uid)
    if not user:
        upsert_user(uid, update.effective_user.username or "", update.effective_user.first_name or "")
        user = get_user(uid)
    await _pix_menu(update, ctx, edit=False)

async def cmd_saldo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    user = get_user(uid)
    bal  = user["balance"] if user else 0
    await update.message.reply_text(
        f"💰 <b>Seu saldo:</b> R$ {bal:.2f}", parse_mode=ParseMode.HTML
    )

async def cmd_estoque(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    produtos = get_products()
    if not produtos:
        await update.message.reply_text(
            "📦 <b>ESTOQUE</b>\n\nNenhum produto disponível no momento.",
            parse_mode=ParseMode.HTML
        )
        return
    linhas = ["📦 <b>ESTOQUE DA LOJA</b>\n"]
    categoria_atual = None
    for p in produtos:
        if p["category"] != categoria_atual:
            categoria_atual = p["category"]
            linhas.append(f"\n🏷️ <b>{categoria_atual}</b>")
        status = f"✅ {p['stock']} un." if p["stock"] > 0 else "❌ Esgotado"
        linhas.append(f"  • {p['name']} — R$ {p['price']:.2f} | {status}")
    await update.message.reply_text(
        "\n".join(linhas), parse_mode=ParseMode.HTML
    )

async def cmd_giftcard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    user = get_user(uid)
    if not user:
        upsert_user(uid, update.effective_user.username or "", update.effective_user.first_name or "")
        user = get_user(uid)
    args = ctx.args or []
    if not args:
        await update.message.reply_text(
            "🎫 <b>RESGATAR GIFT CARD</b>\n\n"
            "Use o comando assim:\n"
            "<code>/giftcard SEU-CODIGO</code>",
            parse_mode=ParseMode.HTML
        )
        return
    codigo = args[0].strip().upper()
    valor  = redeem_gift(codigo, uid)
    if valor is None:
        await update.message.reply_text(
            "❌ <b>Código inválido ou já utilizado.</b>\n\nVerifique o código e tente novamente.",
            parse_mode=ParseMode.HTML
        )
    else:
        saldo = get_user(uid)["balance"]
        await update.message.reply_text(
            f"✅ <b>GIFT CARD RESGATADO!</b>\n\n"
            f"🎫 Código: <code>{codigo}</code>\n"
            f"💵 Valor creditado: R$ {valor:.2f}\n"
            f"💰 Saldo atual: R$ {saldo:.2f}",
            parse_mode=ParseMode.HTML
        )


# ── Callback central ────────────────────────────────

async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q    = update.callback_query
    data = q.data
    uid  = q.from_user.id
    user = get_user(uid)
    if not user:
        upsert_user(uid, q.from_user.username or "", q.from_user.first_name or "")
        user = get_user(uid)
    if user and user["is_banned"]:
        await q.answer("🚫 Você foi banido!", show_alert=True); return

    await q.answer()
    is_admin = uid in ADMIN_IDS

    # ── NOOP (botões de separador decorativo) ──────
    if data == "noop":
        return

    # ── MENU PRINCIPAL ─────────────────────────────
    if data == "start":
        await _send_start(update, ctx, uid, edit=True)

    elif data == "catalog":
        await _show_catalog(q, ctx)

    elif data.startswith("cat_"):
        await _show_category(q, ctx, data[4:])

    elif data.startswith("prod_"):
        await _show_product(q, ctx, int(data[5:]))

    elif data.startswith("buy_"):
        await _process_buy(q, ctx, uid, int(data[4:]))

    elif data == "recharge":
        await _pix_menu(update, ctx, edit=True)

    elif data.startswith("pix_val_"):
        amount = float(data[8:])
        await _generate_pix(q, ctx, uid, amount)

    elif data == "pix_custom":
        ctx.user_data["await"] = "pix_amount"
        await q.edit_message_text(
            f"💰 <b>VALOR PERSONALIZADO</b>\n\nDigite o valor desejado:\n"
            f"(mínimo R$ {get_cfg('min_pix','1.00')})\n\nEx: <code>25.50</code>",
            reply_markup=kb_back("recharge"), parse_mode=ParseMode.HTML
        )

    elif data == "profile":
        await _show_profile(q, ctx, uid)

    elif data == "history":
        await _show_history(q, uid)

    elif data == "redeem_points":
        await _redeem_points(q, uid)

    elif data == "referral":
        await _show_referral(q, ctx, uid)

    elif data == "withdraw":
        await _withdraw_menu(q, ctx, uid)

    elif data == "giftcard":
        ctx.user_data["await"] = "gift_code"
        await q.edit_message_text(
            "🎫 <b>RESGATAR GIFT CARD</b>\n\nDigite o código do seu gift card:",
            reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
        )

    elif data == "ranking":
        await _show_ranking(q)

    elif data == "games":
        await _show_games(q)

    elif data in ("games_today","games_tomorrow"):
        day = "HOJE" if data=="games_today" else "AMANHÃ"
        await q.edit_message_text(
            f"📺 <b>JOGOS DE {day}</b>\n\n"
            "Para ver a grade completa de transmissões, assine um dos nossos pacotes IPTV!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📺 VER IPTV", callback_data="cat_IPTV")],
                [InlineKeyboardButton("↩️ VOLTAR",   callback_data="games")]
            ]), parse_mode=ParseMode.HTML
        )

    elif data == "movies":
        await _show_movies(q)

    elif data == "movies_next":
        await q.answer("Mais filmes em breve! 🎬")

    elif data == "stock_view":
        cats  = get_categories()
        total = get_stock_count()
        text  = f"📊 <b>ESTOQUE DISPONÍVEL</b>\n\nTotal: {total} itens\n\n"
        for c in cats:
            prods = get_products(c)
            cnt   = sum(p["stock"] for p in prods)
            text += f"📁 {c}: {cnt} disponíveis\n"
        await q.edit_message_text(text, reply_markup=kb_back("start"), parse_mode=ParseMode.HTML)

    elif data == "terms":
        await q.edit_message_text(
            get_cfg("terms_msg"), reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN ──────────────────────────────────────
    elif data == "admin":
        if not is_admin: await q.answer("❌"); return
        await q.edit_message_text(
            f"⚙️ <b>PAINEL ADM</b>\n\nEscolha:",
            reply_markup=kb_admin(), parse_mode=ParseMode.HTML
        )

    elif data == "adm_stock":
        if not is_admin: return
        total = get_stock_count()
        await q.edit_message_text(
            f"📦 <b>ESTOQUE: {total} itens</b>\n\nEscolha:",
            reply_markup=kb_stock_admin(), parse_mode=ParseMode.HTML
        )

    elif data == "adm_add_product":
        if not is_admin: return
        ctx.user_data["await"] = "adm_add_product"
        await q.edit_message_text(
            "➕ <b>ADICIONAR PRODUTO</b>\n\n"
            "Envie no formato:\n"
            "<code>Nome | Descrição | Preço | Categoria | Tipo | Duração</code>\n\n"
            "Tipos: <code>login</code> / <code>group</code> / <code>drive</code> / <code>code</code>\n\n"
            "Exemplo:\n"
            "<code>Netflix Premium | Conta compartilhada | 15.00 | Streaming | login | 30</code>",
            reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_add_stock":
        if not is_admin: return
        prods = get_products()
        if not prods:
            await q.answer("Nenhum produto cadastrado!"); return
        kb = [[InlineKeyboardButton(f"{p['name']} (R${p['price']:.2f})", callback_data=f"sel_stock_{p['id']}")] for p in prods]
        kb.append([InlineKeyboardButton("↩️ Voltar", callback_data="adm_stock")])
        await q.edit_message_text("📥 <b>SELECIONE O PRODUTO:</b>",
                                  reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data.startswith("sel_stock_"):
        if not is_admin: return
        pid = int(data[10:])
        ctx.user_data["await"]       = "adm_stock_content"
        ctx.user_data["stock_pid"]   = pid
        prod = get_product(pid)
        await q.edit_message_text(
            f"📥 <b>ADICIONAR ESTOQUE: {prod['name']}</b>\n\n"
            "Envie os dados no formato:\n"
            "<code>NOME===VALOR===DESCRIÇÃO===EMAIL===SENHA===DURAÇÃO</code>\n\n"
            "Exemplo:\n"
            "<code>NETFLIX===29,90===Conta Netflix===email@dominio.com===senha123===30 dias</code>\n\n"
            "💡 Envie vários produtos, um por linha.",
            reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_del_stock":
        if not is_admin: return
        ctx.user_data["await"] = "adm_del_stock"
        await q.edit_message_text(
            "🗑️ <b>EXCLUIR UM ESTOQUE</b>\n\n"
            "Informe o nome e email:\n"
            "<code>NOMEPRODUTO===email@dominio.com</code>",
            reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_rem_product":
        if not is_admin: return
        prods = get_products()
        if not prods:
            await q.answer("Nenhum produto."); return
        kb = [[InlineKeyboardButton(f"❌ {p['name']} ({p['stock']} un)", callback_data=f"confirm_del_{p['id']}")] for p in prods]
        kb.append([InlineKeyboardButton("↩️ Voltar", callback_data="adm_stock")])
        await q.edit_message_text("❌ <b>REMOVER PRODUTO:</b>",
                                  reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data.startswith("confirm_del_"):
        if not is_admin: return
        pid  = int(data[12:])
        prod = get_product(pid)
        if prod:
            await q.edit_message_text(
                f"⚠️ <b>CONFIRMAR EXCLUSÃO</b>\n\nProduto: {prod['name']}\nEstoque: {prod['stock']}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ SIM, EXCLUIR",  callback_data=f"do_del_{pid}"),
                     InlineKeyboardButton("❌ CANCELAR",      callback_data="adm_stock")]
                ]), parse_mode=ParseMode.HTML
            )

    elif data.startswith("do_del_"):
        if not is_admin: return
        delete_product(int(data[7:]))
        await q.answer("✅ Produto removido!")
        await q.edit_message_text("✅ Produto removido!", reply_markup=kb_back("adm_stock"))

    elif data == "adm_clear_all":
        if not is_admin: return
        await q.edit_message_text(
            "⚠️ <b>APAGAR TODOS OS PRODUTOS?</b>\nEssa ação é irreversível!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ SIM", callback_data="do_clear_all"),
                 InlineKeyboardButton("❌ NÃO", callback_data="adm_stock")]
            ]), parse_mode=ParseMode.HTML
        )

    elif data == "do_clear_all":
        if not is_admin: return
        clear_all_products()
        await q.answer("✅ Estoque apagado!")
        await q.edit_message_text("✅ Tudo apagado!", reply_markup=kb_back("adm_stock"))

    elif data == "adm_change_price":
        if not is_admin: return
        prods = get_products()
        if not prods:
            await q.answer("Nenhum produto."); return
        kb = [[InlineKeyboardButton(f"{p['name']} - R${p['price']:.2f}", callback_data=f"chprice_{p['id']}")] for p in prods]
        kb.append([InlineKeyboardButton("↩️ Voltar", callback_data="adm_stock")])
        await q.edit_message_text("💲 <b>ESCOLHA O PRODUTO:</b>",
                                  reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data.startswith("chprice_"):
        if not is_admin: return
        pid = int(data[8:])
        ctx.user_data["await"]      = "adm_change_price"
        ctx.user_data["price_pid"]  = pid
        prod = get_product(pid)
        await q.edit_message_text(
            f"💲 <b>NOVO PREÇO: {prod['name']}</b>\n\nEnvie o valor:\n<code>19.90</code>",
            reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_change_all":
        if not is_admin: return
        ctx.user_data["await"] = "adm_change_all_prices"
        await q.edit_message_text(
            "📋 <b>ALTERAR TODOS OS PREÇOS</b>\n\nEnvie o novo valor:\n<code>19.90</code>",
            reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_view_stock":
        if not is_admin: return
        prods = get_products()
        text  = "📋 <b>ESTOQUE ATUAL</b>\n\n"
        for p in prods:
            text += f"{'✅' if p['stock']>0 else '❌'} {p['name']} — R${p['price']:.2f} [{p['stock']} un]\n"
        if not prods:
            text += "Nenhum produto cadastrado."
        await q.edit_message_text(text, reply_markup=kb_back("adm_stock"), parse_mode=ParseMode.HTML)

    # ── ADMIN TEXTOS ─────────────────────────────────
    elif data == "adm_texts":
        if not is_admin: return
        await q.edit_message_text(
            "✏️ <b>CONFIGURAÇÕES AVANÇADAS</b>\n\n"
            "🚫 ATENÇÃO: alterações são irreversíveis!\n\n"
            "🔑 <b>VARIÁVEIS disponíveis no START:</b>\n"
            "{first_name} {username} {id} {saldo} {indicacoes}\n\n"
            "🔑 <b>VARIÁVEIS disponíveis na COMPRA:</b>\n"
            "{nome} {valor} {saldo} {email} {senha} {duracao} {data_compra} {descricao}",
            reply_markup=kb_texts_admin(), parse_mode=ParseMode.HTML
        )

    elif data.startswith("edit_"):
        if not is_admin: return
        key_map = {
            "edit_pix_msg":      "pix_msg",
            "edit_start_msg":    "start_msg",
            "edit_purchase_msg": "purchase_msg",
            "edit_support_msg":  "support_msg",
            "edit_info_msg":     "info_msg",
            "edit_terms_msg":    "terms_msg",
        }
        cfg_key = key_map.get(data,"")
        if cfg_key:
            ctx.user_data["await"]      = "edit_text"
            ctx.user_data["edit_cfgkey"]= cfg_key
            cur = get_cfg(cfg_key)
            await q.edit_message_text(
                f"✏️ <b>EDITAR: {cfg_key}</b>\n\n"
                f"<b>Atual (primeiros 300 chars):</b>\n<code>{cur[:300]}</code>\n\n"
                "Envie o NOVO texto:",
                reply_markup=kb_back("adm_texts"), parse_mode=ParseMode.HTML
            )

    # ── ADMIN BOTÕES ────────────────────────────────
    elif data == "adm_buttons":
        if not is_admin: return
        ctx.user_data["await"] = None
        with db() as conn:
            btns = conn.execute("SELECT id,label,action,url FROM custom_buttons WHERE is_active=1 ORDER BY position").fetchall()
        text = "🔘 <b>BOTÕES CUSTOMIZADOS</b>\n\nBotões ativos:\n"
        for b in btns:
            text += f"• {b[1]} → {b[2] or b[3]}\n"
        kb = [
            [InlineKeyboardButton("➕ Adicionar Botão",   callback_data="adm_add_btn")],
            [InlineKeyboardButton("❌ Remover Botão",     callback_data="adm_rem_btn")],
            [InlineKeyboardButton("↩️ Voltar",             callback_data="admin")],
        ]
        await q.edit_message_text(text or "Nenhum botão.", reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data == "adm_add_btn":
        if not is_admin: return
        ctx.user_data["await"] = "adm_add_button"
        await q.edit_message_text(
            "➕ <b>ADICIONAR BOTÃO</b>\n\n"
            "Envie no formato:\n"
            "<code>Texto do Botão | URL ou callback</code>\n\n"
            "Exemplo com URL:\n<code>🌐 Meu Site | https://meusite.com</code>\n\n"
            "Exemplo callback:\n<code>📋 Catálogo | catalog</code>",
            reply_markup=kb_back("adm_buttons"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_rem_btn":
        if not is_admin: return
        with db() as conn:
            btns = conn.execute("SELECT id,label FROM custom_buttons WHERE is_active=1").fetchall()
        if not btns:
            await q.answer("Nenhum botão customizado."); return
        kb = [[InlineKeyboardButton(f"❌ {b[1]}", callback_data=f"do_rem_btn_{b[0]}")] for b in btns]
        kb.append([InlineKeyboardButton("↩️ Voltar", callback_data="adm_buttons")])
        await q.edit_message_text("❌ <b>REMOVER BOTÃO:</b>",
                                  reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data.startswith("do_rem_btn_"):
        if not is_admin: return
        bid = int(data[11:])
        with db() as conn:
            conn.execute("UPDATE custom_buttons SET is_active=0 WHERE id=?", (bid,))
        await q.answer("✅ Botão removido!")
        await q.edit_message_text("✅ Botão removido!", reply_markup=kb_back("adm_buttons"))

    # ── ADMIN USUÁRIOS ───────────────────────────────
    elif data == "adm_users":
        if not is_admin: return
        with db() as conn:
            total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            vips  = conn.execute("SELECT COUNT(*) FROM users WHERE is_vip=1").fetchone()[0]
            bal   = conn.execute("SELECT COALESCE(SUM(balance),0) FROM users").fetchone()[0]
        kb = [
            [InlineKeyboardButton("➕ Adicionar Saldo",  callback_data="adm_add_bal"),
             InlineKeyboardButton("➖ Remover Saldo",    callback_data="adm_rem_bal")],
            [InlineKeyboardButton("🚫 Banir",             callback_data="adm_ban"),
             InlineKeyboardButton("✅ Desbanir",          callback_data="adm_unban")],
            [InlineKeyboardButton("👑 Dar VIP",           callback_data="adm_vip"),
             InlineKeyboardButton("📋 Listar",            callback_data="adm_list_users")],
            [InlineKeyboardButton("🔍 Buscar usuário",    callback_data="adm_search_user")],
            [InlineKeyboardButton("↩️ Voltar",            callback_data="admin")],
        ]
        await q.edit_message_text(
            f"👥 <b>USUÁRIOS</b>\n\nTotal: {total}\nVIPs: {vips}\nSaldo total: R$ {bal:.2f}",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML
        )

    elif data in ("adm_add_bal","adm_rem_bal","adm_ban","adm_unban","adm_vip","adm_search_user"):
        if not is_admin: return
        action_map = {
            "adm_add_bal":     ("adm_action_add_bal",    "➕ <b>ADICIONAR SALDO</b>\n\nFormato: <code>ID | VALOR</code>\nEx: <code>123456789 | 50.00</code>"),
            "adm_rem_bal":     ("adm_action_rem_bal",    "➖ <b>REMOVER SALDO</b>\n\nFormato: <code>ID | VALOR</code>"),
            "adm_ban":         ("adm_action_ban",        "🚫 <b>BANIR</b>\n\nEnvie o ID do usuário:"),
            "adm_unban":       ("adm_action_unban",      "✅ <b>DESBANIR</b>\n\nEnvie o ID do usuário:"),
            "adm_vip":         ("adm_action_vip",        "👑 <b>DAR VIP</b>\n\nEnvie o ID do usuário:"),
            "adm_search_user": ("adm_action_search",     "🔍 <b>BUSCAR USUÁRIO</b>\n\nEnvie o ID ou @username:"),
        }
        awit, txt = action_map[data]
        ctx.user_data["await"] = awit
        await q.edit_message_text(txt, reply_markup=kb_back("adm_users"), parse_mode=ParseMode.HTML)

    elif data == "adm_list_users":
        if not is_admin: return
        with db() as conn:
            rows = conn.execute(
                "SELECT user_id,first_name,balance,purchases,is_vip FROM users ORDER BY balance DESC LIMIT 20"
            ).fetchall()
        text = "📋 <b>TOP 20 USUÁRIOS</b>\n\n"
        for r in rows:
            vip = "👑" if r[4] else "👤"
            text += f"{vip} {r[1]} (ID:{r[0]}) — R${r[2]:.2f} | {r[3]} compras\n"
        await q.edit_message_text(text or "Vazio.", reply_markup=kb_back("adm_users"), parse_mode=ParseMode.HTML)

    # ── ADMIN PIX APROVAÇÃO MANUAL ────────────────────
    elif data.startswith("approve_pix_"):
        if not is_admin: return
        parts  = data.split("_")
        pix_uid= int(parts[2])
        db_id  = int(parts[3])
        amount = float(parts[4])
        confirm_pix_db(db_id, pix_uid, amount)
        await q.edit_message_text(f"✅ PIX de R$ {amount:.2f} aprovado para user {pix_uid}!")
        try:
            await ctx.bot.send_message(
                pix_uid,
                f"✅ <b>PAGAMENTO CONFIRMADO!</b>\n\n"
                f"💰 R$ {amount:.2f} adicionado ao seu saldo!\n"
                f"Acesse o menu para comprar: /start",
                parse_mode=ParseMode.HTML
            )
        except: pass

    elif data.startswith("reject_pix_"):
        if not is_admin: return
        parts  = data.split("_")
        pix_uid= int(parts[2])
        db_id  = int(parts[3])
        with db() as conn:
            conn.execute("UPDATE pix_pending SET status='rejected' WHERE id=?", (db_id,))
        await q.edit_message_text(f"❌ PIX rejeitado para user {pix_uid}.")
        try:
            await ctx.bot.send_message(pix_uid, "❌ Seu pagamento foi rejeitado. Entre em contato com o suporte.")
        except: pass

    # ── ADMIN FINANCEIRO ─────────────────────────────
    elif data == "adm_finance":
        if not is_admin: return
        with db() as conn:
            pix_in   = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE ttype='pix_in' AND status='completed'").fetchone()[0]
            sales    = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE ttype='purchase' AND status='completed'").fetchone()[0]
            orders   = conn.execute("SELECT COUNT(*) FROM transactions WHERE ttype='purchase' AND status='completed'").fetchone()[0]
            today_p  = conn.execute("SELECT COALESCE(SUM(amount),0) FROM pix_pending WHERE status='completed' AND DATE(created_at)=DATE('now')").fetchone()[0]
            pending  = conn.execute("SELECT COALESCE(SUM(amount),0) FROM withdrawals WHERE status='pending'").fetchone()[0]
        await q.edit_message_text(
            f"💰 <b>FINANCEIRO</b>\n\n"
            f"📊 Total PIX recebido: R$ {pix_in:.2f}\n"
            f"🛒 Total em vendas: R$ {sales:.2f}\n"
            f"📦 Total pedidos: {orders}\n"
            f"💎 PIX hoje: R$ {today_p:.2f}\n"
            f"💸 Saques pendentes: R$ {pending:.2f}",
            reply_markup=kb_back("admin"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN GIFT CARDS ─────────────────────────────
    elif data == "adm_gifts":
        if not is_admin: return
        with db() as conn:
            ativos = conn.execute("SELECT COUNT(*) FROM gift_cards WHERE is_used=0").fetchone()[0]
            usados = conn.execute("SELECT COUNT(*) FROM gift_cards WHERE is_used=1").fetchone()[0]
        kb = [
            [InlineKeyboardButton("🎫 Criar Gift Card",  callback_data="adm_create_gift")],
            [InlineKeyboardButton("📋 Listar Gift Cards", callback_data="adm_list_gifts")],
            [InlineKeyboardButton("↩️ Voltar",            callback_data="admin")],
        ]
        await q.edit_message_text(
            f"🎫 <b>GIFT CARDS</b>\n\nAtivos: {ativos}\nUsados: {usados}",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML
        )

    elif data == "adm_create_gift":
        if not is_admin: return
        ctx.user_data["await"] = "adm_create_gift"
        await q.edit_message_text(
            "🎫 <b>CRIAR GIFT CARD</b>\n\nEnvie o valor:\n<code>25.00</code>",
            reply_markup=kb_back("adm_gifts"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_list_gifts":
        if not is_admin: return
        with db() as conn:
            rows = conn.execute("SELECT code,value,is_used FROM gift_cards ORDER BY created_at DESC LIMIT 20").fetchall()
        text = "🎫 <b>GIFT CARDS (últimos 20)</b>\n\n"
        for r in rows:
            s = "✅ Ativo" if not r[2] else "❌ Usado"
            text += f"<code>{r[0]}</code> | R$ {r[1]:.2f} | {s}\n"
        await q.edit_message_text(text or "Nenhum.", reply_markup=kb_back("adm_gifts"), parse_mode=ParseMode.HTML)

    # ── ADMIN BROADCAST ──────────────────────────────
    elif data == "adm_broadcast":
        if not is_admin: return
        ctx.user_data["await"] = "adm_broadcast"
        await q.edit_message_text(
            "📢 <b>BROADCAST</b>\n\nEnvie a mensagem para todos os usuários.\nSuporta HTML.",
            reply_markup=kb_back("admin"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN STATS ──────────────────────────────────
    elif data == "adm_stats":
        if not is_admin: return
        with db() as conn:
            users   = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            prods   = conn.execute("SELECT COUNT(*) FROM products WHERE is_active=1").fetchone()[0]
            stock   = conn.execute("SELECT COUNT(*) FROM stock WHERE is_sold=0").fetchone()[0]
            sold    = conn.execute("SELECT COUNT(*) FROM stock WHERE is_sold=1").fetchone()[0]
            revenue = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE ttype='purchase' AND status='completed'").fetchone()[0]
            today_s = conn.execute("SELECT COUNT(*) FROM transactions WHERE ttype='purchase' AND DATE(created_at)=DATE('now')").fetchone()[0]
            week_r  = conn.execute("SELECT COALESCE(SUM(amount),0) FROM pix_pending WHERE status='completed' AND created_at>=datetime('now','-7 days')").fetchone()[0]
        await q.edit_message_text(
            f"📊 <b>ESTATÍSTICAS</b>\n\n"
            f"👥 Usuários: {users}\n"
            f"📦 Produtos: {prods}\n"
            f"📋 Estoque disponível: {stock}\n"
            f"✅ Itens vendidos: {sold}\n"
            f"💰 Receita total: R$ {revenue:.2f}\n"
            f"🛒 Vendas hoje: {today_s}\n"
            f"💎 Recarga últimos 7 dias: R$ {week_r:.2f}",
            reply_markup=kb_back("admin"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN CARTEIRA ───────────────────────────────
    elif data == "adm_wallet":
        if not is_admin: return
        w = get_wallet_balance()
        pix_key  = get_cfg("pix_key",      WALLET_PIX_KEY)
        pix_type = get_cfg("pix_key_type", WALLET_PIX_TYPE)
        kb = [
            [InlineKeyboardButton("💸 TRANSFERIR AGORA",     callback_data="adm_transfer_menu"),
             InlineKeyboardButton("✅ APROVAR SAQUES",        callback_data="adm_approve_withdrawals")],
            [InlineKeyboardButton("📋 EXTRATO HOJE",         callback_data="adm_wh_today"),
             InlineKeyboardButton("📅 EXTRATO SEMANA",       callback_data="adm_wh_week")],
            [InlineKeyboardButton("🗓️ EXTRATO MÊS",          callback_data="adm_wh_month"),
             InlineKeyboardButton("📊 EXTRATO COMPLETO",     callback_data="adm_wh_all")],
            [InlineKeyboardButton("🔑 EDITAR CHAVE PIX",     callback_data="adm_edit_pix_key"),
             InlineKeyboardButton("🏦 EDITAR BANCO",         callback_data="adm_edit_bank")],
            [InlineKeyboardButton("💰 RECEBIMENTOS PIX",     callback_data="adm_pix_received"),
             InlineKeyboardButton("📤 SAQUES APROVADOS",     callback_data="adm_approved_w")],
            [InlineKeyboardButton("↩️ VOLTAR",                callback_data="admin")],
        ]
        text = (
            f"💳 <b>CARTEIRA ANDRÉ STORE</b>\n"
            f"{'─'*30}\n\n"
            f"💚 <b>Entradas totais:</b> R$ {w['entradas']:.2f}\n"
            f"🔴 <b>Saídas totais:</b>   R$ {w['saidas']:.2f}\n"
            f"💎 <b>SALDO ATUAL:</b>     R$ {w['saldo']:.2f}\n\n"
            f"{'─'*30}\n"
            f"📅 <b>HOJE:</b>\n"
            f"  💚 Entradas: R$ {w['hoje_in']:.2f}\n"
            f"  🔴 Saídas:   R$ {w['hoje_out']:.2f}\n\n"
            f"📆 <b>ESTA SEMANA:</b> R$ {w['semana_in']:.2f}\n"
            f"🗓️ <b>ESTE MÊS:</b>    R$ {w['mes_in']:.2f}\n\n"
            f"{'─'*30}\n"
            f"💸 <b>Saques pendentes:</b> {w['pend_count']} (R$ {w['pend_value']:.2f})\n"
            f"⚡ <b>PIX recebidos:</b>    {w['pix_count']} (R$ {w['pix_total']:.2f})\n\n"
            f"🔑 <b>Chave PIX:</b> <code>{pix_key}</code>\n"
            f"📌 <b>Tipo:</b> {pix_type.upper()}"
        )
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    # ── Menu de transferência ────────────────────────
    elif data == "adm_transfer_menu":
        if not is_admin: return
        w = get_wallet_balance()
        ctx.user_data["await"]        = "adm_transfer"
        ctx.user_data["transfer_via"] = "manual"
        await q.edit_message_text(
            f"💸 <b>REGISTRAR TRANSFERÊNCIA</b>\n\n"
            f"💎 Saldo disponível: <b>R$ {w['saldo']:.2f}</b>\n\n"
            f"Envie no formato:\n"
            f"<code>VALOR | BANCO | TIPO_CHAVE | CHAVE | DESCRIÇÃO</code>\n\n"
            f"Ex: <code>200.00 | Nubank | CPF | 123.456.789-00 | Retirada pessoal</code>",
            reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML
        )

    # ── Aprovar saques ───────────────────────────────
    elif data == "adm_approve_withdrawals":
        if not is_admin: return
        with db() as conn:
            rows = conn.execute(
                "SELECT w.id,w.user_id,w.amount,w.pix_key,w.pix_type,u.first_name,w.created_at "
                "FROM withdrawals w JOIN users u ON u.user_id=w.user_id "
                "WHERE w.status='pending' ORDER BY w.id ASC LIMIT 10"
            ).fetchall()
        if not rows:
            await q.answer("✅ Nenhum saque pendente!"); return
        text = f"💸 <b>SAQUES PENDENTES ({len(rows)})</b>\n{'─'*25}\n\n"
        kb   = []
        for r in rows:
            date_str = r[6][:10] if r[6] else "N/A"
            text += (
                f"👤 <b>{r[5]}</b> (ID:{r[1]})\n"
                f"💰 R$ {r[2]:.2f} → {r[4].upper()}: <code>{r[3]}</code>\n"
                f"📅 {date_str}\n\n"
            )
            kb.append([
                InlineKeyboardButton(f"✅ {r[5]} R${r[2]:.2f}", callback_data=f"approve_w_{r[0]}_{r[1]}_{r[2]}"),
                InlineKeyboardButton("❌ Rejeitar",              callback_data=f"reject_w_{r[0]}_{r[1]}"),
            ])
        kb.append([InlineKeyboardButton("↩️ Voltar", callback_data="adm_wallet")])
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    elif data.startswith("approve_w_"):
        if not is_admin: return
        parts  = data.split("_")
        wid    = int(parts[2])
        wuid   = int(parts[3])
        wamt   = float(parts[4]) if len(parts) > 4 else 0.0
        with db() as conn:
            row = conn.execute(
                "SELECT amount,pix_key,pix_type FROM withdrawals WHERE id=?", (wid,)
            ).fetchone()
        if not row:
            await q.answer("❌ Saque não encontrado!"); return
        amount, pix_key_w, pix_type_w = row
        wamt = amount

        with db() as conn:
            conn.execute("UPDATE withdrawals SET status='approved' WHERE id=?", (wid,))
            conn.execute(
                "INSERT INTO wallet (wtype,amount,description) VALUES (?,?,?)",
                ("out", amount, f"Saque {pix_type_w}:{pix_key_w} user {wuid}")
            )
        await q.answer("✅ Saque aprovado!")
        try:
            await ctx.bot.send_message(
                wuid,
                f"✅ <b>SAQUE APROVADO!</b>\n\n"
                f"💰 R$ {amount:.2f}\n"
                f"🔑 {pix_type_w.upper()}: <code>{pix_key_w}</code>\n\n"
                f"⏳ O pagamento será realizado manualmente em breve.",
                parse_mode=ParseMode.HTML
            )
        except: pass
        await q.edit_message_text(
            f"✅ <b>SAQUE APROVADO</b>\n\n"
            f"👤 User: {wuid}\n💰 R$ {amount:.2f}\n🔑 {pix_type_w}: {pix_key_w}\n\n"
            f"🔔 Realize o pagamento via PIX manualmente.",
            reply_markup=kb_back("adm_approve_withdrawals"), parse_mode=ParseMode.HTML
        )

    elif data.startswith("reject_w_"):
        if not is_admin: return
        parts = data.split("_")
        wid, wuid = int(parts[2]), int(parts[3])
        with db() as conn:
            row = conn.execute("SELECT amount FROM withdrawals WHERE id=?", (wid,)).fetchone()
            if row:
                conn.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
                conn.execute(
                    "UPDATE users SET balance=balance+? WHERE user_id=?", (row[0], wuid)
                )
        await q.answer("❌ Saque rejeitado e saldo devolvido!")
        try:
            await ctx.bot.send_message(
                wuid,
                f"❌ <b>SAQUE REJEITADO</b>\n\n"
                f"Seu saldo de R$ {row[0]:.2f} foi devolvido.\n"
                f"Entre em contato com o suporte.",
                parse_mode=ParseMode.HTML
            )
        except: pass
        await q.edit_message_text(
            f"❌ Saque rejeitado. Saldo de R$ {row[0]:.2f} devolvido ao user {wuid}.",
            reply_markup=kb_back("adm_approve_withdrawals")
        )

    # ── Saques aprovados ─────────────────────────────
    elif data == "adm_approved_w":
        if not is_admin: return
        with db() as conn:
            rows = conn.execute(
                "SELECT w.user_id,w.amount,w.pix_key,w.pix_type,w.created_at,u.first_name "
                "FROM withdrawals w JOIN users u ON u.user_id=w.user_id "
                "WHERE w.status='approved' ORDER BY w.id DESC LIMIT 15"
            ).fetchall()
        text = "📤 <b>SAQUES APROVADOS (últimos 15)</b>\n\n"
        for r in rows:
            text += f"👤 {r[5]} | R$ {r[1]:.2f} | {r[3]}:{r[2]} | {r[4][:10]}\n"
        if not rows:
            text += "Nenhum saque aprovado ainda."
        await q.edit_message_text(text, reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML)

    # ── Recebimentos PIX ─────────────────────────────
    elif data == "adm_pix_received":
        if not is_admin: return
        with db() as conn:
            rows = conn.execute(
                "SELECT p.user_id,p.amount,p.provider,p.created_at,u.first_name "
                "FROM pix_pending p JOIN users u ON u.user_id=p.user_id "
                "WHERE p.status='completed' ORDER BY p.id DESC LIMIT 20"
            ).fetchall()
        text = "💚 <b>PIX RECEBIDOS (últimos 20)</b>\n\n"
        total = 0.0
        for r in rows:
            text += f"👤 {r[4]} | R$ {r[1]:.2f} | {r[2].upper()} | {r[3][:10]}\n"
            total += r[1]
        text += f"\n💰 <b>Total: R$ {total:.2f}</b>"
        if not rows:
            text += "Nenhum PIX recebido ainda."
        await q.edit_message_text(text, reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML)

    # ── Extrato por período ───────────────────────────
    elif data in ("adm_wh_today","adm_wh_week","adm_wh_month","adm_wh_all"):
        if not is_admin: return
        period_map = {
            "adm_wh_today": ("today", "HOJE"),
            "adm_wh_week":  ("week",  "ESTA SEMANA"),
            "adm_wh_month": ("month", "ESTE MÊS"),
            "adm_wh_all":   ("all",   "COMPLETO"),
        }
        period, period_name = period_map[data]
        hist = get_wallet_history(period, limit=25)

        total_in  = sum(h["amount"] for h in hist if h["type"]=="in")
        total_out = sum(h["amount"] for h in hist if h["type"]=="out")

        text = f"📋 <b>EXTRATO {period_name}</b>\n{'─'*25}\n\n"
        for h in hist:
            em  = "💚" if h["type"]=="in" else "🔴"
            sig = "+" if h["type"]=="in" else "-"
            dt  = h["date"][:10] if h["date"] else ""
            text += f"{em} {sig}R$ {h['amount']:.2f} | {h['desc'][:28]} | {dt}\n"

        text += (
            f"\n{'─'*25}\n"
            f"💚 Entradas: R$ {total_in:.2f}\n"
            f"🔴 Saídas:   R$ {total_out:.2f}\n"
            f"💎 Saldo:    R$ {total_in - total_out:.2f}"
        )
        if not hist:
            text += "Sem movimentações neste período."
        await q.edit_message_text(text, reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML)

    # ── Editar chave PIX do bot ───────────────────────
    elif data == "adm_edit_pix_key":
        if not is_admin: return
        ctx.user_data["await"]       = "edit_text"
        ctx.user_data["edit_cfgkey"] = "pix_key"
        await q.edit_message_text(
            f"🔑 <b>EDITAR CHAVE PIX DO BOT</b>\n\n"
            f"Chave atual: <code>{get_cfg('pix_key')}</code>\n\n"
            f"Envie a nova chave PIX:",
            reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML
        )

    elif data == "adm_edit_bank":
        if not is_admin: return
        ctx.user_data["await"]       = "edit_text"
        ctx.user_data["edit_cfgkey"] = "pix_key_type"
        await q.edit_message_text(
            f"🏦 <b>EDITAR TIPO DA CHAVE PIX</b>\n\n"
            f"Tipo atual: <b>{get_cfg('pix_key_type').upper()}</b>\n\n"
            f"Tipos disponíveis:\n"
            f"<code>cpf</code> <code>cnpj</code> <code>email</code> <code>telefone</code> <code>aleatoria</code>\n\n"
            f"Envie o novo tipo:",
            reply_markup=kb_back("adm_wallet"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN APIs ───────────────────────────────────
    elif data == "adm_apis":
        if not is_admin: return
        active   = get_cfg("active_payment", "manual")
        pix_key  = get_cfg("pix_key", WALLET_PIX_KEY)
        pix_type = get_cfg("pix_key_type", WALLET_PIX_TYPE)
        _key_preview = {
            "manual":      f"✅ Chave PIX: <code>{pix_key}</code> ({pix_type.upper()})",
            "asaas":       f"{'✅' if get_cfg('asaas_key') else '❌'} Asaas Key: {'configurado' if get_cfg('asaas_key') else 'não configurado'}",
            "mercadopago": f"{'✅' if get_cfg('mp_token') else '❌'} MP Token: {'configurado' if get_cfg('mp_token') else 'não configurado'}",
            "pagbank":     f"{'✅' if get_cfg('pagbank_token') else '❌'} PagBank Token: {'configurado' if get_cfg('pagbank_token') else 'não configurado'}",
            "efibank":     f"{'✅' if get_cfg('efibank_client_id') else '❌'} EfiBank: {'configurado' if get_cfg('efibank_client_id') else 'não configurado'}",
            "suitpay":     f"{'✅' if get_cfg('suitpay_token') else '❌'} SuitPay: {'configurado' if get_cfg('suitpay_token') else 'não configurado'}",
            "primepag":    f"{'✅' if get_cfg('primepag_token') else '❌'} PrimePag: {'configurado' if get_cfg('primepag_token') else 'não configurado'}",
            "pushinpay":   f"{'✅' if get_cfg('pushinpay_token') else '❌'} Pushin Pay: {'configurado' if get_cfg('pushinpay_token') else 'não configurado'}",
        }
        status_line = _key_preview.get(active, "")
        auto_note = "\n⚡ <b>Confirmação automática via polling (sem intervenção)</b>" if active != "manual" else "\n👆 <b>Cliente clica em JÁ PAGUEI para confirmar</b>"
        await q.edit_message_text(
            f"⚙️ <b>CONFIGURAÇÕES DE PAGAMENTO</b>\n\n"
            f"🟢 <b>API Ativa:</b> <code>{active.upper()}</code>\n"
            f"{status_line}\n"
            f"{auto_note}\n\n"
            f"Selecione a API desejada ou configure as chaves abaixo:",
            reply_markup=kb_apis(), parse_mode=ParseMode.HTML
        )

    elif data.startswith("set_provider_"):
        if not is_admin: return
        provider = data.replace("set_provider_", "")
        set_cfg("active_payment", provider)
        auto_note = "⚡ Confirmação automática ativada!" if provider != "manual" else "👆 Modo manual: cliente clica em JÁ PAGUEI."
        await q.answer(f"✅ API {provider.upper()} ativada! {auto_note}", show_alert=True)
        # Atualizar tela
        active = provider
        await q.edit_message_text(
            f"⚙️ <b>CONFIGURAÇÕES DE PAGAMENTO</b>\n\n"
            f"🟢 <b>API Ativa:</b> <code>{active.upper()}</code>\n\n"
            f"{'⚡ Confirmação automática via polling!' if active != 'manual' else '👆 Modo manual: cliente confirma manualmente.'}\n\n"
            f"Selecione a API desejada ou configure as chaves abaixo:",
            reply_markup=kb_apis(), parse_mode=ParseMode.HTML
        )

    elif data.startswith("api_edit_"):
        if not is_admin: return
        _TUTORIALS = {
            "api_edit_pix_key": (
                "pix_key",
                "🔑 <b>CHAVE PIX — Manual (Ng Cash)</b>\n\n"
                "Esta é a chave PIX que aparece para o cliente pagar.\n\n"
                "📌 <b>Tipos de chave aceitos:</b>\n"
                "• CPF: <code>000.000.000-00</code>\n"
                "• CNPJ: <code>00.000.000/0000-00</code>\n"
                "• E-mail: <code>seu@email.com</code>\n"
                "• Telefone: <code>+5511999999999</code>\n"
                "• Chave aleatória: <code>xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx</code>\n\n"
                "Envie a <b>chave PIX</b> que deseja usar:"
            ),
            "api_edit_pix_type": (
                "pix_key_type",
                "📌 <b>TIPO DA CHAVE PIX</b>\n\n"
                "Envie o tipo correspondente à sua chave:\n\n"
                "<code>cpf</code> — para chave CPF\n"
                "<code>cnpj</code> — para chave CNPJ\n"
                "<code>email</code> — para chave e-mail\n"
                "<code>telefone</code> — para chave telefone\n"
                "<code>aleatoria</code> — para chave aleatória\n\n"
                "Envie o <b>tipo</b> da chave:"
            ),
            "api_edit_asaas_key": (
                "asaas_key",
                "💳 <b>ASAAS — Como obter a API Key</b>\n\n"
                "1️⃣ Acesse <b>asaas.com</b> e faça login\n"
                "2️⃣ No menu lateral clique em <b>Configurações</b>\n"
                "3️⃣ Clique em <b>Integrações</b>\n"
                "4️⃣ Vá em <b>API Key</b>\n"
                "5️⃣ Clique em <b>Gerar nova chave</b> (ou copie a existente)\n"
                "6️⃣ A chave começa com <code>$aact_</code>\n\n"
                "⚠️ <b>Atenção:</b> Use o ambiente de produção (não sandbox)\n\n"
                "Cole aqui a sua <b>API Key do Asaas</b>:"
            ),
            "api_edit_mp_token": (
                "mp_token",
                "💳 <b>MERCADO PAGO — Como obter o Access Token</b>\n\n"
                "1️⃣ Acesse <b>mercadopago.com.br</b> e faça login\n"
                "2️⃣ Clique no seu perfil (canto superior direito)\n"
                "3️⃣ Vá em <b>Seu negócio → Configurações</b>\n"
                "4️⃣ Clique em <b>Credenciais</b>\n"
                "5️⃣ Selecione <b>Credenciais de produção</b>\n"
                "6️⃣ Copie o <b>Access Token</b> (começa com <code>APP_USR-</code>)\n\n"
                "⚠️ <b>Não use</b> o token de teste (começa com TEST-)\n\n"
                "Cole aqui o seu <b>Access Token do Mercado Pago</b>:"
            ),
            "api_edit_pagbank_token": (
                "pagbank_token",
                "💳 <b>PAGBANK — Como obter o Token</b>\n\n"
                "1️⃣ Acesse <b>developer.pagbank.com.br</b>\n"
                "2️⃣ Faça login com sua conta PagBank/PagSeguro\n"
                "3️⃣ No menu clique em <b>Minhas Aplicações</b>\n"
                "4️⃣ Crie uma nova aplicação ou clique na existente\n"
                "5️⃣ Vá em <b>Credenciais → Produção</b>\n"
                "6️⃣ Copie o <b>Token de Acesso</b>\n\n"
                "⚠️ <b>Certifique-se</b> que o PIX está habilitado na conta\n\n"
                "Cole aqui o seu <b>Token do PagBank</b>:"
            ),
            "api_edit_efibank_id": (
                "efibank_client_id",
                "💳 <b>EFIBANK/GERENCIANET — Como obter o Client ID</b>\n\n"
                "1️⃣ Acesse <b>app.sejaefi.com.br</b> e faça login\n"
                "2️⃣ No menu lateral vá em <b>API</b>\n"
                "3️⃣ Clique em <b>Criar aplicação</b> (se não tiver)\n"
                "4️⃣ Selecione as permissões: <b>cob.write, cob.read, pix.read</b>\n"
                "5️⃣ Clique em <b>Produção</b> (não Homologação)\n"
                "6️⃣ Copie o <b>Client ID</b>\n\n"
                "⚠️ Você precisará configurar também o <b>Client Secret</b> abaixo\n\n"
                "Cole aqui o seu <b>Client ID do EfiBank</b>:"
            ),
            "api_edit_efibank_secret": (
                "efibank_client_secret",
                "💳 <b>EFIBANK/GERENCIANET — Como obter o Client Secret</b>\n\n"
                "1️⃣ Acesse <b>app.sejaefi.com.br</b> e faça login\n"
                "2️⃣ No menu lateral vá em <b>API</b>\n"
                "3️⃣ Clique na sua aplicação criada\n"
                "4️⃣ Clique em <b>Produção</b>\n"
                "5️⃣ Copie o <b>Client Secret</b> (campo abaixo do Client ID)\n\n"
                "⚠️ O Client Secret só aparece uma vez ao criar — guarde em lugar seguro\n\n"
                "Cole aqui o seu <b>Client Secret do EfiBank</b>:"
            ),
            "api_edit_suitpay_email": (
                "suitpay_email",
                "💳 <b>SUITPAY — Email da conta</b>\n\n"
                "1️⃣ Acesse <b>suitpay.app</b> e faça login\n"
                "2️⃣ O email usado é o mesmo do seu cadastro SuitPay\n"
                "3️⃣ Você pode verificar em <b>Perfil → Minha Conta</b>\n\n"
                "📌 Este email é usado junto com o Token para autenticar\n\n"
                "Cole aqui o <b>email da sua conta SuitPay</b>:"
            ),
            "api_edit_suitpay_token": (
                "suitpay_token",
                "💳 <b>SUITPAY — Como obter o Token</b>\n\n"
                "1️⃣ Acesse <b>suitpay.app</b> e faça login\n"
                "2️⃣ No menu clique em <b>API / Integrações</b>\n"
                "3️⃣ Clique em <b>Gerar Token</b>\n"
                "4️⃣ Copie o token gerado\n\n"
                "⚠️ Configure também o <b>Email da conta</b> no campo acima\n"
                "📌 A autenticação usa <b>email + token</b> juntos\n\n"
                "Cole aqui o seu <b>Token do SuitPay</b>:"
            ),
            "api_edit_primepag_token": (
                "primepag_token",
                "💳 <b>PRIMEPAG — Como obter o Token</b>\n\n"
                "1️⃣ Acesse <b>primepag.com.br</b> e faça login\n"
                "2️⃣ No menu vá em <b>Desenvolvedores</b> ou <b>API</b>\n"
                "3️⃣ Clique em <b>Gerar chave de API</b>\n"
                "4️⃣ Selecione o ambiente <b>Produção</b>\n"
                "5️⃣ Copie o <b>Bearer Token</b> gerado\n\n"
                "⚠️ Certifique-se que sua conta tem PIX habilitado\n\n"
                "Cole aqui o seu <b>Token do PrimePag</b>:"
            ),
            "api_edit_pushinpay_token": (
                "pushinpay_token",
                "💳 <b>PUSHIN PAY — Como obter o Token</b>\n\n"
                "1️⃣ Acesse <b>pushinpay.com.br</b> e faça login\n"
                "2️⃣ No menu lateral clique em <b>API</b> ou <b>Integrações</b>\n"
                "3️⃣ Clique em <b>Gerar Token de Acesso</b>\n"
                "4️⃣ Copie o token gerado (começa com letras e números)\n\n"
                "⚠️ Use o token de <b>produção</b>, não de teste\n"
                "📌 O token é passado no header <b>Authorization: Bearer</b>\n\n"
                "Cole aqui o seu <b>Token do Pushin Pay</b>:"
            ),
        }
        entry = _TUTORIALS.get(data)
        if entry:
            cfg_k, tutorial_text = entry
            ctx.user_data["await"]       = "adm_edit_api"
            ctx.user_data["edit_cfgkey"] = cfg_k
            cur_val = get_cfg(cfg_k) or "(não configurado)"
            preview = cur_val[:40] + "..." if len(cur_val) > 40 else cur_val
            await q.edit_message_text(
                f"{tutorial_text}\n\n"
                f"─────────────────────\n"
                f"🔒 Valor atual: <code>{preview}</code>",
                reply_markup=kb_back("adm_apis"), parse_mode=ParseMode.HTML
            )

    # ── ADMIN EDITAR LINKS ────────────────────────────
    elif data == "adm_links":
        if not is_admin: return
        await q.edit_message_text(
            f"🔗 <b>EDITAR LINKS</b>\n\n"
            f"• Suporte: <code>{get_cfg('support_link')}</code>\n"
            f"• VIP: <code>{get_cfg('vip_link')}</code>\n"
            f"• Alugar Bot: <code>{get_cfg('rent_bot_link')}</code>\n"
            f"• Loja Web: <code>{get_cfg('web_link')}</code>\n\n"
            f"Escolha o link para editar:",
            reply_markup=kb_links_admin(), parse_mode=ParseMode.HTML
        )

    elif data in ("edit_support_link","edit_vip_link","edit_rent_link","edit_web_link"):
        if not is_admin: return
        key_map = {
            "edit_support_link": ("support_link",  "LINK DO SUPORTE"),
            "edit_vip_link":     ("vip_link",       "LINK DA COMUNIDADE VIP"),
            "edit_rent_link":    ("rent_bot_link",   "LINK ALUGAR BOT"),
            "edit_web_link":     ("web_link",        "LINK DA LOJA WEB"),
        }
        cfg_k, name = key_map[data]
        ctx.user_data["await"]       = "edit_link"
        ctx.user_data["edit_cfgkey"] = cfg_k
        await q.edit_message_text(
            f"🔗 <b>EDITAR {name}</b>\n\n"
            f"Atual: <code>{get_cfg(cfg_k)}</code>\n\n"
            f"Envie o novo link (ex: <code>https://t.me/seulink</code>):",
            reply_markup=kb_back("adm_links"), parse_mode=ParseMode.HTML
        )

    # ── ADMIN EDITAR FILMES / JOGOS ───────────────────
    elif data in ("edit_movies_msg","edit_games_msg"):
        if not is_admin: return
        key_map = {
            "edit_movies_msg": ("movies_msg", "TEXTO FILMES EM ALTA"),
            "edit_games_msg":  ("games_msg",  "TEXTO JOGOS DE HOJE"),
        }
        cfg_k, name = key_map[data]
        ctx.user_data["await"]       = "edit_text"
        ctx.user_data["edit_cfgkey"] = cfg_k
        await q.edit_message_text(
            f"✏️ <b>EDITAR {name}</b>\n\n"
            f"Texto atual:\n<code>{get_cfg(cfg_k)[:300]}</code>\n\n"
            f"Envie o novo texto (suporta HTML: &lt;b&gt;, &lt;i&gt;):",
            reply_markup=kb_back("adm_texts"), parse_mode=ParseMode.HTML
        )

    else:
        await q.answer()


# ═══════════════════════════════════════════════════
#           HANDLER DE TEXTO (AWAITS)
# ═══════════════════════════════════════════════════

async def on_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    text = (update.message.text or "").strip()
    awit = ctx.user_data.get("await","")

    if not awit:
        return

    ctx.user_data["await"] = None

    # ── PIX valor personalizado ──────────────────────
    if awit == "pix_amount":
        try:
            amount = float(text.replace(",","."))
            min_p  = float(get_cfg("min_pix","5.00"))
            if amount < min_p:
                await update.message.reply_text(f"❌ Mínimo: R$ {min_p:.2f}")
                return
            await _generate_pix_msg(update, ctx, uid, amount)
        except ValueError:
            await update.message.reply_text("❌ Valor inválido! Ex: <code>25.50</code>", parse_mode=ParseMode.HTML)

    # ── GIFT CARD ────────────────────────────────────
    elif awit == "gift_code":
        value = redeem_gift(text, uid)
        if value is None:
            await update.message.reply_text("❌ Código inválido ou já utilizado!")
        else:
            user = get_user(uid)
            await update.message.reply_text(
                f"✅ <b>GIFT CARD RESGATADO!</b>\n\n"
                f"💰 R$ {value:.2f} adicionado!\n"
                f"💎 Saldo atual: R$ {user['balance']:.2f}",
                parse_mode=ParseMode.HTML,
                reply_markup=kb_back("start")
            )

    # ── SAQUE ────────────────────────────────────────
    elif awit == "withdraw_info":
        try:
            parts = [p.strip() for p in text.split("|")]
            if len(parts) < 3:
                raise ValueError
            amount   = float(parts[0].replace(",","."))
            pix_type = parts[1]
            pix_key  = parts[2]
            user = get_user(uid)
            min_w = float(get_cfg("min_withdraw","20.00"))
            if amount < min_w:
                await update.message.reply_text(f"❌ Mínimo: R$ {min_w:.2f}"); return
            if user["balance"] < amount:
                await update.message.reply_text(f"❌ Saldo insuficiente! Saldo: R$ {user['balance']:.2f}"); return
            sub_balance(uid, amount)
            with db() as conn:
                conn.execute(
                    "INSERT INTO withdrawals (user_id,amount,pix_key,pix_type) VALUES (?,?,?,?)",
                    (uid, amount, pix_key, pix_type)
                )
                wid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            # Notificar admins
            for aid in ADMIN_IDS:
                try:
                    await ctx.bot.send_message(
                        aid,
                        f"💸 <b>SAQUE SOLICITADO</b>\n\n"
                        f"👤 {update.effective_user.first_name} (ID: {uid})\n"
                        f"💰 R$ {amount:.2f}\n"
                        f"🔑 {pix_type}: {pix_key}",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("✅ Aprovar", callback_data=f"approve_w_{wid}_{uid}"),
                             InlineKeyboardButton("❌ Rejeitar", callback_data=f"reject_w_{wid}_{uid}")]
                        ]), parse_mode=ParseMode.HTML
                    )
                except: pass
            await update.message.reply_text(
                f"✅ <b>SAQUE SOLICITADO!</b>\n\nR$ {amount:.2f}\nChave: {pix_type}: {pix_key}\n\nAguarde aprovação do admin.",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("start")
            )
        except:
            await update.message.reply_text("❌ Formato inválido!\nUse: <code>VALOR | TIPO | CHAVE</code>", parse_mode=ParseMode.HTML)

    # ── ADMIN: adicionar produto ──────────────────────
    elif awit == "adm_add_product":
        try:
            parts = [p.strip() for p in text.split("|")]
            if len(parts) < 4:
                raise ValueError("Poucos campos")
            name     = parts[0]
            desc     = parts[1]
            price    = float(parts[2].replace(",","."))
            category = parts[3]
            ptype    = parts[4] if len(parts) > 4 else "login"
            duration = int(parts[5]) if len(parts) > 5 else 30
            pid      = add_product(name, desc, price, category, ptype, duration)
            await update.message.reply_text(
                f"✅ <b>Produto criado!</b>\nID: {pid}\nNome: {name}\nPreço: R$ {price:.2f}\nCategoria: {category}",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_stock")
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Erro: {e}\n\nFormato: <code>Nome | Descrição | Preço | Categoria | Tipo | Duração</code>",
                                            parse_mode=ParseMode.HTML)

    # ── ADMIN: adicionar estoque com formato ===  ─────
    elif awit == "adm_stock_content":
        pid   = ctx.user_data.get("stock_pid",0)
        lines = text.strip().splitlines()
        count = 0
        for line in lines:
            line = line.strip()
            if not line: continue
            # Suporta formato NOME===VALOR===DESC===EMAIL===SENHA===DURACAO
            if "===" in line:
                parts = line.split("===")
                # Extrai email e senha se disponível
                email = parts[3] if len(parts) > 3 else ""
                senha = parts[4] if len(parts) > 4 else ""
                content = f"{email}==={senha}" if email else line
            else:
                content = line
            add_stock_item(pid, content)
            count += 1
        await update.message.reply_text(
            f"✅ <b>{count} itens adicionados ao estoque!</b>",
            parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_stock")
        )

    # ── ADMIN: deletar estoque por email ──────────────
    elif awit == "adm_del_stock":
        if "===" in text:
            p = text.split("===")
            delete_stock_by_content(p[0].strip(), p[1].strip())
            await update.message.reply_text("✅ Item excluído!", reply_markup=kb_back("adm_stock"))
        else:
            await update.message.reply_text("❌ Formato: <code>PRODUTO===email@dominio.com</code>",
                                            parse_mode=ParseMode.HTML)

    # ── ADMIN: alterar preço individual ──────────────
    elif awit == "adm_change_price":
        try:
            price = float(text.replace(",","."))
            pid   = ctx.user_data.get("price_pid",0)
            update_price(pid, price)
            await update.message.reply_text(f"✅ Preço atualizado para R$ {price:.2f}!",
                                            reply_markup=kb_back("adm_stock"))
        except:
            await update.message.reply_text("❌ Valor inválido!")

    # ── ADMIN: alterar todos os preços ────────────────
    elif awit == "adm_change_all_prices":
        try:
            price = float(text.replace(",","."))
            update_all_prices(price)
            await update.message.reply_text(f"✅ Todos os preços atualizados para R$ {price:.2f}!",
                                            reply_markup=kb_back("adm_stock"))
        except:
            await update.message.reply_text("❌ Valor inválido!")

    # ── ADMIN: editar link ───────────────────────────
    elif awit == "edit_link":
        cfg_key = ctx.user_data.get("edit_cfgkey","")
        if cfg_key:
            set_cfg(cfg_key, text)
            await update.message.reply_text(
                f"✅ <b>Link atualizado com sucesso!</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=kb_back("adm_links")
            )

    # ── ADMIN: editar texto ──────────────────────────
    elif awit in ("edit_text","adm_edit_api"):
        cfg_key = ctx.user_data.get("edit_cfgkey","")
        if cfg_key:
            set_cfg(cfg_key, text)
            await update.message.reply_text(f"✅ <b>{cfg_key}</b> atualizado!",
                                            parse_mode=ParseMode.HTML,
                                            reply_markup=kb_back("adm_texts" if awit=="edit_text" else "adm_apis"))

    # ── ADMIN: broadcast ─────────────────────────────
    elif awit == "adm_broadcast":
        with db() as conn:
            uids = [r[0] for r in conn.execute("SELECT user_id FROM users WHERE is_banned=0").fetchall()]
        ok = fail = 0
        await update.message.reply_text(f"📢 Enviando para {len(uids)} usuários...")
        for u_id in uids:
            try:
                await ctx.bot.send_message(u_id, text, parse_mode=ParseMode.HTML)
                ok += 1
            except:
                fail += 1
            await asyncio.sleep(0.05)
        await update.message.reply_text(f"✅ Broadcast concluído!\nEnviados: {ok}\nFalhas: {fail}")

    # ── ADMIN: criar gift card ────────────────────────
    elif awit == "adm_create_gift":
        try:
            value = float(text.replace(",","."))
            code  = create_gift(value)
            await update.message.reply_text(
                f"🎫 <b>GIFT CARD CRIADO!</b>\n\nCódigo: <code>{code}</code>\nValor: R$ {value:.2f}",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_gifts")
            )
        except:
            await update.message.reply_text("❌ Valor inválido!")

    # ── ADMIN: transferência carteira ────────────────
    elif awit == "adm_transfer":
        ctx.user_data.pop("transfer_via", None)
        try:
            parts = [p.strip() for p in text.split("|")]
            if len(parts) < 4:
                raise ValueError("Poucos campos")
            amount    = float(parts[0].replace(",","."))
            banco     = parts[1]
            pix_type  = parts[2]
            pix_key_t = parts[3]
            desc_t    = parts[4] if len(parts) > 4 else ""
            register_wallet_out(amount, f"[MANUAL] {banco} {pix_type}:{pix_key_t} - {desc_t}")
            await update.message.reply_text(
                f"✅ <b>TRANSFERÊNCIA REGISTRADA</b>\n\n"
                f"💰 R$ {amount:.2f}\n"
                f"🏦 Banco: {banco}\n"
                f"🔑 {pix_type.upper()}: <code>{pix_key_t}</code>\n"
                f"📝 Desc: {desc_t}\n\n"
                f"⚠️ <b>Realize o pagamento manualmente no seu banco/app!</b>",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_wallet")
            )
        except ValueError:
            await update.message.reply_text(
                f"❌ Formato inválido!\n\nEsperado: <code>VALOR | BANCO | TIPO | CHAVE | DESCRIÇÃO</code>",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_transfer_menu")
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Erro inesperado: {e}", reply_markup=kb_back("adm_transfer_menu"))

    # ── ADMIN: ações de usuário ───────────────────────
    elif awit == "adm_action_add_bal":
        try:
            p = [x.strip() for x in text.split("|")]
            target_uid, amount = int(p[0]), float(p[1].replace(",","."))
            add_balance(target_uid, amount)
            await update.message.reply_text(f"✅ R$ {amount:.2f} adicionado ao usuário {target_uid}!",
                                            reply_markup=kb_back("adm_users"))
            try:
                await ctx.bot.send_message(target_uid,
                    f"✅ R$ {amount:.2f} foi adicionado ao seu saldo pelo admin!", parse_mode=ParseMode.HTML)
            except: pass
        except:
            await update.message.reply_text("❌ Formato: <code>ID | VALOR</code>", parse_mode=ParseMode.HTML)

    elif awit == "adm_action_rem_bal":
        try:
            p = [x.strip() for x in text.split("|")]
            target_uid, amount = int(p[0]), float(p[1].replace(",","."))
            sub_balance(target_uid, amount)
            await update.message.reply_text(f"✅ R$ {amount:.2f} removido do usuário {target_uid}!",
                                            reply_markup=kb_back("adm_users"))
        except:
            await update.message.reply_text("❌ Formato: <code>ID | VALOR</code>", parse_mode=ParseMode.HTML)

    elif awit == "adm_action_ban":
        try:
            target = int(text)
            with db() as conn:
                conn.execute("UPDATE users SET is_banned=1 WHERE user_id=?", (target,))
            await update.message.reply_text(f"🚫 Usuário {target} banido!", reply_markup=kb_back("adm_users"))
        except:
            await update.message.reply_text("❌ ID inválido!")

    elif awit == "adm_action_unban":
        try:
            target = int(text)
            with db() as conn:
                conn.execute("UPDATE users SET is_banned=0 WHERE user_id=?", (target,))
            await update.message.reply_text(f"✅ Usuário {target} desbanido!", reply_markup=kb_back("adm_users"))
        except:
            await update.message.reply_text("❌ ID inválido!")

    elif awit == "adm_action_vip":
        try:
            target = int(text)
            with db() as conn:
                conn.execute("UPDATE users SET is_vip=1 WHERE user_id=?", (target,))
            await update.message.reply_text(f"👑 Usuário {target} agora é VIP!", reply_markup=kb_back("adm_users"))
            try:
                await ctx.bot.send_message(target, "👑 Você foi promovido a VIP! Obrigado pela confiança!")
            except: pass
        except:
            await update.message.reply_text("❌ ID inválido!")

    elif awit == "adm_action_search":
        try:
            if text.startswith("@"):
                with db() as conn:
                    row = conn.execute("SELECT * FROM users WHERE username=?", (text[1:],)).fetchone()
            else:
                with db() as conn:
                    row = conn.execute("SELECT * FROM users WHERE user_id=?", (int(text),)).fetchone()
            if not row:
                await update.message.reply_text("❌ Usuário não encontrado!")
                return
            cols = ["user_id","username","first_name","balance","total_spent","total_recharge",
                    "purchases","gifts_redeemed","ref_points","ref_count","referred_by",
                    "is_banned","is_vip","created_at","last_activity"]
            u = dict(zip(cols, row))
            await update.message.reply_text(
                f"👤 <b>USUÁRIO</b>\n\n"
                f"ID: {u['user_id']}\nNome: {u['first_name']}\nUser: @{u['username']}\n"
                f"Saldo: R$ {u['balance']:.2f}\nTotal gasto: R$ {u['total_spent']:.2f}\n"
                f"Total recargas: R$ {u['total_recharge']:.2f}\nCompras: {u['purchases']}\n"
                f"VIP: {'✅' if u['is_vip'] else '❌'}\nBanido: {'✅' if u['is_banned'] else '❌'}\n"
                f"Membro desde: {u['created_at'][:10]}",
                parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_users")
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Erro: {e}")

    # ── ADMIN: adicionar botão customizado ────────────
    elif awit == "adm_add_button":
        try:
            parts = [p.strip() for p in text.split("|")]
            if len(parts) < 2:
                raise ValueError
            label, action_or_url = parts[0], parts[1]
            if action_or_url.startswith("http"):
                with db() as conn:
                    conn.execute("INSERT INTO custom_buttons (label,action,url) VALUES (?,?,?)",
                                 (label, "", action_or_url))
            else:
                with db() as conn:
                    conn.execute("INSERT INTO custom_buttons (label,action,url) VALUES (?,?,?)",
                                 (label, action_or_url, ""))
            await update.message.reply_text(f"✅ Botão '<b>{label}</b>' adicionado!",
                                            parse_mode=ParseMode.HTML, reply_markup=kb_back("adm_buttons"))
        except:
            await update.message.reply_text("❌ Formato: <code>Texto | URL_ou_callback</code>", parse_mode=ParseMode.HTML)


# ═══════════════════════════════════════════════════
#                FUNÇÕES AUXILIARES
# ═══════════════════════════════════════════════════

async def _send_start(update, ctx, uid: int, edit: bool):
    user    = get_user(uid)
    is_adm  = uid in ADMIN_IDS
    uname   = update.effective_user.username if update.effective_user else ""
    fname   = update.effective_user.first_name if update.effective_user else ""

    msg = get_cfg("start_msg").format(
        first_name  = fname,
        username    = uname or "N/A",
        id          = uid,
        saldo       = f"{user['balance']:.2f}" if user else "0.00",
        indicacoes  = user["ref_count"] if user else 0,
    )

    if edit and update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                msg, reply_markup=kb_main(is_adm), parse_mode=ParseMode.HTML
            )
        except:
            await update.callback_query.message.reply_text(
                msg, reply_markup=kb_main(is_adm), parse_mode=ParseMode.HTML
            )
    else:
        await update.message.reply_text(
            msg, reply_markup=kb_main(is_adm), parse_mode=ParseMode.HTML
        )

async def _pix_menu(update, ctx, edit: bool):
    uid  = update.effective_user.id if update.effective_user else update.callback_query.from_user.id
    user = get_user(uid)
    text = (
        get_cfg("pix_msg") +
        f"\n\n💰 <b>Saldo atual:</b> R$ {user['balance']:.2f}"
    )
    if edit and update.callback_query:
        await update.callback_query.edit_message_text(
            text, reply_markup=kb_payment_type(), parse_mode=ParseMode.HTML
        )
    else:
        msg = update.message if update.message else update.callback_query.message
        await msg.reply_text(text, reply_markup=kb_payment_type(), parse_mode=ParseMode.HTML)

async def _show_catalog(q, ctx):
    cats = get_categories()
    if not cats:
        await q.edit_message_text(
            "📦 <b>CATÁLOGO</b>\n\n❌ Sem produtos disponíveis.",
            reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
        )
        return
    kb = [[InlineKeyboardButton(f"📁 {c}", callback_data=f"cat_{c}")] for c in cats]
    kb.append([InlineKeyboardButton("↩️ VOLTAR", callback_data="start")])
    await q.edit_message_text(
        "📦 <b>CATÁLOGO DE PRODUTOS</b>\n\nEscolha uma categoria:",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML
    )

async def _show_category(q, ctx, category: str):
    prods = get_products(category)
    if not prods:
        await q.edit_message_text(
            f"📁 <b>{category}</b>\n\n❌ Sem produtos.",
            reply_markup=kb_back("catalog"), parse_mode=ParseMode.HTML
        )
        return
    kb = []
    for p in prods:
        em = "✅" if p["stock"] > 0 else "❌"
        kb.append([InlineKeyboardButton(
            f"{em} {p['name']} — R$ {p['price']:.2f}", callback_data=f"prod_{p['id']}"
        )])
    kb.append([InlineKeyboardButton("↩️ VOLTAR", callback_data="catalog")])
    await q.edit_message_text(
        f"📁 <b>{category}</b>\n\nEscolha um produto:",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML
    )

async def _show_product(q, ctx, pid: int):
    prod = get_product(pid)
    if not prod:
        await q.answer("Produto não encontrado!"); return
    with db() as conn:
        conn.execute("UPDATE products SET viewers=viewers+1 WHERE id=?", (pid,))
    text = (
        f"💎💎 <b>RESUMO DA SUA SELEÇÃO</b>\n\n"
        f"✅ Serviço: <b>{prod['name']}</b>\n"
        f"💎 Preço: <b>R$ {prod['price']:.2f}</b>\n"
        f"📦 Estoque: <b>{prod['stock']}</b>\n\n"
        f"────────────────────\n"
        f"ℹ️ <b>INFORMAÇÕES ADICIONAIS:</b>\n"
        f"{prod['description'] or 'Produto digital de qualidade.'}\n\n"
        f"🔥 <b>{prod['viewers']} USUÁRIOS ESTÃO DE OLHO NESTE PRODUTO AGORA!</b>"
    )
    kb = []
    if prod["stock"] > 0:
        kb.append([InlineKeyboardButton("🛒 COMPRAR", callback_data=f"buy_{pid}")])
    kb.append([InlineKeyboardButton("💎 ADICIONAR SALDO", callback_data="recharge")])
    kb.append([InlineKeyboardButton("↩️ VOLTAR", callback_data="catalog")])
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

async def _process_buy(q, ctx, uid: int, pid: int):
    prod  = get_product(pid)
    user  = get_user(uid)
    if not prod:
        await q.answer("Produto não encontrado!"); return
    if prod["stock"] == 0:
        await q.answer("❌ Produto sem estoque!", show_alert=True); return
    if user["balance"] < prod["price"]:
        diff = prod["price"] - user["balance"]
        await q.edit_message_text(
            f"❌ <b>SALDO INSUFICIENTE</b>\n\n"
            f"💰 Seu saldo: R$ {user['balance']:.2f}\n"
            f"💎 Preço: R$ {prod['price']:.2f}\n"
            f"⚡ Faltam: R$ {diff:.2f}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💎 ADICIONAR SALDO", callback_data="recharge")],
                [InlineKeyboardButton("↩️ VOLTAR",          callback_data=f"prod_{pid}")]
            ]), parse_mode=ParseMode.HTML
        )
        return

    item = get_stock_item(pid)
    if not item:
        await q.answer("❌ Estoque esgotado no momento!", show_alert=True); return

    # Debitar saldo
    sub_balance(uid, prod["price"])
    mark_sold(item["id"], uid)

    # Registrar compra
    with db() as conn:
        conn.execute(
            "INSERT INTO purchases (user_id,product_id,stock_id,amount) VALUES (?,?,?,?)",
            (uid, pid, item["id"], prod["price"])
        )
        conn.execute(
            "UPDATE users SET total_spent=total_spent+?,purchases=purchases+1 WHERE user_id=?",
            (prod["price"], uid)
        )
        conn.execute(
            "INSERT INTO transactions (user_id,ttype,amount,description,status) VALUES (?,?,?,?,?)",
            (uid, "purchase", prod["price"], f"Compra: {prod['name']}", "completed")
        )

    # Processar conteúdo
    content = item["content"]
    email, senha = "N/A", "N/A"
    if "===" in content:
        p = content.split("===")
        email = p[0] if len(p) > 0 else content
        senha = p[1] if len(p) > 1 else "N/A"
    else:
        email = content

    user = get_user(uid)
    msg  = get_cfg("purchase_msg").format(
        nome        = prod["name"],
        valor       = f"{prod['price']:.2f}",
        saldo       = f"{user['balance']:.2f}",
        email       = email,
        senha       = senha,
        duracao     = prod["duration"],
        data_compra = datetime.now().strftime("%d/%m/%Y %H:%M"),
        descricao   = prod["description"] or "Produto digital"
    )
    await q.edit_message_text(msg, reply_markup=kb_back("catalog"), parse_mode=ParseMode.HTML)

    # Notificar admins
    for aid in ADMIN_IDS:
        try:
            await ctx.bot.send_message(
                aid,
                f"🛒 <b>NOVA COMPRA!</b>\n"
                f"👤 {q.from_user.first_name} (ID:{uid})\n"
                f"📦 {prod['name']}\n💰 R$ {prod['price']:.2f}",
                parse_mode=ParseMode.HTML
            )
        except: pass

async def _generate_pix(q, ctx, uid: int, amount: float):
    min_p = float(get_cfg("min_pix", "1.00"))
    if amount < min_p:
        await q.answer(f"❌ Mínimo: R$ {min_p:.2f}", show_alert=True); return

    provider = get_cfg("active_payment", "manual")
    await q.edit_message_text("⏳ <b>Gerando QR Code PIX...</b>", parse_mode=ParseMode.HTML)

    if provider == "manual":
        # ── PIX Manual ──────────────────────────────────
        dados    = create_pix_ngcash(uid, amount)
        db_id    = dados["db_id"]
        pix_key  = dados["pix_key"]
        pix_type = dados["pix_type"]
        qr_img   = dados.get("qr_img")
        texto_pix = (
            f"💚 <b>RECARGA VIA PIX</b>\n\n"
            f"💰 <b>Valor:</b> R$ {amount:.2f}\n"
            f"🔑 <b>Tipo de chave:</b> {pix_type.upper()}\n"
            f"📋 <b>Chave PIX:</b>\n<code>{pix_key}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"1️⃣ Abra seu banco\n"
            f"2️⃣ Escaneie o QR Code <b>OU</b> copie a chave acima\n"
            f"3️⃣ Pague exatamente <b>R$ {amount:.2f}</b>\n"
            f"4️⃣ Clique em <b>✅ JÁ PAGUEI</b> abaixo\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚡ <b>Saldo liberado na hora!</b>"
        )
        kb = [
            [InlineKeyboardButton("✅ JÁ PAGUEI", callback_data=f"manual_pix_{db_id}_{amount}")],
            [InlineKeyboardButton("↩️ VOLTAR", callback_data="recharge")]
        ]
        if qr_img:
            try:
                await q.message.reply_photo(
                    photo=BytesIO(base64.b64decode(qr_img)),
                    caption=texto_pix,
                    reply_markup=InlineKeyboardMarkup(kb),
                    parse_mode=ParseMode.HTML
                )
                await q.delete_message(); return
            except: pass
        await q.edit_message_text(texto_pix, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

    else:
        # ── PIX Automático ──────────────────────────────
        dados = create_pix_auto(uid, amount)
        if not dados:
            await q.edit_message_text(
                f"❌ <b>API {provider.upper()} não configurada!</b>\n\n"
                f"Configure a chave da API no painel admin → APIs.",
                reply_markup=kb_back("recharge"), parse_mode=ParseMode.HTML
            ); return
        db_id   = dados["db_id"]
        ext_id  = dados["ext_id"]
        qr_text = dados.get("qr_text","")
        qr_img  = dados.get("qr_image","")
        chat_id = q.message.chat_id
        # Inicia polling automático em background
        asyncio.create_task(
            poll_pix_payment(ctx.application, db_id, uid, amount, ext_id, provider, chat_id)
        )
        texto_pix = (
            f"💚 <b>RECARGA VIA PIX — {provider.upper()}</b>\n\n"
            f"💰 <b>Valor:</b> R$ {amount:.2f}\n\n"
            f"📋 <b>PIX Copia e Cola:</b>\n<code>{qr_text}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"1️⃣ Abra seu banco\n"
            f"2️⃣ Escaneie o QR Code <b>OU</b> copie o código acima\n"
            f"3️⃣ Pague exatamente <b>R$ {amount:.2f}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚡ <b>Confirmação AUTOMÁTICA em segundos!</b>\n"
            f"🤖 Você será notificado assim que o pagamento for detectado.\n"
            f"⏰ PIX expira em <b>30 minutos</b>."
        )
        kb = [[InlineKeyboardButton("↩️ VOLTAR", callback_data="recharge")]]
        if qr_img:
            try:
                img_bytes = base64.b64decode(qr_img) if not qr_img.startswith("http") else None
                if img_bytes:
                    await q.message.reply_photo(
                        photo=BytesIO(img_bytes),
                        caption=texto_pix,
                        reply_markup=InlineKeyboardMarkup(kb),
                        parse_mode=ParseMode.HTML
                    )
                    await q.delete_message(); return
            except: pass
        await q.edit_message_text(texto_pix, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

async def _generate_pix_msg(update, ctx, uid: int, amount: float):
    """Para mensagem de texto (pix_custom)."""
    provider = get_cfg("active_payment", "manual")

    if provider == "manual":
        dados   = create_pix_ngcash(uid, amount)
        db_id   = dados["db_id"]
        pix_key = dados["pix_key"]
        pix_type= dados["pix_type"]
        qr_img  = dados.get("qr_img")
        texto_pix = (
            f"💚 <b>RECARGA VIA PIX</b>\n\n"
            f"💰 <b>Valor:</b> R$ {amount:.2f}\n"
            f"🔑 <b>Tipo:</b> {pix_type.upper()}\n"
            f"📋 <b>Chave PIX:</b>\n<code>{pix_key}</code>\n\n"
            f"Após pagar clique em <b>✅ JÁ PAGUEI</b>\n"
            f"⚡ <b>Saldo liberado na hora!</b>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ JÁ PAGUEI", callback_data=f"manual_pix_{db_id}_{amount}")],
            [InlineKeyboardButton("↩️ VOLTAR",    callback_data="recharge")]
        ])
        if qr_img:
            try:
                await update.message.reply_photo(
                    photo=BytesIO(base64.b64decode(qr_img)),
                    caption=texto_pix, reply_markup=kb, parse_mode=ParseMode.HTML
                ); return
            except: pass
        await update.message.reply_text(texto_pix, reply_markup=kb, parse_mode=ParseMode.HTML)

    else:
        dados = create_pix_auto(uid, amount)
        if not dados:
            await update.message.reply_text(
                f"❌ <b>API {provider.upper()} não configurada!</b>\n\n"
                f"Configure a chave da API no painel admin → APIs.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("↩️ VOLTAR", callback_data="recharge")]]),
                parse_mode=ParseMode.HTML
            ); return
        db_id   = dados["db_id"]
        ext_id  = dados["ext_id"]
        qr_text = dados.get("qr_text","")
        qr_img  = dados.get("qr_image","")
        chat_id = update.message.chat_id
        asyncio.create_task(
            poll_pix_payment(ctx.application, db_id, uid, amount, ext_id, provider, chat_id)
        )
        texto_pix = (
            f"💚 <b>RECARGA VIA PIX — {provider.upper()}</b>\n\n"
            f"💰 <b>Valor:</b> R$ {amount:.2f}\n\n"
            f"📋 <b>PIX Copia e Cola:</b>\n<code>{qr_text}</code>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"1️⃣ Abra seu banco\n"
            f"2️⃣ Escaneie o QR Code <b>OU</b> copie o código acima\n"
            f"3️⃣ Pague exatamente <b>R$ {amount:.2f}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚡ <b>Confirmação AUTOMÁTICA em segundos!</b>\n"
            f"🤖 Você será notificado assim que detectarmos o pagamento.\n"
            f"⏰ PIX expira em <b>30 minutos</b>."
        )
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("↩️ VOLTAR", callback_data="recharge")]])
        if qr_img:
            try:
                img_bytes = base64.b64decode(qr_img) if not qr_img.startswith("http") else None
                if img_bytes:
                    await update.message.reply_photo(
                        photo=BytesIO(img_bytes), caption=texto_pix, reply_markup=kb, parse_mode=ParseMode.HTML
                    ); return
            except: pass
        await update.message.reply_text(texto_pix, reply_markup=kb, parse_mode=ParseMode.HTML)


async def _unused_check_pix_placeholder(q, ctx, uid: int, db_id: int):
    # Mantido apenas para compatibilidade de referências; nunca chamado
    pass

async def _check_pix(q, ctx, uid: int, db_id: int):
    with db() as conn:
        row = conn.execute(
            "SELECT ext_id,amount,status,provider FROM pix_pending WHERE id=? AND user_id=?", (db_id, uid)
        ).fetchone()
    if not row:
        await q.answer("❌ Transação não encontrada!", show_alert=True); return
    ext_id, amount, status, provider = row
    if status == "completed":
        await q.answer("✅ Já confirmado!", show_alert=True); return
    await q.answer("⏳ Ainda não confirmado. Aguarde alguns segundos.", show_alert=True)

async def _show_profile(q, ctx, uid: int):
    user  = get_user(uid)
    uname = q.from_user.username or "N/A"
    bot_username = (await ctx.bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start={uid}"
    status   = "🚀 <i>Cliente VIP André Store</i>" if user["is_vip"] else "👤 <i>Cliente Regular</i>"
    text = (
        f"🎫 <b>PERFIL DO USUÁRIO</b>\n\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"💰 SALDO: R$ {user['balance']:.2f}\n\n"
        f"────────────────────\n"
        f"📣 <b>INDICAÇÕES E BÔNUS</b>\n"
        f"🎯 Pontos: {user['ref_points']}\n"
        f"👥 Amigos: {user['ref_count']}\n"
        f"🔗 <code>{ref_link}</code>\n\n"
        f"────────────────────\n"
        f"📊 <b>ESTATÍSTICAS DE COMPRA</b>\n"
        f"📁 Itens Comprados: {user['purchases']}\n"
        f"⚡ Recargas PIX: R$ {user['total_recharge']:.2f}\n"
        f"🎁 Resgates Gift: {user['gifts_redeemed']}\n\n"
        f"────────────────────\n"
        f"{status}"
    )
    kb = [
        [InlineKeyboardButton("🗃️ HISTORICO",             callback_data="history")],
        [InlineKeyboardButton("⭐ TROCAR PONTOS POR SALDO", callback_data="redeem_points")],
        [InlineKeyboardButton("↩️ VOLTAR",                  callback_data="start")],
    ]
    await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.HTML)

async def _show_history(q, uid: int):
    with db() as conn:
        rows = conn.execute(
            "SELECT ttype,amount,description,status,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 15",
            (uid,)
        ).fetchall()
    text = "📋 <b>HISTÓRICO DE TRANSAÇÕES</b>\n\n"
    em_map = {"pix_in":"💚","purchase":"🛒","withdraw":"🔴","gift":"🎁","bonus":"⭐"}
    for r in rows:
        em  = em_map.get(r[0],"💫")
        sig = "+" if r[0] in ("pix_in","gift","bonus") else "-"
        text += f"{em} {sig}R$ {r[1]:.2f} | {r[2][:25]} | {r[4][:10]}\n"
    if not rows:
        text += "Nenhuma transação."
    await q.edit_message_text(text, reply_markup=kb_back("profile"), parse_mode=ParseMode.HTML)

async def _redeem_points(q, uid: int):
    user   = get_user(uid)
    pts    = user["ref_points"]
    val    = round(pts * 0.10, 2)
    min_pt = 50
    if pts < min_pt:
        await q.answer(f"Mínimo {min_pt} pontos. Você tem {pts}.", show_alert=True); return
    with db() as conn:
        conn.execute("UPDATE users SET ref_points=0,balance=balance+? WHERE user_id=?", (val, uid))
        conn.execute("INSERT INTO transactions (user_id,ttype,amount,description,status) VALUES (?,?,?,?,?)",
                     (uid,"bonus",val,f"Resgate {pts} pontos","completed"))
    await q.answer(f"✅ {pts} pontos → R$ {val:.2f}!", show_alert=True)

async def _show_referral(q, ctx, uid: int):
    user = get_user(uid)
    bonus = get_cfg("referral_bonus","2.00")
    bot_username = (await ctx.bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start={uid}"
    await q.edit_message_text(
        f"🎁 <b>INDICAR AMIGOS</b>\n\n"
        f"💰 Ganhe R$ {bonus} por cada amigo!\n\n"
        f"🔗 <b>Seu link:</b>\n<code>{ref_link}</code>\n\n"
        f"👥 Indicados: {user['ref_count']}\n"
        f"⭐ Pontos: {user['ref_points']}\n"
        f"💵 Total ganho: R$ {user['ref_count'] * float(bonus):.2f}",
        reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
    )

async def _withdraw_menu(q, ctx, uid: int):
    user  = get_user(uid)
    min_w = float(get_cfg("min_withdraw","20.00"))
    if user["balance"] < min_w:
        await q.edit_message_text(
            f"💳 <b>SACAR SALDO</b>\n\n❌ Mínimo: R$ {min_w:.2f}\n💰 Seu saldo: R$ {user['balance']:.2f}",
            reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
        ); return
    ctx.user_data["await"] = "withdraw_info"
    await q.edit_message_text(
        f"💳 <b>SACAR SALDO</b>\n\n"
        f"💰 Disponível: R$ {user['balance']:.2f}\n"
        f"⬇️ Mínimo: R$ {min_w:.2f}\n\n"
        f"Envie no formato:\n<code>VALOR | TIPO | CHAVE_PIX</code>\n\n"
        f"Exemplos:\n"
        f"<code>50.00 | CPF | 123.456.789-00</code>\n"
        f"<code>100.00 | email | seuemail@gmail.com</code>",
        reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
    )

async def _show_ranking(q):
    with db() as conn:
        rows = conn.execute(
            "SELECT first_name,total_spent,purchases FROM users ORDER BY total_spent DESC LIMIT 10"
        ).fetchall()
    medals = ["🥇","🥈","🥉","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    text   = "🏆 <b>RANKING VIP — TOP 10</b>\n\n"
    for i, r in enumerate(rows):
        text += f"{medals[i] if i<len(medals) else f'{i+1}.'} {r[0]} — R$ {r[1]:.2f} ({r[2]} compras)\n"
    if not rows:
        text += "Nenhum usuário ainda."
    await q.edit_message_text(text, reply_markup=kb_back("start"), parse_mode=ParseMode.HTML)

async def _show_games(q):
    msg = get_cfg("games_msg", "🎮 <b>GUIA DE JOGOS</b>\n\n👇 Escolha o dia desejado:")
    await q.edit_message_text(
        msg,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⚽ JOGOS DE HOJE",   callback_data="games_today"),
             InlineKeyboardButton("📅 JOGOS AMANHÃ",    callback_data="games_tomorrow")],
            [InlineKeyboardButton("↩️ Voltar",           callback_data="start")]
        ]), parse_mode=ParseMode.HTML
    )

async def _show_movies(q):
    msg = get_cfg("movies_msg", "🍿 <b>FILMES EM ALTA</b>\n\nEm breve!")
    await q.edit_message_text(
        msg,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("Próxima ➡️",       callback_data="movies_next"),
             InlineKeyboardButton("🛒 Comprar Acesso", callback_data="catalog")],
            [InlineKeyboardButton("↩️ Voltar",          callback_data="start")]
        ]), parse_mode=ParseMode.HTML
    )

# ── PIX Manual: usuário diz que pagou ───────────────

async def on_manual_pix_notify(q, ctx, uid: int, db_id: int, amount: float):
    # ── Aprovação automática imediata ──────────────────
    confirm_pix_db(db_id, uid, amount)
    user = get_user(uid)

    await q.edit_message_text(
        f"✅ <b>SALDO ADICIONADO COM SUCESSO!</b>\n\n"
        f"💰 R$ {amount:.2f} foi creditado na sua conta!\n"
        f"💎 Saldo atual: <b>R$ {user['balance']:.2f}</b>\n\n"
        f"🛒 Agora você pode comprar seus produtos!",
        reply_markup=kb_back("start"), parse_mode=ParseMode.HTML
    )

    # Apenas notifica o admin (sem precisar de aprovação)
    fname = q.from_user.first_name or "Usuário"
    uname = f"@{q.from_user.username}" if q.from_user.username else f"ID:{uid}"
    for aid in ADMIN_IDS:
        try:
            await ctx.bot.send_message(
                aid,
                f"💰 <b>PIX RECEBIDO!</b>\n\n"
                f"👤 {fname} ({uname})\n"
                f"💵 Valor: R$ {amount:.2f}\n"
                f"✅ Saldo já creditado automaticamente.",
                parse_mode=ParseMode.HTML
            )
        except: pass


# ── Registrar handler de manual_pix no on_callback ──
# (Adicionado inline no on_callback)

_orig_on_callback = on_callback

async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q    = update.callback_query
    data = q.data
    uid  = q.from_user.id

    if data.startswith("manual_pix_"):
        await q.answer()
        parts  = data.split("_")
        db_id  = int(parts[2])
        amount = float(parts[3])
        await on_manual_pix_notify(q, ctx, uid, db_id, amount)
        return

    await _orig_on_callback(update, ctx)


# ═══════════════════════════════════════════════════
#                   MAIN
# ═══════════════════════════════════════════════════

def main():
    init_db()
    logger.info(f"🚀 {BOT_NAME} iniciando...")

    app = Application.builder().token(BOT_TOKEN).build()

    # Comandos
    app.add_handler(CommandHandler("start",    cmd_start))
    app.add_handler(CommandHandler("admin",    cmd_admin))
    app.add_handler(CommandHandler("pix",      cmd_pix))
    app.add_handler(CommandHandler("saldo",    cmd_saldo))
    app.add_handler(CommandHandler("estoque",  cmd_estoque))
    app.add_handler(CommandHandler("giftcard", cmd_giftcard))

    # Callbacks
    app.add_handler(CallbackQueryHandler(on_callback))

    # Mensagens de texto
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))

    logger.info("✅ Bot configurado! Rodando...")
    app.run_polling(allowed_updates=["message","callback_query"])

if __name__ == "__main__":
    main()
