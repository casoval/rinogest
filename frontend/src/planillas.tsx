import { useEffect, useState } from "react";
import { api, bs, Formulario } from "./comun";

const COLS = ["item", "unidad", "contrato", "precio", "anterior", "actual", "acumulado", "saldo", "importe"];

export default function Planillas({ yo, p }: { yo: any; p: any }) {
  const [d, setD] = useState<any>(null);
  const [cuentas, setCuentas] = useState<any[]>([]);
  const [error, setError] = useState("");
  const jefe = ["gerente", "administrador"].includes(yo.rol);
  const base = `proyectos/${p.id}/`;
  const cargar = async () => { setD(await api(base + "planillas")); if (jefe) setCuentas((await api("dinero")).cuentas); };
  useEffect(() => { cargar().catch((e) => setError(e.message)); }, [p.id]);
  if (!d) return <p>{error || "Cargando…"}</p>;
  const enviar = (ruta: string, x: any) => api(base + ruta, x).then(cargar);
  const items = d.items.map((i: any) => [i.id, i.nombre]);
  return (
    <section>
      <h2>Planillas de {p.nombre}</h2>
      <ul>{[["Contrato original", d.contrato_original], ["Contrato vigente", d.contrato_vigente], ["Ejecutado", d.ejecutado], ["Presentado", d.presentado],
        ["Cobrado por planillas", d.cobrado], ["Anticipo por amortizar", d.anticipo_saldo], ["Ejecutado sobre el contrato, pendiente de modificación", d.por_modificar],
        ["Cobrado por encima de lo ejecutado", d.por_ejecutar_cobrado]].map(([t, v]) => <li key={t as string}>{t}: <strong>{bs(v as number)}</strong></li>)}</ul>
      {["gerente", "residente"].includes(yo.rol) && d.items.length > 0 && <details><summary>Emitir planilla</summary>
        <form onSubmit={async (e) => {
          e.preventDefault(); const f = e.currentTarget; setError("");
          const x: any = Object.fromEntries([...new FormData(f)].filter(([, v]) => v !== ""));
          const cantidades: any = {};
          for (const i of d.items) if (x["c" + i.id]) cantidades[i.id] = x["c" + i.id];
          try { await enviar("planillas", { fecha: x.fecha, anticipo_pct: x.anticipo_pct, retencion_pct: x.retencion_pct, multa: x.multa, cantidades }); f.reset(); }
          catch (err: any) { setError(err.message); }
        }}>
          {d.items.map((i: any) => <label key={i.id}>{i.nombre} (disponible: {i.disponible})<input name={"c" + i.id} type="number" min="0" step="any" /></label>)}
          <label>Fecha<input name="fecha" type="date" required /></label>
          <label>Amortización de anticipo (%)<input name="anticipo_pct" type="number" step="any" /></label>
          <label>Retención (%)<input name="retencion_pct" type="number" step="any" /></label>
          <label>Multa (Bs)<input name="multa" type="number" step="0.01" /></label>
          <button>Emitir planilla</button>
        </form></details>}
      {error && <p role="alert">{error}</p>}
      {yo.rol === "gerente" && d.items.length > 0 && <details><summary>Contrato modificatorio u orden de cambio</summary>
        <Formulario boton="Registrar cambio" campos={[["item_id", "Ítem", items], ["cantidad", "Aumento (o disminución en negativo)", "number"], ["documento", "Documento de respaldo"], ["fecha", "Fecha", "date"]]}
          enviar={(x) => enviar("modificaciones", x)} /></details>}
      {jefe && cuentas.length > 0 && <details><summary>Registrar cobro o anticipo</summary>
        <Formulario boton="Registrar ingreso" campos={[["tipo", "Tipo", [["cobro", "Pago de planilla"], ["anticipo", "Anticipo"]]], ["cuenta_id", "Entra a", cuentas.map((c) => [c.id, c.nombre])], ["monto", "Monto (Bs)", "number"], ["concepto", "Concepto"]]}
          enviar={(x) => enviar("cobros", x)} /></details>}
      {d.planillas.map((h: any, n: number) => <details key={h.id} className="hoja"><summary>Planilla {h.numero}, {h.fecha}: líquido {bs(h.liquido)}</summary>
        <h3>{yo.empresa}: planilla de avance {h.numero} de {p.nombre}</h3>
        <div className="tabla"><table><thead><tr>{["Ítem", "Unidad", "Contrato vigente", "Precio", "Anterior", "Actual", "Acumulado", "Saldo", "Importe"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
          <tbody>{h.lineas.map((l: any, k: number) => <tr key={k}>{COLS.map((c) => <td key={c}>{l[c]}</td>)}</tr>)}</tbody></table></div>
        <p>Importe: {bs(h.bruto)}. Amortización: {bs(h.amortizacion)}. Retención: {bs(h.retencion)}. Multa: {bs(h.multa)}. <strong>Líquido: {bs(h.liquido)}</strong></p>
        <button onClick={() => window.print()}>Imprimir</button>{" "}
        {yo.rol === "gerente" && n === d.planillas.length - 1 && <button className="enlace" onClick={() => confirm("¿Anular la planilla?") && api(`${base}planillas/${h.id}/anular`, undefined, "POST").then(cargar).catch((e) => setError(e.message))}>Anular</button>}
      </details>)}
    </section>
  );
}
