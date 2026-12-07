import os
import tempfile
import unittest

from scamshield.exceptions import NomorTidakValidError, SumberTidakTersediaError
from scamshield.models import Tingkat
from scamshield.nomor import (DaftarNomorHitam, DaftarNomorPutih, NomorTelepon, PemeriksaNomor,
                              SumberAPI, SumberDaftarLokal, SumberFormat)


class TestNomorTelepon(unittest.TestCase):
    def test_normalisasi_berbagai_format(self):
        for mentah in ("0812-3456-7890", "+62 812 3456 7890", "6281234567890", "(0812) 34567890"):
            self.assertEqual(NomorTelepon(mentah).nasional, "081234567890", mentah)

    def test_internasional(self):
        self.assertEqual(NomorTelepon("0812345678").internasional, "+62812345678")

    def test_operator(self):
        self.assertEqual(NomorTelepon("081234567890").operator, "Telkomsel")
        self.assertEqual(NomorTelepon("085712345678").operator, "Indosat")
        self.assertEqual(NomorTelepon("08712345678").operator, "Tidak dikenal")
        self.assertEqual(NomorTelepon("02112345678").operator, "Telepon tetap/lainnya")

    def test_nomor_asing(self):
        n = NomorTelepon("+60 12-345 6789")
        self.assertTrue(n.asing)
        self.assertEqual(n.operator, "Luar negeri")

    def test_tidak_valid(self):
        for buruk in ("", "   ", "abc", "123", "8123456789"):
            with self.assertRaises(NomorTidakValidError, msg=repr(buruk)):
                NomorTelepon(buruk)

    def test_sama_jika_nomor_sama(self):
        self.assertEqual(NomorTelepon("+6281234567890"), NomorTelepon("0812-3456-7890"))


class TestDaftarNomor(unittest.TestCase):
    def test_tambah_dan_naikkan_jumlah(self):
        d = DaftarNomorHitam()
        self.assertTrue(d.tambah("0812-3456-7890", "pinjol"))
        self.assertFalse(d.tambah("+62 812 3456 7890"))  # nomor sama
        self.assertEqual(d.cari("081234567890").jumlah, 2)
        self.assertEqual(len(d), 1)

    def test_hapus(self):
        d = DaftarNomorPutih()
        d.tambah("081234567890")
        self.assertTrue(d.hapus("081234567890"))
        self.assertFalse(d.hapus("081234567890"))

    def test_observer_dipanggil_untuk_nomor_baru_saja(self):
        pesan = []

        class P:
            def perbarui(self, item):
                pesan.append(item)

        d = DaftarNomorHitam()
        d.daftarkan(P())
        d.tambah("081234567890")
        d.tambah("081234567890")
        self.assertEqual(len(pesan), 1)

    def test_ekspor_impor_bolak_balik(self):
        d = DaftarNomorHitam()
        d.tambah("081234567890", "pinjol", 3)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "n.csv")
            d.ekspor(path)
            d2 = DaftarNomorHitam()
            self.assertEqual(d2.impor(path), 1)
            self.assertEqual(d2.cari("081234567890").jumlah, 3)
            self.assertEqual(d2.cari("081234567890").kategori, "pinjol")

    def test_impor_melewati_baris_rusak(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "n.csv")
            with open(path, "w") as f:
                f.write("nomor,jumlah,kategori,sumber\nrusak,1,,\n081234567890,x,,\n085712345678,2,,\n")
            d = DaftarNomorHitam()
            self.assertEqual(d.impor(path), 1)  # hanya baris terakhir yang sah

    def test_cari_nomor_tidak_valid_tidak_error(self):
        self.assertIsNone(DaftarNomorHitam().cari("bukan nomor"))


class TestPemeriksaNomor(unittest.TestCase):
    def setUp(self):
        self.hitam, self.putih = DaftarNomorHitam(), DaftarNomorPutih()
        self.pem = PemeriksaNomor([SumberFormat(), SumberDaftarLokal(self.hitam, self.putih)], self.hitam)

    def test_nomor_bersih(self):
        h = self.pem.periksa("081234567890")
        self.assertEqual((h.skor, h.tingkat, h.operator), (0, Tingkat.AMAN, "Telkomsel"))
        self.assertTrue(h.alasan)  # selalu ada penjelasan

    def test_nomor_asing_dan_awalan_tak_dikenal(self):
        self.assertGreater(self.pem.periksa("+60123456789").skor, 0)
        self.assertGreater(self.pem.periksa("08712345678").skor, 0)

    def test_laporan_menaikkan_skor(self):
        sebelum = self.pem.periksa("081234567890").skor
        self.assertTrue(self.pem.laporkan("081234567890", "phishing"))
        sesudah = self.pem.periksa("081234567890")
        self.assertGreater(sesudah.skor, sebelum)
        self.assertEqual(sesudah.tingkat, Tingkat.WASPADA)
        self.pem.laporkan("081234567890")
        self.assertGreater(self.pem.periksa("081234567890").skor, sesudah.skor)

    def test_daftar_putih_mengalahkan_semua(self):
        self.hitam.tambah("081234567890")
        self.putih.tambah("081234567890")
        self.assertEqual(self.pem.periksa("081234567890").skor, 0)

    def test_nomor_tidak_valid_melempar_error(self):
        with self.assertRaises(NomorTidakValidError):
            self.pem.periksa("halo")

    def test_laporkan_tanpa_daftar_hitam(self):
        with self.assertRaises(SumberTidakTersediaError):
            PemeriksaNomor([SumberFormat()]).laporkan("081234567890")


class TestSumberAPI(unittest.TestCase):
    def test_balasan_sesuai_kontrak(self):
        urls = []

        def palsu(url):
            urls.append(url)
            return {"skor": 80, "laporan": 12, "kategori": "pinjol"}

        api = SumberAPI("https://contoh.test/cek/{nomor}", pengambil=palsu)
        lap = api.periksa(NomorTelepon("081234567890"))
        self.assertEqual(lap.skor, 80)
        self.assertEqual(urls, ["https://contoh.test/cek/6281234567890"])
        self.assertIn("12 laporan", lap.alasan[0])

    def test_gagal_hubung_tidak_menjatuhkan_pemeriksa(self):
        def mati(url):
            raise SumberTidakTersediaError("tidak ada internet")

        pem = PemeriksaNomor([SumberFormat(), SumberAPI("https://x/{nomor}", pengambil=mati)])
        h = pem.periksa("081234567890")
        self.assertEqual(h.skor, 0)
        self.assertEqual(len(h.sumber_gagal), 1)

    def test_balasan_tidak_sesuai_kontrak(self):
        api = SumberAPI("https://x/{nomor}", pengambil=lambda u: {"aneh": 1})
        with self.assertRaises(SumberTidakTersediaError):
            api.periksa(NomorTelepon("081234567890"))

    def test_skor_dibatasi_0_100(self):
        api = SumberAPI("https://x/{nomor}", pengambil=lambda u: {"skor": 999})
        self.assertEqual(api.periksa(NomorTelepon("081234567890")).skor, 100)

    def test_dari_lingkungan(self):
        os.environ.pop("SCAMSHIELD_API_URL", None)
        self.assertIsNone(SumberAPI.dari_lingkungan())
        os.environ["SCAMSHIELD_API_URL"] = "https://x/{nomor}"
        try:
            self.assertIsNotNone(SumberAPI.dari_lingkungan())
        finally:
            del os.environ["SCAMSHIELD_API_URL"]


if __name__ == "__main__":
    unittest.main()
