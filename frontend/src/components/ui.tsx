import React from "react";
import type { LayoutItem, OrderStatus } from "../api";

export const STATUS_LABEL: Record<OrderStatus, string> = {
  draft: "Чернетка", quoted: "Розраховано", paid: "Оплачено", queued: "У черзі друку",
  printing: "Друкується", quality_check: "Контроль якості", shipped: "Відправлено",
  completed: "Завершено", cancelled: "Скасовано", refunded: "Кошти повернено", dispute: "Спір",
};

export function StatusBadge({ s }: { s: OrderStatus }) {
  return <span className={`badge badge-${s}`}>{STATUS_LABEL[s]}</span>;
}

export const money = (v: string | number) =>
  `${Number(v).toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} грн`;

export function Shell({ role, active, children }: { role: string; active: string; children: React.ReactNode }) {
  const links: Record<string, string[]> = {
    client: ["Нове замовлення", "Мої замовлення", "Профіль"],
    maker: ["Черга друку", "Мої принтери", "Виплати", "Профіль"],
    admin: ["Фінанси", "Замовлення", "Принтери мережі", "Тарифи"],
  };
  return (
    <div className="shell">
      <header className="top">
        <div className="logo">▲ PrintHub</div>
        <nav>{links[role].map((l) => <a key={l} className={l === active ? "on" : ""}>{l}</a>)}</nav>
        <div className="user">{role === "client" ? "Замовник" : role === "maker" ? "Виробник" : "Адміністратор"}</div>
      </header>
      <main>{children}</main>
    </div>
  );
}

const PALETTE = ["#4f7cff", "#16a394", "#f2994a", "#bb6bd9", "#eb5757", "#2d9cdb", "#6fcf97", "#f2c94c"];

/** SVG-візуалізація розкладки деталей на платформі після нестингу. */
export function PlateView({ W, D, items, width = 420 }: { W: number; D: number; items: LayoutItem[]; width?: number }) {
  const k = width / W;
  const orders = Array.from(new Set(items.map((i) => i.order ?? i.id.split(":")[0])));
  return (
    <svg width={width} height={D * k} viewBox={`0 0 ${W} ${D}`} className="plate">
      <rect x={0} y={0} width={W} height={D} fill="#f4f6fa" stroke="#9aa5b8" strokeWidth={1} />
      {items.map((it) => {
        const o = it.order ?? it.id.split(":")[0];
        const c = PALETTE[orders.indexOf(o) % PALETTE.length];
        return (
          <g key={it.id}>
            <rect x={it.x} y={D - it.y - it.d} width={it.w} height={it.d} fill={c} fillOpacity={0.75} stroke="#1f2a44" strokeWidth={0.6} rx={1.5} />
            {it.w > 18 && it.d > 10 && (
              <text x={it.x + it.w / 2} y={D - it.y - it.d / 2 + 3} fontSize={8} textAnchor="middle" fill="#fff">{o}</text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
