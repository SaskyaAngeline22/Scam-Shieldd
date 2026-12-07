"""Tes end-to-end: seluruh class dirakit AplikasiScamShield dan dijalankan lewat menu."""
import os
import shutil
import tempfile
import unittest

from scamshield import AplikasiScamShield, Berkas, Konsol

DATA_ASLI = os.path.join(os.path.dirname(__file__), "..", "data")


class KonsolTiruan(Konsol):
    """Input dibaca dari daftar; keluaran dikumpulkan. Kehabisan input = EOF (keluar)."""

    def __init__(self, masukan):
        self._masukan, self.keluaran = list(masukan), []

    def tanya(self, prompt=""):
        self.keluaran.append(prompt)
        if not self._masukan:
            raise EOFError
        return self._masukan.pop(0)

    def cetak(self, teks=""):
        self.keluaran.append(teks)

    @property
    def teks(self):
        return "\n".join(self.keluaran)


class TestAplikasi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.dir = os.path.join(cls.tmp, "data")
        shutil.copytree(DATA_ASLI, cls.dir)
        for f in ("riwayat.csv", "statistik.txt"):
            if os.path.exists(os.path.join(cls.dir, f)):
                os.remove(os.path.join(cls.dir, f))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def jalankan(self, *masukan, pembuat_pipeline=None):
        k = KonsolTiruan(masukan)
        app = AplikasiScamShield.bangun(Berkas(self.dir), k, pembuat_pipeline)
        app.jalankan()
        return k.teks, app

    def test_menu_tampil_semua_fitur(self):
        teks, _ = self.jalankan("0")
        for judul in ("Periksa pesan", "Periksa nomor telepon", "Kelola daftar", "Riwayat",
                      "Evaluasi", "Hugging Face"):
            self.assertIn(judul, teks)
        self.assertIn("Sampai jumpa", teks)

    def test_pilihan_tidak_valid_tidak_membuat_crash(self):
        teks, _ = self.jalankan("99", "abc", "")
        self.assertEqual(teks.count("Pilihan tidak valid"), 3)

    def test_periksa_pesan_penipuan(self):
        pesan = "Akun BCA Anda diblokir 24 jam. Segera verifikasi di bit.ly/x, kirim OTP ke 0812-9999-0000"
        teks, app = self.jalankan("1", pesan, "n", "0")
        self.assertIn("BAHAYA", teks)
        self.assertIn("Phishing", teks)
        self.assertIn("ada tautan pendek", teks)
        self.assertEqual(app.konteks.terakhir.skor >= 70, True)

    def test_pesan_kosong_ditampilkan_sebagai_error(self):
        teks, _ = self.jalankan("1", "   ", "0")
        self.assertIn("Pesan tidak boleh kosong", teks)

    def test_pesan_aman(self):
        teks, app = self.jalankan("1", "Besok rapat jam 10 ya, jangan lupa bawa laptop.", "0")
        self.assertIn("AMAN", teks)

    def test_lapor_lalu_nomor_tersimpan_dan_berpengaruh(self):
        nomor = "0857-4444-5555"
        pesan = f"Selamat anda menang undian! transfer biaya admin ke {nomor}, klaim di bit.ly/hadiah"
        self.jalankan("1", pesan, "y", "0")
        with open(os.path.join(self.dir, "nomor_hitam.csv")) as f:
            self.assertIn("085744445555", f.read())
        with open(os.path.join(self.dir, "daftar_hitam.txt")) as f:
            self.assertIn("bit.ly", f.read())
        # sesi baru: nomor yang sama sekarang dikenali dari file
        teks, _ = self.jalankan("2", nomor, "n", "0")
        self.assertIn("daftar hitam", teks)
        self.assertIn("WASPADA", teks)

    def test_periksa_nomor_tidak_valid(self):
        teks, _ = self.jalankan("2", "halo", "0")
        self.assertIn("Error:", teks)

    def test_periksa_nomor_asing(self):
        teks, _ = self.jalankan("2", "+60 12 345 6789", "n", "0")
        self.assertIn("luar negeri", teks)

    def test_submenu_kelola_daftar(self):
        # 3 = Kelola daftar -> 3 = daftar hitam nomor -> 2 = tambah -> kembali, kembali
        teks, _ = self.jalankan("3", "3", "2", "0838-1111-2222", "0", "0", "0")
        self.assertIn("Ditambahkan", teks)
        with open(os.path.join(self.dir, "nomor_hitam.csv")) as f:  # tersimpan otomatis
            self.assertIn("083811112222", f.read())

    def test_hapus_entri_domain(self):
        teks, _ = self.jalankan("3", "1", "2", "contoh-jahat.com", "3", "contoh-jahat.com", "0", "0", "0")
        self.assertIn("Dihapus", teks)

    def test_riwayat_dan_statistik(self):
        self.jalankan("1", "Pinjaman cair tanpa jaminan! buruan di s.id/pinjam", "n", "0")
        teks, _ = self.jalankan("4", "0")
        self.assertIn("pemeriksaan terakhir", teks)
        self.assertIn("Tren jenis penipuan", teks)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "statistik.txt")))

    def test_evaluasi_membandingkan_metode(self):
        teks, _ = self.jalankan("5", "0")
        for kata in ("Aturan", "KNN TF-IDF", "Gabungan", "precision", "recall", "BUKAN uji independen"):
            self.assertIn(kata, teks)

    def test_model_hf_gagal_dimuat_aplikasi_tetap_jalan(self):
        def gagal(nama):
            from scamshield.exceptions import ModelTidakTersediaError
            raise ModelTidakTersediaError("tidak ada internet")

        teks, _ = self.jalankan("6", "", "0", pembuat_pipeline=gagal)
        self.assertIn("Tidak bisa memakai model", teks)
        self.assertIn("tetap berjalan", teks)

    def test_model_hf_berhasil_ikut_menghitung_skor(self):
        pesan = "Halo, besok kita ketemu ya"

        class Palsu:
            def __call__(self, teks, **kw):
                return [{"label": "LABEL_1", "score": 1.0}]

        _, app_tanpa = self.jalankan("1", pesan, "0")
        _, app_dengan = self.jalankan("6", "org/model", "1", pesan, "0", pembuat_pipeline=lambda n: Palsu())
        self.assertGreater(app_dengan.konteks.terakhir.skor, app_tanpa.konteks.terakhir.skor)
        teks, _ = self.jalankan("6", "", "0", pembuat_pipeline=lambda n: Palsu())
        self.assertIn("aktif", teks)


if __name__ == "__main__":
    unittest.main()
