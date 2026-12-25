import { useEffect, useState } from "react";
import { api, bs, Formulario } from "./comun";

export default function Avance({ p }: { p: any }) {
  const [d, setD] = useState<any>(null);
  const [error, setError] = useState("");
  const cargar = () => api(`proyectos/${p.id}/avance`).then(setD).catch((e) => setError(e.message));
  useEffect(() => { cargar(); }, [p.id]);
  if (!d) return <p>{error || "Cargando…"}</p>;
  const barra = (t: string, v: number) => <label>{t}: {v.toFixed(1)} %<progress max={100} value={v} /></label>;
  return (
    <section>
      <h2>Avance de {p.nombre}</h2>
      {barra("Avance físico", d.fisico)}
      {barra(d.base === "costo" ? "Gasto contra costo previsto" : "Gasto sobre precio de venta (faltan costos en los ítems)", d.financiero)}
      <p>Gastado: {bs(d.gastado)}</p>
      <div className="tabla"><table>
        <thead><tr><th>Ítem</th><th>Ejecutado</th><th>Contrato</th><th>Material usado</th></tr></thead>
        <tbody>{d.items.map((i: any) => <tr key={i.id}><td>{i.descripcion}</td><td>{i.ejecutado} {i.unidad}{i.ejecutado > i.cantidad && " (excede el contrato)"}</td><td>{i.cantidad} {i.unidad}</td><td>{bs(i.material)}</td></tr>)}</tbody>
      </table></div>
      {d.items.length > 0 && <>
        <h2>Reporte del día</h2>
        <Formulario boton="Registrar avance" campos={[["item_id", "Ítem", d.items.map((i: any) => [i.id, i.descripcion])], ["cantidad", "Cantidad ejecutada", "number"], ["fecha", "Fecha", "date"], ["nota", "Qué se hizo"]]}
          enviar={async (x) => { await api("avance", x); await cargar(); }} />
      </>}
    </section>
  );
}
