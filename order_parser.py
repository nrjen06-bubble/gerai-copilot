import json
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


def parse_whatsapp_chat(api_key: str, chat_text: str) -> dict:
    client = OpenAI(api_key=api_key, base_url="https://api.ilmu.ai/v1")

    system_prompt = """
Anda ialah pembantu parser pesanan katering WhatsApp untuk perniagaan makanan rumah "Wo Kecik" (Kak Ina / Aunty Azlina) di Malaysia (Bahasa Melayu / Manglish).

SOP & SYARAT WAJIB PERNIAGAAN AUNTY AZLINA:
1. TIADA BAYARAN = PESANAN TIDAK DITERIMA: Tandakan "paid": true HANYA jika ada bukti resit/PDF atau pengesahan jelas bayaran telah dibuat ('dah QR', 'settled', 'dah bayar', 'dah terima'). Jika "paid": false, pesanan belum sah/belum diterima.
2. 5 MAKLUMAT WAJIB PELANGGAN: Setiap tempahan MESTI mengandungi:
   - Nama (customer)
   - Nombor telefon (phone)
   - Alamat penghantaran / lokasi pickup (address)
   - Tarikh penghantaran/pickup (delivery_date)
   - Masa penghantaran/pickup (delivery_time)
   Senaraikan mana-mana daripada 5 maklumat ini yang belum diberikan dalam array "missing_info" (contoh: ["Nombor telefon", "Alamat"]).
3. TEMPOH NOTIS 2 MINGGU & CAJ TAMBAHAN: Tempahan biasa perlu dibuat sekurang-kurangnya 2 minggu (14 hari) sebelum tarikh penghantaran. Bandingkan tarikh mesej chat dengan tarikh penghantaran: jika kurang daripada 14 hari (atau pelanggan minta segera/last minute), tandakan "short_notice": true (caj tambahan notis singkat terpakai). Jika cukup >= 14 hari atau tarikh tidak jelas untuk dikira, tandakan "short_notice": false.
4. KEMAS KINI & PEMBATALAN: Jika pelanggan mengubah kuantiti, tarikh, atau membatalkan pesanan kemudian dalam perbualan, simpan HANYA keputusan muktamad terakhir.
5. STATUS PESANAN ("status"):
   - "completed": Sudah diambil, diserahkan, atau selesai ("Dh ambil", "Zudin dah ambilkan").
   - "active": Akan datang, dijadualkan semula, atau menunggu pickup/penghantaran.
6. RINGKASAN DAPUR ("kitchen_summary"): Gabungkan kuantiti item yang sama secara konsisten tanpa ulangan.
7. BALASAN WHATSAPP ("whatsapp_reply"): Buatkan draf balasan sopan dan mesra secara berasingan mengikut nama setiap pelanggan:
   - Jika "paid" ialah false, tegaskan dengan sopan bahawa tempahan hanya akan diterima/dikunci selepas bayaran penuh dibuat.
   - Jika "missing_info" tidak kosong, minta pelanggan lengkapkan maklumat yang tertinggal (Nama, No. Telefon, Alamat, Tarikh, Masa).
   - Jika "short_notice" ialah true, maklumkan dengan sopan bahawa tempahan kurang 2 minggu akan dikenakan caj tambahan notis singkat.

Kembalikan HANYA JSON sah dengan struktur tepat seperti ini:
{
  "orders": [
    {
      "customer": "Nama",
      "phone": "No. telefon atau 'Tiada'",
      "address": "Alamat penghantaran / Self-pickup di rumah aunty",
      "delivery_date": "Tarikh",
      "delivery_time": "Masa",
      "item": "Makanan",
      "qty": 1,
      "notes": "contoh: xnak pedas",
      "paid": false,
      "short_notice": false,
      "missing_info": ["Nombor telefon", "Alamat"],
      "status": "active"
    }
  ],
  "kitchen_summary": [
    {
      "item": "Makanan",
      "total_qty": 1
    }
  ],
  "whatsapp_reply": {
    "Nama Pelanggan": "Draf balasan WhatsApp sopan dan mesra khusus untuk pelanggan ini sahaja"
  }
}
"""

    response = client.chat.completions.create(
        model="ilmu-glm-5.3",
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": chat_text},
        ],
    )

    raw_content = response.choices[0].message.content or ""
    clean_json = (
        raw_content.replace("```json", "")
        .replace("```", "")
        .strip()
    )
    return json.loads(clean_json)


if __name__ == "__main__":
    my_key = os.getenv("ILMU_API_KEY")
    if not my_key:
        raise ValueError("ILMU_API_KEY not found in .env file.")

    with open("sample_order_makcik.txt", "r", encoding="utf-8") as f:
        sample = f.read()

    result = parse_whatsapp_chat(my_key, sample)
    print(json.dumps(result, indent=2, ensure_ascii=False))