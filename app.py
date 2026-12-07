import os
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


def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("active", []), data.get("archived", []), data.get("replies", {})
        except Exception:
            pass
    return [], [], {}


def save_db():
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "active": st.session_state.get("active_orders", []),
                    "archived": st.session_state.get("archived_orders", []),
                    "replies": st.session_state.get("whatsapp_replies", {}),
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception:
        pass


st.set_page_config(
    page_title="Wo Kecik • Kitchen Journal",
    page_icon="🍱",
    layout="wide",
    initial_sidebar_state="collapsed",
)

if "active_orders" not in st.session_state:
    act, arc, rep = load_db()
    st.session_state["active_orders"] = act
    st.session_state["archived_orders"] = arc
    st.session_state["whatsapp_replies"] = rep

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,800;9..144,900&family=Plus+Jakarta+Sans:wght@400;600;700;800&family=Space+Mono:wght@400;700&display=swap');

    .stApp {
        background-color: #F6F3EB;
        background-image:
            linear-gradient(to right, rgba(24, 24, 23, 0.045) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(24, 24, 23, 0.045) 1px, transparent 1px);
        background-size: 26px 26px;
        font-family: 'Plus Jakarta Sans', sans-serif;
        color: #181817;
    }

    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
        max-width: 1180px;
    }

    .journal-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 1rem;
        padding: 0.6rem 0.2rem 1.2rem 0.2rem;
        border-bottom: 2px solid #181817;
        margin-bottom: 1.4rem;
    }
    .brand-title {
        font-family: 'Fraunces', serif;
        font-size: 2.85rem;
        font-weight: 900;
        line-height: 1;
        color: #F27294;
        -webkit-text-stroke: 1.8px #181817;
        text-shadow: 3px 3px 0px #181817;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .mono-sub {
        font-family: 'Space Mono', monospace;
        font-size: 0.78rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: #4A4842;
        margin-top: 0.45rem;
        font-weight: 700;
    }
    .stamp-badge {
        border: 2px solid #181817;
        background: #FFFDF8;
        border-radius: 999px;
        padding: 0.55rem 1.1rem;
        font-family: 'Space Mono', monospace;
        font-size: 0.74rem;
        font-weight: 700;
        text-align: center;
        box-shadow: 3px 3px 0px #181817;
        transform: rotate(2deg);
    }

    .today-dark-card {
        background: #181817;
        color: #F6F3EB;
        border-radius: 22px;
        padding: 1.35rem 1.6rem;
        margin-bottom: 1.2rem;
        box-shadow: 4px 4px 0px #D8D1C0;
    }
    .today-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 0.65rem;
    }
    .today-title {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: -0.02em;
    }
    .today-date {
        font-family: 'Space Mono', monospace;
        font-size: 0.78rem;
        color: #F4A2B8;
    }
    .today-sentence {
        font-size: 1.08rem;
        line-height: 1.55;
        color: #D6D2C7;
    }
    .today-sentence strong {
        color: #FFFFFF;
        font-weight: 800;
    }

    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: transparent;
        border-bottom: 2px solid #181817;
        padding-bottom: 0;
    }
    .stTabs [data-baseweb="tab"] {
        font-family: 'Space Mono', monospace;
        font-size: 0.8rem;
        font-weight: 700;
        text-transform: uppercase;
        border: 2px solid #181817;
        border-bottom: none;
        border-radius: 14px 14px 0 0;
        padding: 0.55rem 0.95rem;
        background-color: #E7DEC8;
        color: #181817;
    }
    .stTabs [data-baseweb="tab"]:nth-child(2) {
        background-color: #F7C6D2;
    }
    .stTabs [data-baseweb="tab"]:nth-child(3) {
        background-color: #CBE4D6;
    }
    .stTabs [data-baseweb="tab"]:nth-child(4) {
        background-color: #D9D2F2;
    }
    .stTabs [aria-selected="true"] {
        background-color: #FFFDF8 !important;
        transform: translateY(2px);
        box-shadow: 0 -2px 0 #181817;
    }

    .journal-card {
        background: #FFFDF8;
        border: 2px solid #181817;
        border-radius: 18px;
        padding: 1.15rem 1.3rem;
        margin-bottom: 0.45rem;
        box-shadow: 4px 4px 0px #181817;
    }
    .journal-card.unpaid {
        background: #FFF1F2;
        box-shadow: 4px 4px 0px #E11D48;
    }
    .journal-card.archived {
        background: #F4F6F4;
        box-shadow: 4px 4px 0px #6B7280;
    }
    .card-cust-name {
        font-family: 'Fraunces', serif;
        font-size: 1.32rem;
        font-weight: 900;
        color: #181817;
        letter-spacing: -0.01em;
    }
    .mono-label {
        font-family: 'Space Mono', monospace;
        font-size: 0.72rem;
        text-transform: uppercase;
        color: #6B685F;
        letter-spacing: 0.06em;
    }
    .tag-pill {
        display: inline-block;
        border: 1.5px solid #181817;
        border-radius: 999px;
        padding: 2px 10px;
        font-family: 'Space Mono', monospace;
        font-size: 0.72rem;
        font-weight: 700;
    }
    .tag-paid { background: #B8E6C9; color: #123822; }
    .tag-unpaid { background: #FDA4AF; color: #4C0519; }
    .tag-rush { background: #FDE047; color: #422006; }
    .tag-done { background: #DDD6FE; color: #2E1065; }

    .alert-strip {
        margin-top: 0.65rem;
        padding: 0.5rem 0.75rem;
        border-radius: 10px;
        border: 1.5px dashed #181817;
        background: #FEF3C7;
        font-family: 'Space Mono', monospace;
        font-size: 0.76rem;
        color: #181817;
    }
    .receipt-strip {
        margin-top: 0.65rem;
        padding: 0.55rem 0.8rem;
        border-radius: 10px;
        border: 1.5px solid #181817;
        background: #D1FAE5;
        font-size: 0.82rem;
        color: #064E3B;
    }
    .timeline-box {
        margin-top: 0.7rem;
        padding: 0.6rem 0.85rem;
        border-radius: 10px;
        background: #EFECE2;
        border-left: 3px solid #181817;
        font-family: 'Space Mono', monospace;
        font-size: 0.74rem;
        color: #292824;
        line-height: 1.6;
    }

    .bubble-header {
        padding: 0.7rem 1rem;
        border-radius: 18px 18px 18px 4px;
        border: 2px solid #181817;
        font-weight: 800;
        font-size: 0.92rem;
        margin-top: 0.6rem;
        margin-bottom: 0.35rem;
        box-shadow: 3px 3px 0px #181817;
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FFFDF8;
        border: 2px solid #181817 !important;
        border-radius: 20px !important;
        box-shadow: 4px 4px 0px #181817;
    }
    .stButton > button {
        border: 2px solid #181817 !important;
        border-radius: 12px !important;
        font-family: 'Space Mono', monospace !important;
        font-weight: 700 !important;
        box-shadow: 3px 3px 0px #181817 !important;
        transition: transform 0.08s ease;
    }
    .stButton > button:active {
        transform: translate(2px, 2px);
        box-shadow: 1px 1px 0px #181817 !important;
    }
</style>
""", unsafe_allow_html=True)

# Editorial Masthead
st.markdown(
    '<div class="journal-header">'
    '<div>'
    '<h1 class="brand-title">wo kecik</h1>'
    '<div class="mono-sub">KITCHEN JOURNAL • TEMPAHAN • RESIT • ARKIB REKOD</div>'
    '</div>'
    '<div class="stamp-badge">🇲🇾 ILMU SOVEREIGN AI<br>DAPUR AUNTY AZLINA • 2026</div>'
    '</div>',
    unsafe_allow_html=True,
)

api_key = os.getenv("ILMU_API_KEY") or st.secrets.get("ILMU_API_KEY", "")

left_col, right_col = st.columns([1, 1.38], gap="large")

with left_col:
    with st.container(border=True):
        st.markdown("#### 📥 Log Masuk WhatsApp")
        st.markdown(
            '<div class="mono-sub" style="margin-top:-6px; margin-bottom:10px;">'
            'TAMBAH CHAT BARU (TEMPAHAN LAMA KEKAL SELAMAT)</div>',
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
            if st.button("🧹 KOSONGKAN TEKS", use_container_width=True, help="Kosongkan kotak mesej sahaja; senarai tempahan sedia ada kekal."):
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
            height=190,
            placeholder="Tampal mesej tempahan WhatsApp baru di sini...",
        )

        receipt_files = st.file_uploader(
            "🧾 Resit Bayaran (Maybank / TnG / DuitNow):",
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
        with st.spinner("🤖 ILMU sedang menyemak & menyusun tempahan..."):
            parsed = parse_whatsapp_chat(api_key, chat_input)
            new_orders = parsed.get("orders", [])
            new_replies = parsed.get("whatsapp_reply", {})

            receipts_checked = []
            if receipt_files and HAS_RECEIPT_MODULE:
                with st.spinner("🔍 Memadankan resit dengan pelanggan..."):
                    receipts_checked = [
                        check_payment_receipt(api_key, f.getvalue(), new_orders)
                        for f in receipt_files
                    ]

            ts = now_myt()
            for o in new_orders:
                cust_name = (o.get("customer") or "Pelanggan").strip()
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
                            f"🧾 Resit {matched_r.get('bank_atau_ewallet')} ({matched_r.get('jumlah_rm')}) disahkan: {ts}"
                        )
                elif o.get("paid"):
                    o["timeline"].append(f"💳 Bayaran disahkan dalam chat: {ts}")

                o["missing_info"] = compute_missing_fields(o)

                if o.get("status") == "completed":
                    o["completed_at"] = ts
                    o["timeline"].append(f"✅ Rekod lepas diarkibkan: {ts}")
                    st.session_state["archived_orders"].insert(0, o)
                else:
                    st.session_state["active_orders"].insert(0, o)

            st.session_state["whatsapp_replies"].update(new_replies)
            save_db()
            st.toast(f"✅ {len(new_orders)} rekod berjaya ditambah!", icon="🍱")

with right_col:
    active_orders = st.session_state["active_orders"]
    archived_orders = st.session_state["archived_orders"]
    replies_dict = st.session_state["whatsapp_replies"]

    accepted_active = [o for o in active_orders if o.get("paid")]
    unpaid_orders = [o for o in active_orders if not o.get("paid")]
    rush_orders = [o for o in active_orders if o.get("short_notice")]

    st.markdown(
        f'<div class="today-dark-card">'
        f'<div class="today-top">'
        f'<span class="today-title">Ringkasan Hari Ini</span>'
        f'<span class="today-date">● {len(active_orders)} AKTIF • {len(archived_orders)} ARKIB</span>'
        f'</div>'
        f'<div class="today-sentence">'
        f'Ada <strong>{len(accepted_active)} tempahan aktif sah 🍱</strong>, '
        f'<strong>{len(unpaid_orders)} menunggu bayaran ⏳</strong>, dan '
        f'<strong>{len(rush_orders)} notis singkat &lt; 2 minggu ⚡</strong> dalam senarai semasa.'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    t_orders, t_kitchen, t_replies, t_archive = st.tabs([
        f"📁 AKTIF ({len(active_orders)})",
        "🍳 DAPUR",
        f"💬 BALASAN ({len(replies_dict)})",
        f"🗄️ ARKIB ({len(archived_orders)})",
    ])

    with t_orders:
        if not active_orders:
            with st.container(border=True):
                st.markdown("👈 Tiada tempahan aktif buat masa ini. Klik **📂 DEMO AUNTY** atau tampal mesej WhatsApp di sebelah kiri.")
        else:
            for idx, o in enumerate(active_orders):
                oid = o.get("id", str(idx))
                cust_name = (o.get("customer") or "Pelanggan").strip()
                matched_r = o.get("matched_receipt")
                is_paid = bool(o.get("paid"))
                is_rush = bool(o.get("short_notice"))
                missing = compute_missing_fields(o)

                card_cls = "journal-card" if is_paid else "journal-card unpaid"
                if matched_r and "BERJAYA" in str(matched_r.get("status", "")).upper():
                    paid_pill = '<span class="tag-pill tag-paid">✓ RESIT DISAHKAN</span>'
                elif is_paid:
                    paid_pill = '<span class="tag-pill tag-paid">✓ DAH BAYAR</span>'
                else:
                    paid_pill = '<span class="tag-pill tag-unpaid">✕ BELUM BAYAR</span>'

                rush_pill = '<span class="tag-pill tag-rush">⚡ &lt; 2 MINGGU (+CAJ)</span>' if is_rush else ""
                missing_html = (
                    f'<div class="alert-strip">⚠️ <strong>BELUM LENGKAP:</strong> {", ".join(missing)}</div>'
                    if missing else ""
                )
                receipt_html = (
                    f'<div class="receipt-strip">'
                    f'🧾 <strong>{matched_r.get("bank_atau_ewallet")} • {matched_r.get("jumlah_rm")}</strong> '
                    f'(Ruj: {matched_r.get("no_rujukan")}) — <em>{matched_r.get("match_reason", "")}</em></div>'
                    if matched_r else ""
                )

                card_html = (
                    f'<div class="{card_cls}">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:8px;">'
                    f'<span class="card-cust-name">{cust_name}</span>'
                    f'<div>{paid_pill} {rush_pill}</div>'
                    f'</div>'
                    f'<div style="font-size:1rem; font-weight:700; margin-bottom:8px;">{o.get("qty")}x {o.get("item")}</div>'
                    f'<div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:0.85rem; border-top:1px solid #E5DFD0; padding-top:8px;">'
                    f'<div><span class="mono-label">TELEFON</span><br><strong>{o.get("phone") or "Tiada"}</strong></div>'
                    f'<div><span class="mono-label">TARIKH & MASA</span><br><strong>{o.get("delivery_date") or "-"} ({o.get("delivery_time") or "-"})</strong></div>'
                    f'</div>'
                    f'<div style="font-size:0.85rem; margin-top:6px;"><span class="mono-label">LOKASI / ALAMAT</span><br>{o.get("address") or "Tiada"}</div>'
                    f'<div style="font-size:0.84rem; color:#4A4842; margin-top:6px;"><span class="mono-label">NOTA DAPUR</span><br>{o.get("notes") or "-"}</div>'
                    f'{receipt_html}'
                    f'{missing_html}'
                    f'</div>'
                )
                st.markdown(card_html, unsafe_allow_html=True)

                b_done, b_del = st.columns([2.2, 1])
                with b_done:
                    if st.button("✅ Selesai & Pindah ke Arkib", key=f"done_{oid}", use_container_width=True):
                        done_ts = now_myt()
                        o["status"] = "completed"
                        o["completed_at"] = done_ts
                        o.setdefault("timeline", []).append(f"✅ Tempahan selesai & diarkibkan: {done_ts}")
                        st.session_state["archived_orders"].insert(0, o)
                        st.session_state["active_orders"].pop(idx)
                        save_db()
                        st.rerun()
                with b_del:
                    if st.button("🗑️ Padam", key=f"del_{oid}", use_container_width=True):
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

    with t_kitchen:
        st.markdown('<div class="mono-sub" style="margin-bottom:8px;">SENARAI MASAK AKTIF (AUTOMATIK TOLAK YANG SUDAH ARKIB)</div>', unsafe_allow_html=True)
        if not active_orders:
            st.info("Tiada tempahan aktif untuk dimasak.")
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

    with t_replies:
        st.markdown('<div class="mono-sub" style="margin-bottom:8px;">KLIK IKON COPY UNTUK TERUS HANTAR KE WHATSAPP</div>', unsafe_allow_html=True)
        if not replies_dict:
            st.info("Tiada draf balasan WhatsApp lagi.")
        else:
            bubble_colors = ["#FF6B6B", "#FFD93D", "#FF9F43", "#54A0FF", "#C8B6FF"]
            for idx, (customer, reply_text) in enumerate(replies_dict.items()):
                bg = bubble_colors[idx % len(bubble_colors)]
                st.markdown(f'<div class="bubble-header" style="background:{bg};">💬 {customer}</div>', unsafe_allow_html=True)
                st.code(reply_text, language="text")

    with t_archive:
        st.markdown('<div class="mono-sub" style="margin-bottom:8px;">ARKIB TEMPAHAN SELESAI & GARIS MASA PELANGGAN</div>', unsafe_allow_html=True)
        if not archived_orders:
            with st.container(border=True):
                st.info("Belum ada tempahan diarkibkan. Klik **✅ Selesai & Pindah ke Arkib** pada mana-mana kad pelanggan aktif apabila penghantaran selesai.")
        else:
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
                timeline_items = a.get("timeline") or [f"✅ Diarkibkan: {a.get('completed_at', '-')}"]
                timeline_html = "<br>".join(timeline_items)

                arc_html = (
                    f'<div class="journal-card archived">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:8px;">'
                    f'<span class="card-cust-name">{a.get("customer")}</span>'
                    f'<span class="tag-pill tag-done">🗄️ SELESAI • {a.get("completed_at", "-")}</span>'
                    f'</div>'
                    f'<div style="font-size:1rem; font-weight:700; margin-bottom:8px;">{a.get("qty")}x {a.get("item")}</div>'
                    f'<div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:0.85rem; border-top:1px solid #D1D5DB; padding-top:8px;">'
                    f'<div><span class="mono-label">TELEFON</span><br><strong>{a.get("phone") or "Tiada"}</strong></div>'
                    f'<div><span class="mono-label">TARIKH & MASA HANTAR</span><br><strong>{a.get("delivery_date") or "-"} ({a.get("delivery_time") or "-"})</strong></div>'
                    f'</div>'
                    f'<div style="font-size:0.85rem; margin-top:6px;"><span class="mono-label">LOKASI / ALAMAT</span><br>{a.get("address") or "Tiada"}</div>'
                    f'<div style="font-size:0.84rem; color:#4A4842; margin-top:6px;"><span class="mono-label">NOTA DAPUR</span><br>{a.get("notes") or "-"}</div>'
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
                        save_db()
                        st.rerun()
                with d_col:
                    if st.button("🗑️ Padam Kekal", key=f"perm_del_{a_id}", use_container_width=True):
                        st.session_state["archived_orders"].pop(a_idx)
                        save_db()
                        st.rerun()

                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)