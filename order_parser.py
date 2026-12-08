import os
import re
import json
import inspect
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import streamlit as st
from openai import OpenAI

DEFAULT_ILMU_URL = "https://api.ytlailabs.tech/v1"
MYT = timezone(timedelta(hours=8))

NOISE_PATTERNS = (
    "<media omitted>",
    "media omitted",
    "image omitted",
    "sticker omitted",
    "video omitted",
    "audio omitted",
    "messages and calls are end-to-end encrypted",
    "this message was deleted",
    "you deleted this message",
)


def _safe_secret(key: str) -> str:
    try:
        return st.secrets.get(key, "") or ""
    except Exception:
        return ""


def _get_base_url() -> str:
    url = os.getenv("ILMU_BASE_URL") or _safe_secret("ILMU_BASE_URL")
    if url:
        return url
    try:
        import receipt_checker
        src = inspect.getsource(receipt_checker)
        m = re.search(r'base_url\s*=\s*["\'](https?://[^"\']+)["\']', src)
        if m:
            return m.group(1)
    except Exception:
        pass
    return DEFAULT_ILMU_URL


def _clean_text(chat_text: str) -> str:
    cleaned = []
    for raw_line in chat_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if any(p in line.lower() for p in NOISE_PATTERNS):
            continue
        line = re.sub(r"[\u200e\u200f\u202a-\u202e]", "", line)
        cleaned.append(line)
    return "\n".join(cleaned)


def _split_chat_sections(cleaned_text: str) -> list:
    if "=== FULL CHAT:" in cleaned_text:
        parts = re.split(r"(?==== FULL CHAT:)", cleaned_text)
        return [p.strip() for p in parts if p.strip()]

    lines = cleaned_text.splitlines()
    if len(lines) <= 95:
        return [cleaned_text]

    chunks = []
    step = 85
    for i in range(0, len(lines), step):
        chunk = "\n".join(lines[i : i + 95])
        if chunk.strip():
            chunks.append(chunk)
    return chunks


def _parse_section(api_key: str, base_url: str, section_text: str, today_str: str) -> dict:
    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=30.0,
        max_retries=1,
    )

    system_prompt = f"""Anda pembantu pintar dapur "Wo Kecik" (Aunty Azlina). Hari ini: {today_str}.
Analisis perbualan WhatsApp berikut dan ekstrak SETIAP pelanggan ke dalam JSON sah sahaja (tanpa markdown).

Peraturan Penting:
1. SATU KAD BAGI SETIAP PELANGGAN: Jika seorang pelanggan memesan lebih daripada satu lauk/item dalam chat yang sama (contoh: Meehoon 20 pax + Mee Goreng 20 pax, atau Nasi Ayam 70 pek + 4 pek cikgu), GABUNGKAN semua menu mereka ke dalam SATU objek sahaja untuk pelanggan tersebut (jangan pecahkan kepada dua kad).
2. PENENTUAN STATUS AUTOMATIK ("active" vs "completed"):
   - Set "status": "completed" HANYA JIKA chat jelas membuktikan makanan SUDAH diambil oleh pelanggan atau SUDAH dihantar sampai ke lokasi (contoh: "dh ambil", "dah pickup", "dah sampai", "sudah dihantar", "Zudin dah ambilkan", atau lafaz akad jual beli selepas penyerahan).
   - Set "status": "active" JIKA makanan baru siap masak tetapi belum diambil ("semua dah siap" / "maybe pukul 12 datang"), penghantaran belum disahkan selesai ("hantar kt sini kul 3"), belum bayar, atau masih bertanya slot.
3. BAYARAN: Jika ada bukti resit (PDF/gambar) atau pengesahan bayaran diterima, set "paid": true. Jika tiada bukti bayaran, set "paid": false.
4. 5 BUTIRAN WAJIB:
   - "customer": Nama utama pelanggan (tanpa nama panggilan dalam kurungan)
   - "phone": Nombor telefon atau "Tiada"
   - "address": Alamat penghantaran penuh, atau "Pickup rumah aunty" jika pelanggan datang ambil sendiri, atau "Tiada" jika belum dinyatakan
   - "delivery_date": Tarikh penghantaran/pickup atau "Tiada"
   - "delivery_time": Masa penghantaran/pickup atau "Tiada"
   Senaraikan mana-mana daripada 5 butiran ini yang bernilai "Tiada" ke dalam "missing_info".
5. NOTA DAPUR ("notes"): Masukkan jumlah harga (RM), permintaan khas (contoh: tak nak petai, tak nak taugeh, asing plastik, extra buah), dan nama fail resit.
6. NOTIS SINGKAT ("short_notice"): Set true jika tempahan dibuat kurang daripada 14 hari sebelum tarikh acara/penghantaran.
7. BALASAN WHATSAPP ("whatsapp_reply"): Sediakan draf balasan WhatsApp mesra dalam Bahasa Melayu untuk setiap pelanggan yang berstatus "active".

Format JSON tepat:
{{
  "orders": [
    {{
      "customer": "Nama Pelanggan",
      "phone": "01x-xxxxxxx atau Tiada",
      "item": "Ringkasan Semua Menu Pelanggan Ini",
      "qty": 1,
      "delivery_date": "Tarikh atau Tiada",
      "delivery_time": "Masa atau Tiada",
      "address": "Alamat penuh / Pickup atau Tiada",
      "notes": "Harga RM, permintaan khas & rujukan resit",
      "paid": false,
      "short_notice": false,
      "status": "active",
      "missing_info": []
    }}
  ],
  "whatsapp_reply": {{
    "Nama Pelanggan": "Mesej balasan ringkas"
  }}
}}"""

    try:
        stream = client.chat.completions.create(
            model="ilmu-glm-5.3",
            temperature=0.1,
            max_tokens=1600,
            stream=True,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": section_text},
            ],
        )
        chunks = []
        for event in stream:
            delta = event.choices[0].delta.content if event.choices and event.choices[0].delta else None
            if delta:
                chunks.append(delta)
        raw = "".join(chunks).strip()
    except Exception:
        return {"orders": [], "whatsapp_reply": {}}

    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()

    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {"orders": [], "whatsapp_reply": {}}
        return {
            "orders": data.get("orders", []),
            "whatsapp_reply": data.get("whatsapp_reply", {}),
        }
    except Exception:
        return {"orders": [], "whatsapp_reply": {}}


@st.cache_data(ttl=600, show_spinner=False)
def _cached_parallel_parse(_api_key: str, base_url: str, cleaned_text: str, today_str: str) -> dict:
    sections = _split_chat_sections(cleaned_text)

    if len(sections) == 1:
        return _parse_section(_api_key, base_url, sections[0], today_str)

    merged_orders = []
    merged_replies = {}
    seen_orders = set()

    with ThreadPoolExecutor(max_workers=1) as executor:
        futures = [
            executor.submit(_parse_section, _api_key, base_url, sec, today_str)
            for sec in sections
        ]
        for fut in futures:
            res = fut.result()
            for o in res.get("orders", []):
                base_cust = re.sub(r"\(.*?\)", "", str(o.get("customer") or "")).strip().lower()
                dedup_key = (
                    base_cust,
                    str(o.get("phone") or "").strip().lower(),
                    str(o.get("delivery_date") or "").strip().lower(),
                    str(o.get("item") or "").strip().lower(),
                )
                if base_cust and dedup_key not in seen_orders:
                    seen_orders.add(dedup_key)
                    merged_orders.append(o)
            merged_replies.update(res.get("whatsapp_reply", {}))

    return {"orders": merged_orders, "whatsapp_reply": merged_replies}


def parse_whatsapp_chat(api_key: str, chat_text: str) -> dict:
    cleaned = _clean_text(chat_text)
    if not cleaned:
        return {"orders": [], "whatsapp_reply": {}}
    today_str = datetime.now(MYT).strftime("%d %B %Y")
    return _cached_parallel_parse(api_key, _get_base_url(), cleaned, today_str)