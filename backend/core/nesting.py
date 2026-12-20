"""Нестинг (розміщення) деталей на робочих платформах 3D-принтерів.

Задача зводиться до двовимірної задачі пакування прямокутників у контейнери
(2D bin packing): проєкція кожної деталі на площину XY, розширена на
технологічний зазор, розміщується на платформі W x D; висота деталі не
повинна перевищувати висоту робочої зони H.

Реалізовано:
  * MaxRects (Jukka Jylänki, 2010) з евристикою Best Short Side Fit та
    поворотом на 90 градусів - основний алгоритм;
  * Shelf Next-Fit Decreasing Height - базовий алгоритм для порівняння;
  * групування деталей за ключем сумісності (технологія, матеріал, колір,
    висота шару), оскільки на одній платформі друкуються лише сумісні деталі.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Part:
    id: str
    order_id: str
    w: float          # мм, X
    d: float          # мм, Y
    h: float          # мм, Z
    key: tuple = ()   # ключ сумісності
    priority: int = 0  # 0 - звичайний, 1 - терміновий


@dataclass(frozen=True)
class Placement:
    part: Part
    x: float
    y: float
    w: float
    d: float
    rotated: bool


@dataclass
class Plate:
    W: float
    D: float
    placements: list = field(default_factory=list)

    @property
    def used_area(self) -> float:
        return sum(p.part.w * p.part.d for p in self.placements)

    @property
    def utilization(self) -> float:
        return self.used_area / (self.W * self.D)

    @property
    def max_height(self) -> float:
        return max((p.part.h for p in self.placements), default=0.0)


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    d: float

    def contains(self, o: "Rect") -> bool:
        return (o.x >= self.x - 1e-9 and o.y >= self.y - 1e-9 and
                o.x + o.w <= self.x + self.w + 1e-9 and o.y + o.d <= self.y + self.d + 1e-9)


class MaxRectsBin:
    def __init__(self, W: float, D: float):
        self.W, self.D = W, D
        self.free = [Rect(0, 0, W, D)]
        self.used: list[Rect] = []

    def find(self, w: float, d: float, allow_rotate: bool):
        best = None  # (short, long, rect, rotated)
        for fr in self.free:
            for rw, rd, rot in ((w, d, False), (d, w, True)) if allow_rotate else ((w, d, False),):
                if rw <= fr.w + 1e-9 and rd <= fr.d + 1e-9:
                    lw, ld = fr.w - rw, fr.d - rd
                    short, long_ = min(lw, ld), max(lw, ld)
                    cand = (short, long_, Rect(fr.x, fr.y, rw, rd), rot)
                    if best is None or cand[:2] < best[:2]:
                        best = cand
        return best

    def place(self, r: Rect):
        new_free = []
        for fr in self.free:
            if not (r.x >= fr.x + fr.w or r.x + r.w <= fr.x or
                    r.y >= fr.y + fr.d or r.y + r.d <= fr.y):
                # розщеплення вільного прямокутника на до 4 максимальних
                if r.x > fr.x:
                    new_free.append(Rect(fr.x, fr.y, r.x - fr.x, fr.d))
                if r.x + r.w < fr.x + fr.w:
                    new_free.append(Rect(r.x + r.w, fr.y, fr.x + fr.w - r.x - r.w, fr.d))
                if r.y > fr.y:
                    new_free.append(Rect(fr.x, fr.y, fr.w, r.y - fr.y))
                if r.y + r.d < fr.y + fr.d:
                    new_free.append(Rect(fr.x, r.y + r.d, fr.w, fr.y + fr.d - r.y - r.d))
            else:
                new_free.append(fr)
        # видалення вкладених вільних прямокутників
        pruned = []
        for i, a in enumerate(new_free):
            if a.w <= 1e-9 or a.d <= 1e-9:
                continue
            if any(j != i and b.contains(a) and (b != a or j < i) for j, b in enumerate(new_free)):
                continue
            pruned.append(a)
        self.free = pruned
        self.used.append(r)


def _expand(p: Part, gap: float):
    return p.w + gap, p.d + gap


def nest_maxrects(parts, W, D, H, gap=5.0, allow_rotate=True, margin=5.0):
    """Розміщує деталі на мінімальній кількості платформ. Повертає (plates, rejected)."""
    Wu, Du = W - 2 * margin + gap, D - 2 * margin + gap
    rejected = [p for p in parts if p.h > H or not _fits(p, Wu, Du, gap, allow_rotate)]
    todo = [p for p in parts if p not in rejected]
    # термінові - першими, далі за спаданням площі
    todo.sort(key=lambda p: (-p.priority, -(p.w + gap) * (p.d + gap), -max(p.w, p.d)))
    bins: list[MaxRectsBin] = []
    plates: list[Plate] = []
    for p in todo:
        w, d = _expand(p, gap)
        placed = False
        for b, pl in zip(bins, plates):
            f = b.find(w, d, allow_rotate)
            if f:
                _commit(b, pl, p, f, gap, margin)
                placed = True
                break
        if not placed:
            b, pl = MaxRectsBin(Wu, Du), Plate(W, D)
            f = b.find(w, d, allow_rotate)
            _commit(b, pl, p, f, gap, margin)
            bins.append(b)
            plates.append(pl)
    return plates, rejected


def _fits(p, Wu, Du, gap, rot):
    w, d = p.w + gap, p.d + gap
    return (w <= Wu and d <= Du) or (rot and d <= Wu and w <= Du)


def _commit(b, pl, p, f, gap, margin):
    _, _, r, rot = f
    b.place(r)
    w, d = (p.d, p.w) if rot else (p.w, p.d)
    pl.placements.append(Placement(p, r.x + margin, r.y + margin, w, d, rot))


def nest_shelf(parts, W, D, H, gap=5.0, margin=5.0):
    """Базовий алгоритм Shelf NFDH (деталі сортуються за глибиною, ряди-полиці)."""
    Wu, Du = W - 2 * margin, D - 2 * margin
    rejected = [p for p in parts if p.h > H or p.w > Wu or p.d > Du]
    todo = sorted([p for p in parts if p not in rejected], key=lambda p: -p.d)
    plates, cur = [], None
    x = y = shelf_d = 0.0
    for p in todo:
        if cur is None:
            cur, x, y, shelf_d = Plate(W, D), 0.0, 0.0, 0.0
            plates.append(cur)
        if x + p.w > Wu:  # новий ряд
            x, y, shelf_d = 0.0, y + shelf_d + gap, 0.0
        if y + p.d > Du:  # нова платформа
            cur, x, y, shelf_d = Plate(W, D), 0.0, 0.0, 0.0
            plates.append(cur)
        cur.placements.append(Placement(p, x + margin, y + margin, p.w, p.d, False))
        x += p.w + gap
        shelf_d = max(shelf_d, p.d)
    return plates, rejected


def group_by_key(parts):
    groups = defaultdict(list)
    for p in parts:
        groups[p.key].append(p)
    return dict(groups)


def check_no_overlap(plate: Plate, gap: float = 0.0) -> bool:
    pl = plate.placements
    for i in range(len(pl)):
        a = pl[i]
        if a.x < -1e-6 or a.y < -1e-6 or a.x + a.w > plate.W + 1e-6 or a.y + a.d > plate.D + 1e-6:
            return False
        for j in range(i + 1, len(pl)):
            b = pl[j]
            if (a.x < b.x + b.w + gap - 1e-6 and b.x < a.x + a.w + gap - 1e-6 and
                    a.y < b.y + b.d + gap - 1e-6 and b.y < a.y + a.d + gap - 1e-6):
                return False
    return True
