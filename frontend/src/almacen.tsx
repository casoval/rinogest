import { useEffect, useState } from "react";
import { api, bs, Campo, Modal } from "./comun";
import { Kardex, Prestamos, TIPOS } from "./reportes";
import Comprobantes from "./comprobantes";
import Bibliotecas from "./vinculo";
import Biblioteca from "./biblioteca";

const op = (l: any[]) => l.map((x) => [x.id, x.nombre]);

export default function Almacen({ yo, obras }: { yo: any; obras: any[] }) {
  const [d, setD] = useState<any>(null);
  const [c, setC] = useState<any>(null);
  const [cuentas, setCuentas] = useState<any[]>([]);
  const [tab, setTab] = useState("Comprobantes");
  const [buscar, setBuscar] = useState("");
  const [cat, setCat] = useState("");
  const [error, setError] = useState("");
  const rol = yo.rol, gerente = rol === "gerente", jefe = gerente || rol === "administrador";
  const edita = jefe || rol === "almacenero" || rol === "comprador";
  const cargar = async () => { setD(await api("almacen")); setC(await api("catalogo")); if (jefe) setCuentas((await api("dinero")).cuentas); };
  useEffect(() => { cargar().catch((e) => setError(e.message)); }, []);
  if (!d || !c) return <p>{error || "Cargando…"}</p>;
  const enviar = (ruta: string, extra = {}, m = "POST") => async (x: any) => { await api(ruta, { ...x, ...extra }, m); await cargar(); };
  const quitar = (ruta: string, m = "DELETE") => () => { setError(""); if (confirm("¿Confirmas?")) api(ruta, undefined, m).then(cargar).catch((e) => setError(e.message)); };
  const prod = (p: any = {}): Campo[] => [["tipo", "Tipo", [["material", "Material"], ["insumo", "Insumo"], ["epp", "Equipo de protección"], ["herramienta", "Herramienta"], ["equipo", "Equipo o maquinaria"]], { valor: p.tipo }],["nombre", "Nombre", "text", { valor: p.nombre }], ["unidad", "Unidad", "text", { valor: p.unidad }],
    ["codigo", "Código", "text", { valor: p.codigo, opcional: true }], ["categoria_id", "Categoría", [["", "Sin categoría"], ...op(c.categorias)], { valor: p.categoria_id }],
    ["minimo", "Existencia mínima", "number", { valor: p.minimo, opcional: true }]];
  const listo = c.productos.length > 0 && d.almacenes.length > 0;
  const ve = (t: string) => t.toLowerCase().includes(buscar.toLowerCase());
  const tabla = (cab: string[], filas: any) => <div className="tabla"><table><thead><tr>{cab.map((t) => <th key={t}>{t}</th>)}</tr></thead><tbody>{filas}</tbody></table></div>;
  const bajos = c.productos.filter((p: any) => p.bajo).length;
  return (
    <>
      <h1>Almacén</h1>
      <div className="kpis">{[["Productos", c.productos.length], ["Categorías", c.categorias.length], ["Almacenes", d.almacenes.length], ["Bajo el mínimo", bajos]].map(([t, v]) => <div className="kpi" key={t as string}><small>{t}</small><strong>{v}</strong></div>)}</div>
      {listo && (jefe || rol === "almacenero") && <div className="acciones izq"><Modal titulo="Inventario físico" campos={[["producto_id", "Producto", op(c.productos)], ["almacen_id", "Almacén", op(d.almacenes)], ["cantidad", "Cantidad contada", "number"], ["nota", "Motivo o quién contó"]]} enviar={enviar("almacen/movimientos", { tipo: "conteo" })} /></div>}
      {!listo && <p className="vacio">Para registrar movimientos, crea al menos un almacén y un producto en sus pestañas.</p>}
      <div className="pestanas">{["Comprobantes", "Productos", "Biblioteca", "Existencias", "Movimientos", "Préstamos", "Kardex y reportes", "Categorías", "Almacenes"].map((x) => <button key={x} aria-pressed={tab === x} onClick={() => { setTab(x); setError(""); }}>{x}</button>)}</div>
      {error && <p role="alert">{error}</p>}
      {(tab === "Productos" || tab === "Existencias") && <div className="acciones"><input placeholder="Buscar producto" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
        {tab === "Productos" && <select value={cat} onChange={(e) => setCat(e.target.value)}><option value="">Todas las categorías</option>{c.categorias.map((x: any) => <option key={x.id}>{x.nombre}</option>)}</select>}
        {tab === "Productos" && edita && <Modal titulo="+ Nuevo producto" campos={prod()} enviar={enviar("catalogo/productos")} />}
        {tab === "Productos" && jefe && <Bibliotecas listo={cargar} />}</div>}
      {tab === "Biblioteca" && <Biblioteca jefe={jefe} cambio={cargar} />}
      {tab === "Productos" && tabla(["Código", "Producto", "Categoría", "Existencia", "Mínimo", ""], c.productos.filter((p: any) => ve(p.nombre + p.codigo) && (!cat || p.categoria === cat)).map((p: any) =>
        <tr key={p.id}><td>{p.codigo}</td><td>{p.nombre}</td><td>{p.categoria}</td><td className={p.bajo ? "mal" : ""}>{p.existencia} {p.unidad}{p.bajo && " (bajo)"}</td><td>{p.minimo || ""}</td>
          <td>{edita && <><Modal titulo="Editar" clase="enlace" campos={prod(p)} enviar={enviar(`catalogo/productos/${p.id}`, {}, "PUT")} /><button className="enlace" onClick={quitar(`catalogo/productos/${p.id}`)}>Eliminar</button></>}</td></tr>))}
      {tab === "Existencias" && tabla(["Producto", "Almacén", "Cantidad", "Valor"], d.stock.filter((x: any) => ve(x.producto)).map((x: any) =>
        <tr key={x.almacen + x.producto}><td>{x.producto}</td><td>{x.almacen}</td><td>{x.cantidad} {x.unidad}</td><td>{x.valor === null ? "" : bs(x.valor)}</td></tr>))}
      {tab === "Movimientos" && tabla(["Fecha", "Tipo", "Producto", "Cantidad", "Almacén", "Responsable / obra", ""], d.movimientos.map((m: any) =>
        <tr key={m.id}><td>{m.fecha}</td><td>{TIPOS[m.tipo] || m.tipo}{m.nota && <><br /><small>{m.nota}</small></>}</td><td>{m.producto}</td><td>{m.cantidad}</td>
          <td>{m.tipo === "traslado" ? `${m.origen} a ${m.destino}` : m.almacen}</td><td>{[m.persona, m.obra, m.documento].filter(Boolean).join(", ")}</td>
          <td>{gerente && m.tipo !== "compra" && <button className="enlace" onClick={quitar(`almacen/movimientos/${m.id}/anular`, "POST")}>Anular</button>}</td></tr>))}
      {tab === "Comprobantes" && <Comprobantes yo={yo} obras={obras} items={d.items} almacenes={d.almacenes} productos={c.productos} cuentas={cuentas} cambio={cargar} />}
      {tab === "Préstamos" && <Prestamos movs={d.movimientos} />}
      {tab === "Kardex y reportes" && <Kardex movs={d.movimientos} productos={c.productos} almacenes={d.almacenes} />}
      {tab === "Categorías" && <>{edita && <Modal titulo="+ Nueva categoría" campos={[["nombre", "Nombre"]]} enviar={enviar("catalogo/categorias")} />}
        {tabla(["Categoría", ""], c.categorias.map((x: any) => <tr key={x.id}><td>{x.nombre}</td><td>{edita && <button className="enlace" onClick={quitar(`catalogo/categorias/${x.id}`)}>Eliminar</button>}</td></tr>))}</>}
      {tab === "Almacenes" && <>{gerente && <Modal titulo="+ Nuevo almacén" campos={[["nombre", "Nombre"]]} enviar={enviar("almacen/almacenes")} />}
        {tabla(["Almacén", ""], d.almacenes.map((a: any) => <tr key={a.id}><td>{a.nombre}</td><td>{gerente && <><Modal titulo="Editar" clase="enlace" campos={[["nombre", "Nombre", "text", { valor: a.nombre }]]} enviar={enviar(`catalogo/almacenes/${a.id}`, {}, "PUT")} /><button className="enlace" onClick={quitar(`catalogo/almacenes/${a.id}`)}>Eliminar</button></>}</td></tr>))}</>}
    </>
  );
}
