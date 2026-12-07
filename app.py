import os
import re
import json
import uuid
from datetime import datetime, timezone, timedelta
import streamlit as st
import pandas as pd
from dotenv import load_dotenv
from order_parser import parse_whatsapp_chat

try:
    from receipt_checker import check_payment_receipt
    HAS_RECEIPT_MODULE = True
except ImportError:
    HAS_RECEIPT_MODULE = False

load_dotenv()

MYT = timezone(timedelta(hours=8))
DB_FILE = "orders_db.json"


def now_myt() -> str:
    return datetime.now(MYT).strftime("%d/%m/%Y, %I:%M %p")


def order_signature(order: dict) -> str:
    """Combines customer, phone, date, and item so two people with the same name don't collide."""
    base_c = re.sub(r"\(.*?\)", "", str(order.get("customer") or "")).strip().lower()
    phone = str(order.get("phone") or "").strip().lower()
    date = str(order.get("delivery_date") or "").strip().lower()
    item = str(order.get("item") or "").strip().lower()
    return f"{base_c}|{phone}|{date}|{item}"


def compute_missing_fields(order: dict) -> list:
    missing = []
    checks = [
        ("customer", "Nama pelanggan"),
        ("phone", "Nombor telefon"),
        ("address", "Alamat/Lokasi"),
        ("delivery_date", "Tarikh penghantaran"),
        ("delivery_time", "Masa penghantaran"),
    ]
    for key, label in checks:
        val = str(order.get(key) or "").strip()
        if not val or val.lower() in ("tiada", "-", "none", "null", "tidak dinyatakan"):
            missing.append(label)
    return missing


def sync_active_replies():
    """Keeps whatsapp_replies strictly synced with current active_orders only."""
    active = st.session_state.get("active_orders", [])
    legacy_replies = st.session_state.get("whatsapp_replies", {})
    synced = {}
    for o in active:
        cust = (o.get("customer") or "Pelanggan").strip()
        reply = (o.get("reply_text") or "").strip()
        if not reply:
            for k, v in legacy_replies.items():
                if k.strip().lower() == cust.lower() or cust.lower() in k.strip().lower():
                    reply = v
                    o["reply_text"] = v
                    break
        if reply and cust not in synced:
            synced[cust] = reply
    st.session_state["whatsapp_replies"] = synced
    return synced


def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return (
                    data.get("active", []),
                    data.get("archived", []),
                    data.get("replies", {}),
                    set(data.get("deleted_signatures", [])),
                )
        except Exception:
            pass
    return [], [], {}, set()


def save_db():
    synced_replies = sync_active_replies()
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "active": st.session_state.get("active_orders", []),
                    "archived": st.session_state.get("archived_orders", []),
                    "replies": synced_replies,
                    "deleted_signatures": list(st.session_state.get("deleted_signatures", set())),
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception:
        pass


def get_food_cartoon_svg(item_name: str) -> str:
    """Returns a cute miniature cartoon SVG matching the ordered Malaysian dish."""
    name = (item_name or "").lower()
    if any(k in name for k in ["mee", "mihun", "meehoon", "bihun", "kuey", "laksa", "spaghetti"]):
        return (
            '<svg width="58" height="58" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="32" cy="32" r="30" fill="#FEF3C7" stroke="#2B1E16" stroke-width="2.5"/>'
            '<path d="M22 14C20 18 24 20 22 24" stroke="#F97316" stroke-width="2.2" stroke-linecap="round"/>'
            '<path d="M32 12C30 16 34 18 32 22" stroke="#F97316" stroke-width="2.2" stroke-linecap="round"/>'
            '<path d="M42 14C40 18 44 20 42 24" stroke="#F97316" stroke-width="2.2" stroke-linecap="round"/>'
            '<path d="M16 33C20 27 28 28 32 31C36 27 44 27 48 33" fill="#FBBF24" stroke="#2B1E16" stroke-width="2.2"/>'
            '<circle cx="25" cy="30" r="3.5" fill="#EF4444" stroke="#2B1E16" stroke-width="1.8"/>'
            '<ellipse cx="40" cy="30" rx="4" ry="2.5" fill="#22C55E" stroke="#2B1E16" stroke-width="1.8"/>'
            '<path d="M14 33H50C50 44 42 50 32 50C22 50 14 44 14 33Z" fill="#FB7185" stroke="#2B1E16" stroke-width="2.5"/>'
            '<circle cx="27" cy="40" r="1.8" fill="#2B1E16"/><circle cx="37" cy="40" r="1.8" fill="#2B1E16"/>'
            '<path d="M29 43Q32 46 35 43" stroke="#2B1E16" stroke-width="2" stroke-linecap="round"/>'
            '</svg>'
        )
    if any(k in name for k in ["nasi", "lemak", "tomato", "briyani", "beriani", "ayam", "rendang"]):
        return (
            '<svg width="58" height="58" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="32" cy="32" r="30" fill="#DCFCE7" stroke="#2B1E16" stroke-width="2.5"/>'
            '<ellipse cx="32" cy="43" rx="21" ry="8" fill="#4ADE80" stroke="#2B1E16" stroke-width="2.3"/>'
            '<path d="M20 41L32 20L44 41H20Z" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2.4" stroke-linejoin="round"/>'
            '<circle cx="38" cy="38" r="5.5" fill="#DC2626" stroke="#2B1E16" stroke-width="2"/>'
            '<ellipse cx="22" cy="39" rx="5" ry="3.5" fill="#FACC15" stroke="#2B1E16" stroke-width="2"/>'
            '<circle cx="29" cy="33" r="1.6" fill="#2B1E16"/><circle cx="35" cy="33" r="1.6" fill="#2B1E16"/>'
            '<path d="M30 36Q32 38 34 36" stroke="#2B1E16" stroke-width="1.8" stroke-linecap="round"/>'
            '</svg>'
        )
    if any(k in name for k in ["udang", "sambal", "ikan", "sotong", "ketam", "lauk"]):
        return (
            '<svg width="58" height="58" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="32" cy="32" r="30" fill="#FEE2E2" stroke="#2B1E16" stroke-width="2.5"/>'
            '<ellipse cx="32" cy="41" rx="20" ry="9" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2.3"/>'
            '<path d="M22 36C22 27 38 25 42 33C44 37 39 42 33 41C27 40 22 40 22 36Z" fill="#F97316" stroke="#2B1E16" stroke-width="2.3"/>'
            '<path d="M42 33L48 29L46 36L42 33Z" fill="#EF4444" stroke="#2B1E16" stroke-width="1.8"/>'
            '<circle cx="27" cy="34" r="1.6" fill="#2B1E16"/>'
            '<path d="M28 37Q31 39 33 37" stroke="#2B1E16" stroke-width="1.8" stroke-linecap="round"/>'
            '</svg>'
        )
    if any(k in name for k in ["kuih", "karipap", "kek", "cake", "brownies", "puding", "tart", "manis"]):
        return (
            '<svg width="58" height="58" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="32" cy="32" r="30" fill="#FCE7F3" stroke="#2B1E16" stroke-width="2.5"/>'
            '<path d="M20 34H44L40 49H24L20 34Z" fill="#F59E0B" stroke="#2B1E16" stroke-width="2.4" stroke-linejoin="round"/>'
            '<path d="M18 34C18 26 24 22 32 22C40 22 46 26 46 34H18Z" fill="#F472B6" stroke="#2B1E16" stroke-width="2.4"/>'
            '<circle cx="32" cy="18" r="4" fill="#EF4444" stroke="#2B1E16" stroke-width="2"/>'
            '<circle cx="28" cy="41" r="1.6" fill="#2B1E16"/><circle cx="36" cy="41" r="1.6" fill="#2B1E16"/>'
            '<path d="M30 44Q32 46 34 44" stroke="#2B1E16" stroke-width="1.8" stroke-linecap="round"/>'
            '</svg>'
        )
    return (
        '<svg width="58" height="58" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="32" cy="32" r="30" fill="#FFEDD5" stroke="#2B1E16" stroke-width="2.5"/>'
        '<rect x="15" y="22" width="34" height="24" rx="6" fill="#FB923C" stroke="#2B1E16" stroke-width="2.5"/>'
        '<rect x="19" y="26" width="12" height="16" rx="3" fill="#FFFBEB" stroke="#2B1E16" stroke-width="1.8"/>'
        '<circle cx="39" cy="31" r="4" fill="#EF4444" stroke="#2B1E16" stroke-width="1.8"/>'
        '<circle cx="39" cy="39" r="3.5" fill="#22C55E" stroke="#2B1E16" stroke-width="1.8"/>'
        '<circle cx="23" cy="33" r="1.4" fill="#2B1E16"/><circle cx="27" cy="33" r="1.4" fill="#2B1E16"/>'
        '<path d="M23.5 36Q25 38 26.5 36" stroke="#2B1E16" stroke-width="1.6" stroke-linecap="round"/>'
        '</svg>'
    )


def get_finance_working_html(stage_text: str) -> str:
    return (
        '<div class="anim-banner finance-anim">'
        '<svg width="88" height="76" viewBox="0 0 110 90" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<g class="coin-float-1">'
        '<circle cx="20" cy="22" r="11" fill="#FACC15" stroke="#2B1E16" stroke-width="2.2"/>'
        '<text x="12" y="26" font-family="Space Mono, monospace" font-size="9" font-weight="bold" fill="#2B1E16">RM</text>'
        '</g>'
        '<g class="paper-float">'
        '<rect x="80" y="10" width="20" height="25" rx="3" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2"/>'
        '<line x1="84" y1="16" x2="96" y2="16" stroke="#16A34A" stroke-width="2"/>'
        '<line x1="84" y1="21" x2="94" y2="21" stroke="#64748B" stroke-width="1.8"/>'
        '<line x1="84" y1="26" x2="96" y2="26" stroke="#64748B" stroke-width="1.8"/>'
        '</g>'
        '<g class="char-bob">'
        '<circle cx="55" cy="34" r="15" fill="#FDE68A" stroke="#2B1E16" stroke-width="2.4"/>'
        '<path d="M40 30C40 20 70 20 70 30" fill="#2B1E16"/>'
        '<rect x="44" y="30" width="9" height="7" rx="2" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2"/>'
        '<rect x="57" y="30" width="9" height="7" rx="2" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2"/>'
        '<line x1="53" y1="33" x2="57" y2="33" stroke="#2B1E16" stroke-width="2"/>'
        '<circle cx="48.5" cy="33.5" r="1.5" fill="#2B1E16"/><circle cx="61.5" cy="33.5" r="1.5" fill="#2B1E16"/>'
        '<path d="M51 41Q55 44 59 41" stroke="#2B1E16" stroke-width="2" stroke-linecap="round"/>'
        '</g>'
        '<rect x="14" y="66" width="82" height="8" rx="4" fill="#D97706" stroke="#2B1E16" stroke-width="2.2"/>'
        '<rect x="35" y="49" width="28" height="17" rx="3" fill="#38BDF8" stroke="#2B1E16" stroke-width="2.2"/>'
        '<circle cx="49" cy="57" r="3" fill="#FFFFFF"/>'
        '<rect x="68" y="52" width="16" height="14" rx="2" fill="#A7F3D0" stroke="#2B1E16" stroke-width="2"/>'
        '<circle cx="72" cy="57" r="1.2" fill="#2B1E16"/><circle cx="76" cy="57" r="1.2" fill="#2B1E16"/><circle cx="80" cy="57" r="1.2" fill="#2B1E16"/>'
        '<circle cx="72" cy="61" r="1.2" fill="#2B1E16"/><circle cx="76" cy="61" r="1.2" fill="#2B1E16"/><circle cx="80" cy="61" r="1.2" fill="#2B1E16"/>'
        '</svg>'
        '<div>'
        '<div style="font-family:\'Fredoka\',sans-serif; font-size:1.05rem; color:#1E3A8A;">'
        '📊 Akauntan Wo Kecik Sedang Bekerja...'
        '</div>'
        f'<div style="font-family:\'Space Mono\',monospace; font-size:0.75rem; color:#1E40AF; margin-top:2px;">{stage_text}</div>'
        '</div>'
        '</div>'
    )


def get_chef_completed_html(customer_name: str, item_name: str) -> str:
    return (
        '<div class="anim-banner chef-anim">'
        '<svg width="92" height="78" viewBox="0 0 115 92" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<text x="12" y="24" font-size="14" class="sparkle-star">✨</text>'
        '<text x="90" y="22" font-size="14" class="sparkle-star">⭐</text>'
        '<g class="char-bob">'
        '<path d="M23 26C19 26 18 21 21 19C22 14 29 13 33 16C36 12 43 13 45 17C49 15 54 18 53 22C55 25 53 28 50 28H23V26Z" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2.2"/>'
        '<circle cx="37" cy="39" r="13" fill="#FDE68A" stroke="#2B1E16" stroke-width="2.3"/>'
        '<circle cx="32.5" cy="37" r="1.6" fill="#2B1E16"/><circle cx="41.5" cy="37" r="1.6" fill="#2B1E16"/>'
        '<path d="M33 43Q37 47 41 43" stroke="#2B1E16" stroke-width="2.2" stroke-linecap="round"/>'
        '<circle cx="29" cy="41" r="2" fill="#FB7185"/><circle cx="45" cy="41" r="2" fill="#FB7185"/>'
        '<path d="M22 68C22 57 52 57 52 68" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2.3"/>'
        '</g>'
        '<path d="M74 44C72 39 76 36 74 31" stroke="#F97316" stroke-width="2.2" stroke-linecap="round" class="steam-rise"/>'
        '<path d="M84 42C82 37 86 34 84 29" stroke="#F97316" stroke-width="2.2" stroke-linecap="round" class="steam-rise"/>'
        '<ellipse cx="80" cy="67" rx="24" ry="6" fill="#FBBF24" stroke="#2B1E16" stroke-width="2.3"/>'
        '<circle cx="80" cy="61" r="8" fill="#EF4444" stroke="#2B1E16" stroke-width="2"/>'
        '<g class="cloche-lift">'
        '<path d="M59 58C59 45 101 45 101 58H59Z" fill="#CBD5E1" stroke="#2B1E16" stroke-width="2.3"/>'
        '<circle cx="80" cy="45" r="3.5" fill="#FACC15" stroke="#2B1E16" stroke-width="2"/>'
        '</g>'
        '</svg>'
        '<div>'
        '<div style="font-family:\'Fredoka\',sans-serif; font-size:1.12rem; color:#14532D;">'
        f'👨‍🍳 Ding! Pesanan {customer_name} Siap Masak!'
        '</div>'
        f'<div style="font-family:\'Space Mono\',monospace; font-size:0.76rem; color:#166534; margin-top:2px;">'
        f'Hidangan <strong>{item_name}</strong> telah dipindahkan ke Arkib Tempahan Selesai.'
        '</div>'
        '</div>'
        '</div>'
    )


st.set_page_config(
    page_title="Wo Kecik • Whimsical Kitchen Journal",
    page_icon="🍳",
    layout="wide",
    initial_sidebar_state="collapsed",
)

if "active_orders" not in st.session_state:
    act, arc, rep, del_sigs = load_db()
    st.session_state["active_orders"] = act
    st.session_state["archived_orders"] = arc
    st.session_state["whatsapp_replies"] = rep
    st.session_state["deleted_signatures"] = del_sigs
    sync_active_replies()

if "current_tab" not in st.session_state:
    st.session_state["current_tab"] = "orders"

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Plus+Jakarta+Sans:wght@400;600;700;800&family=Space+Mono:wght@400;700&display=swap');

    .stApp {
        background-color: #FFF9EE;
        background-image:
            linear-gradient(90deg, rgba(244, 162, 97, 0.08) 50%, transparent 50%),
            linear-gradient(rgba(244, 162, 97, 0.08) 50%, transparent 50%);
        background-size: 36px 36px;
        font-family: 'Plus Jakarta Sans', sans-serif;
        color: #2B1E16;
    }

    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2.5rem;
        max-width: 1180px;
    }

    @keyframes bobFloat {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-4px); }
    }
    @keyframes coinBounce {
        0%, 100% { transform: translateY(0px) rotate(-6deg); }
        50% { transform: translateY(-7px) rotate(6deg); }
    }
    @keyframes clochePop {
        0% { transform: translateY(8px) rotate(0deg); }
        45% { transform: translateY(-10px) rotate(-8deg); }
        75% { transform: translateY(-6px) rotate(-5deg); }
        100% { transform: translateY(-8px) rotate(-6deg); }
    }
    @keyframes steamUp {
        0% { opacity: 0.2; transform: translateY(3px); }
        50% { opacity: 1; transform: translateY(-4px); }
        100% { opacity: 0.2; transform: translateY(-9px); }
    }
    @keyframes popInBanner {
        0% { opacity: 0; transform: scale(0.94) translateY(-6px); }
        100% { opacity: 1; transform: scale(1) translateY(0px); }
    }

    .char-bob { animation: bobFloat 1.6s ease-in-out infinite; }
    .coin-float-1 { animation: coinBounce 1.3s ease-in-out infinite; transform-origin: center; }
    .paper-float { animation: bobFloat 1.9s ease-in-out infinite reverse; }
    .cloche-lift { animation: clochePop 1.4s ease-in-out infinite alternate; transform-origin: 60px 58px; }
    .steam-rise { animation: steamUp 1.5s ease-in-out infinite; }
    .sparkle-star { animation: coinBounce 1.1s ease-in-out infinite; }

    .anim-banner {
        display: flex;
        align-items: center;
        gap: 14px;
        border: 2.5px solid #2B1E16;
        border-radius: 20px;
        padding: 0.7rem 1.1rem;
        margin-bottom: 1rem;
        box-shadow: 4px 4px 0px #2B1E16;
        animation: popInBanner 0.35s ease-out;
    }
    .finance-anim { background: linear-gradient(135deg, #DBEAFE 0%, #EFF6FF 100%); }
    .chef-anim { background: linear-gradient(135deg, #DCFCE7 0%, #FEF9C3 100%); }

    .kitchen-bunting {
        background: #FFE8D6;
        border: 2.5px solid #2B1E16;
        border-radius: 999px;
        padding: 0.35rem 1rem;
        text-align: center;
        font-family: 'Space Mono', monospace;
        font-size: 0.78rem;
        font-weight: 700;
        color: #7C2D12;
        margin-bottom: 0.9rem;
        box-shadow: 3px 3px 0px #2B1E16;
        letter-spacing: 0.08em;
    }

    .kitchen-masthead {
        background: #FFFDF7;
        border: 3px solid #2B1E16;
        border-radius: 26px;
        padding: 1rem 1.4rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 1rem;
        margin-bottom: 1.3rem;
        box-shadow: 5px 5px 0px #2B1E16;
    }

    .brand-title {
        font-family: 'Fredoka', sans-serif;
        font-size: 2.8rem;
        font-weight: 700;
        line-height: 1;
        color: #FF6B8B;
        -webkit-text-stroke: 1.8px #2B1E16;
        text-shadow: 3px 3px 0px #FDE047;
        margin: 0;
    }

    .mono-sub {
        font-family: 'Space Mono', monospace;
        font-size: 0.76rem;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: #5C4033;
        margin-top: 0.35rem;
        font-weight: 700;
    }

    .chalkboard-card {
        background: #233329;
        color: #FFFDF7;
        border: 3.5px solid #C88A55;
        border-radius: 22px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 1rem;
        box-shadow: 4px 4px 0px #2B1E16;
    }
    .chalkboard-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 0.55rem;
    }
    .chalkboard-title {
        font-family: 'Fredoka', sans-serif;
        font-size: 1.5rem;
        color: #FDE047;
    }
    .chalkboard-badge {
        font-family: 'Space Mono', monospace;
        font-size: 0.75rem;
        background: rgba(255,255,255,0.12);
        padding: 3px 10px;
        border-radius: 999px;
        color: #A7F3D0;
    }
    .chalkboard-text {
        font-size: 1.04rem;
        line-height: 1.55;
        color: #E5E7EB;
    }
    .chalkboard-text strong {
        color: #FFFFFF;
        text-decoration: underline wavy #FBBF24;
    }

    .gallery-toolbar {
        background: #EDE9FE;
        border: 2.5px solid #2B1E16;
        border-radius: 16px;
        padding: 0.65rem 1rem;
        margin-bottom: 0.85rem;
        box-shadow: 3px 3px 0px #2B1E16;
        font-family: 'Space Mono', monospace;
        font-size: 0.78rem;
        color: #3B0764;
    }

    .recipe-card {
        background: #FFFDF7;
        border: 2.5px solid #2B1E16;
        border-radius: 20px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.45rem;
        box-shadow: 4px 4px 0px #2B1E16;
    }
    .recipe-card.unpaid {
        background: #FFF1F2;
        box-shadow: 4px 4px 0px #E11D48;
    }
    .recipe-card.archived {
        background: #F5F5F4;
        box-shadow: 4px 4px 0px #78716C;
    }
    .recipe-card.selected-del {
        background: #FEF2F2;
        border-color: #DC2626;
        box-shadow: 4px 4px 0px #DC2626;
    }
    .card-cust-name {
        font-family: 'Fredoka', sans-serif;
        font-size: 1.35rem;
        color: #2B1E16;
    }
    .mono-label {
        font-family: 'Space Mono', monospace;
        font-size: 0.7rem;
        text-transform: uppercase;
        color: #785A46;
        letter-spacing: 0.06em;
    }
    .tag-pill {
        display: inline-block;
        border: 1.8px solid #2B1E16;
        border-radius: 999px;
        padding: 2px 10px;
        font-family: 'Space Mono', monospace;
        font-size: 0.72rem;
        font-weight: 700;
    }
    .tag-paid { background: #BBF7D0; color: #14532D; }
    .tag-unpaid { background: #FECDD3; color: #881337; }
    .tag-rush { background: #FEF08A; color: #713F12; }
    .tag-done { background: #E9D5FF; color: #4C1D95; }

    .bank-slip {
        position: relative;
        background: #F8FAFC;
        border-left: 2px solid #334155;
        border-right: 2px solid #334155;
        border-top: 3px dashed #334155;
        border-bottom: 3px dashed #334155;
        padding: 0.85rem 1rem;
        margin-top: 0.85rem;
        font-family: 'Space Mono', monospace;
        font-size: 0.76rem;
        color: #0F172A;
        box-shadow: 0 3px 8px rgba(15, 23, 42, 0.08);
    }
    .bank-slip-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1.5px dashed #64748B;
        padding-bottom: 0.4rem;
        margin-bottom: 0.45rem;
        font-weight: 700;
    }
    .bank-stamp {
        border: 2px solid #15803D;
        color: #15803D;
        background: #DCFCE7;
        padding: 1px 7px;
        border-radius: 4px;
        font-size: 0.68rem;
        font-weight: 700;
        transform: rotate(-3deg);
    }
    .bank-row {
        display: flex;
        justify-content: space-between;
        margin: 2px 0;
    }
    .bank-total {
        border-top: 1.5px dashed #64748B;
        margin-top: 0.4rem;
        padding-top: 0.35rem;
        display: flex;
        justify-content: space-between;
        font-size: 0.86rem;
        font-weight: 700;
        color: #065F46;
    }

    .alert-strip {
        margin-top: 0.65rem;
        padding: 0.5rem 0.75rem;
        border-radius: 12px;
        border: 2px dashed #B45309;
        background: #FEF3C7;
        font-family: 'Space Mono', monospace;
        font-size: 0.75rem;
        color: #78350F;
    }

    .timeline-box {
        margin-top: 0.7rem;
        padding: 0.6rem 0.85rem;
        border-radius: 12px;
        background: #F5EFE6;
        border-left: 4px solid #2B1E16;
        font-family: 'Space Mono', monospace;
        font-size: 0.74rem;
        color: #2B1E16;
        line-height: 1.6;
    }

    .bubble-header {
        padding: 0.7rem 1rem;
        border-radius: 20px 20px 20px 4px;
        border: 2.5px solid #2B1E16;
        font-family: 'Fredoka', sans-serif;
        font-size: 1rem;
        margin-top: 0.6rem;
        margin-bottom: 0.35rem;
        box-shadow: 3px 3px 0px #2B1E16;
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FFFDF7;
        border: 2.5px solid #2B1E16 !important;
        border-radius: 22px !important;
        box-shadow: 4px 4px 0px #D97706;
    }
    .stButton > button {
        border: 2.5px solid #2B1E16 !important;
        border-radius: 14px !important;
        font-family: 'Fredoka', sans-serif !important;
        font-size: 0.92rem !important;
        box-shadow: 3px 3px 0px #2B1E16 !important;
        transition: transform 0.08s ease;
    }
    .stButton > button:active {
        transform: translate(2px, 2px);
        box-shadow: 1px 1px 0px #2B1E16 !important;
    }
</style>
""", unsafe_allow_html=True)

# Top Kitchen Utensil Bunting
st.markdown(
    '<div class="kitchen-bunting">'
    '🍳 DAPUR WO KECIK &nbsp;•&nbsp; 🥄 SENDUK &amp; KUALI &nbsp;•&nbsp; 🌶️ SAMBAL PADU &nbsp;•&nbsp; 🫖 TEH TARIK &nbsp;•&nbsp; 🍱 BENTO CATERING'
    '</div>',
    unsafe_allow_html=True,
)

# Whimsical Masthead
st.markdown(
    '<div class="kitchen-masthead">'
    '<div style="display:flex; align-items:center; gap:14px;">'
    '<svg width="68" height="68" viewBox="0 0 80 80" fill="none" xmlns="http://www.w3.org/2000/svg">'
    '<circle cx="40" cy="40" r="37" fill="#FEF08A" stroke="#2B1E16" stroke-width="3"/>'
    '<path d="M24 26C20 26 18 22 21 19C22 14 29 12 34 15C38 11 45 12 48 16C53 14 59 17 58 22C61 25 59 29 55 29H24V26Z" fill="#FFFFFF" stroke="#2B1E16" stroke-width="2.5"/>'
    '<rect x="25" y="28" width="30" height="6" rx="2" fill="#FF6B8B" stroke="#2B1E16" stroke-width="2"/>'
    '<path d="M18 44H62C62 56 52 63 40 63C28 63 18 56 18 44Z" fill="#334155" stroke="#2B1E16" stroke-width="3"/>'
    '<path d="M8 42L18 45" stroke="#D97706" stroke-width="5" stroke-linecap="round"/>'
    '<path d="M8 42L18 45" stroke="#2B1E16" stroke-width="2" stroke-linecap="round"/>'
    '<circle cx="34" cy="51" r="2.2" fill="#FFFFFF"/><circle cx="46" cy="51" r="2.2" fill="#FFFFFF"/>'
    '<path d="M36 55Q40 59 44 55" stroke="#FDE047" stroke-width="2.5" stroke-linecap="round"/>'
    '<circle cx="29" cy="54" r="2.5" fill="#FB7185"/><circle cx="51" cy="54" r="2.5" fill="#FB7185"/>'
    '</svg>'
    '<div>'
    '<h1 class="brand-title">wo kecik</h1>'
    '<div class="mono-sub">KITCHEN JOURNAL • PESANAN AKTIF • SLIP BANK • ARKIB SELESAI</div>'
    '</div>'
    '</div>'
    '<div style="background:#FFFBEB; border:2.5px solid #2B1E16; border-radius:18px; padding:0.55rem 1rem; font-family:\'Space Mono\',monospace; font-size:0.74rem; font-weight:700; text-align:center; box-shadow:3px 3px 0px #2B1E16;">'
    '🇲🇾 ILMU SOVEREIGN AI<br>DAPUR AUNTY AZLINA • 2026'
    '</div>'
    '</div>',
    unsafe_allow_html=True,
)

api_key = os.getenv("ILMU_API_KEY") or st.secrets.get("ILMU_API_KEY", "")

left_col, right_col = st.columns([1, 1.38], gap="large")

with left_col:
    with st.container(border=True):
        st.markdown("#### 🧑‍🍳 Kaunter Pesanan WhatsApp")
        st.markdown(
            '<div class="mono-sub" style="margin-top:-6px; margin-bottom:10px;">'
            'TAMBAH PESANAN BARU KE DALAM BUKU DAPUR</div>',
            unsafe_allow_html=True,
        )

        col_demo, col_clear = st.columns(2)
        with col_demo:
            if os.path.exists("sample_order_makcik.txt"):
                if st.button("📂 DEMO AUNTY", use_container_width=True):
                    with open("sample_order_makcik.txt", "r", encoding="utf-8") as f:
                        st.session_state["chat_box"] = f.read()
                    st.session_state["last_uploaded_file"] = None
        with col_clear:
            if st.button("🧹 KOSONGKAN TEKS", use_container_width=True, help="Kosongkan kotak mesej sahaja; pesanan sedia ada kekal selamat."):
                st.session_state["chat_box"] = ""
                st.session_state["last_uploaded_file"] = None
                st.rerun()

        uploaded_chat = st.file_uploader(
            "📄 Muat Naik Fail WhatsApp (.txt):",
            type=["txt"],
            help="WhatsApp > More > Export chat > Without media (.txt)",
        )
        if uploaded_chat is not None:
            file_id = f"{uploaded_chat.name}_{uploaded_chat.size}"
            if st.session_state.get("last_uploaded_file") != file_id:
                st.session_state["chat_box"] = uploaded_chat.getvalue().decode("utf-8", errors="ignore")
                st.session_state["last_uploaded_file"] = file_id

        chat_input = st.text_area(
            "Perbualan Pelanggan:",
            key="chat_box",
            height=185,
            placeholder="Tampal mesej tempahan WhatsApp pelanggan di sini...",
        )

        receipt_files = st.file_uploader(
            "🏦 Slip Resit Bank / e-Wallet (Maybank / TnG / DuitNow):",
            type=["png", "jpg", "jpeg"],
            accept_multiple_files=True,
        )

        run_btn = st.button("✨ SEMAK & SUSUN", type="primary", use_container_width=True)

if run_btn:
    if not api_key:
        st.error("ILMU_API_KEY tidak dijumpai dalam .env atau Streamlit Secrets.")
    elif not chat_input.strip():
        st.warning("Sila muat naik fail .txt, tampal mesej WhatsApp, atau klik DEMO AUNTY terlebih dahulu.")
    else:
        finance_slot = right_col.empty()
        finance_slot.markdown(
            get_finance_working_html("Mengira kuantiti tempahan & mengasingkan aktif vs selesai..."),
            unsafe_allow_html=True,
        )

        parsed = parse_whatsapp_chat(api_key, chat_input)
        new_orders = parsed.get("orders", [])
        new_replies = parsed.get("whatsapp_reply", {})

        receipts_checked = []
        if receipt_files and HAS_RECEIPT_MODULE:
            finance_slot.markdown(
                get_finance_working_html("Mengaudit slip transaksi bank & memadankan amaun RM..."),
                unsafe_allow_html=True,
            )
            receipts_checked = [
                check_payment_receipt(api_key, f.getvalue(), new_orders)
                for f in receipt_files
            ]

        finance_slot.empty()

        existing_sigs = {
            order_signature(x)
            for x in (st.session_state["active_orders"] + st.session_state["archived_orders"])
        }
        deleted_sigs = st.session_state.get("deleted_signatures", set())

        ts = now_myt()
        added_active = 0
        added_done = 0
        for o in new_orders:
            sig = order_signature(o)
            if sig in deleted_sigs or sig in existing_sigs:
                continue

            cust_name = (o.get("customer") or "Pelanggan").strip()

            matched_reply = ""
            for rk, rv in new_replies.items():
                if rk.strip().lower() == cust_name.lower() or cust_name.lower() in rk.strip().lower() or rk.strip().lower() in cust_name.lower():
                    matched_reply = rv
                    break
            o["reply_text"] = matched_reply

            matched_r = next(
                (
                    r for r in receipts_checked
                    if r.get("matched_customer")
                    and r.get("matched_customer") not in ("Tidak Padan", "Perlu Pengesahan Manual")
                    and (
                        r["matched_customer"].lower() in cust_name.lower()
                        or cust_name.lower() in r["matched_customer"].lower()
                    )
                ),
                None,
            )

            o["id"] = str(uuid.uuid4())[:8]
            o["created_at"] = ts
            o["timeline"] = [f"📥 Diterima & disusun: {ts}"]
            if matched_r:
                o["matched_receipt"] = matched_r
                if "BERJAYA" in str(matched_r.get("status", "")).upper():
                    o["paid"] = True
                    o["timeline"].append(
                        f"🏦 Slip {matched_r.get('bank_atau_ewallet')} ({matched_r.get('jumlah_rm')}) disahkan: {ts}"
                    )
            elif o.get("paid"):
                o["timeline"].append(f"💳 Bayaran disahkan dalam chat: {ts}")

            o["missing_info"] = compute_missing_fields(o)

            if str(o.get("status", "")).lower() == "completed":
                o["completed_at"] = ts
                o["timeline"].append(f"✅ Dikesan selesai dalam chat & masuk Arkib: {ts}")
                st.session_state["archived_orders"].insert(0, o)
                added_done += 1
            else:
                o["status"] = "active"
                st.session_state["active_orders"].insert(0, o)
                added_active += 1

            existing_sigs.add(sig)

        st.session_state["current_tab"] = "orders"
        save_db()
        if added_active or added_done:
            st.toast(f"🍱 {added_active} Aktif & {added_done} Selesai (Arkib) berjaya disusun!", icon="🍳")
        else:
            st.toast("ℹ️ Semua rekod dalam chat ini sudah sedia ada atau telah dipadam sebelum ini.", icon="📋")

with right_col:
    chef_celebration = st.session_state.pop("chef_celebration", None)
    if chef_celebration:
        st.markdown(
            get_chef_completed_html(chef_celebration["customer"], chef_celebration["item"]),
            unsafe_allow_html=True,
        )

    active_orders = st.session_state["active_orders"]
    archived_orders = st.session_state["archived_orders"]
    replies_dict = sync_active_replies()

    accepted_active = [o for o in active_orders if o.get("paid")]
    unpaid_orders = [o for o in active_orders if not o.get("paid")]
    rush_orders = [o for o in active_orders if o.get("short_notice")]

    # Cozy Kitchen Summary
    st.markdown(
        f'<div class="chalkboard-card">'
        f'<div class="chalkboard-top">'
        f'<span class="chalkboard-title">📋 Pesanan Dapur Hari Ini</span>'
        f'<span class="chalkboard-badge">● {len(active_orders)} AKTIF • {len(archived_orders)} ARKIB SELESAI</span>'
        f'</div>'
        f'<div class="chalkboard-text">'
        f'Terdapat <strong>{len(accepted_active)} pesanan sah dibayar 🍱</strong>, '
        f'<strong>{len(unpaid_orders)} menunggu bayaran ⏳</strong>, dan '
        f'<strong>{len(rush_orders)} notis singkat &lt; 2 minggu ⚡</strong> di dapur sekarang.'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Stateful Folder Navigation Bar (stays on selected folder across reruns)
    nav1, nav2, nav3, nav4 = st.columns(4)
    cur = st.session_state["current_tab"]
    with nav1:
        if st.button(
            f"🍱 PESANAN ({len(active_orders)})",
            type="primary" if cur == "orders" else "secondary",
            use_container_width=True,
        ):
            st.session_state["current_tab"] = "orders"
            st.rerun()
    with nav2:
        if st.button(
            "🍳 MEJA MASAK",
            type="primary" if cur == "kitchen" else "secondary",
            use_container_width=True,
        ):
            st.session_state["current_tab"] = "kitchen"
            st.rerun()
    with nav3:
        if st.button(
            f"💬 WHATSAPP ({len(replies_dict)})",
            type="primary" if cur == "replies" else "secondary",
            use_container_width=True,
        ):
            st.session_state["current_tab"] = "replies"
            st.rerun()
    with nav4:
        if st.button(
            f"🗄️ ARKIB ({len(archived_orders)})",
            type="primary" if cur == "archive" else "secondary",
            use_container_width=True,
        ):
            st.session_state["current_tab"] = "archive"
            st.rerun()

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    # VIEW 1: ACTIVE ORDERS
    if cur == "orders":
        if not active_orders:
            with st.container(border=True):
                st.markdown("👈 Tiada pesanan aktif sekarang. Klik **📂 DEMO AUNTY** atau tampal mesej WhatsApp di sebelah kiri.")
        else:
            for idx, o in enumerate(active_orders):
                oid = o.get("id", str(idx))
                cust_name = (o.get("customer") or "Pelanggan").strip()
                item_label = o.get("item") or "Menu"
                food_svg = get_food_cartoon_svg(item_label)
                matched_r = o.get("matched_receipt")
                is_paid = bool(o.get("paid"))
                is_rush = bool(o.get("short_notice"))
                missing = compute_missing_fields(o)

                card_cls = "recipe-card" if is_paid else "recipe-card unpaid"
                if matched_r and "BERJAYA" in str(matched_r.get("status", "")).upper():
                    paid_pill = '<span class="tag-pill tag-paid">✓ SLIP BANK SAH</span>'
                elif is_paid:
                    paid_pill = '<span class="tag-pill tag-paid">✓ DAH BAYAR</span>'
                else:
                    paid_pill = '<span class="tag-pill tag-unpaid">✕ BELUM BAYAR</span>'

                rush_pill = '<span class="tag-pill tag-rush">⚡ &lt; 2 MINGGU (+CAJ)</span>' if is_rush else ""
                missing_html = (
                    f'<div class="alert-strip">⚠️ <strong>BELUM LENGKAP:</strong> {", ".join(missing)}</div>'
                    if missing else ""
                )

                if matched_r:
                    receipt_html = (
                        f'<div class="bank-slip">'
                        f'<div class="bank-slip-header">'
                        f'<span>🏦 {str(matched_r.get("bank_atau_ewallet", "BANK TRANSFER")).upper()}</span>'
                        f'<span class="bank-stamp">DISAHKAN</span>'
                        f'</div>'
                        f'<div class="bank-row"><span>NO. RUJUKAN:</span><strong>{matched_r.get("no_rujukan", "-")}</strong></div>'
                        f'<div class="bank-row"><span>TARIKH/MASA:</span><span>{matched_r.get("tarikh_masa", "-")}</span></div>'
                        f'<div class="bank-row"><span>PADANAN:</span><span>{matched_r.get("match_reason", "-")}</span></div>'
                        f'<div class="bank-total"><span>JUMLAH DITERIMA</span><span>{matched_r.get("jumlah_rm", "-")}</span></div>'
                        f'</div>'
                    )
                else:
                    receipt_html = ""

                card_html = (
                    f'<div class="{card_cls}">'
                    f'<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px;">'
                    f'<div style="flex:1;">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:6px;">'
                    f'<span class="card-cust-name">{cust_name}</span>'
                    f'<div>{paid_pill} {rush_pill}</div>'
                    f'</div>'
                    f'<div style="font-size:1.05rem; font-weight:800; color:#9A3412; margin-bottom:8px;">{o.get("qty")}x {item_label}</div>'
                    f'</div>'
                    f'<div style="flex-shrink:0;">{food_svg}</div>'
                    f'</div>'
                    f'<div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:0.85rem; border-top:1.5px dashed #D6C7B2; padding-top:8px;">'
                    f'<div><span class="mono-label">TELEFON</span><br><strong>{o.get("phone") or "Tiada"}</strong></div>'
                    f'<div><span class="mono-label">TARIKH & MASA</span><br><strong>{o.get("delivery_date") or "-"} ({o.get("delivery_time") or "-"})</strong></div>'
                    f'</div>'
                    f'<div style="font-size:0.85rem; margin-top:6px;"><span class="mono-label">LOKASI / ALAMAT</span><br>{o.get("address") or "Tiada"}</div>'
                    f'<div style="font-size:0.84rem; color:#5C4033; margin-top:6px;"><span class="mono-label">NOTA DAPUR</span><br>{o.get("notes") or "-"}</div>'
                    f'{receipt_html}'
                    f'{missing_html}'
                    f'</div>'
                )
                st.markdown(card_html, unsafe_allow_html=True)

                b_done, b_del = st.columns([2.2, 1])
                with b_done:
                    if st.button("✅ Tandakan Selesai & Pindah ke Arkib", key=f"done_{oid}", use_container_width=True):
                        done_ts = now_myt()
                        o["status"] = "completed"
                        o["completed_at"] = done_ts
                        o.setdefault("timeline", []).append(f"✅ Tempahan selesai & diarkibkan: {done_ts}")
                        st.session_state["archived_orders"].insert(0, o)
                        st.session_state["active_orders"].pop(idx)
                        st.session_state["chef_celebration"] = {
                            "customer": cust_name,
                            "item": f"{o.get('qty')}x {item_label}",
                        }
                        save_db()
                        st.rerun()
                with b_del:
                    if st.button("🗑️ Padam", key=f"del_{oid}", use_container_width=True):
                        st.session_state["deleted_signatures"].add(order_signature(o))
                        st.session_state["active_orders"].pop(idx)
                        save_db()
                        st.rerun()

                with st.expander(f"✏️ Kemaskini Maklumat / Bayaran — {cust_name}"):
                    with st.form(key=f"edit_form_{oid}"):
                        ec1, ec2 = st.columns(2)
                        with ec1:
                            new_name = st.text_input("Nama Pelanggan", value=o.get("customer") or "")
                            new_phone = st.text_input("No. Telefon", value="" if (o.get("phone") or "").lower() == "tiada" else (o.get("phone") or ""))
                            new_date = st.text_input("Tarikh Penghantaran", value=o.get("delivery_date") or "")
                        with ec2:
                            new_item = st.text_input("Menu Tempahan", value=o.get("item") or "")
                            new_qty = st.number_input("Kuantiti", min_value=1, value=int(o.get("qty") or 1))
                            new_time = st.text_input("Masa Penghantaran", value=o.get("delivery_time") or "")

                        new_addr = st.text_input("Alamat / Lokasi Penuh", value="" if (o.get("address") or "").lower() == "tiada" else (o.get("address") or ""))
                        new_notes = st.text_area("Nota Dapur", value=o.get("notes") or "", height=70)

                        ec3, ec4 = st.columns(2)
                        with ec3:
                            new_paid = st.checkbox("✅ Bayaran Sah Diterima", value=bool(o.get("paid")))
                        with ec4:
                            new_rush = st.checkbox("⚡ Notis < 2 Minggu (+Caj)", value=bool(o.get("short_notice")))

                        if st.form_submit_button("💾 Simpan Perubahan", use_container_width=True):
                            edit_ts = now_myt()
                            o["customer"] = new_name.strip() or cust_name
                            o["phone"] = new_phone.strip() or "Tiada"
                            o["delivery_date"] = new_date.strip()
                            o["delivery_time"] = new_time.strip()
                            o["item"] = new_item.strip()
                            o["qty"] = int(new_qty)
                            o["address"] = new_addr.strip() or "Tiada"
                            o["notes"] = new_notes.strip()
                            o["paid"] = new_paid
                            o["short_notice"] = new_rush
                            o["missing_info"] = compute_missing_fields(o)
                            o.setdefault("timeline", []).append(f"✏️ Maklumat dikemaskini oleh Aunty: {edit_ts}")
                            save_db()
                            st.rerun()

                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    # VIEW 2: KITCHEN PREP TABLE
    elif cur == "kitchen":
        st.markdown('<div class="mono-sub" style="margin-bottom:8px;">SENARAI BAHAN & HIDANGAN DI ATAS MEJA MASAK</div>', unsafe_allow_html=True)
        if not active_orders:
            st.info("Tiada pesanan aktif untuk dimasak.")
        else:
            agg = {}
            for o in active_orders:
                menu_name = (o.get("item") or "Menu").strip()
                qty_val = int(o.get("qty") or 0)
                status_tag = "Sah Bayar" if o.get("paid") else "Belum Bayar (KIV)"
                key = (menu_name, status_tag)
                agg[key] = agg.get(key, 0) + qty_val

            kitchen_rows = [
                {"Menu / Hidangan": k[0], "Status Bayaran": k[1], "Jumlah Kuantiti": v}
                for k, v in agg.items()
            ]
            st.dataframe(pd.DataFrame(kitchen_rows), use_container_width=True, hide_index=True)

    # VIEW 3: WHATSAPP REPLIES
    elif cur == "replies":
        st.markdown('<div class="mono-sub" style="margin-bottom:8px;">KLIK IKON COPY UNTUK TERUS HANTAR KE WHATSAPP (PESANAN AKTIF SAHAJA)</div>', unsafe_allow_html=True)
        if not replies_dict:
            st.info("Tiada draf balasan WhatsApp untuk pesanan aktif.")
        else:
            bubble_colors = ["#FF8FA3", "#FDE047", "#FDBA74", "#7DD3FC", "#D8B4FE"]
            for idx, (customer, reply_text) in enumerate(replies_dict.items()):
                bg = bubble_colors[idx % len(bubble_colors)]
                st.markdown(f'<div class="bubble-header" style="background:{bg};">💬 {customer}</div>', unsafe_allow_html=True)
                st.code(reply_text, language="text")

    # VIEW 4: PHOTO-GALLERY STYLE ARCHIVE (MULTI-SELECT DELETE + STAY ON PAGE UNTIL FINISH)
    elif cur == "archive":
        st.markdown(
            '<div class="gallery-toolbar">'
            '🖼️ <strong>ARKIB TEMPAHAN SELESAI:</strong> Tandakan kotak untuk padam banyak rekod serentak '
            'atau padam satu per satu. Anda kekal di halaman Arkib sehingga klik <strong>✅ Selesai &amp; Kembali</strong>.'
            '</div>',
            unsafe_allow_html=True,
        )

        g1, g2, g3 = st.columns([1.2, 1.4, 1.2])
        with g1:
            if st.button("✅ Selesai & Kembali", type="primary", use_container_width=True):
                st.session_state["current_tab"] = "orders"
                st.rerun()
        with g2:
            if archived_orders:
                all_selected = all(
                    st.session_state.get(f"sel_arc_{a.get('id', i)}", False)
                    for i, a in enumerate(archived_orders)
                )
                toggle_label = "☑️ Nyahpilih Semua" if all_selected else "☑️ Pilih Semua"
                if st.button(toggle_label, use_container_width=True):
                    new_val = not all_selected
                    for i, a in enumerate(archived_orders):
                        st.session_state[f"sel_arc_{a.get('id', i)}"] = new_val
                    st.rerun()
        with g3:
            if st.session_state.get("deleted_signatures"):
                if st.button("🔄 Benarkan Import Semula", use_container_width=True, help="Reset senarai rekod yang pernah dipadam supaya boleh diimport semula."):
                    st.session_state["deleted_signatures"] = set()
                    save_db()
                    st.toast("Senarai sekatan rekod dipadam telah direset.", icon="🔄")
                    st.rerun()

        if not archived_orders:
            with st.container(border=True):
                st.info("Tiada rekod dalam Arkib Tempahan Selesai. Klik **✅ Selesai & Kembali** untuk pulang ke senarai pesanan aktif.")
        else:
            selected_indices = [
                i for i, a in enumerate(archived_orders)
                if st.session_state.get(f"sel_arc_{a.get('id', i)}", False)
            ]

            if selected_indices:
                if st.button(
                    f"🗑️ Padam {len(selected_indices)} Rekod Dipilih Secara Kekal",
                    type="primary",
                    use_container_width=True,
                ):
                    for idx_to_del in sorted(selected_indices, reverse=True):
                        item_del = archived_orders.pop(idx_to_del)
                        st.session_state["deleted_signatures"].add(order_signature(item_del))
                        st.session_state.pop(f"sel_arc_{item_del.get('id', idx_to_del)}", None)
                    save_db()
                    st.toast(f"🗑️ {len(selected_indices)} rekod arkib telah dipadam kekal.", icon="✅")
                    st.rerun()

            export_rows = []
            for a in archived_orders:
                export_rows.append({
                    "Pelanggan": a.get("customer"),
                    "Telefon": a.get("phone"),
                    "Menu": a.get("item"),
                    "Kuantiti": a.get("qty"),
                    "Tarikh Hantar": a.get("delivery_date"),
                    "Masa Hantar": a.get("delivery_time"),
                    "Alamat": a.get("address"),
                    "Nota": a.get("notes"),
                    "Tarikh Selesai": a.get("completed_at", "-"),
                    "Garis Masa": " | ".join(a.get("timeline", [])),
                })
            csv_data = pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "📥 Muat Turun Rekod Arkib (.CSV)",
                data=csv_data,
                file_name=f"arkib_wokecik_{datetime.now(MYT).strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True,
            )

            for a_idx, a in enumerate(archived_orders):
                a_id = a.get("id", f"arc_{a_idx}")
                is_checked = st.checkbox(
                    f"Pilih rekod #{a_idx + 1} — {a.get('customer')} ({a.get('qty')}x {a.get('item')})",
                    key=f"sel_arc_{a_id}",
                )

                timeline_items = a.get("timeline") or [f"✅ Selesai: {a.get('completed_at', '-')}"]
                timeline_html = "<br>".join(timeline_items)
                food_svg = get_food_cartoon_svg(a.get("item") or "Menu")
                card_style_cls = "recipe-card selected-del" if is_checked else "recipe-card archived"

                arc_html = (
                    f'<div class="{card_style_cls}">'
                    f'<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px;">'
                    f'<div style="flex:1;">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:6px;">'
                    f'<span class="card-cust-name">{a.get("customer")}</span>'
                    f'<span class="tag-pill tag-done">🗄️ SELESAI • {a.get("completed_at", "-")}</span>'
                    f'</div>'
                    f'<div style="font-size:1rem; font-weight:800; margin-bottom:8px;">{a.get("qty")}x {a.get("item")}</div>'
                    f'</div>'
                    f'<div style="flex-shrink:0;">{food_svg}</div>'
                    f'</div>'
                    f'<div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:0.85rem; border-top:1.5px dashed #A8A29E; padding-top:8px;">'
                    f'<div><span class="mono-label">TELEFON</span><br><strong>{a.get("phone") or "Tiada"}</strong></div>'
                    f'<div><span class="mono-label">TARIKH & MASA HANTAR</span><br><strong>{a.get("delivery_date") or "-"} ({a.get("delivery_time") or "-"})</strong></div>'
                    f'</div>'
                    f'<div style="font-size:0.85rem; margin-top:6px;"><span class="mono-label">LOKASI / ALAMAT</span><br>{a.get("address") or "Tiada"}</div>'
                    f'<div style="font-size:0.84rem; color:#5C4033; margin-top:6px;"><span class="mono-label">NOTA DAPUR</span><br>{a.get("notes") or "-"}</div>'
                    f'<div class="timeline-box"><strong>⏱️ GARIS MASA REKOD:</strong><br>{timeline_html}</div>'
                    f'</div>'
                )
                st.markdown(arc_html, unsafe_allow_html=True)

                r_col, d_col = st.columns([2, 1])
                with r_col:
                    if st.button("↩️ Pulihkan ke Aktif", key=f"restore_{a_id}", use_container_width=True):
                        a["status"] = "active"
                        a.setdefault("timeline", []).append(f"↩️ Dipulihkan ke senarai aktif: {now_myt()}")
                        st.session_state["active_orders"].insert(0, a)
                        st.session_state["archived_orders"].pop(a_idx)
                        st.session_state.pop(f"sel_arc_{a_id}", None)
                        save_db()
                        st.rerun()
                with d_col:
                    if st.button("🗑️ Padam Kekal", key=f"perm_del_{a_id}", use_container_width=True):
                        st.session_state["deleted_signatures"].add(order_signature(a))
                        st.session_state["archived_orders"].pop(a_idx)
                        st.session_state.pop(f"sel_arc_{a_id}", None)
                        save_db()
                        st.rerun()

                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)