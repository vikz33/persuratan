"""Soket pembaca surat.

A (aturan) sudah ada. Untuk B (AI lokal) atau C (API): buat modul baru dengan
fungsi ekstrak(halaman) -> dict berkunci sama seperti aturan.py, lalu daftarkan
di PEMBACA. Pilih lewat variabel lingkungan PERSURATAN_PEMBACA.
"""
from . import aturan

PEMBACA = {"aturan": aturan.ekstrak}
