# ScamShield

**ScamShield** adalah aplikasi Python (antarmuka terminal dengan menu) yang membantu masyarakat umum menilai apakah **pesan WhatsApp/SMS** atau sebuah **nomor telepon** terindikasi penipuan.

Pengguna menempelkan pesan atau memasukkan nomor. Aplikasi memberi **skor risiko 0-100**, **status** (Aman / Waspada / Bahaya), **jenis penipuan**, **alasan**, dan **langkah yang disarankan**. Setiap pemeriksaan dicatat ke riwayat.

## Latar Belakang

Pesan penipuan (phishing, pinjol ilegal, hadiah palsu, impersonasi, paket/APK palsu) semakin meyakinkan sehingga orang awam sulit membedakannya dari pesan asli. ScamShield membantu pengguna memeriksa pesan atau nomor mencurigakan sebelum mereka mengklik tautan, mentransfer uang, atau membagikan data pribadi.

## Menu Aplikasi

```
=== ScamShield - Pemeriksa Pesan Penipuan ===
 1. Periksa pesan (WhatsApp/SMS)
 2. Periksa nomor telepon
 3. Kelola daftar hitam / putih   -> domain hitam/putih, nomor hitam/putih
                                     (lihat, tambah, hapus, impor, ekspor)
 4. Riwayat dan statistik
 5. Evaluasi dan bandingkan metode
 6. Model siap pakai (Hugging Face)
 0. Keluar
```

## Kesesuaian dengan Masukan Dosen

| # | Masukan | Penerapan |
|---|---------|-----------|
| 1 | Klasifikasi pesan dengan indikator tautan mencurigakan, bahasa mendesak, permintaan transfer; dataset diolah dengan baik | 11 aturan regex (`strategies.py`) mencakup tiga indikator itu dan indikator lain (data sensitif, hadiah, instansi palsu, pinjol, APK, kurir, investasi, kerabat bernomor baru). `PemuatDataset` membersihkan dan membagi dataset 80/20. Jenis penipuan ditentukan `PabrikJenis` (6 jenis). |
| 2 | Machine learning, boleh memakai model yang sudah ada | KNN dengan TF-IDF dilatih dari dataset (menu 5 membandingkannya dengan aturan). Model siap pakai dari Hugging Face dapat dipasang lewat menu 6 (`StrategiModelSiapPakai`); lihat catatan di bagian **Model Hugging Face**. |
| 3 | OOP: beberapa menu dan fitur, banyak class yang saling terintegrasi | Menu bernomor dengan submenu (`menu.py`), puluhan class (71 termasuk data class dan exception) dengan tanggung jawab masing-masing, dirakit oleh `AplikasiScamShield.bangun()`. Lihat tabel OOP di bawah. |
| 4 | Pengecekan nomor telepon lewat API atau sumber data pendukung | `nomor.py`: validasi dan normalisasi nomor Indonesia, daftar hitam/putih nomor, pola nomor, dan adapter API opsional. Lihat bagian **Pengecekan Nomor**. |
| 5 | Fitur tambahan | Daftar hitam/putih domain dengan deteksi domain mirip, 3 pesan paling mirip dari dataset, langkah tindakan per jenis, riwayat dan statistik, evaluasi precision/recall, pelaporan oleh pengguna, notifikasi observer. |

## Pengecekan Nomor

Menu 2 memeriksa satu nomor dengan beberapa sumber yang berbeda (setiap sumber adalah class turunan `SumberReputasi`):

| Sumber | Sumber data | Yang dinilai |
|--------|-------------|--------------|
| `SumberFormat` | bentuk nomor | nomor luar negeri, awalan bukan operator seluler Indonesia, panjang tidak wajar |
| `SumberDaftarLokal` | `data/nomor_hitam.csv`, `data/nomor_putih.csv` | nomor yang pernah dilaporkan (makin banyak laporan, makin tinggi skor); daftar putih mengalahkan semuanya |
| `SumberAPI` | layanan eksternal (opsional) | skor dari layanan reputasi nomor |

Nomor yang tercantum di dalam pesan (menu 1) juga dinilai otomatis lewat `StrategiNomor` dan ikut menaikkan skor pesan. Nomor yang dilaporkan pengguna langsung masuk daftar hitam dan tersimpan di file.

**Catatan jujur tentang sumber data:**

- **Basis nomor awal** (`data/nomor_hitam.csv`, 103 nomor) diambil dari nomor seluler Indonesia yang muncul di pesan **spam** pada **data latih** dataset (`skrip/buat_basis_nomor.py`). Itu berarti "muncul di pesan spam/promo", **bukan** bukti bahwa pemiliknya penipu. Hanya data latih yang dipakai supaya evaluasi pada data uji tidak bocor.
- **GetContact** setahu kami tidak menyediakan API publik resmi, jadi tidak dipakai. Mohon dicek kembali bila ingin menjadikannya sumber.
- **`SumberAPI` belum diuji dengan layanan sungguhan.** Class ini adalah adapter dengan kontrak sederhana (HTTP GET, balasan JSON `{"skor": 0-100, "laporan": n, "kategori": "..."}`) dan nonaktif secara bawaan. Aktifkan dengan mengisi variabel lingkungan `SCAMSHIELD_API_URL` (memakai `{nomor}` sebagai placeholder, mis. `https://layanan.contoh/cek/{nomor}`) dan opsional `SCAMSHIELD_API_KEY`. Layanan dengan format balasan berbeda cukup dibuatkan subclass yang meng-override `_ubah_balasan`. Jika layanan tidak bisa dihubungi, aplikasi tetap memakai sumber lain dan menampilkan peringatan. Logika adapter diuji dengan layanan tiruan (`tests/test_nomor.py`).

## Cara Kerja Singkat

```
Pesan masuk
   |
   v
PraProses -> tautan, domain, nomor telepon, rekening
   |
   v
StrategiGabungan (Composite, skor dijumlah, maks 100)
   |- StrategiAturan   (x1.0)  regex + daftar hitam/putih domain
   |- StrategiNomor    (x1.0)  PemeriksaNomor -> SumberFormat, SumberDaftarLokal, [SumberAPI]
   |- StrategiKNN      (x0.4)  TF-IDF + KNN (k=5, cosine) dari dataset
   '- StrategiModelSiapPakai (x0.4, opsional, menu 6)
   |
   v
PabrikJenis (jika skor >= 40) -> jenis + langkah tindakan
   |
   v
HasilAnalisis -> ditampilkan + RiwayatCSV
```

| Skor | Status |
|------|--------|
| 0-39 | AMAN |
| 40-69 | WASPADA |
| 70-100 | BAHAYA |

## Struktur Proyek

```
Scam-Shield/
├── main.py                    # entry point
├── requirements.txt
├── data/
│   ├── combined_sms_spam_ham.csv   # dataset latih (6.311 pesan)
│   ├── contoh_pesan_id.csv         # 60 contoh pesan Indonesia buatan tim (untuk uji)
│   ├── nomor_hitam.csv / nomor_putih.csv
│   ├── daftar_hitam.txt / daftar_putih.txt
│   └── riwayat.csv, statistik.txt  # dibuat otomatis
├── skrip/buat_basis_nomor.py  # membuat basis nomor awal dari data latih
├── scamshield/                # package utama
│   ├── aplikasi.py            # AplikasiScamShield, Berkas: merakit semua class
│   ├── menu.py                # Konsol, Konteks, ItemMenu, Menu, dan item-itemnya
│   ├── analyzer.py            # PenganalisPesan
│   ├── strategies.py          # StrategiDeteksi + Aturan, Nomor, KNN, ModelSiapPakai, Gabungan
│   ├── nomor.py               # NomorTelepon, DaftarNomor*, SumberReputasi*, PemeriksaNomor
│   ├── daftar.py              # DaftarDomain, DaftarHitam, DaftarPutih, Pengamat
│   ├── jenis.py               # JenisPenipuan + PabrikJenis
│   ├── preprocess.py          # PraProses
│   ├── dataset.py, evaluasi.py, riwayat.py
│   ├── models.py              # data class dan enum
│   └── exceptions.py          # hierarki exception
└── tests/                     # 57 tes (unittest)
```

## Penerapan Konsep OOP

| Konsep | Penerapan |
|--------|-----------|
| **Abstraction** | `StrategiDeteksi`, `SumberReputasi`, `ItemMenu`, `JenisPenipuan`, `DaftarDomain`, `DaftarNomor`, `Pengamat` adalah abstract class. |
| **Inheritance** | `StrategiAturan/Nomor/KNN/ModelSiapPakai/Gabungan` mewarisi `StrategiDeteksi`; `SumberFormat/DaftarLokal/API` mewarisi `SumberReputasi`; `DaftarHitam/DaftarPutih` dan `DaftarNomorHitam/Putih` mewarisi basisnya. |
| **Polymorphism** | `StrategiGabungan` memanggil `hitung()` tanpa peduli jenis strategi; `PemeriksaNomor` memanggil `periksa()` pada tiap sumber; `Menu` memanggil `jalankan()` pada tiap item, dan item daftar bekerja sama untuk daftar domain maupun nomor. |
| **Encapsulation** | Data privat (`__data`, `__pipeline`, `__nomor`) dengan akses lewat `@property`; `NomorTelepon` tidak bisa diubah dari luar. |
| **Composition** | `PenganalisPesan` memiliki strategi, daftar, dan riwayat; `PemeriksaNomor` memiliki daftar sumber; `Konteks` memegang semua layanan. |
| **Design pattern** | Strategy (strategi deteksi), Composite (`StrategiGabungan`, `Menu` berisi `Menu`), Factory (`PabrikJenis`), Observer (`Pengamat`/`PemberitahuKonsol`), Command (`ItemMenu`), Template Method (`_setelah_tambah`, `panduan`), Adapter (`SumberAPI`), Dependency Injection (`Konsol`, `pengambil`, `pembuat_pipeline`). |
| **Data class** | `Pesan`, `HasilStrategi`, `HasilAnalisis`, `HasilNomor`, `LaporanSumber`, `EntriNomor`, `Metrik`, `Berkas`. |
| **Exception** | `ScamShieldError` dengan turunan `PesanKosongError`, `NomorTidakValidError`, `SumberTidakTersediaError`, `ModelTidakTersediaError`, `DatasetError`, `BerkasError`, dll. Menu menangkapnya sehingga aplikasi tidak crash. |
| **File handling** | Dataset CSV, daftar domain `.txt`, daftar nomor `.csv`, riwayat `.csv`, ekspor statistik `.txt`. |
| **Integrasi antar-class** | `AplikasiScamShield.bangun()` merakit seluruh objek; `tests/test_aplikasi.py` menjalankan alurnya secara end-to-end. |

## Instalasi dan Menjalankan

Butuh Python 3.10 atau lebih baru.

```bash
pip install -r requirements.txt
python main.py
```

Menjalankan tes:

```bash
python -m unittest discover -s tests -t .
```

## Model Hugging Face (menu 6)

`StrategiModelSiapPakai` membungkus model klasifikasi teks dari Hugging Face tanpa melatih ulang. Syaratnya `pip install transformers torch` dan koneksi internet untuk mengunduh model saat pertama kali dipakai. Jika belum terpasang atau gagal dimuat, aplikasi menampilkan pesan dan tetap berjalan dengan aturan + KNN.

- ID model bawaan di menu: `mrm8488/bert-tiny-finetuned-sms-spam-detection` (model deteksi SMS spam). **Belum diuji di lingkungan pengembangan ini** karena tidak ada internet; tes memakai model tiruan untuk memastikan logika pembungkusnya benar. Silakan coba sendiri, dan cek *model card*-nya untuk memastikan label spam-nya (`label_penipuan`, bawaan: `spam`, `phishing`, `scam`, `LABEL_1`, dst.).
- Banyak model deteksi spam/phishing di Hugging Face dilatih pada data **bahasa Inggris**. Untuk pesan berbahasa Indonesia hasilnya perlu dievaluasi dulu; bandingkan lewat menu 5 sebelum diandalkan.

## Hasil Evaluasi (menu 5)

Data uji dataset (1.263 pesan, 20% terpisah dan tidak dipakai melatih):

| Metode | Ambang | Precision | Recall | Akurasi |
|--------|-------:|----------:|-------:|--------:|
| Aturan | 20 | 96,4% | 19,0% | 81,9% |
| KNN TF-IDF | 50 | 99,2% | 88,5% | 97,3% |
| Gabungan | 40 | 99,5% | 73,1% | 94,0% |

Cara membacanya:

- **Recall aturan rendah itu wajar.** Spam di dataset sebagian besar adalah promo operator dan iklan, sedangkan aturan dirancang untuk penipuan. Aturan hanya menangkap spam yang kebetulan memuat pola penipuan, tetapi hampir selalu benar saat menandai (precision tinggi).
- **Gabungan memakai ambang 40 (batas WASPADA).** KNN hanya menyumbang maksimal 40 poin, sehingga spam yang hanya dikenali KNN sering berada di bawah ambang. Pada ambang 30 recall gabungan naik, tetapi itu bukan batas status yang dipakai aplikasi.
- **KNN sendirian unggul pada dataset ini** karena dataset memang berisi spam/promo; nilai gabungan baru terlihat pada pesan penipuan bergaya Indonesia di luar dataset.

Pada `data/contoh_pesan_id.csv` (30 penipuan + 30 pesan biasa, ditulis tim) metode gabungan mencapai akurasi 98,3% dan KNN saja 86,7%. **Angka ini bukan ukuran akurasi sebenarnya**: aturan disusun sambil melihat contoh tersebut, jadi hasilnya terlalu optimistis. Gunanya hanya sebagai bukti bahwa KNN lemah untuk gaya penipuan Indonesia dan sebagai uji regresi. Untuk klaim akurasi yang jujur, kumpulkan pesan penipuan nyata yang tidak dipakai saat menyusun aturan.

## Batasan

- ScamShield adalah alat bantu, bukan jaminan. Hasil bisa keliru, terutama untuk pola penipuan baru.
- Aplikasi hanya menganalisis teks atau nomor yang dimasukkan pengguna; tidak membaca WhatsApp atau SMS otomatis.
- Dataset: hanya sekitar 18% pesan berbahasa Indonesia dan hampir semuanya promo/spam operator, bukan penipuan personal (mis. "mama minta pulsa"). Aturan membantu menutup celah ini, tetapi kualitasnya bergantung pada kualitas aturan.
- Basis nomor awal hanya berisi nomor yang muncul di pesan spam dataset; nomor penipu nyata baru akan terkumpul dari laporan pengguna atau sumber lain.
- Jika ragu, hubungi langsung lembaga terkait lewat kanal resmi, dan jangan membalas atau mengklik tautan dari pesan tersebut.

## Pengembangan Selanjutnya

- Menghubungkan `SumberAPI` ke layanan reputasi nomor nyata dan mengujinya.
- Menguji model Hugging Face yang mendukung bahasa Indonesia.
- Menambah pesan penipuan Indonesia nyata ke dataset dan uji.
- Fitur koreksi hasil oleh pengguna, penyimpanan ke SQLite, dan antarmuka desktop (GUI).
