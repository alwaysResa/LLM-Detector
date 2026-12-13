# LLM-Detector

**Jean Love Wowo · AI Text Detector** — deteksi teks AI dengan penjelasan per kalimat, highlight frasa AI-slop, statistik gaya, atribusi model, dan laporan PDF.

Powered by **Resa AI**.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square)
![Powered by Resa AI](https://img.shields.io/badge/Powered%20by-Resa%20AI-8E2F45?style=flat-square)

![Tampilan utama Jean Love Wowo](docs/screenshots/01-hero.png)

## Tentang

Web app untuk memeriksa apakah sebuah teks lebih mirip tulisan manusia atau hasil model bahasa. Bukan sekadar angka: setiap kalimat diberi skor dan alasan, frasa khas AI ditandai, dan hasilnya bisa diunduh sebagai laporan PDF.

Tiga lapis sinyal:

1. **Heuristik deterministik** — burstiness, keseragaman panjang kalimat, pengulangan pembuka, kepadatan transisi, leksikon AI-slop (Inggris + Indonesia), kontraksi, dan pengulangan n-gram.
2. **LLM judge (Resa AI)** — menilai tiap kalimat dalam konteks, plus atribusi keluarga model.
3. **Fusi** — 60% LLM + 40% heuristik, dengan ambang verdict yang bisa digeser lewat slider sensitivitas.

## Fitur

- **Skor AI 0–100** dengan verdict Manusia / Campuran / AI dan meter ambang.
- **Highlight per kalimat** (hijau / kuning / merah) beserta alasan singkat.
- **Frasa AI-slop** ditandai dari leksikon Inggris + Indonesia, plus temuan dari model.
- **Atribusi model** (GPT, Claude, Gemini, Llama, DeepSeek, Mistral, Qwen, Grok) — spekulatif, confidence dibatasi 60%.
- **Statistik stilometri**: burstiness, rata-rata panjang kalimat, type-token ratio, transisi/100 kata, kontraksi, em dash, dan lainnya.
- **Komponen skor transparan** — terlihat bobot dan kontribusi tiap sinyal.
- **Laporan PDF** A4 lengkap dengan teks berwarna, tabel per kalimat, dan disclaimer.
- **Export JSON** dan cetak langsung dari browser.
- **Job async** untuk analisis panjang, aman dipakai lewat URL publik.
- Format file: TXT, MD, PDF, DOCX, HTML, CSV, TSV, JSON, XML, LOG (maks 10 MB).

## Tampilan

| Ringkasan hasil | Teks ter-highlight |
| --- | --- |
| ![Ringkasan hasil](docs/screenshots/02-results.png) | ![Teks ter-highlight](docs/screenshots/03-highlight.png) |

<p align="center">
  <img src="docs/screenshots/04-mobile.png" alt="Tampilan mobile" width="300">
</p>

## Cara kerja

```text
Upload / paste
   → ekstraksi teks (TXT, MD, PDF, DOCX, HTML, …)
   → segmentasi kalimat (offset karakter dipertahankan)
   → analisis heuristik ──┐
   → LLM judge (Resa AI) ─┴→ fusi 60/40 → verdict + highlight + laporan
```

- Dokumen panjang dipecah menjadi beberapa bagian (maks 8 panggilan LLM per analisis).
- Sensitivitas menggeser **ambang verdict**, bukan mengubah skor.
- Tanpa API key, app tetap berjalan dalam mode heuristik.
- Jika panggilan LLM gagal, hasil heuristik tetap ditampilkan dengan peringatan.

## Tech stack

| Lapisan | Pilihan |
| --- | --- |
| Backend | Python 3.13, FastAPI, Uvicorn |
| LLM | Resa AI (endpoint OpenAI-compatible, `openai` SDK) |
| Ekstraksi | pypdf, python-docx, BeautifulSoup |
| Laporan | ReportLab |
| Frontend | HTML, CSS, JavaScript vanilla (tanpa build step) |
| Test | pytest, httpx |

## Menjalankan

```bash
git clone https://github.com/alwaysResa/LLM-Detector.git
cd LLM-Detector

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Salin `.env.example` menjadi `.env` dan isi API key Resa AI:

```bash
RESA_API_KEY=...
```

Opsional:

```bash
RESA_BASE_URL=https://api.subq.ai/v1
RESA_MODEL=subq-savant-1.4
```

Jalankan:

```bash
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Buka `http://localhost:8000`. API key juga bisa dimasukkan dari tombol **Pengaturan** di UI; key hanya disimpan di memori server untuk sesi itu.

> Tanpa API key, aplikasi tetap bisa dipakai dalam mode heuristik.

## API

| Method | Endpoint | Keterangan |
| --- | --- | --- |
| `POST` | `/api/detect` | Deteksi sinkron (multipart: `file` atau `text`, `sensitivity`, `use_llm`) |
| `POST` | `/api/jobs` | Deteksi async → `{ job_id }` |
| `GET` | `/api/jobs/{job_id}` | Status dan hasil job |
| `POST` | `/api/report/pdf` | Ubah hasil analisis (JSON) menjadi PDF |
| `GET` | `/api/config` | Status konfigurasi LLM |
| `POST` | `/api/key` | Set API key untuk sesi (`{ "api_key": "..." }`) |
| `GET` | `/health` | Health check |

Contoh:

```bash
curl -F "file=@dokumen.pdf" -F "use_llm=true" http://localhost:8000/api/jobs
curl http://localhost:8000/api/jobs/<job_id>
```

## Struktur proyek

```text
.
├── app/
│   ├── main.py       # FastAPI routes (detect, jobs, PDF, config)
│   ├── extract.py    # PDF / DOCX / HTML / TXT
│   ├── analyzer.py   # segmentasi, heuristik, fusi, verdict
│   ├── lexicon.py    # frasa AI-slop, transisi, penanda model
│   ├── llm.py        # klien LLM + prompt + parsing JSON
│   ├── report.py     # laporan PDF (ReportLab)
│   └── static/       # index.html, style.css, app.js
├── tests/            # pytest (analyzer, API, PDF)
├── docs/screenshots/ # gambar untuk README
├── requirements.txt
└── .env.example
```

## Test

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Batasan

Persentase ini adalah **estimasi probabilistik, bukan bukti**. Detektor AI bisa salah, terutama untuk penulis non-native, teks formal/akademis, dan tulisan yang banyak diedit. Atribusi model tidak bisa dipastikan. Gunakan hasilnya sebagai sinyal awal, bukan dasar sanksi. PDF hasil scan (gambar) belum didukung karena belum ada OCR.

## Lisensi

[GPL-3.0](LICENSE).
