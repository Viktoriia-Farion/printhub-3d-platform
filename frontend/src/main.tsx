import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { api, setToken, type Batch, type Material, type Order } from "./api";
import NewOrder from "./pages/NewOrder";
import Orders from "./pages/Orders";
import MakerQueue from "./pages/MakerQueue";

function Login({ onDone }: { onDone: () => void }) {
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    try {
      const t = await api.login(u, p);
      localStorage.setItem("token", t.access);
      setToken(t.access);
      onDone();
    } catch {
      setErr("Невірний логін або пароль");
    }
  }
  return (
    <div className="shell"><header className="top"><div className="logo">▲ PrintHub</div></header>
      <main><form className="card" style={{ maxWidth: 420, margin: "60px auto" }} onSubmit={submit}>
        <h2>Вхід</h2>
        <div className="form" style={{ gridTemplateColumns: "1fr" }}>
          <label>Логін<input value={u} onChange={(e) => setU(e.target.value)} /></label>
          <label>Пароль<input type="password" value={p} onChange={(e) => setP(e.target.value)} /></label>
          <button className="primary" type="submit">Увійти</button>
        </div>
        {err && <div className="alert">{err}</div>}
      </form></main>
    </div>
  );
}

/** Маршрутизація за hash-адресою: #/new, #/orders, #/maker */
function App() {
  const [logged, setLogged] = useState(() => {
    const t = localStorage.getItem("token");
    if (t) setToken(t);
    return !!t;
  });
  const [route, setRoute] = useState(location.hash || "#/new");
  const [materials, setMaterials] = useState<Material[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const logout = () => { localStorage.removeItem("token"); setToken(null); setLogged(false); };
  useEffect(() => {
    const f = () => setRoute(location.hash);
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  useEffect(() => {
    if (!logged) return;
    const fail = (e: any) => { if (e.status === 401) logout(); };
    if (route === "#/orders") api.orders().then((r) => setOrders(r.results)).catch(fail);
    else if (route === "#/maker") api.batches().then((r) => setBatches(r.results)).catch(fail);
    else api.materials().then((r) => setMaterials(r.results)).catch(fail);
  }, [route, logged]);
  if (!logged) return <Login onDone={() => setLogged(true)} />;
  const nav = (
    <div style={{ position: "fixed", right: 20, bottom: 16, display: "flex", gap: 8 }}>
      <a href="#/new"><button>Нове замовлення</button></a>
      <a href="#/orders"><button>Мої замовлення</button></a>
      <a href="#/maker"><button>Черга виробника</button></a>
      <button onClick={logout}>Вийти</button>
    </div>
  );
  let page;
  if (route === "#/orders") page = <Orders orders={orders} onConfirm={(id) => api.confirm(id).then(() => location.reload())} />;
  else if (route === "#/maker") page = <MakerQueue batches={batches} printers={{}} onAction={(id, a) => api.batchAction(id, a).then(() => location.reload())} />;
  else page = materials.length ? <NewOrder materials={materials} /> :
    <div className="card" style={{ margin: 40 }}>Довідник матеріалів порожній. Додайте матеріали в адмінпанелі: <a href="/admin/">/admin/</a></div>;
  return <>{page}{nav}</>;
}

createRoot(document.getElementById("root")!).render(<App />);
