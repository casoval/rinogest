import { Fragment, useEffect, useState } from "react";
import { api, bs, Campo, Modal } from "./comun";
import Avance from "./avance";
import Planillas from "./planillas";
import Importar from "./importar";

const ESTADOS = ["En ejecución", "Por iniciar", "Paralizada", "Concluida"];
const campos = (o: any = {}): Campo[] => [["nombre", "Nombre de la obra", "text", { valor: o.nombre }],
  ["cliente", "Entidad o cliente", "text", { valor: o.cliente, opcional: true }], ["ubicacion", "Ubicación", "text", { valor: o.ubicacion, opcional: true }],
  ["inicio", "Inicio", "date", { valor: o.inicio, opcional: true }], ["fin", "Fin previsto", "date", { valor: o.fin, opcional: true }],
  ["estado", "Estado", ESTADOS.map((e) => [e, e]), { valor: o.estado }]];
const item = (i: any = {}): Campo[] => [["descripcion", "Descripción", "text", { valor: i.descripcion }], ["unidad", "Unidad", "text", { valor: i.unidad }],
  ["cantidad", "Cantidad", "number", { valor: i.cantidad }], ["precio", "Precio unitario de venta", "number", { valor: i.precio }]];
const conCosto = (i: any = {}): Campo[] => [...item(i), ["costo", "Costo directo unitario", "number", { valor: i.costo, opcional: true }]];

function Presupuesto({ p, yo }: { p: any; yo: any }) {
  const [items, setItems] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [apu, setApu] = useState<any>(null);
  const cargar = () => api(`proyectos/${p.id}/items`).then((x) => { setItems(x); setError(""); }).catch((e) => setError(e.message));
  useEffect(() => { cargar(); }, [p.id]);
  const gerente = yo.rol === "gerente", jefe = gerente || yo.rol === "administrador";
  const venta = items.reduce((t, i) => t + i.cantidad * i.precio, 0);
  const costo = items.reduce((t, i) => t + i.cantidad * (i.costo ?? 0), 0);
  const sinCosto = items.filter((i) => i.costo === null).length;
  return (
    <>
      <div className="kpis">
        <div className="kpi principal"><small>Presupuesto de venta</small><strong>{bs(venta)}</strong></div>
        {jefe && <div className="kpi"><small>Costo directo previsto{sinCosto ? ` (faltan ${sinCosto} ítems)` : ""}</small><strong>{bs(costo)}</strong></div>}
        {jefe && items.length > 0 && !sinCosto && <div className="kpi"><small>Venta menos costo directo</small><strong>{bs(venta - costo)}</strong></div>}
      </div>
      <div className="acciones izq">
        {(gerente || yo.rol === "residente") && <Modal titulo="+ Agregar ítem" campos={gerente ? conCosto() : item()} enviar={async (d) => { await api(`proyectos/${p.id}/items`, d); await cargar(); }} />}
        {gerente && <Importar pid={p.id} listo={cargar} />}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="tabla"><table>
        <thead><tr><th>Ítem</th><th>Unidad</th><th>Cantidad</th><th>Precio</th>{jefe && <th>Costo</th>}<th>Parcial</th><th></th></tr></thead>
        <tbody>{items.map((i, n) => <Fragment key={i.id}>
          {i.modulo && i.modulo !== items[n - 1]?.modulo && <tr><th colSpan={jefe ? 7 : 6}>{i.modulo}</th></tr>}
          <tr><td>{i.descripcion}</td><td>{i.unidad}</td><td>{i.cantidad}</td><td>{bs(i.precio)}</td>{jefe && <td>{i.costo === null ? "" : bs(i.costo)}</td>}<td>{bs(i.cantidad * i.precio)}</td>
            <td>{i.apu.length > 0 && <button className="enlace" onClick={() => setApu(i)}>APU</button>}
              {gerente && <><Modal titulo="Editar" clase="enlace" campos={conCosto(i)} enviar={async (d) => { await api(`catalogo/items/${i.id}`, d, "PUT"); await cargar(); }} />
              <button className="enlace" onClick={() => confirm("¿Eliminar el ítem?") && api(`catalogo/items/${i.id}`, undefined, "DELETE").then(cargar).catch((e) => setError(e.message))}>Eliminar</button></>}</td></tr>
        </Fragment>)}</tbody>
      </table></div>
      {apu && <div className="velo" onClick={() => setApu(null)}><div className="modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="acciones"><h2>{apu.descripcion}</h2><button className="enlace" onClick={() => setApu(null)}>Cerrar</button></div>
        <p><small>Análisis importado, por {apu.unidad}. No incluye gastos generales, utilidad ni IT.</small></p>
        <div className="tabla"><table><thead><tr><th>Recurso</th><th>Cantidad</th><th>Precio</th><th>Parcial</th></tr></thead>
          <tbody>{apu.apu.map((l: any, n: number) => <tr key={n}><td>{l[1]}<br /><small>{l[0]} {l[2]}</small></td><td>{l[3]}</td><td>{l[3] === null ? "" : l[4]}</td><td>{bs(l[3] === null ? l[4] : l[3] * l[4])}</td></tr>)}</tbody></table></div>
      </div></div>}
    </>
  );
}

export default function Obras({ yo, cambio }: { yo: any; cambio: () => void }) {
  const [obras, setObras] = useState<any[]>([]);
  const [id, setId] = useState<number | null>(null);
  const [pestana, setPestana] = useState("Presupuesto");
  const [buscar, setBuscar] = useState("");
  const cargar = () => api("catalogo/obras").then(setObras);
  useEffect(() => { cargar(); }, []);
  const gerente = yo.rol === "gerente";
  const tecnico = ["gerente", "administrador", "residente"].includes(yo.rol);
  const sel = obras.find((o) => o.id === id);
  const guardar = async (ruta: string, d: any, m = "POST") => { await api(ruta, d, m); await cargar(); cambio(); };
  if (sel) return (
    <>
      <button className="enlace" onClick={() => setId(null)}>Volver a las obras</button>
      <div className="acciones"><div><h1>{sel.nombre}</h1><small>{[sel.cliente, sel.ubicacion, sel.estado].filter(Boolean).join(", ")}</small></div>
        {gerente && <Modal titulo="Editar datos" campos={campos(sel)} enviar={(d) => guardar(`catalogo/obras/${sel.id}`, d, "PUT")} />}</div>
      <div className="pestanas">{["Presupuesto", ...(tecnico ? ["Avance", "Planillas"] : [])].map((x) => <button key={x} aria-pressed={pestana === x} onClick={() => setPestana(x)}>{x}</button>)}</div>
      {pestana === "Presupuesto" && <Presupuesto p={sel} yo={yo} />}
      {pestana === "Avance" && <Avance p={sel} />}
      {pestana === "Planillas" && <Planillas yo={yo} p={sel} />}
    </>
  );
  return (
    <>
      <div className="acciones"><h1>Obras y proyectos</h1>{gerente && <Modal titulo="+ Nueva obra" campos={campos()} enviar={(d) => guardar("catalogo/obras", d)} />}</div>
      <input placeholder="Buscar obra o cliente" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
      {!obras.length && <p className="vacio">Todavía no hay obras.</p>}
      <div className="rejilla">{obras.filter((o) => (o.nombre + o.cliente).toLowerCase().includes(buscar.toLowerCase())).map((o) => <article key={o.id}>
        <h3>{o.nombre}</h3><p><small>{o.cliente || "Sin cliente"}<br />{o.ubicacion || "Sin ubicación"}<br />{o.estado}{o.fin && `, fin previsto ${o.fin}`}</small></p>
        <button onClick={() => { setId(o.id); setPestana("Presupuesto"); }}>Abrir obra</button></article>)}</div>
    </>
  );
}
