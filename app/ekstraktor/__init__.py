"""Soket pembaca surat.

Pola (aturan) selalu dipakai lebih dulu. AI lokal atau API (app/ai.py) hanya melengkapi
bagian yang masih kosong, lewat tombol "Bantu dengan AI".
"""
from . import aturan

PEMBACA = {"aturan": aturan.ekstrak}
