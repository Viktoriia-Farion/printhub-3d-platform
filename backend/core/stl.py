"""Аналіз 3D-моделей у форматі STL (ASCII та binary).

Модуль не залежить від Django і може використовуватися як окремий сервіс.
Обчислює об'єм (теорема Гаусса-Остроградського через знакові об'єми
тетраедрів), площу поверхні та габаритний паралелепіпед (bounding box).
"""
from __future__ import annotations

import io
import struct
from dataclasses import dataclass

import numpy as np


class STLError(ValueError):
    """Помилка розбору STL-файлу."""


@dataclass(frozen=True)
class MeshMetrics:
    triangles: int
    volume_mm3: float          # об'єм тіла, мм^3
    area_mm2: float            # площа поверхні, мм^2
    size_mm: tuple             # (dx, dy, dz) габарити, мм
    is_watertight_hint: bool   # евристика: замкнена сітка

    @property
    def volume_cm3(self) -> float:
        return self.volume_mm3 / 1000.0


def _parse_binary(data: bytes) -> np.ndarray:
    if len(data) < 84:
        raise STLError("Файл занадто короткий для binary STL")
    (n,) = struct.unpack("<I", data[80:84])
    expected = 84 + n * 50
    if len(data) < expected:
        raise STLError(f"Очікувалось {expected} байт, отримано {len(data)}")
    dt = np.dtype([("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
    arr = np.frombuffer(data, dtype=dt, count=n, offset=84)
    return arr["v"].astype(np.float64)


def _parse_ascii(text: str) -> np.ndarray:
    verts = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 4 and parts[0] == "vertex":
            verts.append([float(parts[1]), float(parts[2]), float(parts[3])])
    if not verts or len(verts) % 3:
        raise STLError("Некоректний ASCII STL: кількість вершин не кратна 3")
    return np.asarray(verts, dtype=np.float64).reshape(-1, 3, 3)


def load_triangles(data: bytes) -> np.ndarray:
    """Повертає масив трикутників форми (N, 3, 3)."""
    head = data[:512].lstrip()
    if head.startswith(b"solid") and b"facet" in data[:2048]:
        try:
            return _parse_ascii(data.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, STLError):
            pass  # деякі binary-файли теж починаються зі "solid"
    return _parse_binary(data)


def analyze(data: bytes) -> MeshMetrics:
    tri = load_triangles(data)
    if len(tri) == 0:
        raise STLError("Модель не містить трикутників")
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]
    # знаковий об'єм тетраедра (0, v0, v1, v2)
    signed = np.einsum("ij,ij->i", v0, np.cross(v1, v2)) / 6.0
    volume = abs(float(signed.sum()))
    area = float(0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1).sum())
    pts = tri.reshape(-1, 3)
    size = tuple(float(x) for x in (pts.max(axis=0) - pts.min(axis=0)))
    # евристика замкненості: кожне ребро має зустрічатися парну кількість разів
    edges = np.round(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), 5)
    a, b = edges[:, 0], edges[:, 1]
    swap = (a[:, 0] > b[:, 0]) | ((a[:, 0] == b[:, 0]) & (
        (a[:, 1] > b[:, 1]) | ((a[:, 1] == b[:, 1]) & (a[:, 2] > b[:, 2]))))
    lo = np.where(swap[:, None], b, a)
    hi = np.where(swap[:, None], a, b)
    _, counts = np.unique(np.hstack([lo, hi]), axis=0, return_counts=True)
    watertight = bool(np.all(counts % 2 == 0))
    return MeshMetrics(len(tri), volume, area, size, watertight)


# ---------------------------------------------------------------- генератори
def box_stl(dx: float, dy: float, dz: float, binary: bool = True) -> bytes:
    """Генерує STL прямокутного паралелепіпеда (використовується в тестах)."""
    p = np.array([[0, 0, 0], [dx, 0, 0], [dx, dy, 0], [0, dy, 0],
                  [0, 0, dz], [dx, 0, dz], [dx, dy, dz], [0, dy, dz]], float)
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    tris = np.array([[p[a], p[b], p[c]] for a, b, c in faces])
    return _encode(tris, binary)


def cylinder_stl(r: float, h: float, segments: int = 128, binary: bool = True) -> bytes:
    ang = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    ring = np.stack([r * np.cos(ang), r * np.sin(ang)], axis=1)
    tris = []
    for i in range(segments):
        a, b = ring[i], ring[(i + 1) % segments]
        a0, b0 = [*a, 0.0], [*b, 0.0]
        a1, b1 = [*a, h], [*b, h]
        tris += [[[0, 0, 0], b0, a0], [[0, 0, h], a1, b1], [a0, b0, b1], [a0, b1, a1]]
    return _encode(np.array(tris, float), binary)


def _encode(tris: np.ndarray, binary: bool) -> bytes:
    if not binary:
        out = io.StringIO()
        out.write("solid generated\n")
        for t in tris:
            out.write(" facet normal 0 0 0\n  outer loop\n")
            for v in t:
                out.write(f"   vertex {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
            out.write("  endloop\n endfacet\n")
        out.write("endsolid generated\n")
        return out.getvalue().encode()
    buf = bytearray(b"PrintHub generated".ljust(80, b" "))
    buf += struct.pack("<I", len(tris))
    for t in tris:
        buf += struct.pack("<3f", 0, 0, 0)
        for v in t:
            buf += struct.pack("<3f", *v)
        buf += struct.pack("<H", 0)
    return bytes(buf)
