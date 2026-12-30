import { useEffect, useState } from "react";
import { api } from "./comun";
import Vinculadas from "./vinculo";

export default function Biblioteca({ jefe, cambio }: { jefe: boolean; cambio: () => void }) {
  const [filas, setFilas] = useState<any[]>([]), [libs, setLibs] = useState<any[]>([]);
  const [elegida, setElegida] = useState(""), [buscar, setBuscar] = useState(""), [msg, setMsg] = useState(""), [ocupado, setOcupado] = useState(false);
  const leer = () => api("rinocost/insumos").then(setFilas).catch((e) => setMsg(e.message));
  useEffect(() => { leer(); }, []);
  const hacer = async (accion: () => Promise<string>) => {
    setOcupado(true); setMsg("Un momento…");
    try { setMsg(await accion()); await leer(); cambio(); } catch (e: any) { setMsg(e.message); }
    setOcupado(false);
  };
  const ver = filas.filter((f) => (f.nombre + f.codigo + f.biblioteca).toLowerCase().includes(buscar.toLowerCase()));
  return (
    <>
      <h3>Vinculada con RinoCost</h3>
      <p>Se actualiza desde RinoCost. Para cambiar un insumo, edítalo allá.</p>
      {jefe && <div className="acciones">
        <Vinculadas listo={() => { leer(); cambio(); }} />
        <button disabled={ocupado} onClick={() => hacer(async () => (await api("rinocost/sincronizar", undefined, "POST")).fallos ? "No se pudo leer alguna biblioteca. Comprueba tu sesión en RinoCost." : "Actualizada.")}>Actualizar ahora</button>
      </div>}
      <input placeholder="Buscar insumo" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
      <div className="tabla"><table><thead><tr><th>Código</th><th>Insumo</th><th>Unidad</th><th>Tipo</th><th>Biblioteca</th></tr></thead>
        <tbody>{ver.slice(0, 300).map((f) => <tr key={f.id}><td>{f.codigo}</td><td>{f.nombre}</td><td>{f.unidad}</td><td>{f.tipo}</td><td>{f.biblioteca}</td></tr>)}</tbody></table></div>
      {ver.length > 300 && <p>Se muestran 300 de {ver.length}. Usa el buscador.</p>}
      {!ver.length && <p className="vacio">No hay insumos vinculados para mostrar.</p>}
      {jefe && <>
        <h3>Copia propia, editable</h3>
        <p>Importa una biblioteca a <b>Productos</b>. Ahí la editas y agregas lo que falte; los cambios de RinoCost no la tocan. Los nombres repetidos se omiten.</p>
        <div className="acciones">
          <button disabled={ocupado} onClick={() => hacer(async () => { setLibs(await api("rinocost/bibliotecas")); return ""; })}>Ver mis bibliotecas</button>
          {libs.length > 0 && <>
            <select aria-label="Biblioteca a importar" value={elegida} onChange={(e) => setElegida(e.target.value)}><option value="">Elige una biblioteca</option>{libs.map((l) => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select>
            <button disabled={ocupado || !elegida} onClick={() => hacer(async () => `${(await api(`rinocost/importar/${elegida}`, undefined, "POST")).nuevos} productos importados.`)}>Importar copia</button>
          </>}
        </div>
      </>}
      {msg && <p role="status">{msg}</p>}
    </>
  );
}
