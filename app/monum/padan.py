"""Memadankan CEISA dengan IT Inventory per dokumen dan memilih sampel."""
import hashlib
import math
import re
from collections import defaultdict

from .baca import JENIS, satuan

SKALA = 10000
TOLERANSI = 0.02  # pembulatan dua desimal
LABEL_1000 = "Selisih 1000x (cek titik ribuan)"
LABEL_KONVERSI = "Satuan beda, konversi cocok"
TOLERANSI_KONVERSI = 0.005  # pembulatan hasil konversi: 100 YRD = 91,44 MTR sering ditulis 91,4
# Hanya faktor yang pasti. Roll, box, karton, set isinya berbeda tiap barang: tidak dikonversi.
KELUARGA = ({"MTR": 1, "YRD": 0.9144, "FOT": 0.3048}, {"PCE": 1, "DZN": 12, "GRO": 144},
            {"KGM": 1, "TNE": 1000, "GRM": 0.001})


def konversi(jml, sat, tujuan):
    """(jumlah, satuan) dalam salah satu satuan CEISA dokumen itu, atau None."""
    if sat in tujuan:
        return None
    for k in KELUARGA:
        for t in k:
            if sat in k and t in tujuan:
                return round(jml * k[sat] / k[t], 4), t
    return None


def _kata(s):
    return {w[:-1] if len(w) > 3 and w.endswith("S") else w for w in re.findall(r"[A-Z0-9]+", s.upper())}


def mirip(a, b):
    """0..1: porsi kata uraian terpendek yang ada di uraian satunya."""
    x, y = _kata(a), _kata(b)
    if not x or not y:
        return 0.0
    padu = a.upper().replace(" ", ""), b.upper().replace(" ", "")
    if padu[0] in padu[1] or padu[1] in padu[0]:
        return 1.0
    return len(x & y) / min(len(x), len(y))


def _q(v):
    return round(v * SKALA)


def sama(a, b):
    return abs(a - b) <= TOLERANSI


def cocok(c, i, dikonversi=False):
    return sama(c, i) or (dikonversi and abs(c - i) <= abs(c) * TOLERANSI_KONVERSI)


def seribu(c, i):
    return c > 0 and not float(c).is_integer() and sama(c * 1000, i)


def _subset(calon, target):
    """Cari sebagian baris IT (urut kemiripan) yang jumlahnya pas."""
    capai = {0: []}
    for i, q in calon:
        if q <= 0:
            continue
        for s, isi in list(capai.items()):
            t = s + q
            if t <= target and t not in capai:
                capai[t] = isi + [i]
        if target in capai:
            return capai[target]
        if len(capai) > 20000:
            break
    return None


def kelompokkan(ceisa, it, dikonversi=()):
    """ceisa=[(uraian,jml,sat)], it=[(uraian_a,uraian_b,jml,sat)] -> [{'c':[idx], 'i':[idx]}]"""
    def skor(c, i):
        return max(mirip(ceisa[c][0], it[i][0]), mirip(ceisa[c][0], it[i][1]))

    grup, sisa_c, sisa_i = {}, set(range(len(ceisa))), set(range(len(it)))
    urut_c = sorted(sisa_c, key=lambda c: -ceisa[c][1])
    for c in urut_c:  # satu lawan satu, jumlah sama
        calon = [i for i in sisa_i if it[i][3] == ceisa[c][2] and _q(it[i][2]) == _q(ceisa[c][1])]
        if calon:
            i = max(sorted(calon), key=lambda i: skor(c, i))
            grup[c] = [i]
            sisa_c.discard(c)
            sisa_i.discard(i)
    for c in urut_c:  # satu lawan satu, cocok setelah konversi satuan (boleh beda pembulatan)
        if c not in sisa_c:
            continue
        calon = [i for i in sisa_i if i in dikonversi and it[i][3] == ceisa[c][2] and cocok(ceisa[c][1], it[i][2], True)]
        if calon:
            i = max(sorted(calon), key=lambda i: skor(c, i))
            grup[c] = [i]
            sisa_c.discard(c)
            sisa_i.discard(i)
    for c in urut_c:  # CEISA tepat seperseribu IT
        if c not in sisa_c:
            continue
        calon = [i for i in sisa_i if it[i][3] == ceisa[c][2] and seribu(ceisa[c][1], it[i][2])]
        if calon:
            i = max(sorted(calon), key=lambda i: skor(c, i))
            grup[c] = [i]
            sisa_c.discard(c)
            sisa_i.discard(i)
    for c in urut_c:  # satu barang CEISA = beberapa baris IT
        if c not in sisa_c:
            continue
        calon = sorted((i for i in sisa_i if it[i][3] == ceisa[c][2]), key=lambda i: (-skor(c, i), i))
        pilih = _subset([(i, _q(it[i][2])) for i in calon[:80]], _q(ceisa[c][1]))
        if pilih:
            grup[c] = sorted(pilih)
            sisa_c.discard(c)
            sisa_i.difference_update(pilih)
    hasil = [{"c": [c], "i": grup[c]} for c in sorted(grup)]
    # Sisa yang tidak bisa dipasangkan digabung per satuan, supaya selisihnya terlihat.
    for sat in sorted({ceisa[c][2] for c in sisa_c} | {it[i][3] for i in sisa_i}):
        cs = sorted(c for c in sisa_c if ceisa[c][2] == sat)
        ks = sorted(i for i in sisa_i if it[i][3] == sat)
        # Total satuan beda: pecah per nama barang supaya kelihatan barang mana yang selisih.
        if not cocok(sum(ceisa[c][1] for c in cs), sum(it[i][2] for i in ks), any(i in dikonversi for i in ks)):
            pasang = defaultdict(list)
            for i in ks:
                calon = [c for c in cs if skor(c, i) >= 0.5]
                if calon:
                    pasang[max(calon, key=lambda c: skor(c, i))].append(i)
            for c in sorted(pasang):
                hasil.append({"c": [c], "i": pasang[c]})
                cs.remove(c)
                ks = [i for i in ks if i not in pasang[c]]
        if cs or ks:
            hasil.append({"c": cs, "i": ks})
    return hasil


def padankan(baris_ceisa, baris_it, periode, sebutan=None):
    sebutan = sebutan or {}  # satuan tambahan yang disetujui pengguna: tulisan -> satuan baku
    ceisa, it = defaultdict(list), defaultdict(list)
    for j, no, tgl, uraian, jml, sat, proses in baris_ceisa:
        ceisa[(j, no)].append((tgl, uraian, jml, sebutan.get(satuan(sat), satuan(sat)), proses))
    for j, no, tgl, nama, desk, jml, sat in baris_it:
        it[(j, no)].append((tgl, nama, desk, jml, sebutan.get(satuan(sat), satuan(sat))))
    dok = []
    for kunci in set(ceisa) | set(it):
        c, i = ceisa.get(kunci, []), it.get(kunci, [])
        di_c = [x for x in c if x[0].startswith(periode)]
        di_i = [x for x in i if x[0].startswith(periode)]
        if not di_c and not di_i:
            continue
        c = di_c or c
        i = di_i or i
        j, no = kunci
        # setara = jumlah IT dalam satuan CEISA, hanya untuk mencocokkan; angka asli tetap ditampilkan.
        satuan_c = {x[3] for x in c}
        ubah = [konversi(x[3], x[4], satuan_c) for x in i]
        setara = [u or (x[3], x[4]) for u, x in zip(ubah, i)]
        dikonversi = {n for n, u in enumerate(ubah) if u}
        grup = kelompokkan([(x[1], x[2], x[3]) for x in c], [(x[1], x[2], *s) for x, s in zip(i, setara)], dikonversi)
        baris, masalah, ragu, ribuan, lain = [], [], False, False, False
        beda_satuan = False
        tgl_c, tgl_i = (c[0][0] if c else ""), (i[0][0] if i else "")
        for g in grup:
            gc, gi = [c[n] for n in g["c"]], [i[n] for n in g["i"]]
            jc, ji = sum(x[2] for x in gc), sum(setara[n][0] for n in g["i"])
            pakai = bool(gc) and bool(dikonversi & set(g["i"]))
            beda_satuan |= pakai
            beda = not cocok(jc, ji, pakai)
            if beda and len(gc) == 1 and len(gi) == 1 and seribu(jc, ji):
                ribuan = True
            elif beda or not gc or not gi:
                lain = True
            uraian_it = [x[2] or x[1] for x in gi]
            for n, x in enumerate(gi):  # pilih kolom uraian IT yang paling mirip CEISA
                if gc and x[1] and x[2]:
                    uraian_it[n] = max((x[2], x[1]), key=lambda u: mirip(gc[0][1], u))
            cocok_uraian = [bool(gc) and max(mirip(y[1], u) for y in gc) >= 0.5 for u in uraian_it]
            if gc and gi and not all(cocok_uraian):
                ragu = True
            baris.append({"c": [[x[1], x[2], x[3]] for x in gc],
                          "i": [[u, x[3], x[4], ok] for u, x, ok in zip(uraian_it, gi, cocok_uraian)],
                          "setara": [list(setara[n]) for n in g["i"]],
                          "konversi": [f"{angka(i[n][3])} {i[n][4]} = {angka(setara[n][0])} {setara[n][1]}" if n in dikonversi else ""
                                       for n in g["i"]],
                          "selisih": round(jc - ji, 4) if beda else 0})
        if not i:
            masalah.append("Tidak ada di IT Inventory")
        elif not c:
            masalah.append("Tidak ada di CEISA")
        else:
            if tgl_c != tgl_i:
                masalah.append("Tanggal berbeda")
            if lain:
                masalah.append("Jumlah atau satuan berbeda")
            if ribuan:
                masalah.append(LABEL_1000)
            if beda_satuan and not lain:
                masalah.append(LABEL_KONVERSI)
        if any("batal" in x[4].lower() for x in c):
            masalah.append("Status CEISA: pembatalan")
        dok.append({"kunci": f"{j}|{no}", "jenis": j, "nopen": no, "tgl_c": tgl_c, "tgl_i": tgl_i,
                    "ada_c": bool(c), "ada_i": bool(i), "masalah": masalah, "ragu": ragu, "baris": baris})
    return sorted(dok, key=lambda d: (JENIS.index(d["jenis"]), d["tgl_c"] or d["tgl_i"], d["nopen"]))


def angka(v):
    return f"{v:,.4f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,"))


def jumlah_sampel(populasi):
    if populasi <= 5:
        return populasi
    return min(30, max(5, math.ceil(populasi / 10)))


def susun(dok, keputusan, benih):
    """Ringkasan per jenis, sampel, dan daftar yang masih harus dikonfirmasi."""
    hasil = []
    for j in JENIS:
        semua = [d for d in dok if d["jenis"] == j]
        if not semua:
            continue
        hasil_k = {d["kunci"]: keputusan.get(d["kunci"], {}).get("hasil") for d in semua}
        # Dokumen yang hanya ada di IT ikut dihitung setelah diverifikasi sesuai.
        populasi = [d for d in semua if hasil_k[d["kunci"]] != "batal"
                    and (d["ada_c"] or hasil_k[d["kunci"]] in ("sesuai", "catatan"))]
        # Pemeriksaan 100% ada di padanan; laporan mengambil 10% secara acak murni.
        acak = sorted(populasi, key=lambda d: hashlib.sha256(f"{benih}|{d['kunci']}".encode()).hexdigest())
        sampel = {d["kunci"] for d in acak[:jumlah_sampel(len(populasi))]}
        # Beda uraian hanya ditandai. "konfirmasi" = sudah ditanyakan, belum diverifikasi.
        wajib = [d["kunci"] for d in semua if d["masalah"] and hasil_k[d["kunci"]] in (None, "konfirmasi")]
        hasil.append({"jenis": j, "populasi": len(populasi), "diperiksa": len(sampel),
                      "sampel": sampel, "wajib": wajib})
    return hasil
