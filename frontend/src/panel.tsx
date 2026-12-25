import { useEffect, useState } from "react";
import { api, bs, Formulario } from "./comun";

const COLOR: any = { "Atender": "#b00020", "Revisar": "#a65300", "En orden": "#146c2e" };

export default function Panel() {
  const [d, setD] = useState<any>(null);
  const [error, setError] = useState("");
  const cargar = () => api("panel").then(setD).catch((e) => setError(e.message));
  useEffect(() => { cargar(); }, []);
  if (!d) return <p>{error || "Cargando…"}</p>;
  const f = d.flujo;
  const barra = (t: string, v: number, clase: string) => <div className="barra"><span>{t}</span><b>{v.toFixed(0)} %</b><i><i className={clase} style={{ width: Math.min(v, 100) + "%" }} /></i></div>;
  const dato = (t: string, v: number, clase = "") => <div className={"kpi " + clase}><small>{t}</small><strong>{bs(v)}</strong></div>;
  return (
    <>
      <h1>Inicio</h1>
      <div className="kpis">
        {dato("Disponible a 30 días", f.disponible, f.disponible < 0 ? "mal" : "principal")}
        {dato("En cuentas y cajas", f.caja)}
        {dato("Por pagar", f.deudas + f.jornales + f.subcontratos)}
        {dato("Planillas por cobrar", f.por_cobrar)}
      </div>
      <h2>Obras</h2>
      {!d.obras.length && <p className="vacio">Todavía no hay obras. Créalas en la sección Obras.</p>}
      <div className="rejilla">{d.obras.map((o: any) => <article key={o.id}>
        <header><h3>{o.nombre}</h3><span className="estado" style={{ background: COLOR[o.semaforo] }}>{o.semaforo}</span></header>
        {barra("Avance físico", o.fisico, "fisico")}
        {barra(o.base === "costo" ? "Costo previsto gastado" : "Gasto sobre precio de venta", o.financiero, "gasto")}
        <dl>
          <dt>Gastado</dt><dd>{bs(o.gastado)}</dd>
          <dt>Cobrado</dt><dd>{bs(o.cobrado)}</dd>
          <dt>Costo final estimado</dt><dd>{o.final === null ? "Falta avance" : bs(o.final)}</dd>
          <dt>Margen estimado</dt><dd>{o.margen === null ? "Falta avance" : bs(o.margen)}</dd>
        </dl>
        {o.avisos.map((a: string) => <p className="aviso" key={a}>{a}</p>)}
      </article>)}</div>
      <h2>Vencimientos</h2>
      {error && <p role="alert">{error}</p>}
      {!d.vencimientos.length && <p>Anota boletas, pólizas y plazos para recibir el aviso aquí.</p>}
      <ul>{d.vencimientos.map((v: any) => <li key={v.id} style={{ color: v.dias <= 15 ? "#b00020" : undefined }}>
        {v.concepto}: {v.fecha}, {v.dias < 0 ? `vencido hace ${-v.dias} días` : `faltan ${v.dias} días`}{" "}
        <button className="enlace" onClick={() => api(`panel/vencimientos/${v.id}/hecho`, undefined, "POST").then(cargar).catch((e) => setError(e.message))}>Marcar atendido</button></li>)}</ul>
      <Formulario boton="Agregar vencimiento" campos={[["concepto", "Qué vence"], ["fecha", "Fecha", "date"]]} enviar={async (x) => { await api("panel/vencimientos", x); await cargar(); }} />
    </>
  );
}
