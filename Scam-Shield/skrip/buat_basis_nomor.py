"""Membuat data/nomor_hitam.csv dari nomor seluler Indonesia di pesan SPAM pada DATA LATIH.

Hanya data latih (80%) yang dipakai agar evaluasi pada data uji tidak bocor (data leakage).
Catatan: nomor-nomor ini muncul di pesan spam/promo; itu indikasi, bukan bukti penipuan.

Jalankan dari folder proyek:  python skrip/buat_basis_nomor.py
"""
import csv
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scamshield.dataset import PemuatDataset  # noqa: E402
from scamshield.exceptions import NomorTidakValidError  # noqa: E402
from scamshield.nomor import NomorTelepon  # noqa: E402
from scamshield.preprocess import PraProses  # noqa: E402


def main():
    data = PemuatDataset("data/combined_sms_spam_ham.csv").muat()
    praproses, hitung = PraProses(), Counter()
    for teks, y in zip(data.teks_latih, data.y_latih):
        if y != 1:
            continue
        for mentah in praproses.proses(teks).nomor:
            try:
                n = NomorTelepon(mentah)
            except NomorTidakValidError:
                continue
            if n.seluler and n.operator != "Tidak dikenal" and n.panjang_wajar:
                hitung[n.nasional] += 1
    with open("data/nomor_hitam.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nomor", "jumlah", "kategori", "sumber"])
        for nomor, jumlah in hitung.most_common():
            w.writerow([nomor, jumlah, "spam", "dataset_sms_spam"])
    print(f"{len(hitung)} nomor ditulis ke data/nomor_hitam.csv")


if __name__ == "__main__":
    main()
