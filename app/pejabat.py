"""Konseptor dan daftar penanda tangan. Disimpan di data/pengaturan.json.

konseptor = orang yang menyusun dokumen (satu untuk semua menu).
pejabat   = daftar penanda tangan; tiap menu (kartu) memilih sendiri lewat "pilihan".
"""
import secrets
import threading

from fastapi import APIRouter, Body, HTTPException

from .monum.rute import DATA, muat, tulis

BERKAS = DATA / "pengaturan.json"
KARTU = ("monum", "kb", "pembetulan")
ISIAN = ("nama", "jabatan", "nip")
router = APIRouter(prefix="/api/penanda")
kunci_tulis = threading.RLock()


def _rapikan(isi):
    return {k: " ".join(str(isi.get(k) or "").split())[:100] for k in ISIAN}


def baca():
    s = muat(BERKAS, {})
    if "pejabat" in s:
        return s
    # versi lama hanya menyimpan satu nama: itu menjadi konseptor
    kb = muat(DATA / "kb" / "pengaturan.json", {})
    lama = _rapikan({"nama": s.get("nama", kb.get("pbc")), "jabatan": s.get("jabatan"), "nip": s.get("nip", kb.get("nip"))})
    return {"konseptor": lama, "pejabat": [], "pilihan": {}}


def penanda(kartu):
    """Penanda tangan yang dipilih menu ini; isian kosong bila belum dipilih."""
    s = baca()
    pilih = s["pilihan"].get(kartu)
    return next((p for p in s["pejabat"] if p["id"] == pilih), _rapikan({}))


def _cari(s, id):
    p = next((p for p in s["pejabat"] if p["id"] == id), None)
    if not p:
        raise HTTPException(404, "Pejabat tidak ditemukan")
    return p


@router.get("")
def semua():
    return baca()


@router.put("/konseptor")
def ubah_konseptor(isi: dict = Body(...)):
    with kunci_tulis:
        s = baca()
        s["konseptor"] = _rapikan(isi)
        tulis(BERKAS, s)
        return s


@router.post("/pejabat")
def tambah(isi: dict = Body(...)):
    baru = _rapikan(isi)
    if not baru["nama"]:
        raise HTTPException(400, "Nama pejabat belum diisi")
    with kunci_tulis:
        s = baca()
        if len(s["pejabat"]) >= 100:
            raise HTTPException(400, "Daftar pejabat sudah penuh")
        baru["id"] = secrets.token_hex(4)
        s["pejabat"].append(baru)
        if isi.get("kartu") in KARTU:  # yang baru ditambah langsung dipakai menu ini
            s["pilihan"][isi["kartu"]] = baru["id"]
        tulis(BERKAS, s)
        return s


@router.put("/pejabat/{id}")
def ubah(id: str, isi: dict = Body(...)):
    baru = _rapikan(isi)
    if not baru["nama"]:
        raise HTTPException(400, "Nama pejabat belum diisi")
    with kunci_tulis:
        s = baca()
        _cari(s, id).update(baru)
        tulis(BERKAS, s)
        return s


@router.delete("/pejabat/{id}")
def hapus(id: str):
    with kunci_tulis:
        s = baca()
        s["pejabat"].remove(_cari(s, id))
        s["pilihan"] = {k: v for k, v in s["pilihan"].items() if v != id}
        tulis(BERKAS, s)
        return s


@router.put("/pilih/{kartu}")
def pilih(kartu: str, isi: dict = Body(...)):
    if kartu not in KARTU:
        raise HTTPException(404, "Menu tidak dikenal")
    with kunci_tulis:
        s = baca()
        if isi.get("id"):
            s["pilihan"][kartu] = _cari(s, isi["id"])["id"]
        else:
            s["pilihan"].pop(kartu, None)
        tulis(BERKAS, s)
        return s
