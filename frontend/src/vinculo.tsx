import { useState } from "react";
import { api } from "./comun";

export default function Bibliotecas({ listo }: { listo: () => void }) {
  const [abierto, setAbierto] = useState(false), [libs, setLibs] = useState<any[]>([]), [usadas, setUsadas] = useState<number[]>([]), [msg, setMsg] = useState("");
  const leer = async () => { setUsadas((await api("rinocost/vinculos")).map((v: any) => v.id)); setLibs(await api("rinocost/bibliotecas")); };
  const abrir = () => { setAbierto(true); setMsg("Cargando…"); leer().then(() => setMsg("")).catch((e) => setMsg(e.message)); };
  const cambiar = async (id: number, usar: boolean) => {
    if (!usar && !confirm("Se dejará de ofrecer esta biblioteca. Tus productos y existencias se conservan.")) return;
    setMsg("Guardando…");
    try { await api(`rinocost/vinculos/${id}`, undefined, usar ? "POST" : "DELETE"); await leer(); setMsg("Guardado."); listo(); } catch (e: any) { setMsg(e.message); }
  };
  return (
    <>
      <button type="button" onClick={abrir}>Bibliotecas</button>
      {abierto && <div className="velo"><div className="modal ancho">
        <div className="acciones"><h2>Bibliotecas del almacén</h2><button type="button" className="enlace" onClick={() => setAbierto(false)}>Cerrar</button></div>
        <p>Marca las bibliotecas de RinoCost que usa tu empresa. Sus insumos aparecerán al registrar entradas y salidas.</p>
        {libs.map((b) => <label key={b.id} className="opcion"><input type="checkbox" checked={usadas.includes(b.id)} onChange={(e) => cambiar(b.id, e.target.checked)} /> {b.nombre}</label>)}
        {msg && <p role="status">{msg}</p>}
      </div></div>}
    </>
  );
}
