import unittest

from scamshield import (DaftarHitam, DaftarNomorHitam, DaftarNomorPutih, DaftarPutih, PemeriksaNomor,
                        PraProses, StrategiAturan, StrategiGabungan, StrategiModelSiapPakai,
                        StrategiNomor, SumberDaftarLokal, SumberFormat)
from scamshield.exceptions import ModelTidakTersediaError, PesanKosongError
from scamshield.jenis import PabrikJenis


class TestPraProses(unittest.TestCase):
    def setUp(self):
        self.p = PraProses()

    def test_pesan_kosong_ditolak(self):
        for kosong in ("", "   ", None):
            with self.assertRaises(PesanKosongError):
                self.p.proses(kosong)

    def test_ekstrak_nomor_domestik_dan_asing(self):
        m = self.p.proses("Hubungi 0812-3456-7890 atau +62 857 1111 2233 atau +60 123 456 789 segera")
        self.assertEqual(m.nomor, ["081234567890", "+6285711112233", "+60123456789"])

    def test_nomor_duplikat_dihapus(self):
        self.assertEqual(len(self.p.proses("wa 081234567890 / 0812-3456-7890").nomor), 1)

    def test_ekstrak_domain(self):
        self.assertEqual(self.p.proses("klik https://www.bit.ly/abc sekarang").domain, ["bit.ly"])


class TestAturan(unittest.TestCase):
    def setUp(self):
        self.s = StrategiAturan(DaftarHitam(), DaftarPutih())
        self.p = PraProses()

    def skor(self, teks):
        return self.s.hitung(self.p.proses(teks)).skor

    def test_pesan_biasa_rendah(self):
        for t in ("Selamat pagi Pak, rapat jam 10 ya.", "Kita makan malam di rumah Tante Rina Sabtu."):
            self.assertLess(self.skor(t), 20, t)

    def test_pesan_penipuan_tinggi(self):
        t = "Akun BCA diblokir 24 jam. Segera verifikasi di bit.ly/x dan kirim kode OTP"
        self.assertGreaterEqual(self.skor(t), 40)

    def test_indikator_dari_dosen(self):
        alasan = lambda t: self.s.hitung(self.p.proses(t)).alasan
        self.assertIn("ada tautan pendek/mencurigakan", alasan("buka bit.ly/abc"))
        self.assertIn("bahasa mendesak", alasan("segera ya"))
        self.assertIn("minta transfer uang", alasan("tolong transfer sekarang"))

    def test_daftar_putih_meredam_tautan(self):
        putih = DaftarPutih()
        putih.tambah("bit.ly")
        s = StrategiAturan(DaftarHitam(), putih)
        self.assertLess(s.hitung(self.p.proses("buka bit.ly/abc")).skor, 20)


class TestStrategiNomor(unittest.TestCase):
    def setUp(self):
        self.hitam = DaftarNomorHitam()
        pem = PemeriksaNomor([SumberFormat(), SumberDaftarLokal(self.hitam, DaftarNomorPutih())], self.hitam)
        self.s = StrategiNomor(pem)
        self.p = PraProses()

    def test_nomor_di_daftar_hitam_menaikkan_skor(self):
        self.hitam.tambah("081234567890", "pinjol", 3)
        h = self.s.hitung(self.p.proses("hubungi 0812-3456-7890 untuk pinjaman"))
        self.assertGreater(h.skor, 40)
        self.assertTrue(any("081234567890" in a for a in h.alasan))

    def test_tanpa_nomor_skor_nol(self):
        self.assertEqual(self.s.hitung(self.p.proses("halo apa kabar")).skor, 0)

    def test_nomor_bersih_tidak_menambah_alasan(self):
        h = self.s.hitung(self.p.proses("telepon 0812-3456-7890"))
        self.assertEqual((h.skor, h.alasan), (0, []))

    def test_digabung_dengan_aturan(self):
        self.hitam.tambah("081234567890", "pinjol", 3)
        g = StrategiGabungan([(StrategiAturan(DaftarHitam(), DaftarPutih()), 1.0), (self.s, 1.0)])
        tanpa = StrategiAturan(DaftarHitam(), DaftarPutih()).hitung(self.p.proses("hubungi 081234567890"))
        dengan = g.hitung(self.p.proses("hubungi 081234567890"))
        self.assertGreater(dengan.skor, tanpa.skor)


class FakePipeline:
    def __init__(self, label, score):
        self.keluaran = [{"label": label, "score": score}]
        self.panggilan = []

    def __call__(self, teks, **kw):
        self.panggilan.append((teks, kw))
        return self.keluaran


class TestModelSiapPakai(unittest.TestCase):
    def setUp(self):
        self.p = PraProses().proses("Selamat anda menang undian")

    def model(self, label, score):
        fake = FakePipeline(label, score)
        m = StrategiModelSiapPakai("org/model-x", pembuat_pipeline=lambda nama: fake)
        m.muat()
        return m, fake

    def test_label_spam_memakai_skor_langsung(self):
        m, fake = self.model("LABEL_1", 0.9)
        h = m.hitung(self.p)
        self.assertAlmostEqual(h.skor, 90)
        self.assertTrue(h.alasan)
        self.assertTrue(fake.panggilan[0][1]["truncation"])  # teks panjang dipotong

    def test_label_bukan_spam_dibalik(self):
        m, _ = self.model("LABEL_0", 0.95)
        self.assertAlmostEqual(m.hitung(self.p).skor, 5)

    def test_label_kustom(self):
        fake = FakePipeline("phishing email", 0.8)
        m = StrategiModelSiapPakai("a/b", label_penipuan={"phishing email"}, pembuat_pipeline=lambda n: fake)
        m.muat()
        self.assertAlmostEqual(m.hitung(self.p).skor, 80)

    def test_belum_dimuat(self):
        m = StrategiModelSiapPakai("a/b", pembuat_pipeline=lambda n: None)
        self.assertFalse(m.siap)
        with self.assertRaises(ModelTidakTersediaError):
            m.hitung(self.p)

    def test_keluaran_aneh(self):
        fake = FakePipeline("x", 0.5)
        fake.keluaran = [{"tidak": "dikenal"}]
        m = StrategiModelSiapPakai("a/b", pembuat_pipeline=lambda n: fake)
        m.muat()
        with self.assertRaises(ModelTidakTersediaError):
            m.hitung(self.p)

    def test_tanpa_transformers_gagal_dengan_pesan_jelas(self):
        m = StrategiModelSiapPakai("a/b")  # pembuat bawaan
        try:
            import transformers  # noqa: F401
            self.skipTest("transformers terpasang; tes ini untuk lingkungan tanpa transformers")
        except ImportError:
            with self.assertRaises(ModelTidakTersediaError) as c:
                m.muat()
            self.assertIn("transformers", str(c.exception))

    def test_ikut_dihitung_di_gabungan(self):
        m, _ = self.model("LABEL_1", 1.0)
        g = StrategiGabungan([])
        g.tambah(m, 0.4)
        self.assertAlmostEqual(g.hitung(self.p).skor, 40)


class TestJenis(unittest.TestCase):
    def test_jenis_baru(self):
        f = PabrikJenis()
        self.assertEqual(f.buat("paket anda tertahan, pasang file.apk").nama, "Paket/APK palsu")
        self.assertEqual(f.buat("lowongan kerja online komisi besar").nama, "Investasi/lowongan palsu")
        self.assertEqual(f.buat("halo apa kabar").nama, "Tidak diketahui")


if __name__ == "__main__":
    unittest.main()
