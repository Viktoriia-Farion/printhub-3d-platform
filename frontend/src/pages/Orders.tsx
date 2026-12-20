import React from "react";
import type { Order, OrderStatus } from "../api";
import { Shell, StatusBadge, money } from "../components/ui";

const FLOW: OrderStatus[] = ["quoted", "paid", "queued", "printing", "quality_check", "shipped", "completed"];

/** Список замовлень замовника з індикатором етапів життєвого циклу. */
export default function Orders({ orders, onConfirm }: { orders: Order[]; onConfirm?: (id: string) => void }) {
  return (
    <Shell role="client" active="Мої замовлення">
      <h1>Мої замовлення</h1>
      <section className="card">
        <table className="list">
          <thead><tr><th>№</th><th>Дата</th><th>Позиції</th><th>Сума</th><th>Статус</th><th>Етап</th><th /></tr></thead>
          <tbody>
            {orders.map((o) => {
              const step = FLOW.indexOf(o.status);
              return (
                <tr key={o.id}>
                  <td className="mono">{o.id.slice(0, 8)}</td>
                  <td>{new Date(o.created_at).toLocaleDateString("uk-UA")}</td>
                  <td>{o.items.map((i) => `${i.file_name} ×${i.quantity}`).join(", ")}</td>
                  <td>{money(o.total)}</td>
                  <td><StatusBadge s={o.status} />{o.urgent && <span className="urgent">терміново</span>}</td>
                  <td><div className="steps">{FLOW.map((s, i) => <i key={s} className={i <= step ? "done" : ""} title={s} />)}</div></td>
                  <td>{o.status === "shipped" && <button className="primary sm" onClick={() => onConfirm?.(o.id)}>Підтвердити отримання</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </Shell>
  );
}
