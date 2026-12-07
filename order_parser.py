import os
import re
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import streamlit as st
from openai import OpenAI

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


def _clean_lines(chat_text: str) -> list:
    """Removes empty lines and WhatsApp system/media placeholders without dropping real messages."""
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


def _split_into_chunks(lines: list, lines_per_chunk: int = 90, overlap: int = 8) -> list:
    """Splits long chats into overlapping chunks so no order split across boundaries is missed."""
    if len(lines) <= lines_per_chunk:
        return ["\n".join(lines)]
    chunks = []
    step = max(1, lines_per_chunk - overlap)
    for i in range(0, len(lines), step):
        chunk_lines = lines[i : i + lines_per_chunk]
        if chunk_lines:
            chunks.append("\n".join(chunk_lines))
    return chunks


def _parse_single_chunk(api_key: str, chunk_text: str, today_str: str) -> dict:
    base_url = os.getenv("ILMU_BASE_URL", "https://api.ytlailabs.tech/preview/v1")
    client = OpenAI(api_key=api_key, base_url=base_url)

    system_prompt = f"""Anda pembantu dapur "Wo Kecik" (Aunty Azlina). Hari ini: {today_str}.
Ekstrak SEMUA tempahan makanan daripada petikan chat WhatsApp berikut ke dalam JSON sah sahaja (tanpa markdown).

Peraturan SOP Aunty Azlina:
1. Tanpa bayaran/resit = paid: false.
2. 5 butiran wajib: customer, phone, address, delivery_date, delivery_time. Senaraikan yang tiada dalam missing_info.
3. Jika tarikh penghantaran < 14 hari dari hari ini ({today_str}), set short_notice: true.
4. Sediakan balasan WhatsApp ringkas & mesra dalam Bahasa Melayu untuk setiap pelanggan dalam whatsapp_reply.

Format JSON tepat:
{{
  "orders": [
    {{
      "customer": "Nama",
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
    "Nama": "Mesej balasan ringkas"
  }}
}}"""

    response = client.chat.completions.create(
        model="ilmu-glm-5.3",
        temperature=0.1,
        max_tokens=1500,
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
def _cached_parallel_parse(_api_key: str, full_cleaned_text: str, today_str: str) -> dict:
    lines = full_cleaned_text.splitlines()
    chunks = _split_into_chunks(lines, lines_per_chunk=90, overlap=8)

    if len(chunks) == 1:
        return _parse_single_chunk(_api_key, chunks[0], today_str)

    merged_orders = []
    merged_replies = {}
    seen_keys = set()

    # Run all chunks concurrently so 100% of the chat is read without waiting sequentially
    with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as executor:
        futures = [
            executor.submit(_parse_single_chunk, _api_key, c, today_str)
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
    return _cached_parallel_parse(api_key, "\n".join(lines), today_str)