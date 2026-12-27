import { useEffect, useState } from "react";
import { api, bs } from "./comun";
import { TIPOS } from "./reportes";
import "./comprobantes.css";

const CLASES: Record<string, [string, string[]]> = { entrada: ["Nota de entrada", ["ingreso", "compra", "credito", "devolucion", "retorno"]], salida: ["Nota de salida", ["consumo", "prestamo", "baja"]], traslado: ["Nota de traslado", ["traslado"]] };
const hoy = () => new Date(Date.now() - 4 * 3600e3).toISOString().slice(0, 10);

export default function Comprobantes({ yo, obras, items, almacenes, productos, cuentas, cambio }: any) {
  const [lista, setLista] = useState<any[]>([]);
  const [f, setF] = useState<any>(null);
  const [ver, setVer] = useState<any>(null);
  const [error, setError] = useState("");
  const [bib, setBib] = useState<any[]>([]);
  const [q, setQ] = useState(""), [clase, setClase] = useState(""), [desde, setDesde] = useState(""), [hasta, setHasta] = useState("");
  const jefe = yo.rol === "gerente" || yo.rol === "administrador";
  const puede = (m: string) => jefe || (m === "compra" ? ["residente", "comprador"] : ["residente", "almacenero"]).includes(yo.rol) && m !== "ingreso" && m !== "credito";
  const cargar = () => api("almacen/comprobantes").then(setLista);
  useEffect(() => { cargar().catch((e) => setError(e.message)); }, []);
  const verBiblioteca = () => api("rinocost/catalogo").then(setBib).catch(() => {});
  // el gerente refresca la copia al entrar; si RinoCost no responde, queda la anterior
  useEffect(() => { verBiblioteca(); if (jefe) api("rinocost/sincronizar", undefined, "POST").then(async () => { await verBiblioteca(); await cambio(); }).catch(() => {}); }, []);
  const nuevo = (c: string) => { setError(""); setF({ clase: c, motivo: CLASES[c][1].find(puede), fecha: hoy(), lineas: [{}] }); };
  const pon = (k: string, v: any) => setF({ ...f, [k]: v });
  const linea = (i: number, k: string, v: string) => pon("lineas", f.lineas.map((x: any, j: number) => (j === i ? { ...x, [k]: v } : x)));
  const limpio = (o: any) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== ""));
  const guardar = async (e: any) => {
    e.preventDefault(); setError("");
    try {
      const lineas = [];
      for (const l of f.lineas.map(limpio) as any[]) {  // lo elegido de la biblioteca obtiene su ficha
        if (String(l.producto_id).startsWith("b")) l.producto_id = (await api(`rinocost/catalogo/${l.producto_id.slice(1)}/usar`, undefined, "POST")).producto_id;
        lineas.push(l);
      }
      await api("almacen/comprobantes", { ...limpio(f), lineas }); setF(null); await cargar(); await cambio(); await verBiblioteca(); } catch (x: any) { setError(x.message); }
  };
  const anular = async (c: any) => {
    const motivo = prompt(`Motivo para anular ${c.codigo}`);
    if (!motivo) return;
    setError("");
    try { await api(`almacen/comprobantes/${c.id}/anular`, { motivo }); await cargar(); await cambio(); } catch (x: any) { setError(x.message); }
  };
  const campo = (k: string, t: string, tipo = "text", req = false) => <label>{t}<input type={tipo} required={req} value={f[k] || ""} onChange={(e) => pon(k, e.target.value)} /></label>;
  const elige = (k: string, t: string, l: any[], req = true) => <label>{t}<select required={req} value={f[k] || ""} onChange={(e) => pon(k, e.target.value)}><option value="">Elegir</option>{l.map((x: any) => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></label>;
  const conValor = f && ["compra", "credito", "ingreso"].includes(f.motivo);
  const visibles = lista.filter((c) => (!clase || c.clase === clase) && (!desde || c.fecha >= desde) && (!hasta || c.fecha <= hasta) &&
    [c.codigo, c.persona, c.referencia, c.obra, c.observaciones, ...c.lineas.map((l: any) => l.producto)].join(" ").toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <div className="acciones izq">{Object.entries(CLASES).map(([k, [t, m]]) => m.some(puede) && <button key={k} disabled={!almacenes.length || (!productos.length && !bib.length)} onClick={() => nuevo(k)}>+ {t}</button>)}</div>
      <div className="acciones izq">
        <input placeholder="Buscar número, persona, producto" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Clase" value={clase} onChange={(e) => setClase(e.target.value)}><option value="">Todos</option>{Object.entries(CLASES).map(([k, [t]]) => <option key={k} value={k}>{t}</option>)}</select>
        <label>Desde<input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} /></label>
        <label>Hasta<input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} /></label>
      </div>
      {error && !f && <p role="alert">{error}</p>}
      <div className="tabla"><table><thead><tr>{["Número", "Fecha", "Motivo", "Responsable", "Estado", ""].map((t) => <th key={t}>{t}</th>)}</tr></thead><tbody>
        {visibles.map((c) => <tr key={c.id}><td>{c.codigo}</td><td>{c.fecha}</td><td>{TIPOS[c.motivo]}</td><td>{c.persona}</td><td>{c.anulado ? "Anulado" : "Vigente"}</td>
          <td><button className="enlace" onClick={() => setVer(c)}>Ver e imprimir</button>{yo.rol === "gerente" && !c.anulado && c.motivo !== "compra" && <button className="enlace" onClick={() => anular(c)}>Anular</button>}</td></tr>)}
      </tbody></table></div>
      {f && <div className="velo"><form className="modal ancho" onSubmit={guardar}>
        <div className="acciones"><h2>{CLASES[f.clase][0]}</h2><button type="button" className="enlace" onClick={() => setF(null)}>Cerrar</button></div>
        {f.clase !== "traslado" && <label>Motivo<select value={f.motivo} onChange={(e) => pon("motivo", e.target.value)}>{CLASES[f.clase][1].filter(puede).map((m) => <option key={m} value={m}>{TIPOS[m]}</option>)}</select></label>}
        {campo("fecha", "Fecha", "date", true)}
        {elige("almacen_id", f.clase === "entrada" ? "Almacén que recibe" : "Almacén de origen", almacenes)}
        {f.clase === "traslado" && elige("destino_id", "Almacén de destino", almacenes)}
        {["consumo", "devolucion"].includes(f.motivo) && <>{elige("item_id", "Ítem (opcional)", items, false)}{elige("proyecto_id", "Obra (si no eliges ítem)", obras, false)}</>}
        {f.motivo === "compra" && jefe && elige("cuenta_id", "Pagado con (vacío: mi fondo)", cuentas, false)}
        {f.motivo === "credito" && <>{campo("acreedor", "Proveedor", "text", true)}{campo("vence", "Vence", "date", true)}</>}
        {campo("persona", f.clase === "entrada" ? "Entregado por" : "Recibido por", "text", f.clase === "salida" || f.motivo === "retorno")}
        {campo("referencia", "Factura, guía o referencia")}
        {campo("observaciones", f.motivo === "ingreso" ? "Observaciones (indica el origen)" : "Observaciones", "text", f.motivo === "ingreso")}
        <h3>Productos</h3>
        {f.lineas.map((l: any, i: number) => <div className="renglon" key={i}>
          <select aria-label="Producto" required value={l.producto_id || ""} onChange={(e) => linea(i, "producto_id", e.target.value)}><option value="">Producto</option>{productos.map((p: any) => <option key={p.id} value={p.id}>{p.nombre} ({p.existencia} {p.unidad})</option>)}{bib.length > 0 && <optgroup label="De la biblioteca">{bib.map((b) => <option key={"b" + b.id} value={"b" + b.id}>{b.nombre} ({b.unidad})</option>)}</optgroup>}</select>
          <input aria-label="Cantidad" placeholder="Cantidad" type="number" step="any" min="0" required value={l.cantidad || ""} onChange={(e) => linea(i, "cantidad", e.target.value)} />
          {conValor && <input aria-label="Importe total" placeholder="Importe Bs" type="number" step="0.01" required={f.motivo !== "ingreso"} value={l.total || ""} onChange={(e) => linea(i, "total", e.target.value)} />}
          {f.lineas.length > 1 && <button type="button" className="enlace" onClick={() => pon("lineas", f.lineas.filter((_: any, j: number) => j !== i))}>Quitar</button>}
        </div>)}
        <button type="button" className="enlace" onClick={() => pon("lineas", [...f.lineas, {}])}>+ Añadir producto</button>
        <button>Guardar comprobante</button>
        {error && <p role="alert">{error}</p>}
      </form></div>}
      {ver && <div className="velo imprimir"><div className="modal ancho">
        <div className="acciones no-imprimir"><button onClick={() => window.print()}>Imprimir o guardar PDF</button><button className="enlace" onClick={() => setVer(null)}>Cerrar</button></div>
        <h2>{yo.empresa}</h2>
        <h3>{CLASES[ver.clase][0]} {ver.codigo}{ver.anulado && " (ANULADO)"}</h3>
        <p>{[["Fecha", ver.fecha], ["Motivo", TIPOS[ver.motivo]], ["Origen", ver.origen], ["Destino", ver.destino], ["Obra", ver.obra], [ver.clase === "entrada" ? "Entregado por" : "Recibido por", ver.persona], ["Referencia", ver.referencia], ["Observaciones", ver.observaciones], ["Registrado por", ver.usuario], ["Motivo de anulación", ver.anulacion]].filter(([, v]) => v).map(([t, v]) => <span key={t}>{t}: {v}<br /></span>)}</p>
        <table><thead><tr><th>N.º</th><th>Producto</th><th>Unidad</th><th>Cantidad</th><th>Importe</th></tr></thead><tbody>
          {ver.lineas.map((l: any, i: number) => <tr key={i}><td>{i + 1}</td><td>{l.producto}</td><td>{l.unidad}</td><td>{l.cantidad}</td><td>{l.costo === null ? "" : bs(l.costo)}</td></tr>)}
        </tbody></table>
        <div className="firmas">{["Entregué conforme", "Recibí conforme", "V.º B.º"].map((t) => <span key={t}>{t}<small>Nombre y C.I.</small></span>)}</div>
      </div></div>}
    </>
  );
}
