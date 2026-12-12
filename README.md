# Rancangan Implementasi Business Intelligence: Olist Brazilian E-Commerce

Tugas Besar Pengganti UAS, mata kuliah Business Intelligence. Repositori ini berisi **kode pendukung** laporan: notebook analisis dan dashboard interaktif. Semua angka berasal dari data Olist asli, bukan data buatan.

## Latar belakang

Data Olist tersebar di delapan tabel dan angka yang sama bisa dihitung dengan definisi berbeda (misalnya "pesanan terlambat" 8,11% atau 6,77%). Proyek ini merancang model data bintang (*star schema*), pipeline ETL, dan dashboard KPI agar manajemen memakai satu sumber data dan satu definisi.

Temuan utama pada data historis:

- Pesanan terlambat mendapat skor ulasan rata-rata sekitar 2,57, sedangkan yang tepat waktu sekitar 4,29.
- Keterlambatan tidak merata antarwilayah dan antarpenjual.
- Hasil ini berupa **korelasi pengamatan**, bukan bukti sebab-akibat.

## Isi repositori

| File | Fungsi |
|---|---|
| `Olist_BI_Analysis.ipynb` | Profiling, uji mutu, pembersihan, pembangunan model bintang, enam KPI, uji hipotesis H1-H3, dan perbandingan definisi "terlambat". Sudah dijalankan, hasilnya tersimpan. |
| `app.py` | Dashboard Streamlit dengan 6 halaman (lihat di bawah). |
| `requirements.txt` | Daftar pustaka Python. |
| `olist_dataset.zip` | Dataset Olist (8 CSV). |
| `hasil.zip` | Hasil olahan notebook (model bintang). |

## Dataset dan hasil olahan

Repositori menyertakan dua arsip zip:

| File | Isi |
|---|---|
| `olist_dataset.zip` | 8 CSV Olist asli (tanpa geolokasi). Ekstrak menjadi folder `olist_dataset/`. |
| `hasil.zip` | Keluaran notebook: tabel model bintang (`dim_*`, `fact_*`, `tabel_penolakan`) dalam CSV dan satu file SQLite `olist_dw.sqlite`. Ekstrak menjadi folder `hasil/`. |

Ekstrak keduanya di folder yang sama dengan `app.py`:

```bash
unzip olist_dataset.zip
unzip hasil.zip      # opsional: hanya perlu untuk melihat hasil tanpa menjalankan notebook
```

Berkas yang ada di dalam `olist_dataset.zip`:

```
olist_orders_dataset.csv
olist_order_items_dataset.csv
olist_order_payments_dataset.csv
olist_order_reviews_dataset.csv
olist_customers_dataset.csv
olist_sellers_dataset.csv
olist_products_dataset.csv
product_category_name_translation.csv
```

Dataset berasal dari *Brazilian E-Commerce Public Dataset by Olist* (Kaggle), dilisensikan **CC BY-NC-SA 4.0**: boleh dibagikan untuk keperluan non-komersial dengan menyebut sumber. Pastikan penggunaan ini sesuai lisensi tersebut.

File geolokasi (`olist_geolocation_dataset.csv`) **tidak digunakan** dan tidak disertakan. Analisis wilayah memakai level negara bagian (`customer_state`, `seller_state`), sehingga peta dan jarak antarkoordinat berada di luar cakupan.

## Cara menjalankan

Butuh Python 3.9 atau lebih baru. Ekstrak `olist_dataset.zip` terlebih dahulu (lihat bagian di atas).

```bash
pip install -r requirements.txt
```

**Notebook**

```bash
jupyter notebook Olist_BI_Analysis.ipynb
```

Jalankan semua sel dari atas ke bawah. Ubah `DATA_DIR` di sel konfigurasi bila nama folder data berbeda. Variabel `LATE_MODE` mengganti definisi terlambat (`"timestamp"` atau `"date"`). Sel ekspor di bagian akhir menulis ulang tabel model bintang ke folder `hasil/` (isinya sama dengan `hasil.zip`).

**Dashboard**

```bash
streamlit run app.py
```

Path data dapat diubah di sidebar (bawaan: `olist_dataset`).

## Halaman dashboard

1. **Dashboard Eksekutif**: enam KPI dengan status hijau, kuning, merah. Tab Monitoring, Analisis, dan Manajemen mengikuti tiga lapisan dashboard Eckerson.
2. **Analisis & Hipotesis**: H1 (keterlambatan dan skor ulasan), H2 (wilayah dan penjual), H3 (kategori produk), H4 (konsistensi definisi).
3. **Profiling Data**: ukuran tabel, nilai hilang, tren pesanan, status pesanan.
4. **Mutu Data & Pembersihan**: temuan uji mutu, sebelum dan sesudah pembersihan, tabel penolakan.
5. **Model Bintang**: skema, uji rekonsiliasi, pratinjau tabel.
6. **Definisi 'Terlambat'**: perbandingan dua definisi.

Sidebar menyediakan pilihan definisi terlambat, periode, dan negara bagian.

## Model data

Tabel fakta `fact_order_item` (grain: satu baris per item pesanan) dan `fact_review` (satu ulasan terbaru per pesanan) dipisah agar tidak terjadi penghitungan ganda. Dimensi: `dim_date`, `dim_customer` (kunci bisnis `customer_unique_id`), `dim_seller`, `dim_product`, `dim_order_status`.

## Aturan bisnis utama

- GMV dan KPI pengiriman dihitung dari pesanan berstatus `delivered` dengan tanggal terima valid (96.470 pesanan).
- Ulasan ganda: diambil yang terbaru per pesanan.
- Anomali tanggal tidak diperbaiki dengan nilai buatan, melainkan dicatat di tabel penolakan.
- Lama kirim dilaporkan dengan median (distribusi miring) dan rata-rata.

## Catatan penting

- **Target dan ambang KPI adalah usulan [ASUMSI]**, bukan fakta dari data.
- **Definisi "terlambat" belum final.** Cap waktu penuh memberi 8,11%, tanggal saja memberi 6,77%. Kelompok perlu memilih satu dan mencatatnya di laporan.
- Skor ulasan di dashboard dihitung dari pesanan yang punya item, sehingga bisa berbeda tipis (4,10 vs 4,09) dari notebook yang mencakup semua pesanan.
- Hasil analisis tidak boleh dibaca sebagai hubungan sebab-akibat.

## Anggota kelompok

| Nama | NIM | Peran |
|---|---|---|
| ... | ... | Project Lead dan Business Analyst |
| ... | ... | Data Architect |
| ... | ... | ETL dan Governance |
| ... | ... | Visual Analytics |

Dosen pengampu: Eka Indarto, M.Eng.

## Sumber data

Olist, *Brazilian E-Commerce Public Dataset by Olist*, Kaggle.
