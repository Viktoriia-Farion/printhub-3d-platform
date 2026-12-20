import React, { useState } from "react";
import { api, type Material, type Order, type OrderItem } from "../api";
import { Shell, money } from "../components/ui";

interface Props { materials: Material[]; initialOrder?: Order; }

/** Сторінка створення замовлення: завантаження STL, параметри друку, миттєвий розрахунок. */
export default function NewOrder({ materials, initialOrder }: Props) {
  const [order, setOrder] = useState<Order | undefined>(initialOrder);
  const [material, setMaterial] = useState(materials[0]?.id);
  const [infill, setInfill] = useState(20);
  const [layer, setLayer] = useState(0.2);
  const [qty, setQty] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function upload(file: File) {
    setBusy(true); setError(null);
    try {
      const o = order ?? (await api.createOrder());
      const form = new FormData();
      form.append("model_file", file);
      form.append("material", String(material));
      form.append("infill", String(infill / 100));
      form.append("layer_height", String(layer));
      form.append("quantity", String(qty));
      await api.addItem(o.id, form);
      const q = await api.quote(o.id);
      setOrder(q.order);
    } catch (e: any) {
      setError(e.body?.model_file ?? e.message);
    } finally { setBusy(false); }
  }

  async function pay() {
    if (!order) return;
    const { data, signature } = await api.checkout(order.id);
    const f = document.createElement("form");
    f.method = "POST"; f.action = "https://www.liqpay.ua/api/3/checkout";
    for (const [k, v] of Object.entries({ data, signature })) {
      const i = document.createElement("input"); i.name = k; i.value = v; f.appendChild(i);
    }
    document.body.appendChild(f); f.submit();
  }

  return (
    <Shell role="client" active="Нове замовлення">
      <h1>Нове замовлення</h1>
      <div className="grid2">
        <section className="card">
          <h2>1. Модель і параметри друку</h2>
          <label className="drop">
            <input type="file" accept=".stl" disabled={busy} onChange={(e) => e.target.files && upload(e.target.files[0])} />
            <span>Перетягніть STL-файл сюди або натисніть, щоб обрати (до 100 МБ)</span>
          </label>
          <div className="form">
            <label>Матеріал
              <select value={material} onChange={(e) => setMaterial(+e.target.value)}>
                {materials.map((m) => <option key={m.id} value={m.id}>{m.name} — {m.technology}, {money(m.price_per_kg)}/кг</option>)}
              </select>
            </label>
            <label>Заповнення, %<input type="number" min={0} max={100} value={infill} onChange={(e) => setInfill(+e.target.value)} /></label>
            <label>Висота шару, мм
              <select value={layer} onChange={(e) => setLayer(+e.target.value)}>
                {[0.1, 0.15, 0.2, 0.28].map((v) => <option key={v} value={v}>{v}</option>)}
              </select>
            </label>
            <label>Кількість<input type="number" min={1} value={qty} onChange={(e) => setQty(+e.target.value)} /></label>
          </div>
          {error && <div className="alert">{error}</div>}
        </section>
        <section className="card">
          <h2>2. Розрахунок вартості</h2>
          {!order?.items.length && <p className="muted">Завантажте модель, щоб отримати розрахунок.</p>}
          {order?.items.map((it) => <ItemQuote key={it.id} it={it} />)}
          {order && order.items.length > 0 && (
            <div className="total">
              <span>До сплати</span><b>{money(order.total)}</b>
              <button className="primary" onClick={pay}>Оплатити через LiqPay</button>
            </div>
          )}
        </section>
      </div>
    </Shell>
  );
}

function ItemQuote({ it }: { it: OrderItem }) {
  const q = it.quote;
  const rows: [string, string | undefined][] = [
    ["Матеріал", q.material_cost], ["Машинний час", q.machine_cost], ["Постобробка", q.post_cost],
    ["Підготовка платформи", q.setup_cost], ["Резерв на брак", q.risk_cost],
    ["Комісія платформи", q.platform_fee], ["Знижка за кількість", q.discount && `−${q.discount}`],
  ];
  return (
    <div className="item">
      <div className="item-head">
        <b>{it.file_name}</b>
        <span className="muted">{it.size_x.toFixed(1)}×{it.size_y.toFixed(1)}×{it.size_z.toFixed(1)} мм ·
          {" "}{(it.volume_mm3 / 1000).toFixed(1)} см³ · {it.quantity} шт. · {q.mass_g} г · ≈{Number(q.print_hours).toFixed(1)} год</span>
        {!it.watertight && <span className="warn">Сітка не замкнена — можливі дефекти друку</span>}
      </div>
      <table className="breakdown"><tbody>
        {rows.map(([k, v]) => v && <tr key={k}><td>{k}</td><td>{money(v.replace("−", ""))}{v.startsWith("−") ? " (знижка)" : ""}</td></tr>)}
        <tr className="sum"><td>Разом за позицію</td><td>{money(it.price)}</td></tr>
      </tbody></table>
    </div>
  );
}
