"""Opsi A: pencocokan pola, tanpa AI. Yang tidak ketemu dibiarkan kosong."""
import re
from difflib import SequenceMatcher

from ..ocr import baris_teks

KOP = re.compile(r"(^PT\.? .*INDONESIA$|Jalan .*Blok|No\.\d+, |Jakarta Utara, DKI|\(021\)|@\w+)", re.I)


def tanpa_kop(semua, halaman):
    """Buang kop surat: baris di bagian atas yang berulang di halaman lain."""
    atas = [b for b in semua if b["tengah"] < halaman[b["hal"]]["tinggi"] * 0.18]
    batas = {}
    for b in atas:
        if any(o["hal"] != b["hal"] and abs(o["tengah"] - b["tengah"]) < 40
               and SequenceMatcher(None, o["teks"].lower(), b["teks"].lower()).ratio() > 0.75 for o in atas):
            batas[b["hal"]] = max(batas.get(b["hal"], 0), b["tengah"])
    return [b for b in semua if b["tengah"] > batas.get(b["hal"], 0)]


def cari(pola, teks, grup=1):
    m = re.search(pola, teks, re.I | re.M)
    return m.group(grup).strip(" :.,;") if m else ""


def butir(bagian):
    """Pecah daftar bernomor menjadi butir; baris lanjutan digabung."""
    hasil = []
    for baris in bagian:
        m = re.match(r"^\s*(\d{1,2})\s?[.)]\s+(.*)", baris)
        if m and int(m.group(1)) == len(hasil) + 1:
            hasil.append(m.group(2))
        elif hasil:
            hasil[-1] += " " + baris
    return [h.strip() for h in hasil]


def antara(baris, mulai, selesai):
    ambil, aktif = [], False
    for b in baris:
        if aktif and re.search(selesai, b, re.I):
            break
        if aktif and not KOP.search(b):
            ambil.append(b)
        if re.search(mulai, b, re.I):
            aktif = True
    return ambil


def perubahan(semua):
    """Tabel salah/benar: kolom ditentukan dari posisi judul kolomnya."""
    for i, b in enumerate(semua):
        kiri = next((k for k in b["kata"] if re.match(r"(Tertulis|Semula|Diinput|Salah)", k["t"], re.I)), None)
        kanan = next((k for k in b["kata"] if re.match(r"(Seharusnya|Menjadi)", k["t"], re.I)), None)
        if not (kiri and kanan and re.search(r"Uraian|Keterangan|Elemen|Data", b["teks"], re.I)):
            continue
        hasil, y_lalu, hal = [], b["tengah"], b["hal"]
        for n in semua[i + 1:]:
            if KOP.search(n["teks"]):
                continue
            if n["hal"] == hal and n["tengah"] - y_lalu > 170:
                break
            batas = (kiri["x"] - 30, kanan["x"] - 30)
            if any(a["x"] < x <= c["x"] and c["x"] - a["x"] - a["w"] < 30
                   for a, c in zip(n["kata"], n["kata"][1:]) for x in batas):
                break                               # kalimat biasa, tabel sudah habis
            kolom = [[], [], []]
            for k in n["kata"]:
                kolom[2 if k["x"] >= kanan["x"] - 30 else 1 if k["x"] >= kiri["x"] - 30 else 0].append(k["t"])
            u, s, r = (" ".join(c) for c in kolom)
            if re.match(r"(Uraian|Keterangan)", u, re.I):
                hal, y_lalu = n["hal"], n["tengah"]
                continue
            if not (s or r):
                break
            if hasil and not u:                     # sambungan sel yang turun baris
                hasil[-1]["salah"] = f"{hasil[-1]['salah']} {s}".strip()
                hasil[-1]["benar"] = f"{hasil[-1]['benar']} {r}".strip()
            else:
                hasil.append({"uraian": u, "salah": s, "benar": r})
            hal, y_lalu = n["hal"], n["tengah"]
        return hasil
    return []


def ekstrak(halaman):
    semua = baris_teks(halaman)
    teks = "\n".join(b["teks"] for b in semua)        # masih dengan kop, untuk data perusahaan
    semua = tanpa_kop(semua, halaman)
    baris = [b["teks"] for b in semua]
    rata = re.sub(r"\s+", " ", " ".join(b for b in baris if not KOP.search(b)))

    tanggal = r"\d{1,2}[ \-/](?:\w+|\d{1,2})[ \-/]\d{4}"
    d = {
        "jenis": "",
        "nomor_surat": cari(r"^Nomor\s*:\s*(\S+)", teks),
        "tanggal_surat": cari(rf"^\w+,\s*(\d{{1,2}} \w+ \d{{4}})", teks),
        "perusahaan": cari(r"^Perusahaan\s*:\s*(.+)$", teks) or cari(r"^(PT\.? [A-Z .]+)$", teks),
        "npwp": cari(r"NPWP\s*:\s*([\d .\-]{15,})", teks),
        "sppb": "",
        "nomor_aju": "", "nopen": "", "tanggal_daftar": "", "pengusaha_plb": "", "pemilik_barang": "",
    }
    jenis = cari(r"BC\s?(\d\.\d)", cari(r"^Perihal\s*:(.*)$", teks) or teks)
    d["jenis"] = f"BC {jenis}" if jenis else ""
    m = re.search(rf"SPPB\s*(?:Nomor|No\.?)\s*(\S+)\s*tanggal\s*({tanggal}|\d{{2}}-\d{{2}}- ?\d{{4}})", rata, re.I)
    if m:
        d["sppb"] = f"{m.group(1)} tanggal {m.group(2).replace(' ', '') if '-' in m.group(2) else m.group(2)}"

    # baris tabel dokumen: [jenis] aju nopen tanggal; aju bisa turun ke baris berikutnya
    for i, b in enumerate(baris):
        m = re.search(r"(\d{6}[0-9A-Z]{6}\d{4,14})\D{1,8}?(\d{6})\D{1,8}?(\d{2}-\d{2}-\d{4})", b)
        if m:
            aju = m.group(1)
            if len(aju) < 26 and i + 1 < len(baris):
                lanjut = re.search(r"\b\d{%d}\b" % (26 - len(aju)), baris[i + 1])
                aju += lanjut.group(0) if lanjut else ""
            d["nomor_aju"], d["nopen"], d["tanggal_daftar"] = aju, m.group(2), m.group(3)
            break

    m = re.search(r"\bPLB [A-Z]{2,}(?: [A-Z]{2,})*\b", rata)      # peka huruf besar
    d["pengusaha_plb"] = m.group(0) if m else ""
    # OCR sering membaca angka romawi I sebagai 1
    d["nomor_surat"] = re.sub(r"(?<=/)([XVI][XVI1l]*)(?=/)",
                              lambda m: m.group(1).replace("1", "I").replace("l", "I"), d["nomor_surat"])
    mulai = re.search(r"Adapun alasan.*?(?=Uraian Tertulis|Uraian Semula|Keterangan Diinput|Kronologi)", rata, re.I)
    lanjut = re.search(r"(Pemilihan .*?|Data yang benar .*?)(?=Kronologi)", rata, re.I)
    d["alasan"] = " ".join(x.group(0).strip() for x in (mulai, lanjut) if x)
    d["perubahan"] = perubahan(semua)
    krono = butir(antara(baris, r"^Kronologi", r"^(Sehubungan|Demikian|Berdasarkan hal)"))
    d["kronologi"] = [k for k in krono if not k.startswith("Adapun")]
    d["dokumen"] = butir(antara(baris, r"^Lampiran\s*:?\s*$", r"^(Hormat|Demikian)"))
    return d
