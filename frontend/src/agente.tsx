import { useState } from "react";
import { api } from "./comun";

function Propuesta({ a, quitar }: { a: any; quitar: () => void }) {
  const [estado, setEstado] = useState("");
  const [ocupado, setOcupado] = useState(false);
  if (estado === "ok") return <p role="status">Registrado: {a.titulo}.</p>;
  return (
    <form onSubmit={async (e) => {
      e.preventDefault(); setOcupado(true); setEstado("");
      const d = Object.fromEntries([...new FormData(e.currentTarget)].filter(([, v]) => v !== ""));
      try { const r = await api(a.ruta, { ...d, ...a.fijos }); setEstado("ok"); if (r.estado === "pendiente") alert("Quedó pendiente de aprobación."); }
      catch (x: any) { setEstado(x.message); }
      setOcupado(false);
    }}>
      <strong style={{ width: "100%" }}>{a.titulo}</strong>
      {a.campos.map((c: any) => <label key={c.nombre}>{c.etiqueta}
        {c.tipo === "select"
          ? <select name={c.nombre} defaultValue={c.valor} required={!c.opcional}><option value="">{c.opcional ? "Ninguno" : "Elige"}</option>{c.opciones.map(([v, t]: any) => <option key={v} value={v}>{t}</option>)}</select>
          : <input name={c.nombre} type={c.tipo} step="any" defaultValue={c.valor} required={!c.opcional} />}
      </label>)}
      <button disabled={ocupado}>Aceptar</button>
      <button type="button" className="enlace" onClick={quitar}>Cancelar</button>
      {estado && <p role="alert">{estado}</p>}
    </form>
  );
}

export default function Agente() {
  const [texto, setTexto] = useState("");
  const [r, setR] = useState<any>(null);
  const [vuelta, setVuelta] = useState(0);
  const [fuera, setFuera] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const Voz = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  const dictar = () => {
    const v = new Voz(); v.lang = "es-BO";
    v.onresult = (e: any) => setTexto((t) => (t + " " + e.results[0][0].transcript).trim());
    v.onerror = () => setError("No se pudo escuchar. Revisa el permiso del micrófono.");
    v.start();
  };
  const enviar = async () => {
    setOcupado(true); setError("");
    try {
      const previo = r ? r.acciones.filter((_: any, i: number) => !fuera.includes(i)).map((a: any) => ({ accion: a.accion, datos: a.datos })) : [];
      setR(await api("agente", { texto, previo })); setFuera([]); setVuelta(vuelta + 1); setTexto("");
    } catch (x: any) { setError(x.message); }
    setOcupado(false);
  };
  return (
    <>
      <h1>Asistente</h1>
      <p>Di o escribe lo que pasó. Nada se guarda hasta que pulses Aceptar.</p>
      <textarea rows={3} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Compré 40 bolsas de cemento por 2.200 para el almacén central" />
      <nav>{Voz && <button type="button" onClick={dictar}>Dictar</button>}<button disabled={ocupado || texto.trim().length < 3} onClick={enviar}>{ocupado ? "Revisando…" : "Revisar"}</button>
        {r && <button className="enlace" onClick={() => setR(null)}>Empezar de nuevo</button>}</nav>
      {error && <p role="alert">{error}</p>}
      {r?.mensaje && <p>{r.mensaje}</p>}
      {r?.acciones.map((a: any, i: number) => !fuera.includes(i) && <Propuesta key={vuelta + "-" + i} a={a} quitar={() => setFuera([...fuera, i])} />)}
    </>
  );
}
