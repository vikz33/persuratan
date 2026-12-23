"""API modul Monum. Semua data disimpan di folder data/monum di komputer ini."""
import gzip
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import zipfile
from pathlib import Path

from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from fastapi.responses import Response

from .. import ai
from . import baca, ekspor, format_it, padan

DATA = Path(os.environ.get("PERSURATAN_DATA", Path(__file__).parents[2] / "data"))
M = DATA / "monum"
for _d in ("master", "kerja", "template"):
    (M / _d).mkdir(parents=True, exist_ok=True)
router = APIRouter(prefix="/api/monum")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def muat(p: Path, default=None):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def tulis(p: Path, isi):
    p.parent.mkdir(parents=True, exist_ok=True)
    s = p.with_suffix(".tmp")
    s.write_text(json.dumps(isi, ensure_ascii=False), "utf-8")
    s.replace(p)


def unduhan(isi, tipe, nama):
    nama = re.sub(r"[^A-Za-z0-9 ._-]", "", nama)
    return Response(isi, media_type=tipe, headers={"Content-Disposition": f'attachment; filename="{nama}"'})


def cek(periode, pt=None):
    if not re.fullmatch(r"\d{4}-\d\d", periode) or (pt is not None and not re.fullmatch(r"[A-Z0-9]+", pt)):
        raise HTTPException(400, "Permintaan tidak valid")


def master(periode):
    cek(periode)
    p = M / "master" / f"{periode}.json.gz"
    if not p.exists():
        raise HTTPException(404, "File master periode ini belum diunggah")
    return gabung_manual(baca.gabung_pt(json.loads(gzip.decompress(p.read_bytes()))))


def gabung_manual(daftar):
    """Terapkan penggabungan nama yang dipilih pengguna di Pengaturan."""
    for asal, g in muat(M / "gabung.json", {}).items():
        v = daftar.pop(asal, None)
        if v:
            t = daftar.setdefault(g["ke"], {"nama": g["nama"], "baris": []})
            t["baris"] = t["baris"] + v["baris"]
    return daftar


def kerja(periode, pt):
    cek(periode, pt)
    return M / "kerja" / periode / pt


@router.get("/info")
def info():
    return {"periode": sorted((p.name[:7] for p in (M / "master").glob("*.json.gz")), reverse=True),
            "diawasi": muat(M / "diawasi.json", [])}


@router.post("/master")
def unggah_master(berkas: UploadFile = File(...)):
    try:
        periode, pt, peringatan = baca.baca_master(berkas.file.read())
    except Exception as e:
        raise HTTPException(400, f"Gagal membaca file master: {e}")
    (M / "master" / f"{periode}.json.gz").write_bytes(gzip.compress(json.dumps(pt).encode(), 5))
    return {"periode": periode, "peringatan": peringatan}


@router.get("/perusahaan/{periode}")
def perusahaan(periode: str):
    return sorted(({"kunci": k, "nama": v["nama"], "dok": len({(b[0], b[1]) for b in v["baris"]})}
                   for k, v in master(periode).items()), key=lambda x: x["nama"])


@router.put("/diawasi")
def simpan_diawasi(daftar: list = Body(...)):
    tulis(M / "diawasi.json", [k for k in daftar if isinstance(k, str) and re.fullmatch(r"[A-Z0-9]+", k)])
    return {}


def hitung(periode, pt):
    w = kerja(periode, pt)
    data = muat(w / "it.json", {})
    if not data.get("berkas"):
        raise HTTPException(404, "File IT Inventory belum diunggah")
    perusahaan = master(periode).get(pt)
    if not perusahaan:
        raise HTTPException(404, "Perusahaan tidak ada di file master")
    baris_it = [b for f in data["berkas"].values() for b in f["baris"]]
    dok = padan.padankan(perusahaan["baris"], baris_it, periode, muat(M / "satuan.json", {}))
    keputusan = muat(w / "keputusan.json", {})
    ringkas = padan.susun(dok, keputusan, data["benih"])
    return perusahaan["nama"], dok, ringkas, keputusan, data


AI = DATA / "ai.json"
MAKS_PASANGAN, PER_KIRIM = 300, 30


def beda_uraian(dok):
    """Semua pasangan uraian yang ditandai berbeda: (dokumen, baris IT, kunci, pasangan)."""
    for d in dok:
        for b in d["baris"]:
            ceisa = " + ".join(x[0] for x in b["c"])
            for x in b["i"]:
                if ceisa and not x[3]:
                    kunci = hashlib.sha1(json.dumps([ceisa, x[0]]).encode()).hexdigest()[:20]
                    yield d, x, kunci, (ceisa, x[0])


def tempel_ai(dok, nilai):
    """Tambahkan penilaian AI untuk ditampilkan saja; keputusan petugas tidak disentuh."""
    per_dok = {}
    for d, x, kunci, _ in beda_uraian(dok):
        v = nilai.get(kunci)
        x.append(v)
        per_dok.setdefault(d["kunci"], []).append(v)
    for d in dok:
        v = [x["nilai"] if x else None for x in per_dok.get(d["kunci"], [])]
        # "sama" hanya kalau semua baris sudah dinilai sama.
        d["ai"] = "beda" if "beda" in v else "ragu" if "ragu" in v else "sama" if v and None not in v else ""


@router.post("/kerja/{periode}/{pt}/ai-uraian")
def ai_uraian(periode: str, pt: str, isi: dict = Body(...)):
    ai.siap(AI, isi.get("setuju"))
    w = kerja(periode, pt)
    _, dok, _, _, _ = hitung(periode, pt)
    nilai = muat(w / "ai_uraian.json", {})
    belum = list({k: p for _, _, k, p in beda_uraian(dok) if k not in nilai}.items())
    masuk = 0
    for n in range(0, min(len(belum), MAKS_PASANGAN), PER_KIRIM):
        potong = belum[n:n + PER_KIRIM]
        for (k, _), v in zip(potong, ai.nilai_uraian(AI, [p for _, p in potong])):
            if v:
                nilai[k] = v
                masuk += 1
        tulis(w / "ai_uraian.json", nilai)  # yang sudah dinilai tidak hilang kalau berikutnya gagal
    return {"dinilai": masuk, "sisa": len(belum) - masuk}


def ringkas_temuan(dok, ringkas, keputusan):
    """Angka dihitung aplikasi, bukan AI."""
    jumlah = lambda h: sum(keputusan.get(d["kunci"], {}).get("hasil") == h for d in dok)
    per_masalah = {}
    for d in dok:
        for m in d["masalah"]:
            per_masalah[m] = per_masalah.get(m, 0) + 1
    baris = [f"Dokumen dipadankan: {sum(r['populasi'] for r in ringkas)}",
             f"Dokumen dengan perbedaan: {sum(bool(d['masalah']) for d in dok)}",
             *(f"- {m}: {n}" for m, n in per_masalah.items()),
             f"Belum diverifikasi: {sum(len(r['wajib']) for r in ringkas)}",
             f"Diverifikasi sesuai: {jumlah('sesuai')}", f"Sesuai dengan catatan: {jumlah('catatan')}",
             f"Tidak sesuai: {jumlah('tidak')}", f"Hold: {jumlah('hold')}"]
    return "\n".join(baris)


@router.post("/kerja/{periode}/{pt}/ai-ringkasan")
def ai_ringkasan(periode: str, pt: str, isi: dict = Body(...)):
    ai.siap(AI, isi.get("setuju"))
    nama, dok, ringkas, keputusan, _ = hitung(periode, pt)
    fakta = ringkas_temuan(dok, ringkas, keputusan)
    return {"teks": f"{nama}, data {periode}\n\n{ai.narasi_temuan(AI, fakta)}\n\n{fakta}"}


@router.post("/kerja/{periode}/{pt}/ai-pesan")
def ai_pesan(periode: str, pt: str, isi: dict = Body(...)):
    ai.siap(AI, isi.get("setuju"))
    nama, dok, _, keputusan, _ = hitung(periode, pt)
    beda = [d for d in dok if d["masalah"] and keputusan.get(d["kunci"], {}).get("hasil") in (None, "konfirmasi", "hold")]
    if not beda:
        raise HTTPException(400, "Tidak ada perbedaan yang perlu dikonfirmasi")
    pembuka, penutup = ai.pembuka_penutup(AI, len(beda))
    daftar = "\n".join(f"{n}. {baca.nama_jenis(d['jenis'])} nomor {d['nopen']}: {'; '.join(d['masalah'])}"
                       f"{ekspor.selisih_satuan(d).replace(chr(10), chr(10) + '   ')}" for n, d in enumerate(beda, 1))
    return {"teks": f"Kepada {nama}\n\n{pembuka}\n\n{daftar}\n\n{penutup}"}


def satuan_asing(dok):
    pasangan = set()
    for d in dok:
        if "Jumlah atau satuan berbeda" not in d["masalah"]:
            continue
        c = {x[2] for b in d["baris"] for x in b["c"]}
        i = {x[2] for b in d["baris"] for x in b["i"]}
        pasangan |= {(a, b) for a in i - c for b in c - i if a and b and not padan.konversi(1, a, {b})}
    return sorted(pasangan)[:40]


@router.post("/kerja/{periode}/{pt}/ai-satuan")
def ai_satuan(periode: str, pt: str, isi: dict = Body(...)):
    """Hanya usulan; baru dipakai setelah disetujui lewat PUT /satuan."""
    ai.siap(AI, isi.get("setuju"))
    pasangan = satuan_asing(hitung(periode, pt)[1])
    return {"usulan": ai.samakan_satuan(AI, pasangan) if pasangan else []}


@router.put("/satuan")
def simpan_satuan(isi: dict = Body(...)):
    dari, ke = (str(isi.get(k, "")) for k in ("dari", "ke"))
    if not all(re.fullmatch(r"[A-Z0-9 ()./-]{1,30}", v) for v in (dari, ke)) or dari == ke:
        raise HTTPException(400, "Satuan tidak valid")
    peta = muat(M / "satuan.json", {})
    peta = {k: ke if v == dari else v for k, v in peta.items() if k != ke}
    peta[dari] = ke
    tulis(M / "satuan.json", peta)
    return {}


@router.delete("/satuan")
def lupakan_satuan():
    (M / "satuan.json").unlink(missing_ok=True)
    return {}


@router.post("/kerja/{periode}/{pt}/format/{token}/ai")
def ai_format(periode: str, pt: str, token: str, isi: dict = Body(...)):
    ai.siap(AI, isi.get("setuju"))
    _, t = _tunggu(periode, pt, token)
    peta = _peta(isi.get("peta", {}))
    info = _periksa(token, t["nama"], t["baris"], peta)
    kolom = ai.tebak_kolom(AI, [k["judul"] for k in info["kolom"]], [k["contoh"] for k in info["kolom"]], format_it.BIDANG)
    if not kolom:
        raise HTTPException(502, "AI tidak bisa menentukan kolom. Pilih manual.")
    return {"kolom": kolom}


@router.get("/kerja/{periode}/{pt}")
def lihat(periode: str, pt: str):
    w = kerja(periode, pt)
    templat = M / "template" / f"{pt}.docx"
    hasil = {"berkas": [], "template": templat.exists(), "isian": muat(w / "isian.json", {}), "jenis": [], "dok": [],
             "foto": sorted(int(p.stem) for p in (w / "foto").glob("*.img")),
             "salinan": muat(w / "salin.json", {"isian": {}, "foto": []}), "lalu": bulan_lalu(periode, pt),
             "gambar": kartu_template(pt), "sipp": pt not in muat(M / "sipp_mati.json", [])}
    terisi, salinan = set(hasil["foto"]), set(hasil["salinan"]["foto"])
    hasil["foto"] = [k["n"] for k in hasil["gambar"] if terisi & set(k["semua"])]
    hasil["salinan"]["foto"] = [k["n"] for k in hasil["gambar"] if salinan & set(k["semua"])
                                and (hasil["sipp"] or not k["label"].startswith("Cek perkara"))]
    if not muat(w / "it.json", {}).get("berkas"):
        return hasil
    _, dok, ringkas, keputusan, data = hitung(periode, pt)
    wajib = {k for r in ringkas for k in r["wajib"]}
    tempel_ai(dok, muat(w / "ai_uraian.json", {}))
    for r in ringkas:
        semua = [d for d in dok if d["jenis"] == r["jenis"]]
        hasil["jenis"].append({"jenis": baca.nama_jenis(r["jenis"]), "ceisa": sum(d["ada_c"] for d in semua),
                               "it": sum(d["ada_i"] for d in semua), "populasi": r["populasi"],
                               "diperiksa": r["diperiksa"], "perlu": len(r["wajib"])})
    # Yang dikirim hanya dokumen yang perlu dilihat: belum atau sudah dikonfirmasi.
    hasil["dok"] = [{**d, "jenis": baca.nama_jenis(d["jenis"]), "wajib": d["kunci"] in wajib,
                     "keputusan": keputusan.get(d["kunci"])} for d in dok
                    if d["kunci"] in wajib or d["kunci"] in keputusan or d["ragu"]]
    hasil["berkas"] = [{"nama": n, "pt": f["pt"], "baris": len(f["baris"])} for n, f in data["berkas"].items()]
    return hasil


def _tambah(data, nama, baris_mentah, peta, judul):
    baris, lewat = format_it.baku(baris_mentah, peta, judul)
    if not baris:
        raise ValueError("tidak ada baris yang terbaca dengan pilihan kolom ini")
    pemilik = next((teks for r in baris_mentah[:3] for x in r if (teks := baca.teks(x))), "")
    # File dengan nama sama menggantikan yang lama (misalnya kiriman perbaikan).
    data["berkas"][nama] = {"pt": pemilik[:100] if int(peta["kepala"]) else "", "baris": baris}
    return f"{nama}: {lewat} baris dilewati (jenis/nomor/tanggal tidak terbaca)" if lewat else None


def _periksa(token, nama_lembar, baris, peta):
    """Bahan untuk layar pemeriksaan kolom."""
    label = format_it.judul_kolom(baris, peta["kepala"], peta["tinggi"]) if baris else []
    mulai = peta["kepala"] + peta["tinggi"]
    return {"token": token, "nama": nama_lembar, "peta": peta,
            "kolom": [{"judul": l, "contoh": " / ".join(baca.teks(v)[:30] for v in format_it._contoh(baris, mulai, i, 2))}
                      for i, l in enumerate(label)],
            "atas": [" | ".join(baca.teks(x) for x in r if baca.teks(x))[:120] for r in baris[:12]]}


@router.post("/kerja/{periode}/{pt}/it")
def unggah_it(periode: str, pt: str, berkas: list[UploadFile] = File(...)):
    w = kerja(periode, pt)
    data = muat(w / "it.json") or {"benih": secrets.token_hex(8), "berkas": {}}
    tersimpan = muat(M / "format.json", {})
    pesan, periksa = [], []
    for f in berkas:
        nama = (f.filename or "tanpa nama")[:150]
        isi = f.file.read(40 * 1024 * 1024)
        try:
            semua = format_it.lembar(isi, nama)
        except Exception as e:
            pesan.append(f"{nama}: gagal dibaca ({e})")
            continue
        for judul, baris in semua:
            label = f"{nama} - {judul}" if len(semua) > 1 else nama
            peta = format_it.kenali(baris, tersimpan)
            if peta:
                if "jenis" not in peta["kolom"]:  # jenis bisa beda antar file berformat sama
                    peta["jenis_tetap"] = format_it.tebak(baris, judul)["jenis_tetap"]
                try:
                    info = _tambah(data, label, baris, peta, judul)
                    pesan += [info] if info else []
                    continue
                except ValueError:
                    pass
            token = secrets.token_hex(16)
            tulis(w / "tunggu" / f"{token}.json", {"nama": label, "judul": judul,
                                                   "baris": [[x if isinstance(x, (int, float)) else baca.teks(x) if not hasattr(x, "year")
                                                              else baca.tanggal(x) for x in r] for r in baris]})
            periksa.append(_periksa(token, label, baris, format_it.tebak(baris, judul)))
    tulis(w / "it.json", data)
    return {"pesan": pesan, "periksa": periksa}


def _tunggu(periode, pt, token):
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise HTTPException(400, "Permintaan tidak valid")
    p = kerja(periode, pt) / "tunggu" / f"{token}.json"
    if not p.exists():
        raise HTTPException(404, "Unggah ulang file ini")
    return p, muat(p)


def _peta(isi):
    try:
        return {"kepala": max(0, int(isi["kepala"])), "tinggi": min(3, max(1, int(isi["tinggi"]))),
                "kolom": {b: int(i) for b, i in isi["kolom"].items() if b in format_it.BIDANG and i not in ("", None)},
                "jenis_tetap": str(isi.get("jenis_tetap", "")), "angka": str(isi.get("angka", "auto")),
                "isi_turun": bool(isi.get("isi_turun"))}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(400, "Pilihan kolom tidak valid")


@router.post("/kerja/{periode}/{pt}/format/{token}")
def pakai_format(periode: str, pt: str, token: str, isi: dict = Body(...)):
    """simpan=false: hanya pratinjau. ubah_judul=true: baris judul diganti, tebak ulang kolom."""
    p, t = _tunggu(periode, pt, token)
    peta = _peta(isi.get("peta", {}))
    baris = t["baris"]
    if peta["kepala"] + peta["tinggi"] >= len(baris):
        raise HTTPException(400, "Baris judul di luar isi file")
    if not isi.get("simpan"):
        try:
            hasil, lewat = format_it.baku(baris, peta, t["judul"])
        except ValueError as e:
            return {**_periksa(token, t["nama"], baris, peta), "galat": str(e), "contoh": [], "total": 0, "lewat": 0}
        jenis = sorted({r[0] for r in hasil}, key=baca.JENIS.index)
        return {**_periksa(token, t["nama"], baris, peta), "contoh": hasil[:6], "total": len(hasil), "lewat": lewat,
                "jenis": [baca.nama_jenis(j) for j in jenis]}
    w = kerja(periode, pt)
    data = muat(w / "it.json") or {"benih": secrets.token_hex(8), "berkas": {}}
    try:
        info = _tambah(data, t["nama"], baris, peta, t["judul"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    tulis(w / "it.json", data)
    tersimpan = muat(M / "format.json", {})
    tersimpan[format_it.sidik(baris, peta)] = peta
    tulis(M / "format.json", tersimpan)
    p.unlink()
    return {"pesan": info}


@router.delete("/format")
def lupakan_format():
    (M / "format.json").unlink(missing_ok=True)
    return {}


@router.delete("/kerja/{periode}/{pt}/it")
def hapus_it(periode: str, pt: str, nama: str):
    w = kerja(periode, pt)
    data = muat(w / "it.json") or {"berkas": {}}
    data["berkas"].pop(nama, None)
    tulis(w / "it.json", data)
    return {}


@router.put("/kerja/{periode}/{pt}/keputusan")
def konfirmasi(periode: str, pt: str, isi: dict = Body(...)):
    w = kerja(periode, pt)
    k = muat(w / "keputusan.json", {})
    hasil, alasan = isi.get("hasil"), str(isi.get("alasan", ""))[:300].strip()
    if hasil == "catatan" and not alasan:
        raise HTTPException(400, "Tulis dulu catatannya di kotak keterangan")
    for kunci in isi.get("kunci", []):
        if hasil in ekspor.HASIL:
            lama = k.get(str(kunci), {})  # penjelasan perusahaan dan keterangan lama dipertahankan
            k[str(kunci)] = {**lama, "hasil": hasil, "alasan": alasan or lama.get("alasan", "")}
        else:
            k.pop(str(kunci), None)
    tulis(w / "keputusan.json", k)
    return {}


@router.post("/kerja/{periode}/{pt}/jawaban")
def unggah_jawaban(periode: str, pt: str, berkas: UploadFile = File(...)):
    w = kerja(periode, pt)
    try:
        jawaban = ekspor.baca_jawaban(berkas.file.read(20 * 1024 * 1024))
    except Exception:
        raise HTTPException(400, "Harus file daftar konfirmasi (.xlsx) dari aplikasi ini")
    _, dok, _, k, _ = hitung(periode, pt)
    dikenal = {(baca.nama_jenis(d["jenis"]), d["nopen"]): d["kunci"] for d in dok if d["masalah"]}
    masuk = asing = 0
    for kunci, teks in jawaban.items():
        if kunci not in dikenal:
            asing += 1
            continue
        lama = k.get(dikenal[kunci], {})
        # Jawaban perusahaan tidak pernah mengubah hasil verifikasi petugas.
        k[dikenal[kunci]] = {**lama, "hasil": lama.get("hasil") or "konfirmasi", "penjelasan": teks}
        masuk += 1
    tulis(w / "keputusan.json", k)
    return {"masuk": masuk, "asing": asing}


@router.post("/kerja/{periode}/{pt}/acak")
def acak(periode: str, pt: str):
    w = kerja(periode, pt)
    data = muat(w / "it.json")
    if data:
        data["benih"] = secrets.token_hex(8)
        tulis(w / "it.json", data)
    return {}


@router.put("/kerja/{periode}/{pt}/isian")
def simpan_isian(periode: str, pt: str, isi: dict = Body(...)):
    tulis(kerja(periode, pt) / "isian.json", {k: str(v)[:200] for k, v in isi.items()})
    return {}


@router.put("/template/{pt}")
def unggah_template(pt: str, berkas: UploadFile = File(...)):
    cek("2000-01", pt)
    isi = berkas.file.read(30 * 1024 * 1024)
    try:
        ekspor.gambar_template(isi)
    except Exception:
        raise HTTPException(400, "Template harus file Word (.docx)")
    (M / "template" / f"{pt}.docx").write_bytes(isi)
    for foto in (M / "kerja").glob(f"*/{pt}/foto"):  # urutan gambar bisa berubah
        shutil.rmtree(foto)
    return {}


def kartu_template(pt):
    templat = M / "template" / f"{pt}.docx"
    return ekspor.kartu_gambar(ekspor.gambar_template(templat.read_bytes())) if templat.exists() else []


def posisi_kartu(pt, n):
    """Semua posisi gambar yang satu kartu dengan n, posisi utama dulu."""
    return next((k["semua"] for k in kartu_template(pt) if n in k["semua"]), [n])


@router.get("/kerja/{periode}/{pt}/gambar/{n}")
def gambar(periode: str, pt: str, n: int):
    folder = kerja(periode, pt) / "foto"
    for baru in (folder / f"{i}.img" for i in posisi_kartu(pt, n)):
        if not baru.exists():
            continue
        isi = baru.read_bytes()
        return Response(isi, media_type="image/png" if isi.startswith(b"\x89PNG") else "image/jpeg")
    templat = M / "template" / f"{pt}.docx"
    if not templat.exists():
        raise HTTPException(404)
    isi, tipe = ekspor.blob_gambar(templat.read_bytes(), n)
    return Response(isi, media_type=tipe)


@router.put("/kerja/{periode}/{pt}/gambar/{n}")
def ganti_gambar(periode: str, pt: str, n: int, berkas: UploadFile = File(...)):
    isi = berkas.file.read(10 * 1024 * 1024 + 1)
    if len(isi) > 10 * 1024 * 1024 or not isi.startswith((b"\xff\xd8", b"\x89PNG")):
        raise HTTPException(400, "Foto harus JPG/PNG, maksimal 10 MB")
    f = kerja(periode, pt) / "foto"
    f.mkdir(parents=True, exist_ok=True)
    semua = posisi_kartu(pt, n)
    for i in semua:
        (f / f"{i}.img").write_bytes(isi)
    salin = muat(f.parent / "salin.json")
    if salin and set(semua) & set(salin["foto"]):
        salin["foto"] = [i for i in salin["foto"] if i not in semua]
        tulis(f.parent / "salin.json", salin)
    return {}


def bulan_lalu(periode, pt):
    """Periode terakhir sebelum ini yang punya isian atau foto untuk PT tersebut."""
    for p in sorted((M / "kerja").glob("*"), reverse=True):
        if p.name < periode and ((p / pt / "isian.json").exists() or any((p / pt / "foto").glob("*.img"))):
            return p.name
    return ""


@router.post("/kerja/{periode}/{pt}/salin")
def salin_isian(periode: str, pt: str):
    w = kerja(periode, pt)
    lalu = bulan_lalu(periode, pt)
    if not lalu:
        raise HTTPException(400, "Belum ada isian bulan sebelumnya untuk perusahaan ini")
    asal = kerja(lalu, pt)
    isian = muat(w / "isian.json", {})
    salin = muat(w / "salin.json", {"isian": {}, "foto": []})
    for k, v in muat(asal / "isian.json", {}).items():
        if v and not isian.get(k):  # yang sudah diisi bulan ini tidak ditimpa
            isian[k] = salin["isian"][k] = v
    for p in (asal / "foto").glob("*.img"):
        tujuan = w / "foto" / p.name
        if not tujuan.exists():
            tujuan.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, tujuan)
            salin["foto"].append(int(p.stem))
    tulis(w / "isian.json", isian)
    tulis(w / "salin.json", salin)
    return {"dari": lalu}


@router.put("/kerja/{periode}/{pt}/sipp")
def atur_sipp(periode: str, pt: str, isi: dict = Body(...)):
    """Disimpan per perusahaan, berlaku juga untuk bulan berikutnya."""
    kerja(periode, pt)
    mati = set(muat(M / "sipp_mati.json", [])) - {pt}
    if isi.get("sertakan") is False:
        mati.add(pt)
    tulis(M / "sipp_mati.json", sorted(mati))
    return {}


@router.get("/ringkasan/{periode}")
def ringkasan(periode: str):
    daftar = master(periode)
    hasil = []
    for pt in muat(M / "diawasi.json", []):
        w = kerja(periode, pt)
        r = {"kunci": pt, "nama": daftar.get(pt, {}).get("nama", pt), "ada": pt in daftar, "file": 0,
             "dok": 0, "belum": 0, "tidak": 0, "hold": 0, "template": (M / "template" / f"{pt}.docx").exists(),
             "terisi": bool(muat(w / "isian.json", {}).get("pelaksanaan")),
             "tersimpan": w.is_dir(), "unduh": []}
        salin, isian = muat(w / "salin.json", {"isian": {}, "foto": []}), muat(w / "isian.json", {})
        foto_lama = salin["foto"]
        if foto_lama and r["template"]:
            sipp = pt not in muat(M / "sipp_mati.json", [])
            foto_lama = [k["n"] for k in kartu_template(pt) if set(k["semua"]) & set(foto_lama)
                         and (sipp or not k["label"].startswith("Cek perkara"))]
        r["lama"] = len(foto_lama) + sum(isian.get(k) == v for k, v in salin["isian"].items())
        r["file"] = len(muat(w / "it.json", {}).get("berkas", {}))
        if r["ada"] and r["file"]:
            _, dok, ringkas, keputusan, _ = hitung(periode, pt)
            r["dok"] = sum(x["populasi"] for x in ringkas)
            r["belum"] = sum(len(x["wajib"]) for x in ringkas)
            r["hold"] = sum(keputusan.get(d["kunci"], {}).get("hasil") == "hold" for d in dok)
            r["tidak"] = sum(keputusan.get(d["kunci"], {}).get("hasil") == "tidak" for d in dok)
            if not r["belum"]:
                r["unduh"] += (["lengkap", "umum"] if r["template"] else []) + ["ujipetik"]
            r["unduh"].append("padanan")
            if any(d["masalah"] and keputusan.get(d["kunci"], {}).get("hasil") in (None, "konfirmasi", "hold") for d in dok):
                r["unduh"].append("konfirmasi")
        hasil.append(r)
    return hasil


@router.get("/semua/{periode}/{jenis}")
def unduh_semua(periode: str, jenis: str):
    if jenis not in ("lengkap", "konfirmasi", "padanan"):
        raise HTTPException(404)
    cek(periode)
    keluar, lewat, n = io.BytesIO(), [], 0
    with zipfile.ZipFile(keluar, "w", zipfile.ZIP_DEFLATED) as z:
        for r in ringkasan(periode):
            try:
                berkas = ekspor_berkas(periode, r["kunci"], jenis)
            except HTTPException as e:
                lewat.append(f"{r['nama']}: {e.detail}")
                continue
            z.writestr(re.search(r'filename="(.+)"', berkas.headers["content-disposition"])[1], berkas.body)
            n += 1
        if jenis == "lengkap" and n:
            from . import akurasi  # impor di sini: akurasi memakai modul ini
            siap = ",".join(x["kunci"] for x in akurasi.daftar(periode) if not x["alasan"])
            for bentuk in ("excel", "pdf"):
                try:
                    berkas = akurasi.unduh(periode, bentuk, siap)
                except HTTPException as e:
                    lewat.append(f"Akurasi IT-CEISA ({bentuk}): {e.detail}")
                    continue
                z.writestr(re.search(r'filename="(.+)"', berkas.headers["content-disposition"])[1], berkas.body)
        if lewat:
            z.writestr("Tidak dibuat.txt", "\r\n".join(lewat))
    if not n:
        raise HTTPException(400, "Tidak ada file yang bisa dibuat:\n" + "\n".join(lewat))
    return unduhan(keluar.getvalue(), "application/zip", f"Monum semua PT {jenis} {periode}.zip")


def pejabat():
    from ..pejabat import penanda  # impor di sini: modul itu memakai muat/tulis dari sini
    return penanda("monum")


@router.get("/kerja/{periode}/{pt}/ekspor/{jenis}")
def ekspor_berkas(periode: str, pt: str, jenis: str):
    nama, dok, ringkas, keputusan, _ = hitung(periode, pt)
    judul = re.sub(r"[^A-Za-z0-9 ]", "", nama)
    if jenis == "padanan":
        return unduhan(ekspor.excel(dok, ringkas, keputusan), XLSX, f"Padanan {judul} {periode}.xlsx")
    if jenis == "konfirmasi":
        isi, n = ekspor.daftar_konfirmasi(nama, periode, dok, keputusan)
        if not n:
            raise HTTPException(400, "Tidak ada perbedaan yang perlu dikonfirmasi")
        return unduhan(isi, XLSX, f"Konfirmasi {judul} {periode}.xlsx")
    belum = sum(len(r["wajib"]) for r in ringkas)
    if belum:
        raise HTTPException(400, f"Masih ada {belum} dokumen yang belum diverifikasi")
    if jenis == "ujipetik":
        isi = ekspor.uji_excel(nama, periode, dok, ringkas, keputusan, pejabat())
        return unduhan(isi, XLSX, f"Uji Petik {judul} {periode}.xlsx")
    if jenis in ("lengkap", "umum"):  # umum = halaman monitoring umum saja, tanpa uji petik
        templat = M / "template" / f"{pt}.docx"
        if not templat.exists():
            raise HTTPException(400, "Template Monitoring Umum perusahaan ini belum diunggah")
        w = kerja(periode, pt)
        foto = {int(p.stem): p.read_bytes() for p in (w / "foto").glob("*.img")}
        ekspor.sebar_foto(foto, kartu_template(pt))
        doc, _ = ekspor.fase1(templat.read_bytes(), periode, muat(w / "isian.json", {}), ringkas, foto)
        if pt in muat(M / "sipp_mati.json", []):
            ekspor.tanpa_sipp(doc)
        if jenis == "lengkap":
            doc = ekspor.laporan(doc, nama, periode, dok, ringkas, keputusan, pejabat())
        label = "Monum" if jenis == "lengkap" else "Monitoring Umum"
        return unduhan(ekspor.ke_bytes(doc), DOCX, f"{label} {judul} {periode}.docx")
    raise HTTPException(404)
