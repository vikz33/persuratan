"""Ubah PDF menjadi gambar per halaman untuk pratinjau di layar."""
import base64
import io
import threading

import pypdfium2 as pdfium

KUNCI = threading.Lock()  # pdfium tidak aman dipakai bersamaan


def halaman(isi: bytes):
    hasil = []
    with KUNCI:
        dok = pdfium.PdfDocument(isi)
        try:
            for n in range(min(len(dok), 20)):
                buf = io.BytesIO()
                dok[n].render(scale=2).to_pil().save(buf, "PNG")
                hasil.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
        finally:
            dok.close()
    return {"halaman": hasil}
