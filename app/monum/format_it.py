"""Membaca laporan IT Inventory berbagai format menjadi satu bentuk baku.

Baris baku: [jenis, nopen, tanggal, uraian1, uraian2, jumlah, satuan]
"""
import csv
import hashlib
import io
import re

from .baca import JENIS, angka, nopen, satuan, tanggal, teks

BIDANG = ["jenis", "nopen", "tgl", "uraian", "uraian2", "jumlah", "satuan"]
WAJIB = ["nopen", "tgl", "uraian", "jumlah", "satuan"]
MAKS_BARIS = 300_000


def lembar(isi: bytes, nama: str):
    """-> [(nama lembar, [[sel]])]"""
    if isi.startswith(b"PK"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(isi), read_only=True, data_only=True)
        hasil = [(w.title, [list(r) for r in w.iter_rows(values_only=True, max_row=MAKS_BARIS)]) for w in wb]
    elif isi.startswith(b"\xd0\xcf\x11\xe0"):
        import xlrd
        wb = xlrd.open_workbook(file_contents=isi, logfile=io.StringIO())
        hasil = []
        for s in wb.sheets():
            baris = [s.row_values(i) for i in range(min(s.nrows, MAKS_BARIS))]
            for i, r in enumerate(baris):
                for j, t in enumerate(s.row_types(i)):
                    if t == xlrd.XL_CELL_DATE:
                        r[j] = xlrd.xldate_as_datetime(r[j], wb.datemode)
            hasil.append((s.name, baris))
    elif nama.lower().endswith((".csv", ".txt")):
        try:
            t = isi.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = isi.decode("cp1252", "replace")
        atas = t[:5000]
        pemisah = max(";\t,|", key=atas.count)
        hasil = [("CSV", list(csv.reader(io.StringIO(t), delimiter=pemisah))[:MAKS_BARIS])]
    else:
        raise ValueError("Hanya file Excel (.xls, .xlsx) atau CSV yang bisa dibaca")
    return [(n, b) for n, b in hasil if len(b) > 1]


KUNCI = {  # kata kunci judul kolom, urut dari yang paling meyakinkan
    "jenis": [r"jenis (dokumen|dok|bc|pabean)", r"(dokumen|pabean).* jenis", r"kode dok", r"^jenis$", r"tipe dok", r"doc(ument)? type"],
    "nopen": [r"(no|nomor|nomer)\.? ?(pendaftaran|daftar|aju pendaftaran)", r"nopen", r"(dokumen|pabean).* (no|nomor)\b",
              r"(no|nomor)\.? ?(bc|dokumen|dok|peb|pib)\b", r"registration (no|number)"],
    "tgl": [r"(tgl|tanggal)\.? ?(pendaftaran|daftar)", r"(dokumen|pabean).* (tgl|tanggal)", r"(tgl|tanggal)\.? ?(bc|dokumen|dok|peb|pib)",
            r"(pendaftaran|daftar).* (tgl|tanggal)", r"registration date"],
    "uraian": [r"nama barang", r"uraian", r"item name", r"description of goods", r"deskripsi", r"nama item"],
    "uraian2": [r"^description$", r"deskripsi", r"spesifikasi", r"uraian barang"],
    "jumlah": [r"^(jumlah|qty|quantity|kuantitas)$", r"jumlah (barang|satuan)", r"\b(qty|quantity|kuantitas)\b", r"^jumlah\b"],
    "satuan": [r"^(satuan|sat|unit|uom)\.?$", r"kode satuan", r"\bsatuan\b", r"\b(uom|unit)\b"],
}


def jenis_it(v, arah=""):
    s = teks(v).upper()
    if not s:
        return None
    if "P3BET" in s:
        return "P3BET"
    if re.search(r"\bPEB\b", s):
        return "3.0"
    m = re.search(r"(?:BC)?\W*(\d)\W?(\d)(?:\W?(\d))?", s)
    if not m:
        return None
    d = "".join(x for x in m.groups() if x)
    j = {"16": "1.6", "23": "2.3", "25": "2.5", "261": "2.6.1", "262": "2.6.2", "27": "2.7",
         "28": "2.8", "30": "3.0", "33": "3.3", "40": "4.0", "41": "4.1"}.get(d)
    if j == "2.7":
        if re.search(r"\b(OUT|KELUAR|PENGELUARAN)\b", s):
            arah = "OUT"
        elif re.search(r"\b(IN|MASUK|PEMASUKAN|MASUKAN)\b", s):
            arah = "IN"
        return f"2.7 {arah}" if arah else None
    return j


def arah_dari(*teks_judul):
    s = " ".join(teks_judul).upper()
    masuk, keluar = bool(re.search(r"PEMASUKAN|PENERIMAAN|MASUKAN|INBOUND", s)), bool(re.search(r"PENGELUARAN|KELUARAN|OUTBOUND", s))
    return "" if masuk == keluar else "IN" if masuk else "OUT"


def _cocok(label, bidang):
    s = re.sub(r"[_\s]+", " ", label.lower()).strip()
    bawah = s.split(" | ")[-1]
    for nilai, pola in zip(range(len(KUNCI[bidang]), 0, -1), KUNCI[bidang]):
        if re.search(pola, bawah):
            return nilai * 2 + 1
        if re.search(pola, s.replace(" |", "")):
            return nilai * 2
    return 0


def judul_kolom(baris, kepala, tinggi):
    """Label tiap kolom; judul gabungan di baris atas diteruskan ke kanan."""
    lebar = max((len(r) for r in baris[kepala:kepala + tinggi + 20]), default=0)
    lapis = []
    for n in range(tinggi):
        r = [teks(x) for x in baris[kepala + n]] + [""] * lebar
        if n < tinggi - 1:
            for i in range(1, lebar):
                bawah = baris[kepala + n + 1]
                if not r[i] and i < len(bawah) and teks(bawah[i]):
                    r[i] = r[i - 1]
        lapis.append(r[:lebar])
    return [" | ".join(dict.fromkeys(x[i] for x in lapis if x[i])) for i in range(lebar)]


def _contoh(baris, mulai, kolom, n=40):
    hasil = []
    for r in baris[mulai:mulai + 400]:
        if kolom < len(r) and teks(r[kolom]):
            hasil.append(r[kolom])
            if len(hasil) == n:
                break
    return hasil


def _porsi(nilai, uji):
    return sum(map(uji, nilai)) / len(nilai) if nilai else 0


def tebak(baris, judul_lembar=""):
    """-> peta {kepala, tinggi, kolom{}, jenis_tetap, angka, isi_turun}"""
    terbaik = None
    for k in range(min(40, len(baris))):
        for tinggi in (1, 2, 3):
            if k + tinggi >= len(baris):
                continue
            # Baris kedua/ketiga hanya judul kalau tidak berisi data.
            if any(tanggal(x) or isinstance(x, float) for r in baris[k + 1:k + tinggi] for x in r if x not in ("", None)):
                continue
            label = judul_kolom(baris, k, tinggi)
            nilai = sum(max((_cocok(l, b) for l in label), default=0) for b in WAJIB + ["jenis"])
            nilai -= tinggi * 0.5
            if not terbaik or nilai > terbaik[0]:
                terbaik = (nilai, k, tinggi, label)
    if not terbaik or terbaik[0] <= 0:
        return {"kepala": 0, "tinggi": 1, "kolom": {}, "jenis_tetap": "", "angka": "auto", "isi_turun": False}
    _, kepala, tinggi, label = terbaik
    mulai = kepala + tinggi
    kolom, dipakai = {}, set()
    uji = {"tgl": lambda v: bool(tanggal(v)), "jumlah": lambda v: isinstance(v, (int, float)) or bool(re.fullmatch(r"-?[\d.,]+", teks(v))),
           "jenis": lambda v: bool(jenis_it(v, "IN")), "nopen": lambda v: bool(re.fullmatch(r"\d{1,9}(\.0)?", teks(v)))}
    for b in ["jenis", "nopen", "tgl", "jumlah", "satuan", "uraian", "uraian2"]:
        calon = []
        for i, l in enumerate(label):
            if i in dipakai:
                continue
            skor = _cocok(l, b) * 10
            if b in uji:
                p = _porsi(_contoh(baris, mulai, i), uji[b])
                if p < 0.6:
                    continue
                skor += p
            # Tanggal pendaftaran kadang salah judul: ambil kolom tanggal tepat di kanan nomor.
            if b == "tgl" and i == kolom.get("nopen", -9) + 1:
                skor += 45
            if skor >= 10:
                calon.append((skor, -i, i))
        if calon:
            kolom[b] = max(calon)[2]
            dipakai.add(kolom[b])
    atas = [teks(x) for r in baris[:kepala] for x in r if teks(x)]
    tetap = ""
    if "jenis" not in kolom:
        tetap = next((j for t in [judul_lembar, *atas] if "BC" in t.upper() and (j := jenis_it(t, arah_dari(*atas)))), "")
    kosong = 0
    if "nopen" in kolom:
        isi = [r for r in baris[mulai:mulai + 200] if "jumlah" in kolom and kolom["jumlah"] < len(r) and teks(r[kolom["jumlah"]])]
        kosong = _porsi(isi, lambda r: kolom["nopen"] >= len(r) or not teks(r[kolom["nopen"]]))
    return {"kepala": kepala, "tinggi": tinggi, "kolom": kolom, "jenis_tetap": tetap, "angka": "auto",
            "isi_turun": kosong > 0.15}


def gaya_angka(nilai):
    s = [teks(v) for v in nilai if isinstance(v, str)]
    if any(re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+|-?\d+,\d{1,2}|-?\d+,\d{4,}|-?\d{1,3}(\.\d{3}){2,}", x) for x in s):
        return "id"
    return "en"


def _angka(v, gaya):
    if isinstance(v, str) and gaya == "id":
        v = v.replace(".", "").replace(",", ".")
    return angka(v)


def baku(baris, peta, judul_lembar=""):
    """-> (baris baku, jumlah baris dilewati)"""
    k = {b: int(i) for b, i in peta.get("kolom", {}).items() if b in BIDANG and i not in ("", None)}
    kurang = [b for b in WAJIB if b not in k]
    if kurang:
        raise ValueError("Kolom belum dipilih: " + ", ".join(kurang))
    tetap = peta.get("jenis_tetap", "")
    if "jenis" not in k and tetap not in JENIS:
        raise ValueError("Pilih kolom jenis dokumen, atau tentukan jenis untuk seluruh file")
    mulai = int(peta["kepala"]) + int(peta["tinggi"])
    atas = [teks(x) for r in baris[:int(peta["kepala"])] for x in r]
    arah = arah_dari(judul_lembar, *atas)
    gaya = peta.get("angka", "auto")
    if gaya == "auto":
        gaya = gaya_angka([r[k["jumlah"]] for r in baris[mulai:] if k["jumlah"] < len(r)])
    hasil, lewat, lalu = [], 0, ("", "", "")
    for r in baris[mulai:]:
        def ambil(b):
            return r[k[b]] if b in k and k[b] < len(r) else ""
        jumlah_teks = teks(ambil("jumlah"))
        uraian = teks(ambil("uraian")), teks(ambil("uraian2"))
        no, tgl, jn = nopen(ambil("nopen")), tanggal(ambil("tgl")), teks(ambil("jenis"))
        if peta.get("isi_turun") and not no and jumlah_teks and any(uraian):
            jn, no, tgl = jn or lalu[0], lalu[1], tgl or lalu[2]
        lalu = (jn or lalu[0], no or lalu[1], tgl or lalu[2])
        j = jenis_it(jn, arah) if "jenis" in k else tetap
        if j and no and tgl and jumlah_teks and any(uraian):
            hasil.append([j, no, tgl, uraian[0], uraian[1], _angka(ambil("jumlah"), gaya), satuan(ambil("satuan"))])
        elif jumlah_teks and any(uraian) and (no or jn):
            lewat += 1
    return hasil, lewat


def sidik(baris, peta):
    """Penanda format: judul kolomnya."""
    label = judul_kolom(baris, int(peta["kepala"]), int(peta["tinggi"]))
    return hashlib.sha256("\n".join(x.lower() for x in label).strip().encode()).hexdigest()[:20]


def kenali(baris, tersimpan):
    """Cari format yang pernah disetujui dengan judul kolom sama persis."""
    for s, peta in tersimpan.items():
        if int(peta["kepala"]) + int(peta["tinggi"]) <= len(baris):
            for k in range(max(0, int(peta["kepala"]) - 3), int(peta["kepala"]) + 4):
                coba = {**peta, "kepala": k}
                if k + int(peta["tinggi"]) <= len(baris) and sidik(baris, coba) == s:
                    return coba
    return None
