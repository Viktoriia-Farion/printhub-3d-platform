import React, { useState } from "react";
import type { Batch } from "../api";
import { PlateView, Shell } from "../components/ui";

const B_LABEL = { planned: "Заплановано", printing: "Друкується", done: "Надруковано", failed: "Брак" };

/** Робоче місце виробника: черга пакетів друку з розкладкою нестингу. */
export default function MakerQueue({ batches, printers, onAction }: {
  batches: Batch[]; printers: Record<number, string>;
  onAction?: (id: number, a: "start" | "done" | "failed") => void;
}) {
  const [sel, setSel] = useState(batches[0]?.id);
  const b = batches.find((x) => x.id === sel);
  const fmt = (s: string) => new Date(s).toLocaleString("uk-UA", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  return (
    <Shell role="maker" active="Черга друку">
      <h1>Черга друку</h1>
      <div className="grid2 wide-left">
        <section className="card">
          <table className="list">
            <thead><tr><th>Пакет</th><th>Принтер</th><th>Деталей</th><th>Заповнення</th><th>Час, год</th><th>Початок</th><th>Статус</th></tr></thead>
            <tbody>
              {batches.map((x) => (
                <tr key={x.id} className={x.id === sel ? "sel" : ""} onClick={() => setSel(x.id)}>
                  <td>#{x.id}</td><td>{printers[x.printer]}</td><td>{x.layout.items.length}</td>
                  <td><div className="bar"><i style={{ width: `${x.utilization * 100}%` }} /></div>{(x.utilization * 100).toFixed(0)} %</td>
                  <td>{x.est_hours.toFixed(1)}</td><td>{fmt(x.planned_start)}</td>
                  <td><span className={`badge b-${x.status}`}>{B_LABEL[x.status]}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        {b && (
          <section className="card">
            <h2>Пакет #{b.id} — розкладка платформи {b.layout.W}×{b.layout.D} мм</h2>
            <PlateView W={b.layout.W} D={b.layout.D} items={b.layout.items} width={440} />
            <p className="muted">Колір — замовлення. Заповнення платформи {(b.utilization * 100).toFixed(1)} %, деталей: {b.layout.items.length}.</p>
            <div className="actions">
              <button className="primary" disabled={b.status !== "planned"} onClick={() => onAction?.(b.id, "start")}>Почати друк</button>
              <button disabled={b.status !== "printing"} onClick={() => onAction?.(b.id, "done")}>Надруковано</button>
              <button className="danger" disabled={b.status !== "printing"} onClick={() => onAction?.(b.id, "failed")}>Брак</button>
            </div>
          </section>
        )}
      </div>
    </Shell>
  );
}
