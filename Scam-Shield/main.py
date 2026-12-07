"""Entry point ScamShield. Jalankan dari folder ini:  python main.py"""
import os

from scamshield import AplikasiScamShield, Berkas, ScamShieldError

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # supaya path data/ selalu benar
    try:
        AplikasiScamShield.bangun(Berkas("data")).jalankan()
    except ScamShieldError as e:
        print(f"Gagal memulai: {e}")
    except (KeyboardInterrupt, EOFError):
        print("\nSampai jumpa.")
