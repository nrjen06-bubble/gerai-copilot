import os
import re
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import streamlit as st
from openai import OpenAI

DEFAULT_ILMU_URL = "https://api.ilmu.ai/v1"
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


def _get_base_url() -> str:
    return (
        os.getenv("ILMU_BASE_URL")
        or st.secrets.get("ILMU_BASE_URL", "")
        or DEFAULT_ILMU_URL
    )


def _clean_lines(chat_text: str) -> list:
    cleaned = []
    for raw_line in chat_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if any(p in line.lower() for p in NOISE_PATTERNS):
            continue
        line = re.sub(r"[\u200e\u200f\u202a-\u202e]", "", line)
        cleaned.append(line)
    return cleaned


def _split_into_chunks(lines: list, lines_per_chunk: int = 110, overlap: int = 10) -> list:
    if len(lines) <= lines_per_chunk:
        return ["\n".join(lines)]
    chunks = []
    step = max(1, lines_per_chunk - overlap)
    for i in range(0, len(lines), step):
        chunk_lines = lines[i : i + lines_per_chunk]
        if chunk_lines:
            chunks.append("\n".join(chunk_lines))
    return chunks


def _parse_single_chunk(api_key: str, base_url: str, chunk_text: str, today_str: str) -> dict:
    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=40.0,
        max_retries=2,
    )

    system_prompt = f"""Anda pembantu dapur "Wo Kecik" (Aunty Azlina). Hari ini: {today_str}.
Baca KESELURUHAN perbualan WhatsApp di bawah dengan teliti dan ekstrak SETIAP pelanggan & tempahan secara berasingan ke dalam JSON sah sahaja (tanpa markdown).

Peraturan Penting (Jangan Terlepas Mana-Mana Pelanggan):
1. JANGAN gabungkan dua pelanggan berbeza dan JANGAN abaikan pelanggan walaupun maklumat belum lengkap atau belum bayar. Setiap pelanggan/tempahan mesti ada objek sendiri dalam "orders".
2. Status ("active" vs "completed"):
   - Set "status": "completed" HANYA JIKA chat jelas menyatakan makanan sudah dihantar, sudah diambil, atau majlis sudah selesai pada masa lalu (contoh: "dah sampai", "terima kasih sedap", "dah pickup semalam").
   - Set "status": "active" untuk SEMUA tempahan akan datang, baru ditanya, belum bayar, atau belum lengkap maklumat.
3. Bayaran: Tanpa bukti/pengesahan bayaran = "paid": false.
4. 5 butiran wajib: customer, phone, address, delivery_date, delivery_time. Senaraikan yang tiada dalam "missing_info".
5. Jika tarikh penghantaran < 14 hari dari hari ini ({today_str}), set "short_notice": true.
6. Sediakan draf balasan WhatsApp mesra dalam Bahasa Melayu untuk setiap pelanggan aktif dalam "whatsapp_reply".

Format JSON tepat:
{{
  "orders": [
    {{
      "customer": "Nama Pelanggan",
      "phone": "01x-xxxxxxx atau Tiada",
      "item": "Nama Menu",
      "qty": 1,
      "delivery_date": "Tarikh atau Tiada",
      "delivery_time": "Masa atau Tiada",
      "address": "Alamat penuh atau Tiada",
      "notes": "Nota ringkas atau -",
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

    response = client.chat.completions.create(
        model="ilmu-glm-5.3",
        temperature=0.1,
        max_tokens=3000,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": chunk_text},
        ],
    )

    raw = (response.choices[0].message.content or "").strip()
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
def _cached_parallel_parse(_api_key: str, base_url: str, full_cleaned_text: str, today_str: str) -> dict:
    lines = full_cleaned_text.splitlines()
    chunks = _split_into_chunks(lines, lines_per_chunk=110, overlap=10)

    if len(chunks) == 1:
        return _parse_single_chunk(_api_key, base_url, chunks[0], today_str)

    merged_orders = []
    merged_replies = {}
    seen_keys = set()

    with ThreadPoolExecutor(max_workers=min(3, len(chunks))) as executor:
        futures = [
            executor.submit(_parse_single_chunk, _api_key, base_url, c, today_str)
            for c in chunks
        ]
        for fut in futures:
            res = fut.result()
            for o in res.get("orders", []):
                dedup_key = (
                    str(o.get("customer") or "").strip().lower(),
                    str(o.get("item") or "").strip().lower(),
                    str(o.get("delivery_date") or "").strip().lower(),
                )
                if dedup_key not in seen_keys:
                    seen_keys.add(dedup_key)
                    merged_orders.append(o)
            merged_replies.update(res.get("whatsapp_reply", {}))

    return {"orders": merged_orders, "whatsapp_reply": merged_replies}


def parse_whatsapp_chat(api_key: str, chat_text: str) -> dict:
    lines = _clean_lines(chat_text)
    if not lines:
        return {"orders": [], "whatsapp_reply": {}}
    today_str = datetime.now(MYT).strftime("%d %B %Y")
    return _cached_parallel_parse(api_key, _get_base_url(), "\n".join(lines), today_str)