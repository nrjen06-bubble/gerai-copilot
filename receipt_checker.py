import base64
import json
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


def check_payment_receipt(api_key: str, image_bytes: bytes, orders: list | None = None) -> dict:
    client = OpenAI(api_key=api_key, base_url="https://api.ilmu.ai/v1")

    mime_type = "image/png" if image_bytes.startswith(b"\x89PNG") else "image/jpeg"
    b64_image = base64.b64encode(image_bytes).decode("utf-8")

    customer_context = ""
    if orders:
        summary_list = [
            {
                "customer": o.get("customer"),
                "item": o.get("item"),
                "qty": o.get("qty"),
                "delivery_date": o.get("delivery_date"),
                "notes": o.get("notes"),
                "paid_in_chat": o.get("paid"),
            }
            for o in orders
        ]
        customer_context = f"\nSenarai tempahan pelanggan dalam chat:\n{json.dumps(summary_list, ensure_ascii=False)}"

    system_prompt = f"""
Anda ialah pembantu semakan & padanan resit automatik untuk perniagaan katering "Wo Kecik" di Malaysia (Maybank2u, CIMB, DuitNow QR, Touch 'n Go eWallet).
Pelanggan selalunya TIDAK menulis nama atau rujukan pada resit. Gunakan gabungan 4 petunjuk ini untuk memadankan resit dengan pelanggan secara automatik:{customer_context}

KAEDAH PADANAN AUTOMATIK:
1. JUMLAH RM (Paling Utama): Kira anggaran harga pesanan dalam nota/chat (cth: RM2.50 x 40 = RM100, atau RM340) dan padankan dengan jumlah bayaran pada resit.
2. NAMA AKAUN vs NAMA WHATSAPP: Padankan nama penuh IC pada resit dengan nama panggilan WhatsApp pelanggan.
3. TARIKH & MASA: Bandingkan tarikh/masa transaksi resit dengan konteks perbualan tempahan.
4. PERLINDUNGAN PERTINDIHAN: Jika resit tiada nama pembayar (contoh resit DuitNow QR) DAN terdapat lebih daripada seorang pelanggan dengan jumlah RM yang sama, tetapkan "matched_customer": "Perlu Pengesahan Manual" dan nyatakan sebabnya dalam "match_reason".

Kembalikan HANYA JSON sah dengan struktur tepat:
{{
  "matched_customer": "Nama tepat pelanggan dari senarai di atas, atau 'Perlu Pengesahan Manual' / 'Tidak Padan'",
  "match_reason": "Sebab padanan ringkas (cth: Jumlah RM340.00 sepadan dengan pesanan Dewi)",
  "bank_atau_ewallet": "Nama bank atau e-wallet (cth: Maybank / TnG / DuitNow)",
  "jumlah_rm": "Jumlah dalam RM (cth: RM100.00)",
  "tarikh_masa": "Tarikh dan masa transaksi",
  "no_rujukan": "Nombor rujukan transaksi",
  "status": "BERJAYA / GAGAL / PERLU SEMAKAN"
}}
"""

    try:
        response = client.chat.completions.create(
            model="ilmu-glm-5.3",
            temperature=0.1,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Ekstrak butiran resit ini dan padankan secara automatik dengan pelanggan yang betul dalam JSON sah sahaja.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64_image}"},
                        },
                    ],
                },
            ],
        )

        raw_content = response.choices[0].message.content or ""
        clean_json = raw_content.replace("```json", "").replace("```", "").strip()
        return json.loads(clean_json)

    except Exception as e:
        return {
            "matched_customer": "Tidak Padan",
            "match_reason": "Ralat bacaan gambar resit",
            "bank_atau_ewallet": "Tidak dapat dibaca",
            "jumlah_rm": "-",
            "tarikh_masa": "-",
            "no_rujukan": "-",
            "status": f"PERLU SEMAKAN ({str(e)[:60]})",
        }