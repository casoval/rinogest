import { useEffect, useState } from "react";
import { api, bs, Campo, Modal } from "./comun";

const op = (l: any[]) => l.map((x) => [x.id, x.nombre]);
const ENTRA = ["cobro", "anticipo"], SALE = ["gasto", "pago_deuda", "adelanto", "sueldo", "subcontrato"];

async function reducir(archivo: File) {
  const img = await createImageBitmap(archivo), k = Math.min(1, 1600 / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = img.width * k; c.height = img.height * k;
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.8);
}

export default function Dinero({ yo, obras, equipo }: { yo: any; obras: any[]; equipo: any[] }) {
  const [d, setD] = useState<any>(null);
  const [x, setX] = useState<any>(null);
  const [tab, setTab] = useState("Movimientos");
  const [f, setF] = useState<any>({});
  const [foto, setFoto] = useState("");
  const [error, setError] = useState("");
  const gerente = yo.rol === "gerente", jefe = gerente || yo.rol === "administrador";
  const cargar = async () => { setD(await api("dinero")); setX(await api("finanzas")); };
  const fallo = (e: any) => setError(e.message);
  useEffect(() => { cargar().catch(fallo); }, []);
  if (!d || !x) return <p>{error || "Cargando…"}</p>;

  const nombre = (l: any[], id: any) => l.find((a) => a.id === id)?.nombre || "";
  const movs = d.movimientos.map((m: any) => {
    const det = x.detalle[m.id] || {};
    return { ...m, fecha: det.fecha || m.fecha, documento: det.documento || "", categoria: nombre(x.categorias, det.categoria_id),
      proveedor: nombre(x.proveedores, det.proveedor_id), obra: nombre(obras, m.proyecto_id) };
  });
  const filtrados = movs.filter((m: any) => (!f.desde || m.fecha >= f.desde) && (!f.hasta || m.fecha <= f.hasta) && (!f.obra || m.obra === f.obra) &&
    (!f.categoria || m.categoria === f.categoria) && (!f.texto || (m.concepto + m.proveedor + (m.persona || m.autor)).toLowerCase().includes(f.texto.toLowerCase())));
  const suma = (tipos: string[]) => filtrados.filter((m: any) => m.estado === "aprobado" && tipos.includes(m.tipo)).reduce((t: number, m: any) => t + m.monto, 0);

  const exportar = () => {
    const cols = ["fecha", "tipo", "concepto", "categoria", "proveedor", "documento", "obra", "persona", "autor", "monto", "estado"];
    const celda = (v: any) => { let t = typeof v === "number" ? v.toFixed(2).replace(".", ",") : String(v ?? ""); if (/^[=+\-@]/.test(t)) t = "'" + t; return `"${t.replace(/"/g, '""')}"`; };
    const csv = "\ufeff" + [cols, ...filtrados.map((m: any) => cols.map((c) => m[c]))].map((r) => r.map(celda).join(";")).join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "movimientos.csv"; a.click();
  };

  const extra: Campo[] = [["categoria_id", "Categoría", [["", "Sin categoría"], ...op(x.categorias)]], ["proveedor_id", "Proveedor", [["", "Sin proveedor"], ...op(x.proveedores)]],
    ["documento", "N.º de factura o recibo", "text", { opcional: true }], ["fecha", "Fecha del gasto", "date", { opcional: true }]];
  const base: Campo[] = [["monto", "Monto (Bs)", "number"], ["concepto", "Concepto"]];
  const cuenta: Campo = ["cuenta_id", "Cuenta", op(d.cuentas)];
  const persona: Campo = ["persona_id", "Persona", op(equipo.length ? equipo : d.fondos)];
  const obra: Campo = ["proyecto_id", "Obra", [["", "Gasto de la empresa"], ...op(obras)]];
  const mov = (titulo: string, tipo: string, campos: Campo[]) => <Modal titulo={titulo} campos={campos} enviar={async (v) => {
    const r = await api("dinero/movimientos", { ...v, tipo });
    if (tipo === "gasto") await api(`finanzas/detalle/${r.id}`, v, "PUT");
    await cargar();
  }} />;
  const nuevo = (titulo: string, ruta: string, campos: Campo[]) => <Modal titulo={titulo} campos={campos} enviar={async (v) => { await api(ruta, v); await cargar(); }} />;
  const hacer = (ruta: string, m: string) => { setError(""); if (confirm("¿Confirmas?")) api(ruta, undefined, m).then(cargar).catch(fallo); };
  const borrar = (ruta: string) => <button className="enlace" onClick={() => hacer(ruta, "DELETE")}>Eliminar</button>;
  const tabla = (cab: string[], filas: any) => <div className="tabla"><table><thead><tr>{cab.map((t) => <th key={t}>{t}</th>)}</tr></thead><tbody>{filas}</tbody></table></div>;
  const filtro = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });

  return (
    <>
      <h1>Dinero</h1>
      <div className="kpis">
        {jefe && <div className="kpi principal"><small>En cuentas y cajas</small><strong>{bs(d.cuentas.reduce((t: number, c: any) => t + c.saldo, 0))}</strong></div>}
        {jefe && <div className="kpi"><small>Entradas filtradas</small><strong>{bs(suma(ENTRA))}</strong></div>}
        <div className="kpi"><small>Salidas filtradas</small><strong>{bs(suma(SALE))}</strong></div>
        <div className="kpi"><small>Pendientes de aprobar</small><strong>{d.movimientos.filter((m: any) => m.estado === "pendiente").length}</strong></div>
      </div>
      <div className="acciones izq">
        {yo.rol !== "contratista" && mov("+ Gasto de mi fondo", "gasto", [...base, obra, ...extra])}
        {jefe && d.cuentas.length > 0 && <>
          {mov("Gasto desde cuenta", "gasto", [cuenta, ...base, obra, ...extra])}
          {mov("Entregar dinero", "entrega", [persona, cuenta, ...base])}
          {mov("Recibir devolución", "devolucion", [persona, cuenta, ...base])}
        </>}
      </div>
      <div className="pestanas">{["Movimientos", "Fondos", ...(jefe ? ["Cuentas", "Deudas", "Categorías"] : []), "Proveedores"].map((t) => <button key={t} aria-pressed={tab === t} onClick={() => { setTab(t); setError(""); }}>{t}</button>)}</div>
      {error && <p role="alert">{error}</p>}
      {tab === "Movimientos" && <>
        <div className="acciones izq">
          <label>Desde<input type="date" onChange={filtro("desde")} value={f.desde || ""} /></label>
          <label>Hasta<input type="date" onChange={filtro("hasta")} value={f.hasta || ""} /></label>
          <label>Obra<select onChange={filtro("obra")} value={f.obra || ""}><option value="">Todas</option>{obras.map((o) => <option key={o.id}>{o.nombre}</option>)}</select></label>
          <label>Categoría<select onChange={filtro("categoria")} value={f.categoria || ""}><option value="">Todas</option>{x.categorias.map((c: any) => <option key={c.id}>{c.nombre}</option>)}</select></label>
          <label>Buscar<input onChange={filtro("texto")} value={f.texto || ""} /></label>
          <button onClick={exportar}>Exportar a Excel (CSV)</button>
        </div>
        {tabla(["Fecha", "Concepto", "Tipo", "Obra", "Persona", "Monto", "Estado", "Recibo", ""], filtrados.map((m: any) => <tr key={m.id}>
          <td>{m.fecha}</td><td>{m.concepto}<br /><small>{[m.categoria, m.proveedor, m.documento].filter(Boolean).join(", ")}</small></td><td>{m.tipo.replace("_", " de ")}</td><td>{m.obra}</td><td>{m.persona || m.autor}</td><td>{bs(m.monto)}</td><td>{m.estado}</td>
          <td>{x.fotos.includes(m.id) ? <button className="enlace" onClick={() => api(`finanzas/foto/${m.id}`).then((r) => setFoto(r.data)).catch(fallo)}>Ver</button>
            : <label className="enlace">Subir foto<input type="file" accept="image/*" hidden onChange={async (e) => { const a = e.target.files?.[0]; if (a) try { await api(`finanzas/foto/${m.id}`, { data: await reducir(a) }, "PUT"); await cargar(); } catch (er) { fallo(er); } }} /></label>}</td>
          <td>{gerente && m.estado === "pendiente" && <><button onClick={() => hacer(`dinero/movimientos/${m.id}/aprobar`, "POST")}>Aprobar</button> <button className="enlace" onClick={() => hacer(`dinero/movimientos/${m.id}/rechazar`, "POST")}>Rechazar</button></>}
            {gerente && m.estado === "aprobado" && <button className="enlace" onClick={() => hacer(`dinero/movimientos/${m.id}/anular`, "POST")}>Anular</button>}</td></tr>))}
      </>}
      {tab === "Fondos" && tabla(["Persona", "Saldo por rendir"], d.fondos.map((p: any) => <tr key={p.id}><td>{p.nombre}</td><td>{bs(p.saldo)}</td></tr>))}
      {tab === "Cuentas" && <>{nuevo("+ Nueva cuenta", "dinero/cuentas", [["nombre", "Nombre"], ["inicial", "Saldo inicial", "number"]])}
        {tabla(["Cuenta", "Saldo", ""], d.cuentas.map((c: any) => <tr key={c.id}><td>{c.nombre}</td><td>{bs(c.saldo)}</td><td>{borrar(`finanzas/cuentas/${c.id}`)}</td></tr>))}</>}
      {tab === "Deudas" && <><div className="acciones izq">{nuevo("+ Nueva deuda", "dinero/deudas", [["acreedor", "A quién se debe"], ["total", "Total", "number"], ["vence", "Vence", "date"]])}
        {d.deudas.length > 0 && d.cuentas.length > 0 && mov("Pagar deuda", "pago_deuda", [["deuda_id", "Deuda", d.deudas.map((a: any) => [a.id, a.acreedor])], cuenta, ...base])}</div>
        {tabla(["Acreedor", "Saldo", "Vence"], d.deudas.map((a: any) => <tr key={a.id}><td>{a.acreedor}</td><td>{bs(a.saldo)}</td><td>{a.vence}</td></tr>))}</>}
      {tab === "Categorías" && <>{nuevo("+ Nueva categoría", "finanzas/categorias", [["nombre", "Nombre"]])}
        {tabla(["Categoría", ""], x.categorias.map((c: any) => <tr key={c.id}><td>{c.nombre}</td><td>{borrar(`finanzas/categorias/${c.id}`)}</td></tr>))}</>}
      {tab === "Proveedores" && <>{nuevo("+ Nuevo proveedor", "finanzas/proveedores", [["nombre", "Nombre"], ["nit", "NIT", "text", { opcional: true }], ["telefono", "Teléfono", "text", { opcional: true }]])}
        {tabla(["Proveedor", "NIT", "Teléfono", ""], x.proveedores.map((p: any) => <tr key={p.id}><td>{p.nombre}</td><td>{p.nit}</td><td>{p.telefono}</td><td>{jefe && borrar(`finanzas/proveedores/${p.id}`)}</td></tr>))}</>}
      {foto && <div className="velo" onClick={() => setFoto("")}><div className="modal"><button className="enlace">Cerrar</button><img src={foto} alt="Recibo" style={{ maxWidth: "100%" }} /></div></div>}
    </>
  );
}
