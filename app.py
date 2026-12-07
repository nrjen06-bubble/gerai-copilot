import os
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

st.set_page_config(
    page_title="Wo Kecik • Kitchen Journal",
    page_icon="🍱",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Custom CSS: Cream graph-paper grid, retro display typography, folder tabs & speech bubbles
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,800;9..144,900&family=Plus+Jakarta+Sans:wght@400;600;700;800&family=Space+Mono:wght@400;700&display=swap');

    /* Subtle graph-paper cream background */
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

    /* Editorial Masthead (Bloom Journal inspired) */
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

    /* Dark "Today" Summary Card (Image 2 inspired) */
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

    /* Physical Folder Tabs styling */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: transparent;
        border-bottom: 2px solid #181817;
        padding-bottom: 0;
    }
    .stTabs [data-baseweb="tab"] {
        font-family: 'Space Mono', monospace;
        font-size: 0.82rem;
        font-weight: 700;
        text-transform: uppercase;
        border: 2px solid #181817;
        border-bottom: none;
        border-radius: 14px 14px 0 0;
        padding: 0.55rem 1.1rem;
        background-color: #E7DEC8;
        color: #181817;
    }
    .stTabs [data-baseweb="tab"]:nth-child(2) {
        background-color: #F7C6D2;
    }
    .stTabs [data-baseweb="tab"]:nth-child(3) {
        background-color: #CBE4D6;
    }
    .stTabs [aria-selected="true"] {
        background-color: #FFFDF8 !important;
        transform: translateY(2px);
        box-shadow: 0 -2px 0 #181817;
    }

    /* Tactile Journal Order Card */
    .journal-card {
        background: #FFFDF8;
        border: 2px solid #181817;
        border-radius: 18px;
        padding: 1.15rem 1.3rem;
        margin-bottom: 0.95rem;
        box-shadow: 4px 4px 0px #181817;
    }
    .journal-card.unpaid {
        background: #FFF1F2;
        box-shadow: 4px 4px 0px #E11D48;
    }
    .journal-card.completed {
        background: #F4F8F5;
        opacity: 0.9;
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

    /* Colorful Chat Bubbles for Replies (Image 2 inspired) */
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

    /* Tactile Buttons & Input Containers */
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
st.markdown("""
<div class="journal-header">
    <div>
        <h1 class="brand-title">wo kecik</h1>
        <div class="mono-sub">KITCHEN JOURNAL • TEMPAHAN • RESIT • SOP AUTOMATIK</div>
    </div>
    <div class="stamp-badge">
        🇲🇾 ILMU SOVEREIGN AI<br>DAPUR AUNTY AZLINA • 2026
    </div>
</div>
""", unsafe_allow_html=True)

api_key = os.getenv("ILMU_API_KEY") or st.secrets.get("ILMU_API_KEY", "")

left_col, right_col = st.columns([1, 1.38], gap="large")

with left_col:
    with st.container(border=True):
        st.markdown("#### 📥 Log Masuk WhatsApp")
        st.markdown('<div class="mono-sub" style="margin-top:-6px; margin-bottom:10px;">CHAT EXPORT ATAU TAMPAL TERUS</div>', unsafe_allow_html=True)

        col_demo, col_clear = st.columns(2)
        with col_demo:
            if os.path.exists("sample_order_makcik.txt"):
                if st.button("📂 DEMO AUNTY", use_container_width=True):
                    with open("sample_order_makcik.txt", "r", encoding="utf-8") as f:
                        st.session_state["chat_box"] = f.read()
                    st.session_state["last_uploaded_file"] = None
        with col_clear:
            if st.button("🗑️ KOSONGKAN", use_container_width=True):
                st.session_state["chat_box"] = ""
                st.session_state["last_uploaded_file"] = None
                st.session_state.pop("parsed_data", None)
                st.session_state.pop("receipts", None)

        uploaded_chat = st.file_uploader(
            "📄 Muat Naik Fail WhatsApp (.txt):",
            type=["txt"],
            help="WhatsApp > More > Export chat > Without media (.txt)"
        )
        if uploaded_chat is not None:
            file_id = f"{uploaded_chat.name}_{uploaded_chat.size}"
            if st.session_state.get("last_uploaded_file") != file_id:
                st.session_state["chat_box"] = uploaded_chat.getvalue().decode("utf-8", errors="ignore")
                st.session_state["last_uploaded_file"] = file_id

        chat_input = st.text_area(
            "Perbualan Pelanggan:",
            key="chat_box",
            height=195,
            placeholder="Tampal mesej tempahan WhatsApp di sini..."
        )

        receipt_files = st.file_uploader(
            "🧾 Resit Bayaran (Maybank / TnG / DuitNow):",
            type=["png", "jpg", "jpeg"],
            accept_multiple_files=True
        )

        run_btn = st.button("✨ SEMAK SOP & SUSUN", type="primary", use_container_width=True)

if run_btn:
    if not api_key:
        st.error("ILMU_API_KEY tidak dijumpai dalam .env atau Streamlit Secrets.")
    elif not chat_input.strip():
        st.warning("Sila muat naik fail .txt, tampal mesej WhatsApp, atau klik DEMO AUNTY terlebih dahulu.")
    else:
        with st.spinner("🤖 ILMU sedang menyemak syarat SOP Aunty Azlina..."):
            st.session_state["parsed_data"] = parse_whatsapp_chat(api_key, chat_input)

        if receipt_files:
            if HAS_RECEIPT_MODULE:
                with st.spinner("🔍 Memadankan resit dengan pelanggan..."):
                    parsed_orders = st.session_state["parsed_data"].get("orders", [])
                    st.session_state["receipts"] = [
                        check_payment_receipt(api_key, f.getvalue(), parsed_orders)
                        for f in receipt_files
                    ]
            else:
                st.info("Modul `receipt_checker.py` belum dijumpai dalam folder.")

with right_col:
    if "parsed_data" not in st.session_state:
        st.markdown("""
        <div class="today-dark-card">
            <div class="today-top">
                <span class="today-title">Hari Ini</span>
                <span class="today-date">● SOP AUNTY AZLINA</span>
            </div>
            <div class="today-sentence">
                Sedia menyemak <strong>bayaran sah ✅</strong>, memastikan <strong>5 butiran wajib 📋</strong> lengkap, dan mengesan <strong>tempahan notis &lt; 2 minggu ⚡</strong> secara automatik.
            </div>
        </div>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("👈 Klik **📂 DEMO AUNTY** atau muat naik fail **`.txt`** WhatsApp di sebelah kiri untuk mula.")
    else:
        data = st.session_state["parsed_data"]
        orders = data.get("orders", [])
        receipts_list = st.session_state.get("receipts", [])

        def get_matched_receipt(customer_name: str):
            c_lower = (customer_name or "").strip().lower()
            if not c_lower:
                return None
            return next(
                (
                    r for r in receipts_list
                    if r.get("matched_customer")
                    and r.get("matched_customer") not in ("Tidak Padan", "Perlu Pengesahan Manual")
                    and (
                        r["matched_customer"].lower() in c_lower
                        or c_lower in r["matched_customer"].lower()
                    )
                ),
                None,
            )

        accepted_active = [
            o for o in orders
            if o.get("status") == "active" and (o.get("paid") or get_matched_receipt(o.get("customer")))
        ]
        unpaid_orders = [
            o for o in orders
            if not o.get("paid") and not get_matched_receipt(o.get("customer"))
        ]
        rush_orders = [o for o in orders if o.get("short_notice")]

        # Dark "Today" Summary Card (Image 2 aesthetic)
        st.markdown(f"""
        <div class="today-dark-card">
            <div class="today-top">
                <span class="today-title">Ringkasan Hari Ini</span>
                <span class="today-date">● {len(orders)} REKOD DIKESAN</span>
            </div>
            <div class="today-sentence">
                Ada <strong>{len(accepted_active)} tempahan aktif sah 🍱</strong>,
                <strong>{len(unpaid_orders)} menunggu bayaran ⏳</strong>, dan
                <strong>{len(rush_orders)} notis singkat &lt; 2 minggu ⚡</strong> perlu perhatian.
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Physical Folder-Tab Bar (Image 1 aesthetic)
        t_orders, t_kitchen, t_replies = st.tabs([
            f"📁 PELANGGAN ({len(orders)})",
            f"🍳 DAPUR ({len(data.get('kitchen_summary', []))})",
            f"💬 BALASAN ({len(data.get('whatsapp_reply', {}))})"
        ])

        with t_orders:
            for o in orders:
                cust_name = (o.get("customer") or "").strip()
                matched_r = get_matched_receipt(cust_name)

                is_done = o.get("status") == "completed"
                receipt_verified = matched_r is not None and "BERJAYA" in str(matched_r.get("status", "")).upper()
                is_paid = bool(o.get("paid")) or receipt_verified
                is_rush = bool(o.get("short_notice"))
                missing = o.get("missing_info") or []

                card_cls = "journal-card completed" if is_done else ("journal-card" if is_paid else "journal-card unpaid")
                if receipt_verified:
                    paid_pill = '<span class="tag-pill tag-paid">✓ RESIT DISAHKAN</span>'
                elif is_paid:
                    paid_pill = '<span class="tag-pill tag-paid">✓ DAH BAYAR</span>'
                else:
                    paid_pill = '<span class="tag-pill tag-unpaid">✕ BELUM BAYAR</span>'

                rush_pill = '<span class="tag-pill tag-rush">⚡ &lt; 2 MINGGU (+CAJ)</span>' if is_rush else ""
                missing_html = f'<div class="alert-strip">⚠️ <strong>BELUM LENGKAP:</strong> {", ".join(missing)}</div>' if missing else ""
                receipt_html = (
                    f'<div class="receipt-strip">'
                    f'🧾 <strong>{matched_r.get("bank_atau_ewallet")} • {matched_r.get("jumlah_rm")}</strong> '
                    f'(Ruj: {matched_r.get("no_rujukan")}) — <em>{matched_r.get("match_reason", "")}</em></div>'
                    if matched_r else ""
                )

                st.markdown(f"""
                <div class="{card_cls}">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:8px;">
                        <span class="card-cust-name">{cust_name}</span>
                        <div>{paid_pill} {rush_pill}</div>
                    </div>
                    <div style="font-size:1rem; font-weight:700; margin-bottom:8px;">
                        {o.get('qty')}x {o.get('item')}
                    </div>
                    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:0.85rem; border-top:1px solid #E5DFD0; padding-top:8px;">
                        <div><span class="mono-label">TELEFON</span><br><strong>{o.get('phone') or 'Tiada'}</strong></div>
                        <div><span class="mono-label">TARIKH & MASA</span><br><strong>{o.get('delivery_date') or '-'} ({o.get('delivery_time') or '-'})</strong></div>
                    </div>
                    <div style="font-size:0.85rem; margin-top:6px;">
                        <span class="mono-label">LOKASI / ALAMAT</span><br>{o.get('address') or 'Tiada'}
                    </div>
                    <div style="font-size:0.84rem; color:#4A4842; margin-top:6px;">
                        <span class="mono-label">NOTA DAPUR</span><br>{o.get('notes') or '-'}
                    </div>
                    {receipt_html}
                    {missing_html}
                </div>
                """, unsafe_allow_html=True)

        with t_kitchen:
            st.markdown('<div class="mono-sub" style="margin-bottom:8px;">SENARAI PENYEDIAAN BAHAN & KUANTITI</div>', unsafe_allow_html=True)
            if data.get("kitchen_summary"):
                kitchen_df = pd.DataFrame(data["kitchen_summary"]).rename(
                    columns={"item": "Menu / Bahan", "total_qty": "Jumlah Kuantiti"}
                )
                st.dataframe(kitchen_df, use_container_width=True, hide_index=True)

        with t_replies:
            st.markdown('<div class="mono-sub" style="margin-bottom:8px;">KLIK IKON COPY UNTUK TERUS HANTAR KE WHATSAPP</div>', unsafe_allow_html=True)
            bubble_colors = ["#FF6B6B", "#FFD93D", "#FF9F43", "#54A0FF", "#C8B6FF"]
            for idx, (customer, reply_text) in enumerate(data.get("whatsapp_reply", {}).items()):
                bg = bubble_colors[idx % len(bubble_colors)]
                st.markdown(f'<div class="bubble-header" style="background:{bg};">💬 {customer}</div>', unsafe_allow_html=True)
                st.code(reply_text, language="text")

        if receipts_list:
            st.markdown('<div class="mono-sub" style="margin-top:1rem;">LOG SEMAKAN RESIT</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(receipts_list), use_container_width=True, hide_index=True)