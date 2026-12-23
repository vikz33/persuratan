"""Mengisi template lembar analisis. Semua yang belum terisi ditulis merah."""
import os
import copy
import io
import re
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches

# Template berkop kantor tidak ikut ke GitHub: tiap PC mengimpornya sekali.
_DATA = Path(os.environ.get("PERSURATAN_DATA", Path(__file__).parent.parent / "data"))
_IMPOR = _DATA / "lembar_analisis.docx"
_BAWAAN = Path(__file__).parent / "templates" / "lembar_analisis.docx"


def template():
    return _IMPOR if _IMPOR.exists() else _BAWAAN if _BAWAAN.exists() else None
M0, M1 = "\x01", "\x02"          # penanda awal/akhir teks merah
TOKEN = re.compile(r"\{\{(@?\w+)\}\}")


def merah(teks):
    return f"{M0}{teks}{M1}"


def bersih(teks):
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(teks or "")).strip()


def _runs(p, teks, rpr):
    for c in list(p):
        if c.tag != qn("w:pPr"):
            p.remove(c)
    for i, bagian in enumerate(re.split(f"[{M0}{M1}]", teks)):
        if not bagian:
            continue
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        for j, s in enumerate(re.split(r"[\t\n]", bagian)):
            if j:
                pemisah = re.findall(r"[\t\n]", bagian)[j - 1]
                r.append(OxmlElement("w:tab" if pemisah == "\t" else "w:br"))
            if s:
                t = OxmlElement("w:t")
                t.text = s
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                r.append(t)
        if i % 2:
            warna = r.get_or_add_rPr().get_or_add_color()
            warna.attrib.clear()
            warna.set(qn("w:val"), "FF0000")
        p.append(r)


def _teks(p):
    bagian = []
    for r in p.findall(qn("w:r")):
        for e in r:
            if e.tag == qn("w:t"):
                bagian.append(e.text or "")
            elif e.tag == qn("w:tab"):
                bagian.append("\t")
    return "".join(bagian)


def _rpr(p):
    for r in p.findall(qn("w:r")):
        return r.find(qn("w:rPr"))
    return None


def konteks(data, jenis, pejabat):
    def f(kunci, label):
        return bersih(data.get(kunci)) or merah(f"[{label}]")

    pt = f("perusahaan", "nama perusahaan")
    info = jenis.get(data.get("jenis"))
    nama_dok = info["nama"] if info else merah("[jenis dokumen]")
    kode = data.get("jenis") if info else merah("[jenis dokumen]")
    npwp = bersih(data.get("npwp"))
    k = {
        "perusahaan": pt,
        "nomor_surat": f("nomor_surat", "nomor surat"),
        "tanggal_surat": f("tanggal_surat", "tanggal surat"),
        "kalimat_data": f"Bahwa {pt}{f' (NPWP {npwp})' if npwp else ''} mengajukan permohonan "
                        f"pembetulan data {nama_dok} dengan data sebagai berikut:",
        "nomor_aju": f("nomor_aju", "nomor aju"),
        "pendaftaran": f"{f('nopen', 'nomor pendaftaran')} tanggal {f('tanggal_daftar', 'tanggal')}",
        "sppb": f("sppb", "nomor dan tanggal SPPB"),
        "pengusaha_plb": f("pengusaha_plb", "pengusaha PLB/PDPLB"),
        "pemilik_barang": f("pemilik_barang", "pemilik barang"),
        "kalimat_perubahan": f"Atas dokumen {kode} sebagaimana dimaksud pada butir 1 di atas, {pt} "
                             "mengajukan permohonan perubahan data, dengan data sebagai berikut:",
        "alasan": f("alasan", "alasan pembetulan"),
        "cek_fisik": "Pemeriksaan fisik barang: " + f("cek_fisik", "hasil pemeriksaan / tidak diperlukan"),
        "status_sistem": "Status dokumen pada CEISA 4.0 dan IT Inventory: " + f("status_sistem", "hasil pengecekan"),
        "analisis": "Penelitian pemeriksa: " + f("analisis", "analisis pemeriksa"),
        "dasar_pembuka": info["dasar_pembuka"] if info else merah("[dasar hukum]"),
        "kota_tanggal": f"Jakarta, {f('tanggal_analisis', 'tanggal analisis')}",
        "jabatan": bersih(pejabat.get("jabatan")) or merah("[jabatan]"),
        "nama_pejabat": bersih(pejabat.get("nama")) or merah("[nama pemeriksa]"),
    }
    # penilaian: hanya dicentang kalau sudah dipilih pemeriksa
    for nama in ("surat", "dukung", "ceisa", "fisik"):
        pilih = data.get(f"cek_{nama}_hasil")
        k[f"{nama}_ya"] = "√" if pilih == "ya" else (merah("?") if pilih not in ("ya", "tidak") else "")
        k[f"{nama}_tidak"] = "√" if pilih == "tidak" else ""
    ba = data.get("berita_acara")
    k["ba_tolak"] = "√" if ba == "tolak" else ""
    k["ba_setuju"] = "√" if ba == "setuju" else ""
    k["ba_dalami"] = "√" if ba == "dalami" else (merah("?") if ba not in ("tolak", "setuju") else "")
    for nama in ("kembali", "terima", "dalami"):
        pilih = data.get("kesimpulan")
        if pilih in ("kembali", "terima", "dalami"):
            k[f"k_{nama}"] = "☒" if pilih == nama else "☐"
        else:
            k[f"k_{nama}"] = merah("☐")

    daftar = {
        "kronologi": [f"{chr(97 + i % 26)}.\t{t}" for i, t in enumerate(map(bersih, data.get("kronologi", []))) if t]
                     or [merah("[kronologi]")],
        "dasar_butir": info["dasar_butir"] if info else [],
        "dokumen": [t for t in map(bersih, data.get("dokumen", [])) if t] or [merah("[dokumen pendukung]")],
    }
    return k, daftar


# nama bagian untuk tanda merah yang isinya hanya simbol
LABEL_MERAH = {"surat_ya": "cek surat permohonan", "dukung_ya": "cek dokumen pendukung", "ceisa_ya": "cek data CEISA",
               "fisik_ya": "cek fisik barang", "ba_dalami": "kesimpulan berita acara",
               "k_kembali": "kesimpulan", "k_terima": "kesimpulan", "k_dalami": "kesimpulan",
               "jabatan": "jabatan penanda tangan", "nama_pejabat": "nama penanda tangan"}


def _nama_merah(teks, kunci=""):
    if M0 not in teks:
        return []
    if kunci in LABEL_MERAH:
        return [LABEL_MERAH[kunci]]
    return [x.strip("[]") for x in re.findall(f"{M0}(.*?){M1}", teks)]


def buat(data, jenis, pejabat, foto=(), belum=None):
    """Isi .docx. belum (list) diisi nama bagian yang tercetak merah."""
    d = Document(template())
    k, daftar = konteks(data, jenis, pejabat)
    catat = lambda nama: belum is not None and belum.extend(x for x in nama if x not in belum)
    isi = lambda s: TOKEN.sub(lambda m: str(k.get(m.group(1), m.group(0))), s)

    # tabel perubahan data: satu baris per perubahan
    for tr in list(d.element.body.iter(qn("w:tr"))):
        if "{{ubah_uraian}}" not in "".join(t.text or "" for t in tr.findall(f"{qn('w:tc')}/{qn('w:p')}/{qn('w:r')}/{qn('w:t')}")):
            continue
        ubah = [u for u in data.get("perubahan", []) if any(bersih(v) for v in u.values())] or [{}]
        for u in ubah:
            baru = copy.deepcopy(tr)
            tr.addprevious(baru)
            for p in baru.iter(qn("w:p")):
                m = TOKEN.search(_teks(p))
                if m:
                    kunci = m.group(1).removeprefix("ubah_")
                    nilai = bersih(u.get(kunci)) or merah(f"[{kunci}]")
                    catat(_nama_merah(nilai) and [f"{kunci} perubahan data"])
                    _runs(p, nilai, _rpr(p))
        tr.getparent().remove(tr)

    for p in list(d.element.body.iter(qn("w:p"))):
        teks = _teks(p)
        m = TOKEN.search(teks)
        if not m:
            continue
        kunci, rpr = m.group(1), _rpr(p)
        if kunci == "@foto":
            for isi_foto in foto:
                baru = OxmlElement("w:p")
                p.addprevious(baru)
                from docx.text.paragraph import Paragraph
                Paragraph(baru, d._body).add_run().add_picture(io.BytesIO(isi_foto), width=Inches(2.6))
            p.getparent().remove(p)
        elif kunci.startswith("@"):
            for item in daftar[kunci[1:]]:
                catat(_nama_merah(item))
                baru = copy.deepcopy(p)
                p.addprevious(baru)
                _runs(baru, item, rpr)
            p.getparent().remove(p)
        else:
            for nama in TOKEN.findall(teks):
                catat(_nama_merah(str(k.get(nama, "")), nama))
            _runs(p, isi(teks), rpr)

    hasil = io.BytesIO()
    d.save(hasil)
    return hasil.getvalue()
