"""Sekali jalan: ubah contoh konsep menjadi template bersih (tanpa data & foto perusahaan).
Pakai: python alat/buat_template.py konsep.docx app/templates/lembar_analisis.docx"""
import copy, sys
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def isi(p, teks):
    runs = p.findall(qn('w:r'))
    dasar = next((r for r in runs if r.find(qn('w:t')) is not None), None)
    rpr = None if dasar is None else dasar.find(qn('w:rPr'))
    rpr = None if rpr is None else copy.deepcopy(rpr)
    for c in list(p):
        if c.tag != qn('w:pPr'):
            p.remove(c)
    r = OxmlElement('w:r')
    if rpr is not None:
        r.append(rpr)
    for i, s in enumerate(teks.split('\t')):
        if i:
            r.append(OxmlElement('w:tab'))
        t = OxmlElement('w:t'); t.text = s
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); r.append(t)
    p.append(r)

d = Document(sys.argv[1])
P = list(d.element.body.iter(qn('w:p')))
isi(P[10], 'Nama Perusahaan\t: {{perusahaan}}')
isi(P[11], 'Nomor Surat Permohonan\t: {{nomor_surat}}')
isi(P[12], 'Tanggal Surat Permohonan\t: {{tanggal_surat}}')
# tanda centang tabel kelengkapan
for i, k in {17:'surat_ya',19:'surat_tidak',23:'dukung_ya',25:'dukung_tidak',30:'ceisa_ya',32:'ceisa_tidak',
             36:'fisik_ya',38:'fisik_tidak',42:'ba_tolak',44:'ba_setuju',50:'ba_dalami'}.items():
    isi(P[i], '{{%s}}' % k)
isi(P[55], '{{kalimat_data}}')
isi(P[56], 'Nomor Pengajuan\t: {{nomor_aju}}')
isi(P[57], 'No. dan Tgl. Pendaftaran\t: {{pendaftaran}}')
sppb = copy.deepcopy(P[56]); P[57].addnext(sppb); isi(sppb, 'No. dan Tgl. SPPB\t: {{sppb}}')
isi(P[58], 'Pengusaha PLB/PDPLB\t: {{pengusaha_plb}}')
isi(P[59], 'Pemilik Barang\t: {{pemilik_barang}}')
isi(P[60], '{{kalimat_perubahan}}')
# tabel perubahan: sisakan satu baris contoh
for i, k in {64:'{{ubah_uraian}}',65:'{{ubah_salah}}',66:'{{ubah_benar}}'}.items():
    isi(P[i], k)
baris2 = P[67].getparent().getparent(); baris2.getparent().remove(baris2)
isi(P[71], '{{alasan}}')
isi(P[72], 'Kronologi kejadian berdasarkan surat permohonan:')
krono = copy.deepcopy(P[76]); P[72].addnext(krono); isi(krono, '{{@kronologi}}')
pPr = krono.find(qn('w:pPr'))
ind = pPr.find(qn('w:ind'))
if ind is None:
    ind = pPr._add_ind()
kiri = int(ind.get(qn('w:left')) or ind.get(qn('w:start')) or 360)
ind.set(qn('w:left'), str(kiri + 360)); ind.set(qn('w:hanging'), '360')
isi(P[73], '{{cek_fisik}}')
isi(P[74], '{{status_sistem}}')
isi(P[75], '{{dasar_pembuka}}')
isi(P[76], '{{@dasar_butir}}')
isi(P[80], '{{analisis}}')
for p in P[77:80]:
    p.getparent().remove(p)
isi(P[81], 'Terlampir dokumen pendukung berupa:')
sel = P[81].getparent()
dok = copy.deepcopy(P[84])
for p in P[82:90]:
    for gambar in p.iter(qn('w:drawing')):
        for blip in gambar.iter(qn('a:blip')):
            d.part.drop_rel(blip.get(qn('r:embed')))
    sel.remove(p)
P[81].addnext(dok); isi(dok, '{{@dokumen}}')
foto = OxmlElement('w:p'); dok.addnext(foto); isi(foto, '{{@foto}}')
# kesimpulan: kotak melayang diganti kotak centang teks
for p, k, label in ((P[94],'k_kembali','Permohonan dikembalikan'),
                    (P[101],'k_terima','Permohonan dapat diteruskan dengan rekomendasi diterima'),
                    (P[106],'k_dalami','Permohonan dapat diteruskan dengan rekomendasi penelitian lebih mendalam')):
    isi(p, '{{%s}}  %s' % (k, label))
for i in (93, 107):
    if not ''.join(t.text or '' for t in P[i].iter(qn('w:t'))).strip():
        P[i].getparent().remove(P[i])
isi(P[108], '{{kota_tanggal}}')
isi(P[109], '{{jabatan}},')
isi(P[117], ' ')
isi(P[118], '{{nama_pejabat}}')
cp = d.core_properties
cp.author = cp.last_modified_by = cp.title = cp.subject = cp.keywords = cp.comments = ''
d.save(sys.argv[2])
