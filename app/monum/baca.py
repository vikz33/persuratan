"""Membaca file master CEISA, serta pembersih nilai."""
import datetime as dt
import io
import re
from collections import Counter

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]
INGGRIS = ["january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"]
# Urutan sekaligus daftar jenis dokumen yang dikenal.
JENIS = ["1.6", "2.3", "2.5", "2.6.1", "2.6.2", "2.7 IN", "2.7 OUT", "2.8", "3.0", "3.3", "4.0", "4.1", "P3BET"]
SHEET = {"16": "1.6", "23": "2.3", "25": "2.5", "261": "2.6.1", "262": "2.6.2", "27IN": "2.7 IN",
         "27OUT": "2.7 OUT", "28": "2.8", "30": "3.0", "33": "3.3", "40": "4.0", "41": "4.1", "P3BET": "P3BET"}
SATUAN = {"PIECE": "PCE", "PIECES": "PCE", "PCS": "PCE", "PC": "PCE", "YARD": "YRD", "YARDS": "YRD",
          "METRE": "MTR", "METER": "MTR", "M": "MTR", "KILOGRAM": "KGM", "KG": "KGM", "ROLL": "ROL",
          "EACH": "EA", "RO": "ROL", "CONS": "CJ", "CONES": "CJ", "YDS": "YRD", "YD": "YRD", "YR": "YRD",
          "MTRS": "MTR", "BOX": "BX", "CNS": "CJ", "NIU": "UNIT", "PCES": "PCE", "SETS": "SET", "PAIR": "NPR", "PRS": "NPR", "CONE": "CJ", "DOZEN": "DZN", "PR": "NPR", "GRS": "GRO", "GROSS": "GRO"}


def nama_jenis(j):
    return j if j == "P3BET" else "BC " + j.replace("IN", "in").replace("OUT", "out")


def kunci_pt(nama):
    s = re.sub(r"[^A-Z0-9 ]", " ", str(nama or "").upper())
    s = re.sub(r"\b(PT|CV|TBK|PERSERO)\b", " ", s)
    # Tulisan beda untuk PT yang sama: GARMENTS = GARMENT, LOGISTIK = LOGISTIC(S).
    kata = [w[:-1] if len(w) > 3 and w.endswith("S") and not w.endswith("SS") else w for w in s.split()]
    return "".join("LOGISTIC" if w == "LOGISTIK" else w for w in kata)


def gabung_pt(daftar):
    """Satukan entri dengan kunci sama (juga untuk master yang diunggah sebelum aturan ini)."""
    hasil, terbesar = {}, {}
    for lama, v in daftar.items():
        k = kunci_pt(v["nama"]) or lama
        g = hasil.setdefault(k, {"nama": v["nama"], "baris": []})
        g["baris"] = g["baris"] + v["baris"]
        if len(v["baris"]) > terbesar.get(k, 0):  # nama tampilan = tulisan yang paling sering
            g["nama"], terbesar[k] = v["nama"], len(v["baris"])
    return hasil


def teks(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def satuan(v):
    s = teks(v).upper()
    dalam = re.search(r"\(([A-Z]+)\)", s)
    if dalam:
        s = dalam.group(1)
    return SATUAN.get(s, s)


def angka(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(teks(v).replace(",", ""))
    except ValueError:
        return 0.0


def tanggal(v):
    """Hasil 'YYYY-MM-DD' atau ''."""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and 40000 < v < 60000:  # nomor seri tanggal Excel
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(v))).isoformat()
    s = teks(v)
    m = re.match(r"(\d{1,2})[ -]([A-Za-z]{3,})[ -](\d{2}(?:\d{2})?)\b", s)
    if m:
        nama = m.group(2)[:3].lower()
        daftar = [b[:3].lower() for b in BULAN]
        daftar_en = [b[:3] for b in INGGRIS]
        bl = daftar.index(nama) if nama in daftar else daftar_en.index(nama) if nama in daftar_en else {"agt": 7, "peb": 1, "nop": 10}.get(nama)
        if bl is not None:
            th = int(m.group(3))
            return f"{th + 2000 if th < 100 else th}-{bl + 1:02d}-{int(m.group(1)):02d}"
    m = re.match(r"(\d{4})[-/](\d\d)[-/](\d\d)", s)
    if m:
        return "-".join(m.groups())
    m = re.match(r"([A-Za-z]+) (\d{1,2}), (\d{4})", s)
    if m and m.group(1).lower() in INGGRIS:
        return f"{m.group(3)}-{INGGRIS.index(m.group(1).lower()) + 1:02d}-{int(m.group(2)):02d}"
    m = re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return ""


def nopen(v):
    s = teks(v)
    s = re.sub(r"\.0$", "", s)
    return s.zfill(6) if s.isdigit() else s


def baca_master(isi: bytes):
    """-> (periode 'YYYY-MM', {kunci_pt: {'nama', 'baris': [...]}}, peringatan)"""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(isi), read_only=True, data_only=True)
    pt, nama, bulan, peringatan = {}, {}, Counter(), []
    for ws in wb:
        judul = re.sub(r"\(\d+\)$", "", ws.title).upper().replace("BC", "").replace(" ", "")
        jenis = SHEET.get(judul)
        baris = ws.iter_rows(values_only=True)
        kepala = next(baris, None)
        if kepala and str(kepala[0]).startswith("Column"):
            kepala = next(baris, None)
        if not kepala:
            continue
        if "GUDANG" in judul:  # rincian proses gudang, bukan daftar dokumen
            continue
        if not jenis:
            peringatan.append(f"Sheet '{ws.title}' tidak dikenal, dilewati")
            continue
        k = {teks(h).lower(): i for i, h in reversed(list(enumerate(kepala))) if h}

        def cari(*pilihan):
            return next((k[p] for p in pilihan if p in k), None)

        kolom = {
            "pt": cari({"2.7 IN": "nama penerima", "3.0": "nama eksportir", "3.3": "nama eksportir", "P3BET": "nama plb p3bet"}.get(jenis, "nama pengusaha")),
            "nopen": cari("nomor daftar", "nomor peb", "nomor daftar p3bet"),
            "tgl": cari("month, day, year of tanggal daftar", "month, day, year of tanggal peb",
                        "month, day, year of tanggal daftar p3bet"),
            "uraian": cari("uraian barang", "uraian p3bet"),
            "jumlah": cari("jumlah satuan", "jumlah satuan p3bet"),
            "satuan": cari("kode satuan", "jenis satuan", "jenis kemasan barang p3bet"),
        }
        kurang = [n for n, i in kolom.items() if i is None and not (jenis == "P3BET" and n == "satuan")]
        if kurang:
            peringatan.append(f"Sheet '{ws.title}': kolom {', '.join(kurang)} tidak ditemukan, dilewati")
            continue
        proses = cari("uraian proses")
        k_plb = cari("nama plb") if jenis == "3.3" else None
        for r in baris:
            def ambil(i):
                return r[i] if i is not None and i < len(r) else None
            tgl, no, p = tanggal(ambil(kolom["tgl"])), nopen(ambil(kolom["nopen"])), teks(ambil(kolom["pt"]))
            if not (tgl and no and p):
                continue
            bulan[tgl[:7]] += 1
            isi_baris = [jenis, no, tgl, teks(ambil(kolom["uraian"])), angka(ambil(kolom["jumlah"])),
                         satuan(ambil(kolom["satuan"])), teks(ambil(proses))]
            # BC 3.3 dihitung untuk eksportir dan juga untuk PLB-nya, mana pun yang diawasi.
            pemilik = {kunci_pt(x): x for x in (teks(ambil(k_plb)), p) if x}
            for kp, x in pemilik.items():
                nama.setdefault(kp, Counter())[x] += 1
                pt.setdefault(kp, []).append(isi_baris)
    if not pt:
        raise ValueError("Tidak ada data dokumen yang terbaca dari file master")
    hasil = {kp: {"nama": nama[kp].most_common(1)[0][0], "baris": b} for kp, b in pt.items()}
    return bulan.most_common(1)[0][0], gabung_pt(hasil), peringatan
