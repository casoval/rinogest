import { useEffect, useState } from "react";
import { api, bs, Campo, Modal } from "./comun";
import Avance from "./avance";
import Planillas from "./planillas";

const ESTADOS = ["En ejecución", "Por iniciar", "Paralizada", "Concluida"];
const campos = (o: any = {}): Campo[] => [["nombre", "Nombre de la obra", "text", { valor: o.nombre }],
  ["cliente", "Entidad o cliente", "text", { valor: o.cliente, opcional: true }], ["ubicacion", "Ubicación", "text", { valor: o.ubicacion, opcional: true }],
  ["inicio", "Inicio", "date", { valor: o.inicio, opcional: true }], ["fin", "Fin previsto", "date", { valor: o.fin, opcional: true }],
  ["estado", "Estado", ESTADOS.map((e) => [e, e]), { valor: o.estado }]];
const item = (i: any = {}): Campo[] => [["descripcion", "Descripción", "text", { valor: i.descripcion }], ["unidad", "Unidad", "text", { valor: i.unidad }],
  ["cantidad", "Cantidad", "number", { valor: i.cantidad }], ["precio", "Precio unitario", "number", { valor: i.precio }]];

function Presupuesto({ p, yo }: { p: any; yo: any }) {
  const [items, setItems] = useState<any[]>([]);
  const [error, setError] = useState("");
  const cargar = () => api(`proyectos/${p.id}/items`).then(setItems).catch((e) => setError(e.message));
  useEffect(() => { cargar(); }, [p.id]);
  const gerente = yo.rol === "gerente";
  return (
    <>
      <div className="acciones"><p className="total">{bs(items.reduce((t, i) => t + i.cantidad * i.precio, 0))}</p>
        {(gerente || yo.rol === "residente") && <Modal titulo="+ Agregar ítem" campos={item()} enviar={async (d) => { await api(`proyectos/${p.id}/items`, d); await cargar(); }} />}</div>
      {error && <p role="alert">{error}</p>}
      <div className="tabla"><table>
        <thead><tr><th>Ítem</th><th>Unidad</th><th>Cantidad</th><th>Precio</th><th>Parcial</th><th></th></tr></thead>
        <tbody>{items.map((i) => <tr key={i.id}><td>{i.descripcion}</td><td>{i.unidad}</td><td>{i.cantidad}</td><td>{bs(i.precio)}</td><td>{bs(i.cantidad * i.precio)}</td>
          <td>{gerente && <><Modal titulo="Editar" clase="enlace" campos={item(i)} enviar={async (d) => { await api(`catalogo/items/${i.id}`, d, "PUT"); await cargar(); }} />
            <button className="enlace" onClick={() => confirm("¿Eliminar el ítem?") && api(`catalogo/items/${i.id}`, undefined, "DELETE").then(cargar).catch((e) => setError(e.message))}>Eliminar</button></>}</td></tr>)}</tbody>
      </table></div>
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
