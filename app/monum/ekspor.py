"""Excel padanan, laporan uji petik (Word), dan pengisian template monitoring umum."""
import calendar
import copy
import io
import re

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .baca import BULAN, nama_jenis, nopen

CATATAN = [
    "Jumlah dokumen yang dianalisis minimal 10% dari populasi dokumen periode tersebut (minimal 5 dokumen, maksimal 30 dokumen)",
    "Dalam hal jumlah dokumen kurang dari 5, jumlah dokumen yang dianalisis adalah 100% dari populasi",
    "Analisis meliputi kesesuaian no/tanggal dokumen, uraian, jumlah, dan satuan antara IT Inventory dengan data CEISA",
    "Dalam hal analisis 10% dari populasi ditemukan ketidaksesuaian, maka analisis ditingkatkan menjadi seluruh jumlah populasi",
    "Keterangan diisi apabila ditemukan hasil pemeriksaan yang tidak sesuai untuk menjelaskan tentang ketidaksesuaian tersebut.",
]
HASIL = {"konfirmasi": "Sudah dikonfirmasi, menunggu verifikasi", "sesuai": "Terverifikasi sesuai",
         "catatan": "Terverifikasi dengan catatan",
         "tidak": "Tidak sesuai", "hold": "Hold (belum diputuskan)", "batal": "Dokumen batal"}


def tgl(s):
    return f"{s[8:10]}/{s[5:7]}/{s[:4]}" if s else ""


def label_periode(periode):
    """Periode laporan = bulan sesudah bulan data, mis. ('OKTOBER 2026', '01 s.d. 30 September 2026')."""
    th, bl = int(periode[:4]), int(periode[5:7])
    lap = f"{BULAN[bl % 12].upper()} {th + (bl == 12)}"
    return lap, f"01 s.d. {calendar.monthrange(th, bl)[1]} {BULAN[bl - 1]} {th}"


def angka_id(v):
    return f"{v:,.2f}".replace(",", "~").replace(".", ",").replace("~", ".")


def excel(dok, ringkas, keputusan):
    wb = Workbook()
    awal = wb.active
    awal.title = "Ringkasan"
    awal.append(["Jenis", "Populasi", "Diperiksa", "Belum diverifikasi"])
    for r in ringkas:
        awal.append([nama_jenis(r["jenis"]), r["populasi"], r["diperiksa"], len(r["wajib"])])
    for k, w in zip("ABCD", (16, 12, 12, 18)):
        awal.column_dimensions[k].width = w
    merah, kuning, abu, hijau = (PatternFill("solid", fgColor=c) for c in ("F4B6B6", "FFE9A8", "D9D9D9", "C5E0B4"))
    tipis = Side(style="thin", color="BBBBBB")
    kepala = ["Nopen", "Tgl CEISA", "Uraian CEISA", "Jumlah CEISA", "Satuan CEISA", "Tgl IT", "Uraian IT",
              "Jumlah IT", "Satuan IT", "Selisih", "Status", "Hasil konfirmasi", "Keterangan", "Sampel"]
    for r in ringkas:
        ws = wb.create_sheet(nama_jenis(r["jenis"]))
        ws.append(kepala)
        for c in ws[1]:
            c.fill, c.font = hijau, Font(bold=True)
        for d in (d for d in dok if d["jenis"] == r["jenis"]):
            k = keputusan.get(d["kunci"], {})
            catatan = "".join(f"\n{t}" for b in d["baris"] for t in b["konversi"] if t)
            status = "; ".join(d["masalah"]) + catatan if d["masalah"] else ("Cek uraian" if d["ragu"] and k.get("hasil") not in ("sesuai", "catatan", "tidak") else "Cocok" if k.get("hasil") != "tidak" else "Tidak sesuai")
            mulai = True
            for b in d["baris"]:
                for n in range(max(len(b["c"]), len(b["i"]), 1)):
                    c = b["c"][n] if n < len(b["c"]) else None
                    i = b["i"][n] if n < len(b["i"]) else None
                    ws.append([d["nopen"], tgl(d["tgl_c"]), *(c or ["", None, ""]), tgl(d["tgl_i"]),
                               *(i[:3] if i else ["", None, ""]), (b["selisih"] or None) if n == 0 else None,
                               status if mulai else "", HASIL.get(k.get("hasil"), "") if mulai else "",
                               k.get("alasan", "") if mulai else "", "Ya" if d["kunci"] in r["sampel"] else ""])
                    mulai = False
                    baris = ws[ws.max_row]
                    warnai = []
                    if not d["ada_i"]:
                        baris[6].value = "TIDAK ADA DI IT"
                        warnai = [(5, 10, merah)]
                    elif not d["ada_c"]:
                        baris[2].value = "TIDAK ADA DI CEISA"
                        warnai = [(1, 5, merah)]
                    elif d["masalah"]:
                        warnai = [(10, 11, merah)]
                    elif d["ragu"] and i and not i[3] and k.get("hasil") not in ("sesuai", "catatan"):
                        warnai = [(6, 7, kuning), (10, 11, kuning)]
                    if k.get("hasil") == "hold":
                        warnai = [(10, 13, kuning)]
                    if k.get("hasil") == "batal":
                        warnai = [(0, len(kepala), abu)]
                    for a, z, f in warnai:
                        for sel in baris[a:z]:
                            sel.fill = f
        for h, w in zip("ABCDEFGHIJKLMN", (9, 11, 46, 13, 8, 11, 46, 13, 8, 10, 34, 24, 30, 8)):
            ws.column_dimensions[h].width = w
        for row in ws.iter_rows():
            for c in row:
                c.border = Border(top=tipis, bottom=tipis, left=tipis, right=tipis)
                c.alignment = Alignment(vertical="top", wrap_text=True)
                if c.row > 1 and c.column in (4, 8, 10):
                    c.number_format = "#,##0.00"
                if c.data_type == "f":  # teks dari file perusahaan tidak boleh jadi rumus
                    c.data_type = "s"
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
    keluar = io.BytesIO()
    wb.save(keluar)
    return keluar.getvalue()


# ---------- daftar konfirmasi ke perusahaan ----------
KEPALA_KONFIRMASI = ["Jenis", "Nomor", "Tanggal CEISA", "Tanggal IT", "Temuan", "Barang menurut CEISA",
                     "Barang menurut IT Inventory", "Penjelasan Perusahaan"]


def selisih_satuan(d):
    """Baris 'PCE: CEISA 10 | IT 8' untuk tiap satuan yang totalnya berbeda."""
    total = {}
    for b in d["baris"]:
        for x in b["c"]:
            total.setdefault(x[2], [0, 0])[0] += x[1]
        for jml, sat in b["setara"]:  # satuan yang bisa dikonversi dihitung dalam satuan CEISA
            total.setdefault(sat, [0, 0])[1] += jml
    if not d["ada_c"] or not d["ada_i"]:
        return ""
    return "".join(f"\n{s}: CEISA {angka_id(c)} | IT {angka_id(i)}" for s, (c, i) in total.items() if abs(c - i) > 0.02)


def daftar_konfirmasi(nama_pt, periode, dok, keputusan):
    """Hanya dokumen berbeda yang belum diverifikasi. Tanpa info sampel. -> (bytes, jumlah)"""
    wb = Workbook()
    ws = wb.active
    ws.title = "Konfirmasi"
    ws.append([f"Daftar konfirmasi perbedaan data CEISA dan IT Inventory - {nama_pt}"])
    ws.append([f"Data {label_periode(periode)[1]}. Mohon isi kolom Penjelasan Perusahaan. Kolom lain jangan diubah."])
    ws.append(KEPALA_KONFIRMASI)
    jumlah = 0
    for d in dok:
        k = keputusan.get(d["kunci"], {})
        if not d["masalah"] or k.get("hasil") not in (None, "konfirmasi", "hold"):
            continue
        barang = {s: "\n".join(f"{x[0]} = {angka_id(x[1])} {x[2]}" for b in d["baris"] for x in b[s])[:32000] for s in "ci"}
        ws.append([nama_jenis(d["jenis"]), d["nopen"], tgl(d["tgl_c"]), tgl(d["tgl_i"]), "; ".join(d["masalah"]) + selisih_satuan(d),
                   barang["c"] or "TIDAK ADA", barang["i"] or "TIDAK ADA", k.get("penjelasan", "")])
        jumlah += 1
    tipis = Side(style="thin", color="999999")
    for w, lebar in zip("ABCDEFGH", (11, 10, 14, 12, 28, 52, 52, 44)):
        ws.column_dimensions[w].width = lebar
    ws["A1"].font = Font(bold=True, size=13)
    for row in ws.iter_rows(min_row=3):
        for c in row:
            c.border = Border(top=tipis, bottom=tipis, left=tipis, right=tipis)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if c.data_type == "f":
                c.data_type = "s"
            if c.row == 3:
                c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="C5E0B4")
            elif c.column == 8:
                c.fill = PatternFill("solid", fgColor="FFF6CC")
    ws.freeze_panes = "C4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "3:3"
    keluar = io.BytesIO()
    wb.save(keluar)
    return keluar.getvalue(), jumlah


def baca_jawaban(isi: bytes):
    """-> {(nama jenis, nopen): penjelasan} dari daftar konfirmasi yang sudah diisi."""
    ws = load_workbook(io.BytesIO(isi), read_only=True, data_only=True).worksheets[0]
    kolom, hasil = None, {}
    for r in ws.iter_rows(values_only=True):
        r = [str(x).strip() if x is not None else "" for x in r]
        if kolom is None:
            if all(n in r for n in ("Jenis", "Nomor", "Penjelasan Perusahaan")):
                kolom = [r.index(n) for n in ("Jenis", "Nomor", "Penjelasan Perusahaan")]
            continue
        j, no, ket = (r[i] if i < len(r) else "" for i in kolom)
        if j and no and ket:
            hasil[(j, nopen(no))] = ket[:500]
    if kolom is None:
        raise ValueError("Bukan file daftar konfirmasi")
    return hasil


# ---------- laporan uji petik ----------
LEBAR = [8, 13, 17, 13, 17, 43, 43, 13, 17, 18, 14, 11, 16, 13, 21]  # mm, total 277


def _bersih(s):
    return re.sub(r"[^\x09\x20-\uD7FF\uE000-\uFFFD]", "", str(s))


def _isi(sel, teks, tebal=False, rata=None, ukuran=6.5):
    p = sel.paragraphs[0]
    f = p.paragraph_format
    f.space_before = f.space_after = Pt(0)
    f.line_spacing = 1.0
    f.left_indent = f.right_indent = f.first_line_indent = Pt(0)
    p.alignment = rata
    r = p.add_run(_bersih(teks))
    r.bold, r.font.size, r.font.name = tebal, Pt(ukuran), "Arial"
    r.font.color.rgb = RGBColor(0, 0, 0)


def _garis(tabel):
    tepi = OxmlElement("w:tblBorders")
    for n in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{n}")
        for a, v in (("val", "single"), ("sz", "4"), ("color", "000000")):
            e.set(qn(f"w:{a}"), v)
        tepi.append(e)
    tabel._tbl.tblPr.append(tepi)
    mar = OxmlElement("w:tblCellMar")
    for n in ("left", "right"):
        e = OxmlElement(f"w:{n}")
        e.set(qn("w:w"), "40")
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tabel._tbl.tblPr.append(mar)


def _hijau(sel):
    s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear")
    s.set(qn("w:fill"), "C5E0B4")
    sel._tc.get_or_add_tcPr().append(s)


def _par(doc, teks="", tebal=False, rata=None, ukuran=8):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.left_indent = p.paragraph_format.first_line_indent = Pt(0)
    p.alignment = rata
    r = p.add_run(_bersih(teks))
    r.bold, r.font.size, r.font.name = tebal, Pt(ukuran), "Arial"
    r.font.color.rgb = RGBColor(0, 0, 0)
    return p


JUDUL_UJI = [(0, 0, "NO. URUT"), (1, 2, "CEISA"), (3, 4, "IT INVENTORY"), (5, 7, "URAIAN BARANG"),
             (8, 10, "JUMLAH"), (11, 13, "SATUAN"), (14, 14, "KETERANGAN")]
SUB_UJI = ["", "NOMOR", "TANGGAL", "NOMOR", "TANGGAL", "CEISA", "IT INVENTORY", "SESUAI/ TIDAK", "CEISA",
           "IT INVENTORY", "SELISIH", "CEISA", "IT INVENTORY", "SESUAI/ TIDAK", ""]


def baris_uji(urut, d, keputusan):
    """Baris tabel uji petik (15 kolom) untuk satu dokumen; dipakai Word dan Excel."""
    k = keputusan.get(d["kunci"], {})
    pertama = True
    for b in d["baris"]:
        for n in range(max(len(b["c"]), len(b["i"]), 1)):
            c = b["c"][n] if n < len(b["c"]) else None
            i = b["i"][n] if n < len(b["i"]) else None
            isi = [""] * len(LEBAR)
            if pertama:
                isi[0:5] = [str(urut), d["nopen"] if d["ada_c"] else "", tgl(d["tgl_c"]),
                            d["nopen"] if d["ada_i"] else "", tgl(d["tgl_i"])]
                isi[14] = k.get("alasan") or ("Hold, belum diputuskan" if k.get("hasil") == "hold" else "-")
            if c:
                isi[5], isi[8], isi[11] = c[0], c[1], c[2]
            if n == 0:
                isi[10] = b["selisih"] or "-"
            # Terverifikasi sesuai dinyatakan sesuai. Beda bahasa pada uraian bukan ketidaksesuaian.
            ok = k.get("hasil") in ("sesuai", "catatan")  # catatannya tampil di Keterangan
            if i:
                isi[6], isi[9], isi[12] = i[0], i[1], i[2]
                # Dokumen yang hanya beda uraian tetapi diputuskan petugas tidak sesuai harus tertulis "Tidak".
                ditolak = k.get("hasil") == "tidak" and not d["masalah"] and not i[3]
                isi[7] = "Sesuai" if ok or (b["c"] and not ditolak) else "Tidak"
                isi[13] = "Sesuai" if ok or (not b["selisih"] and b["c"]) else "Tidak"
            elif c:
                isi[7] = isi[13] = "Sesuai" if ok else "Tidak"
            if i and b["konversi"][n] and k.get("hasil") == "tidak":  # satuan dikonversi, petugas menolak
                isi[13] = "Tidak"
            if k.get("hasil") == "hold" and (i or c):  # belum diputuskan: jangan tertulis sesuai/tidak
                isi[7] = isi[13] = "Hold"
            yield isi
            pertama = False


def uji_excel(nama_pt, periode, dok, ringkas, keputusan, pejabat):
    """Laporan uji petik versi Excel: satu lembar per jenis dokumen."""
    lap, rentang = label_periode(periode)
    wb = Workbook()
    wb.remove(wb.active)
    tipis = Side(style="thin", color="000000")
    kotak = Border(top=tipis, bottom=tipis, left=tipis, right=tipis)
    hijau = PatternFill("solid", fgColor="C5E0B4")
    pt = "PT. " + nama_pt.upper().removeprefix("PT. ").removeprefix("PT ")
    for r in ringkas:
        if not r["diperiksa"]:
            continue
        ws = wb.create_sheet(nama_jenis(r["jenis"]))

        def tulis(baris, kolom, v, **gaya):
            c = ws.cell(baris, kolom, _bersih(v) if isinstance(v, str) else v)
            if c.data_type == "f":  # teks dari file perusahaan tidak boleh jadi rumus
                c.data_type = "s"
            for a, x in gaya.items():
                setattr(c, a, x)
            return c

        for n, teks in enumerate(("LAPORAN MONITORING IT INVENTORY", pt, f"PERIODE {lap}",
                                  f"(Pemeriksaan atas IT Inventory dan CEISA {rentang})"), 1):
            tulis(n, 1, teks, font=Font(bold=True), alignment=Alignment(horizontal="center"))
            ws.merge_cells(start_row=n, start_column=1, end_row=n, end_column=15)
        for n, (a, b) in enumerate((("Dokumen", nama_jenis(r["jenis"])), ("Jumlah Populasi", r["populasi"]),
                                    ("Diperiksa", r["diperiksa"])), 6):
            tulis(n, 1, f"{a} : {b}", font=Font(bold=True))
        for n in (10, 11):
            for m in range(1, 16):
                tulis(n, m, None, border=kotak, fill=hijau, font=Font(bold=True),
                      alignment=Alignment(horizontal="center", vertical="center", wrap_text=True))
        for a, z, teks in JUDUL_UJI:
            ws.cell(10, a + 1).value = teks
            ws.merge_cells(start_row=10, start_column=a + 1, end_row=11 if a in (0, 14) else 10, end_column=z + 1)
        for m, teks in enumerate(SUB_UJI, 1):
            if teks:
                ws.cell(11, m).value = teks
        baris = 12
        sampel = sorted((d for d in dok if d["kunci"] in r["sampel"]), key=lambda d: (d["tgl_c"], d["nopen"]))
        for urut, d in enumerate(sampel, 1):
            for isi in baris_uji(urut, d, keputusan):
                for m, v in enumerate(isi, 1):
                    c = tulis(baris, m, v if v != "" else None, border=kotak,
                              alignment=Alignment(vertical="top", wrap_text=True,
                                                  horizontal="right" if m in (9, 10, 11) else None))
                    if isinstance(v, float):
                        c.number_format = "#,##0.00"
                baris += 1
        for teks in ["", "Catatan :"] + [f"{n}. {c}" for n, c in enumerate(CATATAN, 1)]:
            tulis(baris, 1, teks or None, font=Font(size=9))
            baris += 1
        for teks in ("", pejabat.get("jabatan", ""), "", "", "", pejabat.get("nama", "")):
            tulis(baris, 13, teks or None)
            baris += 1
        for m, lebar in enumerate((7, 9, 12, 9, 12, 34, 34, 10, 13, 13, 11, 8, 13, 10, 24), 1):
            ws.column_dimensions["ABCDEFGHIJKLMNO"[m - 1]].width = lebar
        ws.print_title_rows = "10:11"
        ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_options.horizontalCentered = True
        ws.page_margins.left = ws.page_margins.right = 0.3
    if not wb.sheetnames:
        wb.create_sheet("Kosong")
    keluar = io.BytesIO()
    wb.save(keluar)
    return keluar.getvalue()


def _tabel(doc, dokumen_sampel, keputusan):
    t = doc.add_table(rows=2, cols=len(LEBAR))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    _garis(t)
    for a, z, teks in JUDUL_UJI:
        sel = t.cell(0, a)
        if z > a:
            sel = sel.merge(t.cell(0, z))
        if a in (0, 14):
            sel = sel.merge(t.cell(1, a))
        _isi(sel, teks, True, WD_ALIGN_PARAGRAPH.CENTER)
        _hijau(sel)
    for n, teks in enumerate(SUB_UJI):
        if teks:
            _isi(t.cell(1, n), teks, True, WD_ALIGN_PARAGRAPH.CENTER)
            _hijau(t.cell(1, n))
    for row in t.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))

    for urut, d in enumerate(dokumen_sampel, 1):
        for isi in baris_uji(urut, d, keputusan):
            row = t.add_row()
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for m, teks in enumerate(isi):
                if m in (8, 9, 10) and not isinstance(teks, str):
                    teks = angka_id(teks)
                _isi(row.cells[m], teks,
                     rata=WD_ALIGN_PARAGRAPH.RIGHT if m in (8, 9, 10) else None)
    for n, kolom in enumerate(t.columns):
        kolom.width = Mm(LEBAR[n])
        for sel in kolom.cells:
            sel.width = Mm(LEBAR[n])


def laporan(doc, nama_pt, periode, dok, ringkas, keputusan, pejabat):
    """Tambahkan bagian uji petik (lanskap) ke dokumen; doc=None berarti dokumen baru."""
    baru = doc is None
    if baru:
        doc = Document()
        bagian = doc.sections[0]
    else:
        bagian = doc.add_section(WD_SECTION.NEW_PAGE)
    bagian.orientation = WD_ORIENT.LANDSCAPE
    bagian.page_width, bagian.page_height = Mm(297), Mm(210)
    for a in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(bagian, a, Mm(10))
    lap, rentang = label_periode(periode)
    pertama = True
    for r in ringkas:
        if not r["diperiksa"]:
            continue
        if not pertama:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        pertama = False
        for teks in ("LAPORAN MONITORING IT INVENTORY", ("PT. " + nama_pt.upper().removeprefix("PT. ").removeprefix("PT ")), f"PERIODE {lap}",
                     f"(Pemeriksaan atas IT Inventory dan CEISA {rentang})"):
            _par(doc, teks, True, WD_ALIGN_PARAGRAPH.CENTER, 9)
        for a, b in (("Dokumen", nama_jenis(r["jenis"])), ("Jumlah Populasi", r["populasi"]),
                     ("Diperiksa", r["diperiksa"])):
            p = _par(doc, f"{a}\t: {b}", True)
            p.paragraph_format.tab_stops.add_tab_stop(Mm(32))
        sampel = sorted((d for d in dok if d["kunci"] in r["sampel"]), key=lambda d: (d["tgl_c"], d["nopen"]))
        _tabel(doc, sampel, keputusan)
        _par(doc, "")
        _par(doc, "Catatan :", ukuran=7)
        for n, c in enumerate(CATATAN, 1):
            _par(doc, f"{n}. {c}", ukuran=7)
        for teks in ("", pejabat.get("jabatan", ""), "", "", "", pejabat.get("nama", "")):
            p = _par(doc, teks)
            p.paragraph_format.left_indent = Mm(210)
            p.paragraph_format.keep_with_next = True
    return doc


# ---------- template monitoring umum (fase 1) ----------
def _paragraf(doc):
    return list(doc.element.body.iter(qn("w:p")))


def _teks(p):
    """(gabungan teks, [elemen w:t]) milik paragraf itu sendiri, tanpa isi kotak teks."""
    t = [x for r in p.iterchildren(qn("w:r"), qn("w:hyperlink"), qn("w:ins"))
         for x in r.iter(qn("w:t")) if not any(a.tag == qn("w:txbxContent") for a in x.iterancestors())]
    return "".join(x.text or "" for x in t), t


def _ganti(p, pola, baru):
    """Ganti kecocokan regex (grup 1) walau teksnya terpecah di banyak run."""
    gabung, t = _teks(p)
    m = re.search(pola, gabung)
    if not m:
        return False
    a, z = m.span(1)
    pos, ditulis = 0, False
    for x in t:
        s = x.text or ""
        awal, akhir = pos, pos + len(s)
        pos = akhir
        if akhir <= a or awal >= z:
            continue
        kiri, kanan = s[:max(a - awal, 0)], s[z - awal:] if akhir > z else ""
        x.text = kiri + ("" if ditulis else baru) + kanan
        x.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        ditulis = True
    return ditulis


# Keterangan foto memakai pakem formulir: isi kolom kriteria (tabel) atau judul lampiran,
# bukan teks terdekat sebelum gambar (sering meleset satu).
PAKEM_BARIS = (
    ("tanda nama", "Foto lokasi", "Papan nama perusahaan"),
    ("tersedia ruang hanggar", "Foto lokasi", "Ruang hanggar"),
    ("diakses langsung", "Foto lokasi", "Akses jalan ke lokasi"),
    ("batas-batas", "Foto lokasi", "Batas-batas lokasi"),
    ("tidak berhubungan", "Foto lokasi", "Tidak berhubungan dengan bangunan lain"),
    ("mencakup pencatatan", "IT Inventory", "Tangkapan layar pencatatan"),
    ("pengeluaran barang yang dapat diunduh", "IT Inventory", "Tangkapan layar pencatatan"),
    ("direkam", "CCTV", "Hasil rekaman CCTV"),
    ("cctv dapat diakses", "CCTV", "CCTV diakses online"),
)
PAKEM_LAMPIRAN = (
    (r"playback", "CCTV: Playback"),
    (r"live\s*view", "CCTV: Live View"),
    (r"pkpu|pailit", "Cek perkara PKPU/kepailitan (SIPP)"),
    (r"it\s*inventory", "IT Inventory"),
)


def _semua_teks(e):
    return "".join(t.text or "" for t in e.iter(qn("w:t"))).strip().lower()


def _kenali(blip, semua, i):
    baris = next((a for a in blip.iterancestors() if a.tag == qn("w:tr")), None)
    if baris is not None:
        sel = [_semua_teks(c) for c in baris.findall(qn("w:tc"))]
        kriteria = " ".join(sel[:2])
        for kunci, grup, label in PAKEM_BARIS:
            if kunci in kriteria:
                return grup, label
    else:
        for q in reversed(semua[max(0, i - 12):i + 1]):
            t = _semua_teks(q)
            for pola, label in PAKEM_LAMPIRAN:
                if re.search(pola, t):
                    return "Lampiran", label
    return "Lainnya", "Foto lain (cek di Word)"


def gambar_template(isi: bytes):
    """Daftar gambar berurutan beserta kelompok dan keterangannya."""
    doc = Document(io.BytesIO(isi))
    hasil, semua = [], _paragraf(doc)
    for i, p in enumerate(semua):
        for b in p.iter(qn("a:blip")):
            rid = b.get(qn("r:embed"))
            if rid:
                grup, label = _kenali(b, semua, i)
                hasil.append({"grup": grup, "label": label, "rid": rid})
    kembar = {}
    for g in hasil:
        if not g["label"].startswith(("Cek perkara", "Foto lain")):
            kembar.setdefault((g["grup"], g["label"]), []).append(g)
    for (_, label), daftar in kembar.items():
        if label == "Ruang hanggar":
            for n, g in enumerate(daftar):
                g["label"] += (": tampak luar", ": tampak dalam")[n] if n < 2 else f" ({n + 1})"
        elif len(daftar) > 1:
            for n, g in enumerate(daftar, 1):
                g["label"] += f" ({n})"
    return hasil


def tanpa_sipp(doc):
    """Buang halaman cek SIPP dan kalimat kesimpulan yang menyebutnya, kalau SIPP tidak dicek."""
    isi = doc.element.body
    for p in list(isi.iter(qn("w:p"))):
        t = _semua_teks(p)
        if p.getparent() is not isi and re.search(r"pkpu|pailit", t) and "sipp" in t:
            sel = p.getparent()
            sel.remove(p)
            if sel.find(qn("w:p")) is None:  # sel tabel wajib punya paragraf
                sel.append(sel.makeelement(qn("w:p"), {}))
    anak = list(isi)
    awal = next((i for i, e in enumerate(anak) if e.tag == qn("w:p") and re.search(r"pkpu|pailit", _semua_teks(e))), None)
    if awal is None:
        return doc
    buang = []
    for e in anak[awal:]:
        if e.tag != qn("w:p") or next(e.iter(qn("w:sectPr")), None) is not None:
            break
        if re.search(r"playback|live\s*view|it\s*inventory", _semua_teks(e)):
            break
        buang.append(e)
    # baris kosong dan pemisah halaman tepat sebelum judulnya, supaya tidak tersisa halaman kosong
    for e in reversed(anak[:awal]):
        if e.tag != qn("w:p") or _semua_teks(e) or next(e.iter(qn("a:blip")), None) is not None \
                or next(e.iter(qn("w:sectPr")), None) is not None:
            break
        buang.append(e)
    for e in buang:
        isi.remove(e)
    return doc


# Tangkapan layar yang sama dipasang dua kali (kecil di formulir, besar di lampiran): satu unggahan saja.
PASANGAN = (
    ("Tangkapan layar pencatatan (1)", "IT Inventory (1)", "IT Inventory", "IT Inventory: Pemasukan", "poin 8"),
    ("Tangkapan layar pencatatan (2)", "IT Inventory (2)", "IT Inventory", "IT Inventory: Pengeluaran", "poin 8"),
    ("CCTV diakses online", "CCTV: Live View", "CCTV", "CCTV: Live View", "poin 15"),
    ("Hasil rekaman CCTV", "CCTV: Playback", "CCTV", "CCTV: Playback", "poin 16"),
)


def kartu_gambar(gambar):
    """Kartu unggah: n = posisi utama (versi lampiran bila ada), semua = posisi yang diisi."""
    posisi = {g["label"]: n for n, g in enumerate(gambar)}
    kartu, sudah = [], set()
    for n, g in enumerate(gambar):
        if n in sudah:
            continue
        k = {"n": n, "semua": [n], "grup": g["grup"], "label": g["label"], "ket": ""}
        if g["label"].startswith("Cek perkara"):
            k["grup"] = "Cek perkara"
        for form, lampiran, grup, label, poin in PASANGAN:
            if g["label"] in (form, lampiran):
                semua = [posisi[x] for x in (lampiran, form) if x in posisi]
                ket = f"Dipakai di {poin} dan lampiran" if len(semua) > 1 else ""
                k = {"n": semua[0], "semua": semua, "grup": grup, "label": label, "ket": ket}
                break
        sudah.update(k["semua"])
        kartu.append(k)
    return kartu


def sebar_foto(foto, kartu):
    """Satu foto untuk semua posisi dalam kartunya; kalau keduanya terisi, versi lampiran yang dipakai."""
    for k in kartu:
        isi = next((foto[n] for n in k["semua"] if n in foto), None)
        if isi is not None:
            foto.update({n: isi for n in k["semua"]})
    return foto


def blob_gambar(isi: bytes, n: int):
    doc = Document(io.BytesIO(isi))
    bagian = doc.part.related_parts[gambar_template(isi)[n]["rid"]]
    return bagian.blob, bagian.content_type


def _pasang_gambar(doc, blip, data):
    rid, gambar = doc.part.get_or_add_image(io.BytesIO(data))
    blip.set(qn("r:embed"), rid)
    induk = next((a for a in blip.iterancestors() if a.tag in (qn("wp:inline"), qn("wp:anchor"))), None)
    if induk is None:
        return
    kotak = induk.find(qn("wp:extent"))
    cx, cy = int(kotak.get("cx")), int(kotak.get("cy"))
    skala = min(cx / gambar.px_width, cy / gambar.px_height)  # muat di kotak lama, tidak gepeng
    w, h = int(gambar.px_width * skala), int(gambar.px_height * skala)
    pic = next(a for a in blip.iterancestors() if a.tag == qn("pic:pic"))
    for e in [kotak, *pic.iter(qn("a:ext"))]:
        if e.get("cx") is not None:
            e.set("cx", str(w))
            e.set("cy", str(h))
    for potong in pic.iter(qn("a:srcRect")):
        potong.attrib.clear()


def _centang(p, aktif):
    """Warnai kotak kesimpulan (bentuk Word dan cadangan VML-nya)."""
    for sp in p.iter("{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}spPr"):
        isi = sp.find(qn("a:solidFill"))
        if isi is not None:
            for anak in list(isi):
                isi.remove(anak)
            warna = OxmlElement("a:srgbClr")
            warna.set("val", "00B050" if aktif else "FFFFFF")
            isi.append(warna)
    for v in p.iter("{urn:schemas-microsoft-com:vml}rect"):
        v.set("fillcolor", "#00b050" if aktif else "white")


def fase1(isi: bytes, periode, isian, ringkas, foto):
    """foto = {nomor gambar: bytes}. -> (Document, daftar peringatan)"""
    doc = Document(io.BytesIO(isi))
    peringatan = []
    lap, rentang = label_periode(periode)
    semua = _paragraf(doc)

    pelaksanaan, cctv, putar = (isian.get(k, "").strip() for k in ("pelaksanaan", "tgl_cctv", "tgl_putar"))
    kesimpulan = isian.get("kesimpulan", "")
    ada = set()
    for p in semua:
        t = _teks(p)[0]
        if "dokumen nihil" in t:
            _ganti(p, r"(\s*\(dokumen nihil\))", "")
        if pelaksanaan and _ganti(p, r"Tanggal pelaksanaan\s*:\s*(.*)$", pelaksanaan):
            ada.add("pelaksanaan")
        _ganti(p, r"periode (\d{1,2} s\.d\. \d{1,2} \w+ \d{4})", rentang)
        if cctv and _ganti(p, r"diakses tanggal (\d{1,2} \w+ \d{4})", cctv):
            ada.add("cctv")
        if putar:
            _ganti(p, r"playback tanggal (\d{1,2} \w+ \d{4})", putar)
        for n, frasa in (("1", "Telah Sesuai"), ("2", "perbaikan data baru"), ("3", "ketidaksesuaian pada check list")):
            if kesimpulan and "Hasil Monitoring Umum" in t and frasa in t:
                _centang(p, kesimpulan == n)
                ada.add("kesimpulan")
                if n == "3" and isian.get("nomor_cek"):
                    _ganti(p, r"nomor\s*(.*)$", " " + isian["nomor_cek"] if kesimpulan == "3" else "")
    if pelaksanaan and "pelaksanaan" not in ada:
        peringatan.append("Baris 'Tanggal pelaksanaan' tidak ditemukan di template")

    # Daftar populasi per jenis dokumen
    pola = r"-\s*BC\s*([\d.]+(?:\s*(?:in|out))?)\s*:\s*(\d+)\s*dokumen"
    baris = [(p, m) for p in semua if (m := re.search(pola, _teks(p)[0], re.I))]
    if baris:
        contoh = copy.deepcopy(baris[-1][0])
        sisa = {r["jenis"].upper(): r["populasi"] for r in ringkas}
        for p, m in baris:
            j = re.sub(r"\s+", " ", m.group(1).strip().upper())
            _ganti(p, r":\s*(\d+)\s*dokumen", str(sisa.pop(j, 0)))
        akhir = baris[-1][0]
        for j, n in sisa.items():
            p = copy.deepcopy(contoh)
            _ganti(p, r"(BC\s*[\d.]+(?:\s*(?:in|out))?)", nama_jenis(j))
            _ganti(p, r":\s*(\d+)\s*dokumen", str(n))
            akhir.addnext(p)
            akhir = p
    else:
        peringatan.append("Daftar populasi '- BC x : n dokumen' tidak ditemukan di template")

    blip = [b for p in semua for b in p.iter(qn("a:blip")) if b.get(qn("r:embed"))]
    for n, data in foto.items():
        if n < len(blip):
            _pasang_gambar(doc, blip[n], data)
    return doc, peringatan


def ke_bytes(doc):
    keluar = io.BytesIO()
    doc.save(keluar)
    return keluar.getvalue()
