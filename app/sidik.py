"""Penanda versi kode, supaya peluncur tahu server yang sedang jalan sudah usang."""
from pathlib import Path


def sidik():
    akar = Path(__file__).parent
    return str(max(p.stat().st_mtime_ns for p in akar.rglob("*.py"))) + "@" + str(akar)
