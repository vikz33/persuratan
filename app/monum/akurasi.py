"""Akurasi IT-CEISA: rekap jumlah dokumen semua perusahaan yang laporan Monum-nya sudah siap."""
import calendar
import io

from fastapi import APIRouter, HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .. import pratinjau
from ..datakb import BULAN, setelan
from .baca import nama_jenis
from .rute import M, XLSX, hitung, kerja, master, muat, pejabat, unduhan

router = APIRouter(prefix="/api/monum/akurasi")
BAGIAN = [("JUMLAH DOKUMEN PEMASUKAN", ["1.6", "2.3", "2.4", "2.6.2", "2.7 IN", "3.3", "4.0"], "70AD47"),
          ("JUMLAH DOKUMEN PENGELUARAN", ["2.5", "2.6.1", "2.7 OUT", "2.8", "3.0", "4.1", "P3BET"], "FFC000")]
SUB = ["CEISA LAMA", "CEISA 4.0", "IT INV."]
SAH = ("sesuai", "catatan")


def judul_jenis(j):
    return nama_jenis(j).replace(" in", " In").replace(" out", " Out")


def daftar(periode):
    """Tiap perusahaan diawasi beserta alasan kalau belum bisa dimasukkan."""
    semua, hasil = master(periode), []
    for pt in muat(M / "diawasi.json", []):
        r = {"kunci": pt, "nama": semua.get(pt, {}).get("nama", pt), "alasan": ""}
        if pt not in semua:
            r["alasan"] = "Tidak ada di file master bulan ini"
        elif not muat(kerja(periode, pt) / "it.json", {}).get("berkas"):
            r["alasan"] = "File IT belum diunggah"
        else:
            belum = sum(len(x["wajib"]) for x in hitung(periode, pt)[2])
            if belum:
                r["alasan"] = f"{belum} dokumen belum diverifikasi"
        hasil.append(r)
    return hasil


def jumlah(dok, keputusan):
    """{jenis: [CEISA 4.0, IT]}. Diverifikasi sesuai = terhitung di keduanya."""
    hasil = {}
    for d in dok:
        h = keputusan.get(d["kunci"], {}).get("hasil")
        if h == "batal":
            continue
        n = hasil.setdefault(d["jenis"], [0, 0])
        n[0] += d["ada_c"] or h in SAH
        n[1] += d["ada_i"] or h in SAH
    return hasil


def susun(periode, pt: str):
    cek_siap = {r["kunci"]: r for r in daftar(periode)}
    pilihan = [k for k in cek_siap if k in set(pt.split(","))]
    if not pilihan:
        raise HTTPException(400, "Pilih minimal satu perusahaan")
    baris = []
    for k in pilihan:
        if cek_siap[k]["alasan"]:
            raise HTTPException(400, f"{cek_siap[k]['nama']}: {cek_siap[k]['alasan']}")
        nama, dok, _, keputusan, _ = hitung(periode, k)
        nama = nama if nama.upper().startswith("PT") else f"PT {nama}"
        baris.append((nama, jumlah(dok, keputusan)))
    baris.sort()
    th, bl = int(periode[:4]), int(periode[5:])
    lapor = (th + bl // 12, bl % 12)  # laporan dibuat bulan berikutnya
    judul = [f"LAPORAN DATA UJI AKURASI IT INVENTORY PADA CLUSTER {setelan()['cluster'].upper()}",
             f"PERIODE : {BULAN[lapor[1]].upper()} {lapor[0]}",
             f"CUT OFF DATA TANGGAL 01 S.D. {calendar.monthrange(th, bl)[1]} {BULAN[bl - 1].upper()} {th}"]
    return judul, baris, f"Akurasi IT-CEISA {BULAN[lapor[1]]} {lapor[0]}"


def angka_baris(isi, jenis):
    return [x for j in jenis for x in (0, *isi.get(j, (0, 0)))]


def excel(judul, baris, penanda):
    wb = Workbook()
    ws = wb.active
    ws.title = "Akurasi"
    tipis, tebal = Side(style="thin"), Side(style="medium")
    tengah = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def sel(r, c, v, b=False, rata=tengah, warna=None):
        x = ws.cell(r, c, v)
        x.font, x.alignment = Font(name="Cambria", size=10, bold=b), rata
        if x.data_type == "f":
            x.data_type = "s"
        if warna:
            x.fill = PatternFill("solid", fgColor=warna)
        return x

    akhir = 2 + len(BAGIAN[0][1]) * 3
    for i, teks in enumerate(judul, 1):
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=akhir)
        sel(i, 1, teks, True)
    r = 5
    for kepala, jenis, warna in BAGIAN:
        atas = r
        for c, teks in ((1, "NO"), (2, "NAMA PERUSAHAAN")):
            ws.merge_cells(start_row=r, start_column=c, end_row=r + 2, end_column=c)
            sel(r, c, teks, True)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=akhir)
        sel(r, 3, kepala, True, warna=warna)
        for n, j in enumerate(jenis):
            c = 3 + n * 3
            ws.merge_cells(start_row=r + 1, start_column=c, end_row=r + 1, end_column=c + 2)
            sel(r + 1, c, judul_jenis(j), True, warna=warna)
            for i, sub in enumerate(SUB):
                sel(r + 2, c + i, sub, True)
        ws.row_dimensions[r + 2].height = 27
        r += 3
        for no, (nama, isi) in enumerate(baris, 1):
            sel(r, 1, no, rata=Alignment(horizontal="right"))
            sel(r, 2, nama, rata=Alignment(horizontal="left"))
            for i, v in enumerate(angka_baris(isi, jenis)):
                sel(r, 3 + i, v, rata=Alignment(horizontal="right")).number_format = '#,##0;-#,##0;"-"'
            r += 1
        for row in ws.iter_rows(min_row=atas, max_row=r - 1, max_col=akhir):
            for x in row:  # garis tebal memisahkan tiap jenis dokumen
                k = x.column
                x.border = Border(top=tipis, bottom=tipis, left=tebal if k >= 3 and (k - 3) % 3 == 0 or k == 1 else tipis,
                                  right=tebal if k == akhir else tipis)
        r += 2
    for i, teks in enumerate(("Ditandatangani secara elektronik", penanda), 3):
        x = ws.cell(r + i, akhir - 4, teks)
        x.font = Font(name="Cambria", size=10, color="A6A6A6" if i == 3 else "000000")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 5, 42
    for c in range(3, akhir + 1):
        ws.column_dimensions[ws.cell(7, c).column_letter].width = 8
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = 0.3
    keluar = io.BytesIO()
    wb.save(keluar)
    return keluar.getvalue()


def pdf(judul, baris, penanda):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table
    except ImportError:
        raise HTTPException(500, "Pustaka PDF belum terpasang. Tutup aplikasi, sambungkan internet, lalu jalankan pasang lagi.")
    from xml.sax.saxutils import escape

    t = ParagraphStyle("j", fontName="Times-Bold", fontSize=9, leading=12, alignment=1)
    ttd = ParagraphStyle("t", fontName="Times-Roman", fontSize=8, leading=11, leftIndent=590)
    isi_hal = [Paragraph(escape(x), t) for x in judul] + [Spacer(1, 16)]
    lebar = [22, 164] + [28.5] * 21
    for kepala, jenis, warna in BAGIAN:
        data = [["NO", "NAMA PERUSAHAAN", kepala] + [""] * 20,
                ["", ""] + [x for j in jenis for x in (judul_jenis(j), "", "")],
                ["", ""] + ["CEISA\nLAMA", "CEISA\n4.0", "IT INV."] * 7]
        for no, (nama, isi) in enumerate(baris, 1):
            nm = Paragraph(escape(nama), ParagraphStyle("n", fontName="Times-Roman", fontSize=7, leading=8))
            data.append([no, nm] + [f"{v:,}".replace(",", ".") if v else "-" for v in angka_baris(isi, jenis)])
        w = colors.HexColor(f"#{warna}")
        gaya = [("FONT", (0, 0), (-1, 2), "Times-Bold", 6.5, 8), ("FONT", (0, 3), (-1, -1), "Times-Roman", 7, 8),
                ("ALIGN", (0, 0), (-1, 2), "CENTER"), ("ALIGN", (2, 3), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
                ("SPAN", (0, 0), (0, 2)), ("SPAN", (1, 0), (1, 2)), ("SPAN", (2, 0), (-1, 0)),
                ("BACKGROUND", (2, 0), (-1, 1), w), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("BOX", (0, 0), (-1, -1), 1.2, colors.black)]
        for n in range(7):
            gaya += [("SPAN", (2 + n * 3, 1), (4 + n * 3, 1)),
                     ("LINEBEFORE", (2 + n * 3, 1), (2 + n * 3, -1), 1.2, colors.black)]
        isi_hal += [Table(data, colWidths=lebar, style=gaya, repeatRows=3), Spacer(1, 22)]
    isi_hal.append(KeepTogether([Spacer(1, 40), Paragraph("<font color='#a6a6a6'>Ditandatangani secara elektronik</font>", ttd),
                                 Paragraph(escape(penanda), ttd)]))
    keluar = io.BytesIO()
    SimpleDocTemplate(keluar, pagesize=landscape(A4), leftMargin=20, rightMargin=20, topMargin=40,
                      bottomMargin=30, title=judul[0]).build(isi_hal)
    return keluar.getvalue()


@router.get("/{periode}")
def lihat(periode: str):
    return {"cluster": setelan()["cluster"], "baris": daftar(periode)}


@router.get("/{periode}/{jenis}")
def unduh(periode: str, jenis: str, pt: str = ""):
    if jenis not in ("excel", "pdf", "pratinjau"):
        raise HTTPException(404, "Tidak dikenal")
    judul, baris, nama = susun(periode, pt)
    penanda = pejabat()["nama"]
    if jenis == "pratinjau":
        return pratinjau.halaman(pdf(judul, baris, penanda))
    if jenis == "excel":
        return unduhan(excel(judul, baris, penanda), XLSX, f"{nama}.xlsx")
    return unduhan(pdf(judul, baris, penanda), "application/pdf", f"{nama}.pdf")
