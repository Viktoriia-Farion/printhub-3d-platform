// Серверний рендер сторінок з демонстраційними даними для знімків екрана
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync, writeFileSync } from "node:fs";
import NewOrder from "./src/pages/NewOrder";
import Orders from "./src/pages/Orders";
import MakerQueue from "./src/pages/MakerQueue";
import AdminFinance from "./src/pages/AdminFinance";

const d = JSON.parse(readFileSync("../screens/demo.json", "utf8"));
const css = readFileSync("./src/styles.css", "utf8");
const page = (el: React.ReactElement) =>
  `<!doctype html><html lang="uk"><head><meta charset="utf-8"><style>${css}</style></head><body>${renderToStaticMarkup(el)}</body></html>`;
writeFileSync("../screens/new_order.html", page(<NewOrder materials={d.materials} initialOrder={d.order} />));
writeFileSync("../screens/orders.html", page(<Orders orders={d.orders} />));
writeFileSync("../screens/maker.html", page(<MakerQueue batches={d.batches} printers={d.printers} />));
writeFileSync("../screens/finance.html", page(<AdminFinance s={d.finance} />));
console.log("rendered");
