"""PDF -> gambar halaman + kata beserta posisinya. Seluruhnya lokal."""
import os
import shutil
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract

# Pemasang Tesseract di Windows tidak menambahkannya ke PATH.
if not shutil.which("tesseract"):
    for _akar in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for _p in ("Tesseract-OCR/tesseract.exe", "Programs/Tesseract-OCR/tesseract.exe"):
            if _akar and (Path(_akar) / _p).exists():
                pytesseract.pytesseract.tesseract_cmd = str(Path(_akar) / _p)

DPI = 250
MAKS_HALAMAN = 30


def baca(pdf: Path, folder: Path, bahasa="ind+eng"):
    dok = pdfium.PdfDocument(pdf)
    if len(dok) > MAKS_HALAMAN:
        raise ValueError(f"PDF lebih dari {MAKS_HALAMAN} halaman")
    halaman = []
    for n in range(len(dok)):
        gambar = dok[n].render(scale=DPI / 72).to_pil().convert("RGB")
        gambar.save(folder / f"hal-{n + 1}.jpg", quality=85)
        d = pytesseract.image_to_data(_tanpa_garis(gambar), lang=bahasa, config="--psm 4",
                                      output_type=pytesseract.Output.DICT)
        kata = [{"t": d["text"][i].strip(), "x": d["left"][i], "y": d["top"][i],
                 "w": d["width"][i], "h": d["height"][i],
                 "baris": [d["block_num"][i], d["par_num"][i], d["line_num"][i]]}
                for i in range(len(d["text"])) if d["text"][i].strip()]
        halaman.append({"lebar": gambar.width, "tinggi": gambar.height, "kata": kata})
    return halaman


def _tanpa_garis(gambar):
    """Garis tabel mengacaukan OCR; hapus dulu."""
    import cv2
    import numpy as np
    abu = np.array(gambar.convert("L"))
    hitam = cv2.threshold(abu, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    for inti in ((60, 1), (1, 60)):
        garis = cv2.morphologyEx(hitam, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, inti))
        abu[cv2.dilate(garis, np.ones((3, 3), np.uint8)) > 0] = 255
    return abu


def baris_teks(halaman):
    """Susun kata menjadi baris berurutan (atas ke bawah) untuk semua halaman."""
    semua = []
    for n, h in enumerate(halaman):
        baris = []
        for k in sorted(h["kata"], key=lambda k: (k["y"] + k["h"] / 2, k["x"])):
            tengah = k["y"] + k["h"] / 2
            if baris and abs(tengah - baris[-1]["tengah"]) < max(k["h"], 20) * 0.6:
                baris[-1]["kata"].append(k)
            else:
                baris.append({"tengah": tengah, "kata": [k], "hal": n})
        for b in baris:
            b["kata"].sort(key=lambda k: k["x"])
            b["teks"] = " ".join(k["t"] for k in b["kata"])
        semua += baris
    return semua
