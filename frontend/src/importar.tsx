import { useState } from "react";
import { api, bs } from "./comun";

const leer = (a: File) => new Promise<string>((ok, mal) => {
  const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = mal; r.readAsDataURL(a);
});

export default function Importar({ pid, listo }: { pid: number; listo: () => void }) {
  const [abierto, setAbierto] = useState(false);
  const [data, setData] = useState("");
  const [v, setV] = useState<any>(null);
  const [reemplazar, setReemplazar] = useState(false);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const cerrar = () => { setAbierto(false); setData(""); setV(null); setError(""); setReemplazar(false); };
  const enviar = async (archivo: string, confirmar: boolean) => {
    setError(""); setOcupado(true);
    try {
      const r = await api(`proyectos/${pid}/importar`, { data: archivo, confirmar, reemplazar });
      if (confirmar) { cerrar(); listo(); } else setV(r);
    } catch (e: any) { setError(e.message); }
    setOcupado(false);
  };
  return (
    <>
      <button type="button" onClick={() => setAbierto(true)}>Importar desde Excel o RinoCost</button>
      {abierto && <div className="velo"><div className="modal" role="dialog" aria-modal="true" aria-label="Importar presupuesto">
        <div className="acciones"><h2>Importar presupuesto</h2><button type="button" className="enlace" onClick={cerrar}>Cerrar</button></div>
        <p><small>En RinoCost, exporta el proyecto a Excel (libro completo, en bolivianos). También sirve una planilla con las columnas Descripción, Unidad, Cantidad, Precio unitario y, si quieres, Costo.</small></p>
        <input type="file" accept=".xlsx,.xlsm" onChange={async (e) => {
          const a = e.target.files?.[0]; setV(null);
          if (!a) return;
          if (a.size > 5_000_000) return setError("El archivo pasa de 5 MB.");
          const d = await leer(a); setData(d); await enviar(d, false);
        }} />
        {ocupado && <p>Leyendo…</p>}
        {v && <>
          <p><strong>{v.items} ítems</strong>, {v.con_costo} con costo. Venta {bs(v.venta)}{v.con_costo > 0 && `, costo ${bs(v.costo)}`}.</p>
          {v.sin_precio > 0 && <p className="aviso">{v.sin_precio} ítems no tienen precio; entran con Bs 0.</p>}
          {v.omitidas.length > 0 && <p className="aviso">No se importarán: {v.omitidas.join("; ")}</p>}
          <div className="tabla"><table><thead><tr><th>Primeros ítems</th><th>Cantidad</th><th>Precio</th><th>Costo</th></tr></thead>
            <tbody>{v.muestra.map((i: any, n: number) => <tr key={n}><td>{i.descripcion}</td><td>{i.cantidad} {i.unidad}</td><td>{bs(i.precio)}</td><td>{i.costo === null ? "" : bs(i.costo)}</td></tr>)}</tbody></table></div>
          {v.existentes > 0 && <label className="marcar"><input type="checkbox" checked={reemplazar} onChange={(e) => setReemplazar(e.target.checked)} />Reemplazar los {v.existentes} ítems que ya tiene la obra</label>}
          <div className="acciones izq"><button disabled={ocupado || (v.existentes > 0 && !reemplazar)} onClick={() => enviar(data, true)}>Importar {v.items} ítems</button></div>
        </>}
        {error && <p role="alert">{error}</p>}
      </div></div>}
    </>
  );
}
