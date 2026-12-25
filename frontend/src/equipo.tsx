import { useEffect, useState } from "react";
import { api } from "./comun";

const ROLES = ["residente", "administrador", "comprador", "almacenero", "contratista", "gerente"];

export default function Equipo({ yo, obras, cambio }: { yo: any; obras: any[]; cambio: () => void }) {
  const [lista, setLista] = useState<any[]>([]);
  const [x, setX] = useState<any>(null);
  const [error, setError] = useState("");
  const cargar = () => api("equipo").then(setLista).catch((e) => setError(e.message));
  useEffect(() => { cargar(); }, []);
  const abrir = (p: any) => { setError(""); setX({ ...p, clave: "" }); };
  const pon = (k: string, v: any) => setX({ ...x, [k]: v });
  const jefe = (r: string) => r === "gerente" || r === "administrador";
  const nombres = (p: any) => jefe(p.rol) ? "Todas" : obras.filter((o) => p.obras.includes(o.id)).map((o) => o.nombre).join(", ") || "Ninguna";
  const guardar = async (e: any) => {
    e.preventDefault(); setError("");
    const { id, correo, clave, ...d } = x;
    try {
      if (id) await api(`equipo/${id}`, { ...d, clave: clave || null }, "PUT");
      else await api("equipo", { ...d, correo, clave });
      setX(null); await cargar(); cambio();
    } catch (er: any) { setError(er.message); }
  };
  return (
    <>
      <div className="acciones"><h1>Equipo</h1><button onClick={() => abrir({ nombre: "", correo: "", rol: "residente", activo: true, obras: [] })}>+ Agregar persona</button></div>
      {!x && error && <p role="alert">{error}</p>}
      <div className="tabla"><table>
        <thead><tr><th>Nombre</th><th>Rol</th><th>Obras</th><th>Estado</th><th></th></tr></thead>
        <tbody>{lista.map((p) => <tr key={p.id}><td>{p.nombre}<br /><small>{p.correo}</small></td><td>{p.rol}</td><td>{nombres(p)}</td><td>{p.activo ? "Activo" : "Desactivado"}</td>
          <td><button className="enlace" onClick={() => abrir(p)}>Editar</button></td></tr>)}</tbody>
      </table></div>
      {x && <div className="velo"><div className="modal" role="dialog" aria-modal="true">
        <div className="acciones"><h2>{x.id ? "Editar persona" : "Agregar persona"}</h2><button className="enlace" onClick={() => setX(null)}>Cerrar</button></div>
        <form onSubmit={guardar}>
          <label>Nombre<input required minLength={2} value={x.nombre} onChange={(e) => pon("nombre", e.target.value)} /></label>
          {!x.id && <label>Correo<input required type="email" value={x.correo} onChange={(e) => pon("correo", e.target.value)} /></label>}
          <label>Rol<select value={x.rol} disabled={x.id === yo.id} onChange={(e) => pon("rol", e.target.value)}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></label>
          <label>{x.id ? "Nueva contraseña (vacío = no cambiar)" : "Contraseña inicial"}<input type="password" autoComplete="new-password" minLength={8} required={!x.id} value={x.clave} onChange={(e) => pon("clave", e.target.value)} /></label>
          {!jefe(x.rol) && <fieldset><legend>Obras que puede ver</legend>
            {!obras.length && <small>Todavía no hay obras.</small>}
            {obras.map((o) => <label key={o.id} className="marcar"><input type="checkbox" checked={x.obras.includes(o.id)}
              onChange={(e) => pon("obras", e.target.checked ? [...x.obras, o.id] : x.obras.filter((i: number) => i !== o.id))} />{o.nombre}</label>)}
          </fieldset>}
          {x.id && x.id !== yo.id && <label className="marcar"><input type="checkbox" checked={x.activo} onChange={(e) => pon("activo", e.target.checked)} />Puede ingresar (activo)</label>}
          <button>Guardar</button>
          {error && <p role="alert">{error}</p>}
        </form>
      </div></div>}
    </>
  );
}
