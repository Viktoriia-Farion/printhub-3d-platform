"""Модель автоматизованого білінгу колективного 3D-друку.

Вартість позиції замовлення формується як

    S = (C_mat + C_mach + C_post + C_setup) / (1 - p_fail)            (1)
    P_maker = S * (1 + mu)                                            (2)
    P_client = P_maker * (1 + kappa) * (1 - d(q))                     (3)

де C_mat - вартість матеріалу, C_mach - вартість машинного часу,
C_post - постобробка, C_setup - частка спільних витрат на підготовку
платформи (розподіляється між деталями пакета нестингу пропорційно до
займаної площі), p_fail - імовірність браку, mu - націнка виробника,
kappa - комісія платформи, d(q) - знижка за кількість.

Усі грошові розрахунки виконуються в Decimal з округленням до копійки.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

CENT = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ довідники
@dataclass(frozen=True)
class Material:
    code: str
    technology: str          # FDM | SLA
    density_g_cm3: float
    price_per_kg: float      # грн/кг (для смоли - грн/кг)
    waste_factor: float = 0.05   # підтримки, кайма, промивка


@dataclass(frozen=True)
class PrinterProfile:
    name: str
    technology: str
    build_x: float
    build_y: float
    build_z: float
    flow_mm3_s: float         # ефективна об'ємна продуктивність, мм^3/с
    hourly_rate: float        # амортизація + електроенергія + обслуговування, грн/год
    setup_minutes: float = 10.0   # підготовка платформи на один запуск
    failure_rate: float = 0.04    # історична частка браку


@dataclass(frozen=True)
class PrintSettings:
    layer_height: float = 0.2
    infill: float = 0.2          # 0..1
    wall_mm: float = 1.2
    quantity: int = 1
    post_minutes: float = 5.0    # ручна постобробка на одну деталь


@dataclass(frozen=True)
class Tariff:
    maker_markup: float = 0.25       # mu
    platform_commission: float = 0.12  # kappa
    post_rate_hour: float = 200.0    # грн/год ручної праці
    payment_fee: float = 0.015       # комісія платіжного шлюзу
    min_order: float = 50.0          # мінімальна вартість позиції
    max_discount: float = 0.20
    discount_alpha: float = 0.05


# ------------------------------------------------------------- оцінки фізики
def effective_volume_mm3(volume: float, area: float, s: PrintSettings) -> float:
    """Об'єм матеріалу з урахуванням оболонки та заповнення."""
    shell = min(volume, area * s.wall_mm * 0.5)  # половина - перекриття периметрів
    return shell + s.infill * max(volume - shell, 0.0)


def print_time_h(v_eff: float, height: float, p: PrinterProfile, s: PrintSettings) -> float:
    layers = max(1, math.ceil(height / s.layer_height))
    # коефіцієнт якості: тонкий шар знижує продуктивність
    q = min(1.0, s.layer_height / 0.2) if p.technology == "FDM" else 1.0
    t_extrude = v_eff / (p.flow_mm3_s * max(q, 0.3))
    t_layers = layers * (1.5 if p.technology == "FDM" else 6.0)  # переходи/експозиція шару, с
    return (t_extrude + t_layers) / 3600.0


def quantity_discount(q: int, t: Tariff) -> float:
    return min(t.max_discount, t.discount_alpha * math.log(q)) if q > 1 else 0.0


# ------------------------------------------------------------------- котирування
@dataclass
class Quote:
    mass_g: float
    print_hours: float
    material_cost: Decimal
    machine_cost: Decimal
    post_cost: Decimal
    setup_cost: Decimal
    risk_cost: Decimal
    maker_price: Decimal
    platform_fee: Decimal
    discount: Decimal
    client_price: Decimal
    breakdown: dict = field(default_factory=dict)


def quote(volume_mm3: float, area_mm2: float, height_mm: float,
          material: Material, printer: PrinterProfile, s: PrintSettings,
          t: Tariff = Tariff(), setup_share: float = 1.0) -> Quote:
    """Розрахунок вартості позиції.

    setup_share - частка витрат на підготовку платформи, що припадає на
    позицію (1.0 - деталь друкується окремо; після нестингу < 1.0).
    """
    if material.technology != printer.technology:
        raise ValueError("Матеріал несумісний з технологією принтера")
    q = s.quantity
    v_eff = effective_volume_mm3(volume_mm3, area_mm2, s)
    mass = v_eff / 1000.0 * material.density_g_cm3 * (1 + material.waste_factor)
    hours = print_time_h(v_eff, height_mm, printer, s)

    c_mat = mass / 1000.0 * material.price_per_kg * q
    c_mach = hours * printer.hourly_rate * q
    c_post = s.post_minutes / 60.0 * t.post_rate_hour * q
    c_setup = printer.setup_minutes / 60.0 * (printer.hourly_rate + t.post_rate_hour) * setup_share
    base = c_mat + c_mach + c_post + c_setup
    s_total = base / (1 - printer.failure_rate)
    risk = s_total - base
    maker = max(s_total * (1 + t.maker_markup), t.min_order / (1 + t.platform_commission))
    d = quantity_discount(q, t)
    gross = maker * (1 + t.platform_commission)
    client = gross * (1 - d)
    # знижку фінансують пропорційно виробник і платформа
    maker_after = money(maker * (1 - d))
    client_m = money(client)
    fee = client_m - maker_after  # залишок після округлення - інваріант суми
    return Quote(
        mass_g=round(mass * q, 2), print_hours=round(hours * q, 3),
        material_cost=money(c_mat), machine_cost=money(c_mach), post_cost=money(c_post),
        setup_cost=money(c_setup), risk_cost=money(risk),
        maker_price=maker_after, platform_fee=fee,
        discount=money(gross - client), client_price=client_m,
        breakdown={"v_eff_mm3": round(v_eff, 1), "discount_rate": round(d, 4)},
    )


def allocate_setup(areas: Iterable[float]) -> list:
    """Розподіл спільних витрат на підготовку пакета пропорційно площам деталей."""
    areas = list(areas)
    total = sum(areas)
    return [a / total for a in areas] if total > 0 else []


# ------------------------------------------------------- подвійний запис (ledger)
class LedgerError(RuntimeError):
    pass


@dataclass
class Entry:
    order_id: str
    debit: str
    credit: str
    amount: Decimal
    memo: str


class Ledger:
    """Спрощена бухгалтерська книга з подвійним записом.

    Рахунки: client:<id>, escrow, maker:<id>, platform, gateway.
    Інваріант: сума всіх сальдо дорівнює нулю.
    """

    def __init__(self):
        self.entries: list[Entry] = []

    def post(self, order_id, debit, credit, amount, memo=""):
        amount = money(amount)
        if amount <= 0:
            raise LedgerError("Сума проводки має бути додатною")
        self.entries.append(Entry(order_id, debit, credit, amount, memo))

    def balance(self, account: str) -> Decimal:
        b = Decimal("0")
        for e in self.entries:
            if e.debit == account:
                b += e.amount
            if e.credit == account:
                b -= e.amount
        return b

    def total(self) -> Decimal:
        accs = {e.debit for e in self.entries} | {e.credit for e in self.entries}
        return sum((self.balance(a) for a in accs), Decimal("0"))

    # --- бізнес-операції
    def capture_payment(self, order_id, client, q: Quote, t: Tariff = Tariff()):
        """Оплата замовлення: кошти утримуються на escrow до виконання."""
        gw = money(q.client_price * Decimal(str(t.payment_fee)))
        self.post(order_id, "escrow", f"client:{client}", q.client_price - gw, "оплата (escrow)")
        self.post(order_id, "gateway", f"client:{client}", gw, "комісія платіжного шлюзу")

    def settle(self, order_id, maker, q: Quote):
        """Після підтвердження отримання: виплата виробнику та дохід платформи."""
        held = self.order_escrow(order_id)
        self.post(order_id, f"maker:{maker}", "escrow", q.maker_price, "виплата виробнику")
        rest = held - q.maker_price
        if rest > 0:
            self.post(order_id, "platform", "escrow", rest, "комісія платформи")

    def refund(self, order_id, client):
        held = self.order_escrow(order_id)
        if held > 0:
            self.post(order_id, f"client:{client}", "escrow", held, "повернення коштів")

    def order_escrow(self, order_id) -> Decimal:
        b = Decimal("0")
        for e in self.entries:
            if e.order_id != order_id:
                continue
            if e.debit == "escrow":
                b += e.amount
            if e.credit == "escrow":
                b -= e.amount
        return b
