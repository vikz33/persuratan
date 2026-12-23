"""Data KB: kompilasi data tiap perusahaan Kawasan Berikat. Semua disimpan di data/kb di komputer ini."""
import io
import re
import time
from datetime import date

from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side

from . import pratinjau
from .monum.rute import DATA, M, XLSX, master, muat, tulis, unduhan

KB = DATA / "kb"
router = APIRouter(prefix="/api/kb")
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
         "Oktober", "November", "Desember"]
# urutan kolom C..L pada format laporan
KOLOM = ["awal_wna", "awal_tetap", "awal_tidak", "jalan_wna", "jalan_tetap", "jalan_tidak",
         "impor", "ekspor30", "ekspor27", "masuk27"]
ORANG, AKUMULASI = KOLOM[:6], KOLOM[6:]
JUDUL = "Laporan Perusahaan KB pada Cluster {cluster} KPPBC TMP A Marunda"
KETERANGAN = """Keterangan:
 *) Awal periode:
  1) Awal tahun -> apabila perusahaan mendapatkan fasilitas sebelum tahun berjalan
  2) Awal periode setelah perusahaan beroperasi (melakukan impor dan ekspor langsung/ tidak langsung) -> apabila perusahaan mendapatkan fasilitas mulai pada periode tahun berjalan

 **) Nilai BC 2.3 dalam CIF tidak termasuk impor barang modal

 - Cut off data yang digunakan adalah tanggal 1 Januari {tahun} s.d. 20 {bulan} {tahun}"""
RUPIAH = '_-"Rp"* #,##0.00_-;\\-"Rp"* #,##0.00_-;_-"Rp"* "-"_-;_-@_-'


# ---------- membaca angka dari PT ----------
def angka(v, bulat=False):
    """-> (nilai atau None, teks asli kalau ditulis sebagai teks, "" | "kosong" | "salah")."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, "", "kosong"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if bulat and v != int(v):
            return None, str(v), "salah"
        return (int(v) if bulat else round(float(v), 2)), "", ""
    asli = str(v).strip()[:80]
    s = asli.lower().replace("\xa0", " ")
    if s.strip(" .") in ("-", "–", "—", "nihil", "nol", "rp -", "rp-"):
        return 0, asli, ""
    s = re.sub(r"rp\.?|idr|orang|org\b|\s|'", "", s)
    s = re.sub(r"[.,][-–]+$", "", s)
    if s in ("-", "–"):
        return 0, asli, ""
    if not re.fullmatch(r"-?\d[\d.,]*", s):
        return None, asli, "salah"
    tanda, s = (-1, s[1:]) if s.startswith("-") else (1, s)
    s = s.rstrip(".,")
    pemisah = [c for c in s if c in ".,"]
    desimal = ""
    if pemisah:
        akhir = pemisah[-1]
        ekor = len(s) - s.rfind(akhir) - 1
        if len(set(pemisah)) == 2 or (len(pemisah) == 1 and (ekor != 3 or s.startswith("0" + akhir))):
            desimal = akhir
    utuh, _, pecahan = s.rpartition(desimal) if desimal else (s, "", "")
    grup = re.split(r"[.,]", utuh)
    if len(set(c for c in utuh if c in ".,")) > 1 or (len(grup) > 1 and (len(grup[0]) > 3 or any(len(g) != 3 for g in grup[1:]))):
        return None, asli, "salah"
    nilai = tanda * float("".join(grup) + ("." + pecahan if pecahan else ""))
    if bulat:
        return (int(nilai), asli, "") if nilai == int(nilai) else (None, asli, "salah")
    return round(nilai, 2), asli, ""


def kunci(nama):
    return re.sub(r"[^A-Z0-9]", "", re.sub(r"\bPT\b\.?|\(.*?\)", " ", str(nama).upper()))


def _lembar(isi: bytes, nama_file: str):
    """Hasilkan tiap sheet sebagai daftar baris nilai."""
    if nama_file.lower().endswith(".xls"):
        import xlrd
        for s in xlrd.open_workbook(file_contents=isi).sheets():
            yield [[c if c != "" else None for c in s.row_values(i)] for i in range(s.nrows)]
        return
    nilai = load_workbook(io.BytesIO(isi), data_only=True)
    rumus = load_workbook(io.BytesIO(isi))
    for ws in nilai.worksheets:
        baris = []
        for i, row in enumerate(ws.iter_rows(max_row=min(ws.max_row, 500), max_col=min(ws.max_column, 40)), 1):
            r = []
            for c in row:
                v = c.value
                if v is None:  # rumus yang belum dihitung Excel: hanya jumlah angka biasa
                    f = str(rumus[ws.title].cell(i, c.column).value or "")
                    if re.fullmatch(r"=\s*\d+(\.\d+)?(\s*\+\s*\d+(\.\d+)?)*", f):
                        v = sum(float(x) for x in f[1:].split("+"))
                r.append(v)
            baris.append(r)
        yield baris


def baca_file(isi: bytes, nama_file: str):
    for baris in _lembar(isi, nama_file):
        kepala = next(((i, j) for i, r in enumerate(baris) for j, v in enumerate(r)
                       if isinstance(v, str) and v.strip().lower() == "nama perusahaan"), None)
        if not kepala:
            continue
        i0, j = kepala
        hasil = []
        for r in baris[i0 + 1:]:
            r = list(r) + [None] * (j + 11)
            if any(isinstance(v, str) and v.strip().lower().startswith("keterangan") for v in r[:j + 1]):
                break
            nama = r[j] if isinstance(r[j], str) else ""
            terisi = any(angka(v)[2] == "" for v in r[j + 1:j + 11])  # teks judul kolom bukan angka
            if len(kunci(nama)) < 4:
                if not terisi:
                    continue
                nama = ""  # angka ada, nama PT belum ditulis
            data = {"nama": " ".join(nama.split())[:120], "nilai": {}, "asli": {}, "salah": []}
            for k, v in zip(KOLOM, r[j + 1:j + 11]):
                n, asli, status = angka(v, k in ORANG)
                data["nilai"][k] = n
                if asli:
                    data["asli"][k] = asli
                if status == "salah":
                    data["salah"].append(k)
            hasil.append(data)
        if hasil or any(isinstance(v, str) and v.startswith("Petunjuk:") for r in baris for v in r):
            return hasil
    raise HTTPException(400, f"{nama_file}: tidak ada baris di bawah kolom 'Nama Perusahaan'")


# ---------- penyimpanan ----------
def cek(periode):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", periode):
        raise HTTPException(400, "Bulan tidak valid")


def setelan():
    s = {"judul": JUDUL, "cluster": "CAK-12", "pbc": "", "nip": "", "pakai_monum": False, "daftar": [],
         **muat(KB / "pengaturan.json", {})}
    s["judul"] = s["judul"].replace("{cluster}", s["cluster"])
    pejabat = muat(DATA / "pengaturan.json", {})  # nama dan NIP satu untuk semua menu
    lama = {k: s[asal] for k, asal in (("nama", "pbc"), ("nip", "nip")) if s[asal] and k not in pejabat}
    if lama:
        pejabat |= lama
        tulis(DATA / "pengaturan.json", pejabat)
    s["pbc"], s["nip"] = pejabat.get("nama", ""), pejabat.get("nip", "")
    return s


def pola_judul(judul, cluster):
    """Nama cluster di judul disimpan sebagai penanda supaya ikut kolom Cluster."""
    return judul.replace(cluster, "{cluster}") if cluster else judul


def simpan_setelan(s):
    tulis(KB / "pengaturan.json", {**s, "judul": pola_judul(s["judul"], s["cluster"])})


def bulan(periode):
    cek(periode)
    return muat(KB / "bulan" / f"{periode}.json", {})


def simpan_bulan(periode, isi):
    tulis(KB / "bulan" / f"{periode}.json", isi)


def nama_pt(nama):
    return nama if re.match(r"(?i)\s*PT\b", nama) else f"PT {nama}"


def daftar_pt(s):
    if not s["pakai_monum"]:
        return [(kunci(n), n) for n in s["daftar"]]
    nama = {}
    for p in sorted((M / "master").glob("*.json.gz")):
        try:
            nama.update({k: v["nama"] for k, v in master(p.name[:7]).items()})
        except HTTPException:
            pass
    return [(kunci(nama.get(k, k)), nama_pt(nama.get(k, k))) for k in muat(M / "diawasi.json", [])]


def sebelumnya(periode, k):
    """Data bulan terakhir sebelum ini pada tahun yang sama (akumulasi mulai lagi tiap Januari)."""
    for p in sorted((KB / "bulan").glob(f"{periode[:4]}-*.json"), reverse=True):
        if p.stem < periode and k in (d := muat(p, {})):
            return p.stem, d[k]
    return None, None


def baris_laporan(periode):
    s, data = setelan(), bulan(periode)
    urut = daftar_pt(s)
    semua = dict(urut)
    for k, d in data.items():
        semua.setdefault(k, d["nama"])
    hasil = []
    for k, nama in semua.items():
        d = data.get(k)
        r = {"kunci": k, "nama": d["nama"] if d else nama, "entri": bool(d), "di_daftar": k in dict(urut),
             "ada": bool(d) and (bool(d["salah"]) or any(v is not None for v in d["nilai"].values())),
             "nilai": dict.fromkeys(KOLOM), "asli": {}, "salah": [], "turun": {}}
        if d:
            lalu_p, lalu = sebelumnya(periode, k)
            turun = {c: lalu["nilai"][c] for c in AKUMULASI
                     if lalu and d["nilai"].get(c) is not None and lalu["nilai"].get(c) is not None
                     and d["nilai"][c] < lalu["nilai"][c]}
            r |= {"nilai": d["nilai"], "asli": d["asli"], "salah": d["salah"], "turun": turun}
        hasil.append(r)
    return hasil


@router.get("/info/{periode}")
def info(periode: str):
    return {"setelan": setelan(), "baris": baris_laporan(periode)}


@router.put("/setelan")
def ubah_setelan(isi: dict = Body(...)):
    s = setelan()
    if "cluster" in isi:  # judul ikut berganti
        cluster = " ".join(str(isi["cluster"]).split())[:30] or "CAK-12"
        s["judul"] = pola_judul(s["judul"], s["cluster"]).replace("{cluster}", cluster)
        s["cluster"] = cluster
    for k in ("judul", "pbc", "nip"):
        if k in isi:
            s[k] = str(isi[k]).strip()[:200]
    if "pakai_monum" in isi:
        s["pakai_monum"] = isi["pakai_monum"] is True
    if isinstance(isi.get("daftar"), list):
        unik = {kunci(n): " ".join(str(n).split())[:120] for n in isi["daftar"] if len(kunci(n)) >= 4}
        s["daftar"] = list(unik.values())[:100]
    simpan_setelan(s)
    if "pbc" in isi or "nip" in isi:
        pejabat = muat(DATA / "pengaturan.json", {})
        if "pbc" in isi:
            pejabat["nama"] = s["pbc"]
        pejabat["nip"] = s["nip"]
        tulis(DATA / "pengaturan.json", pejabat)
    return s


@router.post("/{periode}/unggah")
def unggah(periode: str, berkas: list[UploadFile] = File(...)):
    data, masuk, gagal = bulan(periode), [], []
    for f in berkas:
        nama = (f.filename or "file.xlsx")[:120]
        try:
            isi = f.file.read(10 * 1024 * 1024 + 1)
            if len(isi) > 10 * 1024 * 1024:
                raise HTTPException(400, f"{nama}: terlalu besar")
            isian = [d for d in baca_file(isi, nama) if d["salah"] or any(v is not None for v in d["nilai"].values())]
            if not isian:  # baris PT yang kosong diabaikan; beri tahu hanya kalau seluruh file kosong
                gagal.append(f"{nama}: belum ada angka yang diisi")
            for d in isian:
                if not d["nama"]:
                    gagal.append(f"{nama}: nama perusahaan belum ditulis")
                    continue
                data[kunci(d["nama"])] = d | {"file": nama, "waktu": time.time()}  # yang terbaru menggantikan
                masuk.append(d["nama"])
        except HTTPException as e:
            gagal.append(e.detail)
        except Exception:
            gagal.append(f"{nama}: bukan file Excel yang bisa dibaca")
    simpan_bulan(periode, data)
    catat(masuk)
    return {"masuk": masuk, "gagal": gagal}


def catat(nama_baru):
    """Tambahkan ke daftar sendiri, supaya bulan berikutnya terlihat siapa yang belum kirim."""
    s = setelan()
    ada = {kunci(n) for n in s["daftar"]}
    for n in nama_baru:
        if kunci(n) not in ada:
            ada.add(kunci(n))
            s["daftar"].append(n)
    simpan_setelan(s)


def entri(nama):
    return {"nama": nama, "nilai": dict.fromkeys(KOLOM), "asli": {}, "salah": []}


@router.post("/{periode}/pt")
def tambah_pt(periode: str, isi: dict = Body(...)):
    nama = " ".join(str(isi.get("nama", "")).split())[:120]
    if len(kunci(nama)) < 4:
        raise HTTPException(400, "Nama perusahaan terlalu pendek")
    data = bulan(periode)
    if kunci(nama) in data:
        raise HTTPException(400, "Perusahaan itu sudah ada di tabel")
    data[kunci(nama)] = entri(nama)
    simpan_bulan(periode, data)
    catat([nama])
    return {}


@router.put("/{periode}/pt/{k}")
def ubah_angka(periode: str, k: str, isi: dict = Body(...)):
    data = bulan(periode)
    c = isi.get("kolom")
    daftar = dict(daftar_pt(setelan()))
    if (k not in data and k not in daftar) or c not in KOLOM:
        raise HTTPException(404, "Data tidak ditemukan")
    n, _, status = angka(isi.get("teks"), c in ORANG)
    if status == "salah":
        raise HTTPException(400, "Angka tidak terbaca")
    d = data.setdefault(k, entri(daftar.get(k)))
    d["nilai"][c] = n
    d["asli"].pop(c, None)
    d["salah"] = [x for x in d["salah"] if x != c]
    simpan_bulan(periode, data)
    return {}


@router.delete("/{periode}/pt/{k}")
def hapus(periode: str, k: str):
    data = bulan(periode)
    data.pop(k, None)
    simpan_bulan(periode, data)
    return {}


# ---------- Excel ----------
def _buat(periode, baris, s, form=False):
    """baris = [(nama, nilai)]. form=True: template kosong untuk diisi satu PT."""
    wb = Workbook()
    ws = wb.active
    ws.title = BULAN[int(periode[5:]) - 1].lower()
    tipis = Side(style="thin")
    kotak = Border(top=tipis, bottom=tipis, left=tipis, right=tipis)
    tengah = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def tulis_sel(alamat, nilai, tebal=False, rata=None, ukuran=11):
        c = ws[alamat]
        c.value, c.font = nilai, Font(name="Calibri Light", size=ukuran, bold=tebal)
        if rata:
            c.alignment = rata
        if c.data_type == "f":  # nama dari file PT tidak boleh jadi rumus
            c.data_type = "s"
        return c

    for i, teks in enumerate((s["judul"], f"Periode : 01 Jan {periode[:4]} s.d. 20 {BULAN[int(periode[5:]) - 1]} {periode[:4]}",
                              f"PBC : {s['pbc']}"), 1):
        ws.merge_cells(f"A{i}:L{i}")
        tulis_sel(f"A{i}", teks, True, tengah, 12)
    kepala = {"A6:A9": "No", "B6:B9": "Nama Perusahaan", "C6:H6": "Jumlah Tenaga Kerja", "I6:L6": None,
              "C7:E7": "Awal Periode*", "F7:H7": "Periode Berjalan", "C8:C9": "WNA", "D8:E8": "WNI", "F8:F9": "WNA",
              "G8:H8": "WNI", "D9": "Tetap", "E9": "Tidak Tetap", "G9": "Tetap", "H9": "Tidak Tetap",
              "I7:I9": "Akumulasi Nilai Impor (BC 2.3) dalam Rupiah", "J7": "Terdapat BC 3.0 \n(Ekspor Langsung)",
              "J8:J9": "Akumulasi Nilai Ekspor (FOB) dalam Rupiah",
              "K7": "Terdapat BC 2.7 Keluar\n(Melakukan Ekspor Tidak Langsung)",
              "K8:K9": "Akumulasi Nilai Barang (BC 2.7 Keluar Tujuan Ekspor) dalam Rupiah",
              "L7:L9": "Akumulasi Nilai Barang\n(BC 2.7 masuk) dalam Rupiah"}
    for area, teks in kepala.items():
        if ":" in area:
            ws.merge_cells(area)
        tulis_sel(area.split(":")[0], teks, True, tengah)
    r = 10
    for no, (nama, nilai) in enumerate(baris, 1):
        tulis_sel(f"A{r}", no, rata=Alignment(horizontal="center"))
        b = tulis_sel(f"B{r}", nama)
        if form:
            b.fill, b.protection = PatternFill("solid", fgColor="FFF2A8"), Protection(locked=False)
        for i, k in enumerate(KOLOM):
            c = tulis_sel(f"{chr(ord('C') + i)}{r}", nilai.get(k), rata=Alignment(horizontal="center") if k in ORANG else None)
            c.number_format = "#,##0" if k in ORANG else RUPIAH
            if form:
                c.fill, c.protection = PatternFill("solid", fgColor="FFF2A8"), Protection(locked=False)
        r += 1
    for row in ws.iter_rows(min_row=6, max_row=r - 1, max_col=12):
        for c in row:
            c.border = kotak
    ws.merge_cells(f"A{r + 1}:L{r + 1}")
    ket = KETERANGAN.format(tahun=periode[:4], bulan=BULAN[int(periode[5:]) - 1])
    tulis_sel(f"A{r + 1}", ket, True, Alignment(vertical="top", wrap_text=True))
    ws.row_dimensions[r + 1].height = 135
    if form:
        ws.merge_cells(f"A{r + 2}:L{r + 2}")
        tulis_sel(f"A{r + 2}", "Petunjuk: tulis nama perusahaan dan isi kolom kuning dengan angka, tanpa Rp dan tanpa titik. "
                               f"Nilai rupiah adalah akumulasi sejak 1 Januari {periode[:4]}. Susunan tabel jangan diubah.", True)
        ws.protection.sheet = True
    else:
        tulis_sel(f"K{r + 2}", "Ditandatangani secara elektronik").font = Font(name="Calibri Light", size=11, color="A6A6A6")
        tulis_sel(f"K{r + 3}", s["pbc"])
        tulis_sel(f"K{r + 4}", f"NIP {s['nip']}" if s["nip"] else "")
    for kol, lebar in zip("ABCDEFGHIJKL", (6, 46, 10, 10, 12, 10, 10, 12, 31, 31, 31, 30)):
        ws.column_dimensions[kol].width = lebar
    ws.row_dimensions[7].height, ws.row_dimensions[9].height = 47, 32
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0
    keluar = io.BytesIO()
    wb.save(keluar)
    return keluar.getvalue()


@router.get("/{periode}/template")
def template(periode: str):
    cek(periode)
    label = f"{BULAN[int(periode[5:]) - 1]} {periode[:4]}"
    return unduhan(_buat(periode, [(None, {})], setelan(), form=True), XLSX, f"Template Data KB - {label}.xlsx")


def _isian(periode):
    baris = [(r["nama"], r["nilai"]) for r in baris_laporan(periode) if r["ada"]]
    if not baris:
        raise HTTPException(400, "Belum ada data perusahaan untuk bulan ini")
    return baris


def _pdf(periode, baris, s):
    """Susunan yang sama dengan Excel, dipakai untuk pratinjau."""
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

    tengah = ParagraphStyle("j", fontName="Helvetica-Bold", fontSize=9, leading=12, alignment=1)
    kecil = ParagraphStyle("k", fontName="Helvetica-Bold", fontSize=6, leading=7.5, alignment=1)
    biasa = ParagraphStyle("n", fontName="Helvetica", fontSize=6.5, leading=8)
    ket = ParagraphStyle("t", parent=biasa, fontName="Helvetica-Bold")
    P = lambda t, g=kecil: Paragraph(escape(t).replace("\n", "<br/>"), g)
    label = f"{BULAN[int(periode[5:]) - 1]} {periode[:4]}"
    isi = [P(x, tengah) for x in (s["judul"], f"Periode : 01 Jan {periode[:4]} s.d. 20 {label}", f"PBC : {s['pbc']}")]
    data = [[P("No"), P("Nama Perusahaan"), P("Jumlah Tenaga Kerja")] + [""] * 9,
            ["", "", P("Awal Periode*"), "", "", P("Periode Berjalan"), "", "", P("Akumulasi Nilai Impor (BC 2.3) dalam Rupiah"),
             P("Terdapat BC 3.0\n(Ekspor Langsung)"), P("Terdapat BC 2.7 Keluar\n(Melakukan Ekspor Tidak Langsung)"),
             P("Akumulasi Nilai Barang\n(BC 2.7 masuk) dalam Rupiah")],
            ["", "", P("WNA"), P("WNI"), "", P("WNA"), P("WNI"), "", "", P("Akumulasi Nilai Ekspor (FOB) dalam Rupiah"),
             P("Akumulasi Nilai Barang (BC 2.7 Keluar Tujuan Ekspor) dalam Rupiah"), ""],
            ["", "", "", P("Tetap"), P("Tidak Tetap"), "", P("Tetap"), P("Tidak Tetap"), "", "", "", ""]]
    for no, (nama, nilai) in enumerate(baris, 1):
        sel = []
        for k in KOLOM:
            v = nilai.get(k)
            if v is None:
                sel.append("")
            elif k in ORANG:
                sel.append(str(v))
            else:
                sel.append("Rp " + f"{v:,.2f}".translate(str.maketrans(",.", ".,")) if v else "Rp -")
        data.append([no, P(nama, biasa)] + sel)
    gaya = [("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("FONT", (0, 4), (-1, -1), "Helvetica", 6.5), ("ALIGN", (2, 4), (7, -1), "CENTER"),
            ("ALIGN", (8, 4), (-1, -1), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]
    for a, b in (((0, 0), (0, 3)), ((1, 0), (1, 3)), ((2, 0), (7, 0)), ((8, 0), (11, 0)), ((2, 1), (4, 1)), ((5, 1), (7, 1)),
                 ((2, 2), (2, 3)), ((3, 2), (4, 2)), ((5, 2), (5, 3)), ((6, 2), (7, 2)), ((8, 1), (8, 3)), ((9, 2), (9, 3)),
                 ((10, 2), (10, 3)), ((11, 1), (11, 3))):
        gaya.append(("SPAN", a, b))
    isi += [Spacer(1, 14), Table(data, colWidths=[18, 130] + [34] * 6 + [104, 104, 104, 104], style=gaya, repeatRows=4), Spacer(1, 10)]
    isi.append(P(KETERANGAN.format(tahun=periode[:4], bulan=BULAN[int(periode[5:]) - 1]), ket))
    ttd = ParagraphStyle("s", parent=biasa, leftIndent=560, fontSize=8, leading=11)
    isi += [Spacer(1, 24), Paragraph("<font color='#a6a6a6'>Ditandatangani secara elektronik</font>", ttd), P(s["pbc"], ttd),
            P(f"NIP {s['nip']}" if s["nip"] else "", ttd)]
    keluar = io.BytesIO()
    SimpleDocTemplate(keluar, pagesize=landscape(A4), leftMargin=14, rightMargin=14, topMargin=30, bottomMargin=24).build(isi)
    return keluar.getvalue()


@router.get("/{periode}/pratinjau")
def lihat_dulu(periode: str):
    cek(periode)
    return pratinjau.halaman(_pdf(periode, _isian(periode), setelan()))


@router.get("/{periode}/excel")
def excel(periode: str):
    return unduhan(_buat(periode, _isian(periode), setelan()), XLSX,
                   f"Data Kawasan Berikat {periode[:4]} {BULAN[int(periode[5:]) - 1]}.xlsx")
