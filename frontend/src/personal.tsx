import { useEffect, useState } from "react";
import { api, bs, Campo, Formulario, Modal } from "./comun";

const op = (l: any[]) => l.map((x) => [x.id, x.nombre]);

export default function Personal({ yo, obras }: { yo: any; obras: any[] }) {
  const [d, setD] = useState<any>(null);
  const [cuentas, setCuentas] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [hecho, setHecho] = useState("");
  const [ver, setVer] = useState(0);
  const jefe = ["gerente", "administrador"].includes(yo.rol);
  const cargar = async () => { setD(await api("personal")); if (jefe) setCuentas((await api("dinero")).cuentas); };
  useEffect(() => { cargar().catch((e) => setError(e.message)); }, []);
  if (!d) return <p>{error || "Cargando…"}</p>;
  const form = (titulo: string, ruta: string, campos: Campo[]) => <details><summary>{titulo}</summary>
    <Formulario boton={titulo} campos={campos} enviar={async (x) => {
      const r = await api("personal/" + ruta, x);
      setHecho(r.liquido === undefined ? "Guardado." : `Ganado ${bs(r.ganado)}, adelanto descontado ${bs(r.adelanto)}, descuento ${bs(r.descuento)}, líquido pagado ${bs(r.liquido)}.`);
      await cargar();
    }} /></details>;
  const quien: Campo = ["trabajador_id", "Trabajador", op(d.gente)];
  const cuenta: Campo = ["cuenta_id", "Cuenta", op(cuentas)];
  const sub: Campo = ["subcontrato_id", "Subcontrato", op(d.subcontratos)];
  return (
    <>
      <h1>Personal</h1>
      {hecho && <p role="status">{hecho}</p>}
      <div className="tabla"><table>
        <thead><tr><th>Nombre</th><th>Cargo</th><th>Días sin pagar</th><th>Ganado sin pagar</th><th>Adelanto pendiente</th><th></th></tr></thead>
        <tbody>{d.gente.map((t: any) => <tr key={t.id}><td>{t.nombre}</td><td>{t.cargo}</td><td>{t.dias}</td><td>{bs(t.ganado)}</td><td>{bs(t.adelanto)}</td><td>
          {jefe && <Modal titulo="Editar" clase="enlace" campos={[["nombre", "Nombre", "text", { valor: t.nombre }], ["cargo", "Cargo", "text", { valor: t.cargo }], ["jornal", "Jornal por día (Bs)", "number", { valor: t.jornal }]]}
            enviar={async (x) => { await api(`personal/trabajadores/${t.id}`, x, "PUT"); await cargar(); }} />}
          {t.asistencias.length > 0 && <button className="enlace" onClick={() => setVer(ver === t.id ? 0 : t.id)}>Días</button>}</td></tr>)}</tbody>
      </table></div>
      {d.gente.filter((t: any) => t.id === ver).map((t: any) => <div key={t.id}>
        <h2>Días sin pagar de {t.nombre}</h2>
        <ul>{t.asistencias.map((a: any) => <li key={a.id}>{a.fecha}, {a.dias === 1 ? "día completo" : "medio día"}, {obras.find((o) => o.id === a.proyecto_id)?.nombre || "trabajo general"}{" "}
          <button className="enlace" onClick={() => confirm("¿Quitar este día?") && api(`personal/asistencia/${a.id}`, undefined, "DELETE").then(cargar).catch((e) => setError(e.message))}>Quitar</button></li>)}</ul>
      </div>)}
      {error && <p role="alert">{error}</p>}
      {d.aportes !== null && <p>Descuentos y aportes patronales acumulados de los pagos: {bs(d.aportes)}</p>}
      {jefe && form("Agregar trabajador", "trabajadores", [["nombre", "Nombre"], ["cargo", "Cargo"], ["jornal", "Jornal por día (Bs)", "number"]])}
      {d.gente.length > 0 && form("Registrar asistencia", "asistencia", [quien, ["proyecto_id", "Obra", [["", "Trabajo general"], ...op(obras)]], ["fecha", "Fecha", "date"], ["dias", "Días", [[1, "Día completo"], [0.5, "Medio día"]]]])}
      {jefe && d.gente.length > 0 && cuentas.length > 0 && <>
        {form("Dar adelanto", "adelantos", [quien, cuenta, ["monto", "Monto (Bs)", "number"]])}
        {form("Pagar jornales", "pagos", [quien, cuenta, ["hasta", "Pagar hasta", "date"], ["descuento_pct", "Descuento al trabajador (%)", "number"], ["patronal_pct", "Aporte patronal (%)", "number"]])}
      </>}
      <h2>Subcontratos</h2>
      <div className="tabla"><table>
        <thead><tr><th>Contratista y alcance</th><th>Contratado</th><th>Ejecutado</th><th>Retenido</th><th>Pagado</th><th>Por pagar</th></tr></thead>
        <tbody>{d.subcontratos.map((x: any) => <tr key={x.id}><td>{x.nombre}</td><td>{bs(x.monto)}</td><td>{bs(x.avance)}</td><td>{bs(x.retenido)}</td><td>{bs(x.pagado)}</td><td>{x.saldo < 0 ? `Adelantado ${bs(-x.saldo)}` : bs(x.saldo)}</td></tr>)}</tbody>
      </table></div>
      {jefe && obras.length > 0 && form("Nuevo subcontrato", "subcontratos", [["proyecto_id", "Obra", op(obras)], ["contratista", "Contratista"], ["alcance", "Alcance"], ["monto", "Monto (Bs)", "number"], ["retencion_pct", "Retención (%)", "number"]])}
      {d.subcontratos.length > 0 && <>
        {form("Certificar avance de subcontrato", "certificados", [sub, ["avance", "Valor ejecutado (Bs)", "number"]])}
        {jefe && cuentas.length > 0 && form("Pagar subcontrato", "pagos-subcontrato", [sub, cuenta, ["monto", "Monto (Bs)", "number"]])}
      </>}
    </>
  );
}
