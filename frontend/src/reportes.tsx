import { useState } from "react";
import { bs } from "./comun";

export const TIPOS: Record<string, string> = { compra: "Compra", credito: "Compra a crédito", ingreso: "Ingreso sin compra", consumo: "Consumo en obra",
  devolucion: "Devolución de obra", traslado: "Traslado", baja: "Baja por daño", conteo: "Ajuste por inventario", prestamo: "Préstamo", retorno: "Retorno" };

const tabla = (cab: string[], filas: (string | number)[][]) => <div className="tabla"><table><thead><tr>{cab.map((t) => <th key={t}>{t}</th>)}</tr></thead>
  <tbody>{filas.map((f, i) => <tr key={i}>{f.map((x, j) => <td key={j}>{x}</td>)}</tr>)}</tbody></table></div>;

function descargar(nombre: string, filas: (string | number)[][]) {
  // apóstrofo: evita que Excel ejecute como fórmula un texto escrito por un usuario
  const celda = (x: string | number) => `"${String(typeof x === "string" && /^[=+\-@]/.test(x) ? "'" + x : x).replace(/"/g, '""')}"`;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + filas.map((f) => f.map(celda).join(";")).join("\r\n")], { type: "text/csv" }));
  a.download = nombre; a.click(); URL.revokeObjectURL(a.href);
}

export function Prestamos({ movs }: { movs: any[] }) {
  const r: Record<string, [string, string, number, string]> = {};
  [...movs].reverse().forEach((m) => {
    if (m.tipo !== "prestamo" && m.tipo !== "retorno") return;
    const k = m.persona.toLowerCase() + "|" + m.producto_id;
    const x = (r[k] ||= [m.persona, m.producto, 0, m.fecha]);
    if (m.tipo === "prestamo") { if (!x[2]) x[3] = m.fecha; x[2] += m.cantidad; } else x[2] -= m.cantidad;
  });
  const filas = Object.values(r).filter((x) => x[2] > 0.00001);
  return filas.length ? tabla(["Responsable", "Herramienta o equipo", "Pendiente", "Desde"], filas) : <p className="vacio">No hay herramientas ni equipos por devolver.</p>;
}

export function Kardex({ movs, productos, almacenes }: { movs: any[]; productos: any[]; almacenes: any[] }) {
  const [p, setP] = useState(""), [a, setA] = useState(""), [desde, setDesde] = useState(""), [hasta, setHasta] = useState("");
  let saldo = 0;
  const filas: (string | number)[][] = [];
  const obras: Record<string, number> = {};
  [...movs].reverse().sort((x, y) => x.fecha.localeCompare(y.fecha)).forEach((m) => {
    const enRango = (!desde || m.fecha >= desde) && (!hasta || m.fecha <= hasta);
    const suyo = (!p || String(m.producto_id) === p) && (!a || m.origen === a || m.destino === a);
    if (!suyo) return;
    const entra = m.destino && (!a || m.destino === a) ? m.cantidad : 0;
    const sale = m.origen && (!a || m.origen === a) ? m.cantidad : 0;
    saldo = Math.round((saldo + entra - sale) * 10000) / 10000;
    if (!enRango) return;
    if (m.obra && m.costo !== null) obras[m.obra] = (obras[m.obra] || 0) + (m.tipo === "devolucion" ? -m.costo : m.tipo === "consumo" ? m.costo : 0);
    filas.push([m.fecha, TIPOS[m.tipo] || m.tipo, m.producto, entra || "", sale || "", p ? saldo : "", m.persona, m.obra, m.documento]);
  });
  const cab = ["Fecha", "Movimiento", "Producto", "Entra", "Sale", "Saldo", "Responsable", "Obra", "Documento"];
  return (
    <>
      <div className="acciones izq">
        <label>Producto<select value={p} onChange={(e) => setP(e.target.value)}><option value="">Todos</option>{productos.map((x) => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></label>
        <label>Almacén<select value={a} onChange={(e) => setA(e.target.value)}><option value="">Todos</option>{almacenes.map((x) => <option key={x.id}>{x.nombre}</option>)}</select></label>
        <label>Desde<input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} /></label>
        <label>Hasta<input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} /></label>
        <button type="button" disabled={!filas.length} onClick={() => descargar("kardex.csv", [cab, ...filas])}>Descargar para Excel</button>
      </div>
      {!p && <p>Elige un producto para ver el saldo.</p>}
      {tabla(cab, filas)}
      {Object.keys(obras).length > 0 && <><h2>Material consumido por obra</h2>{tabla(["Obra", "Costo neto"], Object.entries(obras).map(([o, v]) => [o, bs(v)]))}</>}
    </>
  );
}
