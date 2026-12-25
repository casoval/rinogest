import { useState } from "react";

export async function api(ruta: string, datos?: object, metodo = datos ? "POST" : "GET"): Promise<any> {
  const r = await fetch("/api/" + ruta, {
    method: metodo,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + localStorage.getItem("token") },
    body: datos && JSON.stringify(datos),
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Revisa los datos.");
  return j;
}

export const bs = (n: number) => "Bs " + n.toLocaleString("es-BO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export type Campo = [string, string, (string | (string | number)[][])?, { valor?: any; opcional?: boolean }?];

export function Formulario({ campos, boton, enviar }: { campos: Campo[]; boton: string; enviar: (d: any) => Promise<void> }) {
  const [error, setError] = useState("");
  return (
    <form onSubmit={async (e) => {
      e.preventDefault(); const f = e.currentTarget; setError("");
      const d = Object.fromEntries([...new FormData(f)].filter(([, v]) => v !== ""));
      try { await enviar(d); f.reset(); } catch (x: any) { setError(x.message); }
    }}>
      {campos.map(([n, t, tipo, extra]) => <label key={n}>{t}
        {Array.isArray(tipo)
          ? <select name={n} defaultValue={extra?.valor ?? undefined}>{tipo.map(([v, texto]) => <option key={v} value={v}>{texto}</option>)}</select>
          : <input name={n} type={tipo || "text"} step="any" defaultValue={extra?.valor ?? ""} required={!extra?.opcional} />}
      </label>)}
      <button>{boton}</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function Modal({ titulo, campos, enviar, clase }: { titulo: string; campos: Campo[]; enviar: (d: any) => Promise<void>; clase?: string }) {
  const [abierto, setAbierto] = useState(false);
  return (
    <>
      <button type="button" className={clase} onClick={() => setAbierto(true)}>{titulo}</button>
      {abierto && <div className="velo"><div className="modal" role="dialog" aria-modal="true" aria-label={titulo}>
        <div className="acciones"><h2>{titulo.replace("+ ", "")}</h2><button type="button" className="enlace" onClick={() => setAbierto(false)}>Cerrar</button></div>
        <Formulario boton="Guardar" campos={campos} enviar={async (d) => { await enviar(d); setAbierto(false); }} />
      </div></div>}
    </>
  );
}
