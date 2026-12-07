"""Tampilan jendela (Tkinter) untuk ScamShield.  Jalankan:  python app_gui.py

Logika deteksi TIDAK diubah: jendela ini hanya memakai objek yang dirakit
AplikasiScamShield (Konteks: analis, pemeriksa_nomor, riwayat, daftar).
Logika (paket scamshield) dan tampilan (file ini) terpisah.
"""
import os
import queue
import threading
import tkinter as tk
from dataclasses import replace
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    from scamshield import AplikasiScamShield, Berkas, Konsol, ScamShieldError
except ImportError as _e:  # mis. scikit-learn / pandas diblokir atau belum terpasang
    _root = tk.Tk()
    _root.withdraw()
    messagebox.showerror("ScamShield tidak bisa dimulai",
                         f"Pustaka yang dibutuhkan gagal dimuat:\n\n{_e}\n\n"
                         "Pasang dengan: pip install -r requirements.txt\n"
                         "Jika diblokir kebijakan Windows, minta izin atau pakai Python lain.")
    raise SystemExit(1)

WARNA = {"AMAN": "#2e7d32", "WASPADA": "#f9a825", "BAHAYA": "#c62828"}
JUDUL_DAFTAR = {
    "domain_hitam": "Daftar hitam domain",
    "domain_putih": "Daftar putih domain",
    "nomor_hitam": "Daftar hitam nomor telepon",
    "nomor_putih": "Daftar putih nomor telepon",
}
AMBANG_LAPOR = 40  # sama dengan menu terminal (MenuPeriksaPesan)


# ----------------------------------------------------------------- fungsi format (tanpa widget)
def teks_hasil_pesan(h) -> str:
    """Rincian HasilAnalisis sebagai teks (isi sama dengan menu terminal)."""
    baris = [f"Jenis: {h.jenis}", "", "Alasan:"]
    baris += [f"  - {a}" for a in h.alasan] or ["  (tidak ada)"]
    if h.pesan.domain:
        baris.append("\nDomain: " + ", ".join(h.pesan.domain))
    if h.pesan.nomor:
        baris.append("Nomor : " + ", ".join(h.pesan.nomor))
    if h.mirip:
        baris.append("\nPesan paling mirip di dataset:")
        baris += [f"  {i}. [{t.label}] {t.teks[:70]} (kemiripan {t.kemiripan:.0%})"
                  for i, t in enumerate(h.mirip, 1)]
    baris.append("\nLangkah yang disarankan:")
    baris += [f"  * {s}" for s in h.tindakan]
    return "\n".join(baris)


def teks_hasil_nomor(h, nama_sumber) -> str:
    baris = [f"Nomor : {h.nomor} ({h.operator})", "", "Alasan:"]
    baris += [f"  - {a}" for a in h.alasan]
    baris += [f"  ! {g}" for g in h.sumber_gagal]
    baris.append(f"\nSumber data dipakai: {', '.join(nama_sumber)}")
    return "\n".join(baris)


def nama_entri(baris_tampil: str) -> str:
    """Daftar nomor menampilkan '0812...  (2 laporan)'; ambil bagian nomornya saja."""
    return baris_tampil.split("  (")[0].strip()


class KonsolGUI(Konsol):
    """Pengganti Konsol: keluaran ke antrean (aman dari thread), masukan lewat kotak dialog."""

    def __init__(self, jendela):
        self._jendela = jendela
        self.antrean = queue.Queue()

    def cetak(self, teks: str = "") -> None:
        self.antrean.put(str(teks))

    def tanya(self, prompt: str = "") -> str:
        jawab = simpledialog.askstring("ScamShield", prompt.strip(), parent=self._jendela)
        if jawab is None:
            raise EOFError  # dibatalkan
        return jawab


# ----------------------------------------------------------------- jendela utama
class JendelaScamShield(tk.Tk):
    def __init__(self, app: AplikasiScamShield):
        super().__init__()
        self.title("ScamShield - Pemeriksa Pesan Penipuan")
        self.geometry("860x640")
        self._app, self._ktx = app, app.konteks
        self._konsol = KonsolGUI(self)
        self._hasil_pesan = None
        self._hasil_nomor = None

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self._tab = {}
        for kunci, judul in [("pesan", "Periksa Pesan"), ("nomor", "Periksa Nomor"),
                             ("daftar", "Daftar Hitam/Putih"), ("riwayat", "Riwayat"),
                             ("evaluasi", "Evaluasi")]:
            f = ttk.Frame(nb)
            nb.add(f, text=judul)
            self._tab[kunci] = f
        nb.bind("<<NotebookTabChanged>>", self._tab_berganti)

        self._bangun_pesan()
        self._bangun_nomor()
        self._bangun_daftar()
        self._bangun_riwayat()
        self._bangun_evaluasi()

        self.status = tk.StringVar(value="Siap.")
        ttk.Label(self, textvariable=self.status, foreground="gray").pack(anchor="w", padx=10, pady=(0, 6))
        self.after(150, self._kuras_antrean)

    # ---- util
    def _galat(self, e: Exception) -> None:
        messagebox.showerror("Error", str(e), parent=self)
        self.status.set(f"Error: {e}")

    @staticmethod
    def _isi(kotak: tk.Text, teks: str) -> None:
        kotak.config(state="normal")
        kotak.delete("1.0", "end")
        kotak.insert("end", teks)
        kotak.config(state="disabled")

    def _tab_berganti(self, _event=None) -> None:
        self._segarkan_daftar()
        self._segarkan_riwayat()

    # ---- tab: periksa pesan
    def _bangun_pesan(self) -> None:
        t = self._tab["pesan"]
        ttk.Label(t, text="Tempel pesan WhatsApp/SMS:").pack(anchor="w", padx=8, pady=(8, 0))
        self.kotak_pesan = tk.Text(t, height=8, wrap="word")
        self.kotak_pesan.pack(fill="x", padx=8, pady=4)
        baris = ttk.Frame(t)
        baris.pack(pady=4)
        ttk.Button(baris, text="Periksa", command=self._periksa_pesan).pack(side="left", padx=4)
        self.tombol_lapor_pesan = ttk.Button(baris, text="Laporkan domain/nomor",
                                             command=self._lapor_pesan, state="disabled")
        self.tombol_lapor_pesan.pack(side="left", padx=4)
        self.lbl_pesan = tk.Label(t, text="", font=("Segoe UI", 16, "bold"))
        self.lbl_pesan.pack(pady=4)
        self.rincian_pesan = tk.Text(t, state="disabled", wrap="word")
        self.rincian_pesan.pack(fill="both", expand=True, padx=8, pady=4)

    def _periksa_pesan(self) -> None:
        teks = self.kotak_pesan.get("1.0", "end").strip()
        try:
            h = self._ktx.analis.periksa(teks)
        except ScamShieldError as e:
            return self._galat(e)
        self._hasil_pesan = self._ktx.terakhir = h
        self.lbl_pesan.config(text=f"Skor risiko {h.skor}/100 ({h.tingkat.value})",
                              fg=WARNA[h.tingkat.value])
        self._isi(self.rincian_pesan, teks_hasil_pesan(h))
        bisa = h.skor >= AMBANG_LAPOR and bool(h.pesan.domain or h.pesan.nomor)
        self.tombol_lapor_pesan.config(state="normal" if bisa else "disabled")
        self.status.set("Pemeriksaan selesai dan dicatat di riwayat.")

    def _lapor_pesan(self) -> None:
        h = self._hasil_pesan
        if h is None:
            return
        try:
            baru = self._ktx.analis.laporkan(h)
            baru_nomor = [n for n in h.pesan.nomor if self._ktx.pemeriksa_nomor.laporkan(n, h.jenis)]
            self._ktx.simpan_daftar()
        except ScamShieldError as e:
            return self._galat(e)
        self.tombol_lapor_pesan.config(state="disabled")
        messagebox.showinfo("Dilaporkan", f"{len(baru)} domain dan {len(baru_nomor)} nomor "
                                          "baru masuk daftar hitam.", parent=self)
        self._segarkan_daftar()

    # ---- tab: periksa nomor
    def _bangun_nomor(self) -> None:
        t = self._tab["nomor"]
        ttk.Label(t, text="Nomor (mis. 0812-3456-7890 atau +62...):").pack(anchor="w", padx=8, pady=(8, 0))
        self.entri_nomor = ttk.Entry(t)
        self.entri_nomor.pack(fill="x", padx=8, pady=4)
        self.entri_nomor.bind("<Return>", lambda _e: self._periksa_nomor())
        baris = ttk.Frame(t)
        baris.pack(pady=4)
        ttk.Button(baris, text="Periksa", command=self._periksa_nomor).pack(side="left", padx=4)
        self.tombol_lapor_nomor = ttk.Button(baris, text="Laporkan sebagai penipuan",
                                             command=self._lapor_nomor, state="disabled")
        self.tombol_lapor_nomor.pack(side="left", padx=4)
        self.lbl_nomor = tk.Label(t, text="", font=("Segoe UI", 16, "bold"))
        self.lbl_nomor.pack(pady=4)
        self.rincian_nomor = tk.Text(t, state="disabled", wrap="word")
        self.rincian_nomor.pack(fill="both", expand=True, padx=8, pady=4)

    def _periksa_nomor(self) -> None:
        try:
            h = self._ktx.pemeriksa_nomor.periksa(self.entri_nomor.get())
        except ScamShieldError as e:
            return self._galat(e)
        self._hasil_nomor = h
        self.lbl_nomor.config(text=f"Risiko {h.skor}/100 ({h.tingkat.value})", fg=WARNA[h.tingkat.value])
        self._isi(self.rincian_nomor, teks_hasil_nomor(h, self._ktx.pemeriksa_nomor.nama_sumber))
        self.tombol_lapor_nomor.config(state="normal")

    def _lapor_nomor(self) -> None:
        h = self._hasil_nomor
        if h is None:
            return
        kategori = simpledialog.askstring("Laporkan nomor", "Kategori (boleh kosong):", parent=self) or ""
        try:
            baru = self._ktx.pemeriksa_nomor.laporkan(h.nomor, kategori.strip())
            self._ktx.simpan_daftar()
        except ScamShieldError as e:
            return self._galat(e)
        self.status.set("Nomor dicatat di daftar hitam." if baru
                        else "Laporan ditambahkan ke nomor yang sudah ada.")
        self._segarkan_daftar()

    # ---- tab: daftar hitam/putih
    def _bangun_daftar(self) -> None:
        t = self._tab["daftar"]
        atas = ttk.Frame(t)
        atas.pack(fill="x", padx=8, pady=8)
        ttk.Label(atas, text="Daftar:").pack(side="left")
        self.pilih_daftar = ttk.Combobox(atas, state="readonly", width=32,
                                         values=[JUDUL_DAFTAR[k] for k in self._ktx.daftar])
        self.pilih_daftar.current(0)
        self.pilih_daftar.pack(side="left", padx=6)
        self.pilih_daftar.bind("<<ComboboxSelected>>", lambda _e: self._segarkan_daftar())
        self.lbl_jumlah = ttk.Label(atas, text="")
        self.lbl_jumlah.pack(side="left", padx=6)

        self.lb = tk.Listbox(t, selectmode="extended")
        self.lb.pack(fill="both", expand=True, padx=8)

        bawah = ttk.Frame(t)
        bawah.pack(fill="x", padx=8, pady=8)
        self.entri_daftar = ttk.Entry(bawah)
        self.entri_daftar.pack(side="left", fill="x", expand=True)
        self.entri_daftar.bind("<Return>", lambda _e: self._tambah_entri())
        for teks, fn in [("Tambah", self._tambah_entri), ("Hapus terpilih", self._hapus_entri),
                         ("Impor...", self._impor), ("Ekspor...", self._ekspor)]:
            ttk.Button(bawah, text=teks, command=fn).pack(side="left", padx=3)

    def _daftar_aktif(self):
        kunci = list(self._ktx.daftar)[self.pilih_daftar.current()]
        return self._ktx.daftar[kunci][0]

    def _segarkan_daftar(self) -> None:
        d = self._daftar_aktif()
        self.lb.delete(0, "end")
        for x in d.daftar_teks():
            self.lb.insert("end", x)
        self.lbl_jumlah.config(text=f"{len(d)} entri")

    def _tambah_entri(self) -> None:
        nilai = self.entri_daftar.get().strip()
        if not nilai:
            return
        try:
            baru = self._daftar_aktif().tambah(nilai)
            self._ktx.simpan_daftar()
        except ScamShieldError as e:
            return self._galat(e)
        self.entri_daftar.delete(0, "end")
        self.status.set("Ditambahkan." if baru else "Sudah ada (jumlah laporan dinaikkan untuk nomor).")
        self._segarkan_daftar()

    def _hapus_entri(self) -> None:
        pilihan = [nama_entri(self.lb.get(i)) for i in self.lb.curselection()]
        if not pilihan:
            return
        try:
            for p in pilihan:
                self._daftar_aktif().hapus(p)
            self._ktx.simpan_daftar()
        except ScamShieldError as e:
            return self._galat(e)
        self.status.set(f"{len(pilihan)} entri dihapus.")
        self._segarkan_daftar()

    def _impor(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Impor dari file")
        if not path:
            return
        try:
            n = self._daftar_aktif().impor(path)
            self._ktx.simpan_daftar()
        except ScamShieldError as e:
            return self._galat(e)
        self.status.set(f"{n} entri baru diimpor.")
        self._segarkan_daftar()

    def _ekspor(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, title="Ekspor ke file")
        if not path:
            return
        try:
            self._daftar_aktif().ekspor(path)
        except ScamShieldError as e:
            return self._galat(e)
        self.status.set(f"Diekspor ke {path}.")

    # ---- tab: riwayat
    def _bangun_riwayat(self) -> None:
        t = self._tab["riwayat"]
        kolom = [("waktu", "Waktu", 140), ("skor", "Skor", 50), ("tingkat", "Tingkat", 80),
                 ("jenis", "Jenis", 160), ("cuplikan", "Cuplikan", 360)]
        self.tabel = ttk.Treeview(t, columns=[k for k, _, _ in kolom], show="headings", height=10)
        for k, judul, lebar in kolom:
            self.tabel.heading(k, text=judul)
            self.tabel.column(k, width=lebar, anchor="w")
        for tingkat, warna in WARNA.items():
            self.tabel.tag_configure(tingkat, foreground=warna)
        self.tabel.pack(fill="both", expand=True, padx=8, pady=8)
        self.stat = tk.Text(t, height=7, state="disabled", wrap="word")
        self.stat.pack(fill="x", padx=8)
        baris = ttk.Frame(t)
        baris.pack(pady=6)
        ttk.Button(baris, text="Segarkan", command=self._segarkan_riwayat).pack(side="left", padx=4)
        ttk.Button(baris, text="Ekspor statistik (.txt)", command=self._ekspor_statistik).pack(side="left", padx=4)

    def _segarkan_riwayat(self) -> None:
        r = self._ktx.riwayat
        try:
            semua = r.baca()
            tren, dom, nom = r.tren_jenis(), r.domain_teratas(), r.nomor_teratas()
        except ScamShieldError as e:
            return self._galat(e)
        self.tabel.delete(*self.tabel.get_children())
        for x in reversed(semua[-200:]):
            self.tabel.insert("", "end", tags=(x["tingkat"],),
                              values=(x["waktu"], x["skor"], x["tingkat"], x["jenis"], x["cuplikan"]))
        self._isi(self.stat, f"Total pemeriksaan: {len(semua)}\n"
                             f"Tren jenis penipuan: {dict(tren.most_common()) or '-'}\n"
                             f"Domain teratas     : {dom or '-'}\n"
                             f"Nomor teratas      : {nom or '-'}")

    def _ekspor_statistik(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, title="Simpan statistik", defaultextension=".txt",
                                            initialfile="statistik.txt")
        if not path:
            return
        try:
            self._ktx.riwayat.ekspor_statistik_txt(path)
        except ScamShieldError as e:
            return self._galat(e)
        self.status.set(f"Statistik diekspor ke {path}.")

    # ---- tab: evaluasi + model siap pakai
    def _bangun_evaluasi(self) -> None:
        t = self._tab["evaluasi"]
        baris = ttk.Frame(t)
        baris.pack(fill="x", padx=8, pady=8)
        self.tombol_eval = ttk.Button(baris, text="Jalankan evaluasi", command=self._evaluasi)
        self.tombol_eval.pack(side="left")
        ttk.Button(baris, text="Pasang model Hugging Face...", command=self._model_hf).pack(side="left", padx=8)
        self.keluaran = tk.Text(t, wrap="none", font=("Consolas", 10), state="disabled")
        self.keluaran.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _evaluasi(self) -> None:
        self.tombol_eval.config(state="disabled")
        self._isi(self.keluaran, "")
        self.status.set("Menghitung evaluasi...")
        ktx = replace(self._ktx, konsol=self._konsol)

        def kerja():
            try:
                self._app.menu_evaluasi.jalankan(ktx)
            except Exception as e:  # thread tidak boleh menyentuh widget; kirim lewat antrean
                self._konsol.cetak(f"Error: {e}")
            self._konsol.cetak("\x00selesai")

        threading.Thread(target=kerja, daemon=True).start()

    def _model_hf(self) -> None:
        # Berjalan di thread utama karena menu bertanya lewat dialog; jendela bisa diam sebentar saat model dimuat.
        self.status.set("Memuat model... (jendela bisa diam sebentar)")
        self.update_idletasks()
        try:
            self._app.menu_hf.jalankan(replace(self._ktx, konsol=self._konsol))
        except EOFError:
            self.status.set("Dibatalkan.")
        except ScamShieldError as e:
            self._galat(e)

    def _kuras_antrean(self) -> None:
        """Pindahkan keluaran konsol ke kotak teks (dipanggil berkala di thread utama)."""
        try:
            while True:
                teks = self._konsol.antrean.get_nowait()
                if teks == "\x00selesai":
                    self.tombol_eval.config(state="normal")
                    self.status.set("Evaluasi selesai.")
                    continue
                self.keluaran.config(state="normal")
                self.keluaran.insert("end", teks + "\n")
                self.keluaran.see("end")
                self.keluaran.config(state="disabled")
        except queue.Empty:
            pass
        self.after(150, self._kuras_antrean)


def main() -> None:
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # supaya path data/ selalu benar
    print("Memuat ScamShield (melatih model KNN)...")
    try:
        app = AplikasiScamShield.bangun(Berkas("data"))
    except ScamShieldError as e:
        print(f"Gagal memulai: {e}")
        return
    JendelaScamShield(app).mainloop()


if __name__ == "__main__":
    main()
