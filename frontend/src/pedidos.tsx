import { useEffect, useState } from "react";
import { api, bs } from "./comun";

const PASOS = [["aprobacion", "Aprobación"], ["dinero", "Dinero"], ["compra", "Compra"], ["recepcion", "Recepción"]];
function Pasos({ estado }: { estado: string }) {
  const n = estado === "completado" ? 4 : PASOS.findIndex(([k]) => k === estado);
  if (n < 0) return null;
  return <ol className="pasos">{PASOS.map(([k, t], i) => <li key={k} className={i < n ? "hecho" : ""} aria-current={i === n ? "step" : undefined}>{t}</li>)}</ol>;
}
const NOMBRE: Record<string, string> = { aprobacion: "Por aprobar", observado: "Observado", dinero: "Falta entregar dinero", compra: "Por comprar", recepcion: "Por recibir", regularizar: "Por regularizar", completado: "Completado", rechazado: "Rechazado", anulado: "Anulado", cerrado: "Cerrado con faltantes" };
const COLOR: Record<string, string> = { observado: "#a65300", regularizar: "#b00020", rechazado: "#b00020", anulado: "#5a6785", cerrado: "#a65300", completado: "#146c2e" };
const op = (l: any[]) => l.map((x) => <option key={x.id} value={x.id}>{x.nombre}</option>);
const VACIA = { producto_id: "", nombre: "", unidad: "", cantidad: "", precio: "" };

function Ventana({ titulo, cerrar, children }: { titulo: string; cerrar: () => void; children: any }) {
  return <div className="velo"><div className="modal ancho" role="dialog" aria-modal="true" aria-label={titulo}>
    <div className="acciones"><h2>{titulo}</h2><button type="button" className="enlace" onClick={cerrar}>Cerrar</button></div>{children}</div></div>;
}

function Solicitud({ d, previo, enviar, cerrar }: { d: any; previo?: any; enviar: (x: any) => Promise<void>; cerrar: () => void }) {
  const [x, setX] = useState<any>(previo ? { proyecto_id: previo.proyecto_id, nota: previo.nota, para: previo.para || "", urgente: previo.urgente } : { proyecto_id: d.obras[0]?.id ?? "", nota: "", para: "", urgente: false });
  const [lineas, setLineas] = useState<any[]>(previo ? previo.lineas.map((l: any) => ({ ...VACIA, producto_id: l.producto_id, cantidad: l.cantidad, precio: l.precio || "" })) : [{ ...VACIA }]);
  const [error, setError] = useState("");
  const pon = (n: number, k: string, v: string) => setLineas(lineas.map((l, i) => i === n ? { ...l, [k]: v } : l));
  return <Ventana titulo={previo ? "Corregir pedido" : "Nuevo pedido"} cerrar={cerrar}>
    {!d.obras.length ? <p>No tienes obras asignadas. Pide al gerente que te asigne una en Equipo.</p> :
    <form onSubmit={async (e) => {
      e.preventDefault(); setError("");
      try {
        await enviar({ ...x, para: x.para || null, lineas: lineas.map((l) => ({ ...l, producto_id: l.producto_id || null, precio: l.precio || 0 })) });
      } catch (er: any) { setError(er.message); }
    }}>
      <label>Obra<select value={x.proyecto_id} onChange={(e) => setX({ ...x, proyecto_id: e.target.value })}>{op(d.obras)}</select></label>
      <label>Para qué<input required minLength={2} value={x.nota} onChange={(e) => setX({ ...x, nota: e.target.value })} /></label>
      <label>Se necesita el<input type="date" value={x.para} onChange={(e) => setX({ ...x, para: e.target.value })} /></label>
      {lineas.map((l, n) => <fieldset key={n}><legend>Producto {n + 1}</legend>
        <label>Producto<select value={l.producto_id} onChange={(e) => pon(n, "producto_id", e.target.value)}><option value="">Nuevo…</option>{op(d.productos)}</select></label>
        {!l.producto_id && <><label>Nombre<input required value={l.nombre} onChange={(e) => pon(n, "nombre", e.target.value)} /></label>
          <label>Unidad<input required value={l.unidad} onChange={(e) => pon(n, "unidad", e.target.value)} /></label></>}
        <label>Cantidad<input required type="number" step="any" min="0" value={l.cantidad} onChange={(e) => pon(n, "cantidad", e.target.value)} /></label>
        <label>Precio estimado por unidad<input type="number" step="any" min="0" value={l.precio} onChange={(e) => pon(n, "precio", e.target.value)} /></label>
        {lineas.length > 1 && <button type="button" className="enlace" onClick={() => setLineas(lineas.filter((_, i) => i !== n))}>Quitar</button>}
      </fieldset>)}
      <button type="button" className="enlace" onClick={() => setLineas([...lineas, { ...VACIA }])}>+ Otro producto</button>
      {!previo && <label className="marcar"><input type="checkbox" checked={x.urgente} onChange={(e) => setX({ ...x, urgente: e.target.checked })} />Urgente: comprar ya y aprobar después</label>}
      <button>{previo ? "Reenviar" : "Enviar pedido"}</button>
      {error && <p role="alert">{error}</p>}
    </form>}
  </Ventana>;
}

/** Compra y recepción: una cantidad por línea pendiente. */
function PorLineas({ d, p, tipo, enviar, cerrar }: { d: any; p: any; tipo: "comprar" | "recibir"; enviar: (x: any) => Promise<void>; cerrar: () => void }) {
  const compra = tipo === "comprar";
  const pend = p.lineas.map((l: any) => ({ ...l, resta: +(compra ? l.cantidad - l.comprado : l.comprado - l.recibido).toFixed(4) })).filter((l: any) => l.resta > 0);
  const [v, setV] = useState<any>(() => Object.fromEntries(pend.map((l: any) => [l.id, { cantidad: l.resta, total: compra && l.precio ? +(l.resta * l.precio).toFixed(2) : "" }])));
  const [otros, setOtros] = useState<any>({ almacen_id: d.almacenes[0]?.id ?? "", cuenta_id: "", proveedor_id: "", documento: "", nota: "" });
  const [error, setError] = useState("");
  const pon = (id: number, k: string, val: string) => setV({ ...v, [id]: { ...v[id], [k]: val } });
  const campo = (k: string) => ({ value: otros[k], onChange: (e: any) => setOtros({ ...otros, [k]: e.target.value }) });
  return <Ventana titulo={compra ? "Registrar compra" : "Recibir en almacén"} cerrar={cerrar}>
    {!compra && !d.almacenes.length ? <p>Primero crea un almacén en la sección Almacén.</p> :
    <form onSubmit={async (e) => {
      e.preventDefault(); setError("");
      const items = pend.filter((l: any) => +v[l.id].cantidad > 0).map((l: any) => ({ linea_id: l.id, cantidad: v[l.id].cantidad, ...(compra ? { total: v[l.id].total } : {}) }));
      try {
        await enviar(compra ? { items, cuenta_id: otros.cuenta_id || null, proveedor_id: otros.proveedor_id || null, documento: otros.documento }
          : { items, almacen_id: otros.almacen_id, nota: otros.nota });
      } catch (er: any) { setError(er.message); }
    }}>
      {pend.map((l: any) => <fieldset key={l.id}><legend>{l.producto}: falta {l.resta} {l.unidad}</legend>
        <label>{compra ? "Cantidad comprada" : "Cantidad que llegó"}<input type="number" step="any" min="0" max={l.resta} value={v[l.id].cantidad} onChange={(e) => pon(l.id, "cantidad", e.target.value)} /></label>
        {compra && <label>Importe pagado (Bs)<input type="number" step="any" min="0" required={+v[l.id].cantidad > 0} value={v[l.id].total} onChange={(e) => pon(l.id, "total", e.target.value)} /></label>}
      </fieldset>)}
      {compra ? <>
        {d.cuentas.length > 0 && <label>Se paga con<select {...campo("cuenta_id")}><option value="">Mi fondo</option>{op(d.cuentas)}</select></label>}
        <label>Proveedor<select {...campo("proveedor_id")}><option value="">Sin proveedor</option>{op(d.proveedores)}</select></label>
        <label>N.º de factura o recibo<input {...campo("documento")} /></label>
      </> : <>
        <label>Almacén<select {...campo("almacen_id")}>{op(d.almacenes)}</select></label>
        <label>Observación<input {...campo("nota")} /></label>
      </>}
      <button>Guardar</button>
      {error && <p role="alert">{error}</p>}
    </form>}
  </Ventana>;
}

function Configurar({ d, listo }: { d: any; listo: () => Promise<void> }) {
  const [c, setC] = useState<any>(d.config);
  const [aviso, setAviso] = useState("");
  const [error, setError] = useState("");
  const pon = (k: string, v: any) => { setAviso(""); setC({ ...c, [k]: v }); };
  const paso = (n: number, k: string, v: any) => pon("aprobaciones", c.aprobaciones.map((a: any, i: number) => i === n ? { ...a, [k]: v } : a));
  const roles = (l: string[]) => l.map((r) => <option key={r}>{r}</option>);
  return <form onSubmit={async (e) => {
    e.preventDefault(); setError("");
    try { await api("pedidos/flujo", { ...c, aprobaciones: c.aprobaciones.map((a: any) => ({ ...a, desde: a.desde || 0 })) }, "PUT"); setAviso("Guardado. Vale para los pedidos nuevos."); await listo(); }
    catch (er: any) { setError(er.message); }
  }}>
    <fieldset><legend>Aprobaciones, en orden</legend>
      {!d.niveles && <p>Tu plan no tiene aprobaciones.</p>}
      {c.aprobaciones.map((a: any, n: number) => <div className="acciones izq" key={n}>
        <label>Paso {n + 1}: aprueba<select value={a.rol} onChange={(e) => paso(n, "rol", e.target.value)}>{roles(["gerente", "administrador", "residente"])}</select></label>
        <label>Solo desde (Bs)<input type="number" min="0" step="any" value={a.desde} onChange={(e) => paso(n, "desde", e.target.value)} /></label>
        <button type="button" className="enlace" onClick={() => pon("aprobaciones", c.aprobaciones.filter((_: any, i: number) => i !== n))}>Quitar</button>
      </div>)}
      {c.aprobaciones.length < d.niveles && <button type="button" className="enlace" onClick={() => pon("aprobaciones", [...c.aprobaciones, { rol: "gerente", desde: 0 }])}>+ Agregar paso</button>}
    </fieldset>
    <label>Quién compra<select value={c.comprador} onChange={(e) => pon("comprador", e.target.value)}>{roles(["comprador", "administrador", "residente", "almacenero"])}</select></label>
    <label>Quién recibe<select value={c.receptor} onChange={(e) => pon("receptor", e.target.value)}>{roles(["almacenero", "residente", "administrador", "comprador"])}</select></label>
    <label className="marcar"><input type="checkbox" checked={c.entrega} onChange={(e) => pon("entrega", e.target.checked)} />Antes de comprar se entrega dinero</label>
    <label className="marcar"><input type="checkbox" checked={c.exigir} onChange={(e) => pon("exigir", e.target.checked)} />Solo el gerente puede comprar sin pedido</label>
    <p><small>El gerente puede hacer cualquier paso. Quien pide no puede aprobar su propio pedido.</small></p>
    <button>Guardar flujo</button>
    {aviso && <p role="status">{aviso}</p>}
    {error && <p role="alert">{error}</p>}
  </form>;
}

export default function Pedidos({ yo, cambio }: { yo: any; cambio: () => void }) {
  const [d, setD] = useState<any>(null);
  const [tab, setTab] = useState("");
  const [abierto, setAbierto] = useState<any>(null); // { tipo, p }
  const [error, setError] = useState("");
  const cargar = async () => { setD(await api("pedidos")); cambio(); };
  useEffect(() => { cargar().catch((e) => setError(e.message)); }, []);
  if (!d) return <p>{error || "Cargando…"}</p>;
  const gerente = yo.rol === "gerente";
  const mios = d.pedidos.filter((p: any) => p.me_toca);
  const actual = tab || (mios.length ? "Me toca" : "Todos");
  const enviar = async (ruta: string, x: any, metodo = "POST") => { await api(ruta, x, metodo); setAbierto(null); await cargar(); };
  const decidir = async (p: any, accion: string) => {
    setError("");
    const pide = ["observar", "rechazar", "anular", "cerrar"].includes(accion);
    const nota = pide ? prompt("Motivo:") : "";
    if (nota === null || (!pide && !confirm("¿Confirmas?"))) return;
    try { await enviar(`pedidos/${p.id}/decidir/${accion}`, { nota }); } catch (e: any) { setError(e.message); }
  };
  const BOTON: Record<string, string> = { aprobar: "Aprobar", entregar: "Entregar dinero", comprar: "Registrar compra", recibir: "Recibir", reenviar: "Corregir y reenviar", observar: "Observar", rechazar: "Rechazar", sin_entrega: "Ya tiene dinero", anular: "Anular", cerrar: "Cerrar con faltantes", anular_recepcion: "Anular recepción" };
  const ENLACE = ["observar", "rechazar", "sin_entrega", "anular", "cerrar"];
  return (
    <>
      <div className="acciones"><h1>Pedidos y compras</h1><button onClick={() => setAbierto({ tipo: "nuevo" })}>+ Nuevo pedido</button></div>
      <div className="pestanas">{[`Me toca`, "Todos", ...(gerente ? ["Configurar flujo"] : [])].map((t) => <button key={t} aria-pressed={actual === t} onClick={() => { setTab(t); setError(""); }}>{t}{t === "Me toca" && mios.length > 0 && ` (${mios.length})`}</button>)}</div>
      {error && <p role="alert">{error}</p>}
      {actual === "Configurar flujo" ? <Configurar d={d} listo={cargar} /> : <>
        {!(actual === "Todos" ? d.pedidos : mios).length && <p className="vacio">{actual === "Todos" ? "Todavía no hay pedidos." : "No tienes pedidos pendientes."}</p>}
        {(actual === "Todos" ? d.pedidos : mios).map((p: any) => <article key={p.id} className="pedido">
          <header><h3>Pedido {p.id}: {p.nota}</h3><span className="estado" style={{ background: COLOR[p.estado] || "#022255" }}>{NOMBRE[p.estado]}</span></header>
          <p><small>{p.obra}. Pidió {p.solicitante} el {p.fecha}{p.para && `, para el ${p.para}`}{p.urgente && ". URGENTE"}{p.paso && `. ${p.paso}`}</small></p>
          <Pasos estado={p.estado} />
          {p.aviso && <p className="aviso">{p.aviso}</p>}
          <div className="tabla"><table><thead><tr><th>Producto</th><th>Pedido</th><th>Comprado</th><th>Recibido</th>{p.estimado !== null && <th>Estimado</th>}</tr></thead>
            <tbody>{p.lineas.map((l: any) => <tr key={l.id}><td>{l.producto}</td><td>{l.cantidad} {l.unidad}</td><td>{l.comprado}</td><td>{l.recibido}</td>{p.estimado !== null && <td>{l.precio ? bs(l.cantidad * l.precio) : ""}</td>}</tr>)}</tbody></table></div>
          {p.gastado > 0 && <p>Pagado: <strong>{bs(p.gastado)}</strong></p>}
          <div className="acciones izq">{p.acciones.map((a: string) => <button key={a} className={ENLACE.includes(a) ? "enlace" : ""}
            onClick={() => ["entregar", "comprar", "recibir", "reenviar"].includes(a) ? setAbierto({ tipo: a, p }) : decidir(p, a)}>{BOTON[a]}</button>)}</div>
          <details><summary>Historial</summary><ul className="historial">{p.historial.map((h: any, n: number) => <li key={n}>{h.fecha}, {h.quien}: {h.texto}</li>)}</ul></details>
        </article>)}
      </>}
      {abierto?.tipo === "nuevo" && <Solicitud d={d} cerrar={() => setAbierto(null)} enviar={(x) => enviar("pedidos", x)} />}
      {abierto?.tipo === "reenviar" && <Solicitud d={d} previo={abierto.p} cerrar={() => setAbierto(null)} enviar={(x) => enviar(`pedidos/${abierto.p.id}`, x, "PUT")} />}
      {(abierto?.tipo === "comprar" || abierto?.tipo === "recibir") && <PorLineas d={d} p={abierto.p} tipo={abierto.tipo} cerrar={() => setAbierto(null)} enviar={(x) => enviar(`pedidos/${abierto.p.id}/${abierto.tipo}`, x)} />}
      {abierto?.tipo === "entregar" && <Entrega d={d} p={abierto.p} cerrar={() => setAbierto(null)} enviar={(x) => enviar(`pedidos/${abierto.p.id}/entregar`, x)} />}
    </>
  );
}

function Entrega({ d, p, enviar, cerrar }: { d: any; p: any; enviar: (x: any) => Promise<void>; cerrar: () => void }) {
  const [x, setX] = useState<any>({ persona_id: d.personas[0]?.id ?? "", cuenta_id: d.cuentas[0]?.id ?? "", monto: p.estimado || "" });
  const [error, setError] = useState("");
  const campo = (k: string) => ({ value: x[k], onChange: (e: any) => setX({ ...x, [k]: e.target.value }) });
  return <Ventana titulo="Entregar dinero" cerrar={cerrar}>
    {!d.cuentas.length ? <p>Primero crea una cuenta en Dinero.</p> :
    <form onSubmit={async (e) => { e.preventDefault(); setError(""); try { await enviar(x); } catch (er: any) { setError(er.message); } }}>
      <label>A quién<select {...campo("persona_id")}>{op(d.personas)}</select></label>
      <label>Desde la cuenta<select {...campo("cuenta_id")}>{op(d.cuentas)}</select></label>
      <label>Monto (Bs)<input required type="number" step="any" min="0" {...campo("monto")} /></label>
      <button>Entregar</button>
      {error && <p role="alert">{error}</p>}
    </form>}
  </Ventana>;
}
