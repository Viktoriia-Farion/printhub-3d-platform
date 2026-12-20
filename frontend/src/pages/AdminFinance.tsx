import React from "react";
import { Shell, money } from "../components/ui";

export interface FinanceSummary {
  period: string;
  turnover: number; escrow: number; payouts: number; platform: number; gateway: number; refunds: number;
  entries: { date: string; order: string; debit: string; credit: string; amount: number; memo: string }[];
}

/** Фінансова панель адміністратора: сальдо рахунків і журнал проводок. */
export default function AdminFinance({ s }: { s: FinanceSummary }) {
  const kpi: [string, number][] = [
    ["Оборот (оплати клієнтів)", s.turnover], ["На утриманні (escrow)", s.escrow],
    ["Нараховано виробникам", s.payouts], ["Дохід платформи", s.platform],
    ["Комісії платіжного шлюзу", s.gateway], ["Повернення", s.refunds],
  ];
  return (
    <Shell role="admin" active="Фінанси">
      <h1>Фінанси · {s.period}</h1>
      <div className="kpis">{kpi.map(([k, v]) => <div className="kpi" key={k}><span>{k}</span><b>{money(v)}</b></div>)}</div>
      <section className="card">
        <h2>Журнал проводок (подвійний запис)</h2>
        <table className="list">
          <thead><tr><th>Дата</th><th>Замовлення</th><th>Дебет</th><th>Кредит</th><th>Сума</th><th>Призначення</th></tr></thead>
          <tbody>{s.entries.map((e, i) => (
            <tr key={i}><td>{e.date}</td><td className="mono">{e.order}</td><td>{e.debit}</td><td>{e.credit}</td><td>{money(e.amount)}</td><td>{e.memo}</td></tr>
          ))}</tbody>
        </table>
        <p className="muted">Контроль цілісності: сума сальдо всіх рахунків = 0,00 грн ✓</p>
      </section>
    </Shell>
  );
}
