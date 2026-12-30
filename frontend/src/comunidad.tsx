import { useEffect, useState } from "react";
import { api } from "./comun";

export default function Comunidad() {
  const [r, setR] = useState<any>(null), [p, setP] = useState<any>(null);
  const [q, setQ] = useState(""), [tipo, setTipo] = useState(""), [pagina, setPagina] = useState(1);
  const [texto, setTexto] = useState(""), [msg, setMsg] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const hacer = async (f: () => Promise<void>) => {
    setOcupado(true); setMsg("");
    try { await f(); } catch (e: any) { setMsg(e.message); }
    setOcupado(false);
  };
  const buscar = (n: number) => hacer(async () => { setR(await api(`comunidad?${new URLSearchParams({ q, tipo, pagina: String(n) })}`)); setPagina(n); });
  const abrir = (id: number) => hacer(async () => { setP(await api(`comunidad/${id}`)); setTexto(""); });
  useEffect(() => { buscar(1); }, [tipo]);
  const estado = msg && <p role="status">{msg}</p>;
  if (p) return (
    <>
      <button className="enlace" onClick={() => { setP(null); setMsg(""); }}>← Volver</button>
      <h1>{p.titulo}</h1>
      <p><small>{p.tipo} · {p.autor.nombre} · {p.llevadas} llevadas · {p.calificacion.promedio ?? "sin"} calificación</small></p>
      <p>{p.descripcion}</p>
      <div className="acciones">
        <button disabled={ocupado} onClick={() => hacer(async () => { await api(`comunidad/${p.id}/llevar`, undefined, "POST"); setMsg(p.tipo === "biblioteca" ? "Copiada a tu RinoCost. Ya puedes vincularla o importarla en Almacén → Biblioteca." : "Copiado a tus plantillas de RinoCost."); })}>Llevar a mi cuenta</button>
        {p.puede_calificar && <select aria-label="Calificar" disabled={ocupado} value={p.mi_calificacion || ""} onChange={(e) => hacer(async () => { await api(`comunidad/${p.id}/calificacion`, { estrellas: +e.target.value }, "PUT"); setP(await api(`comunidad/${p.id}`)); })}>
          <option value="" disabled>Calificar</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{"★".repeat(n)}</option>)}</select>}
      </div>
      {estado}
      <h2>Comentarios</h2>
      {p.puede_comentar && <div className="acciones">
        <input aria-label="Comentario" placeholder="Escribe un comentario" maxLength={5000} value={texto} onChange={(e) => setTexto(e.target.value)} />
        <button disabled={ocupado || !texto.trim()} onClick={() => hacer(async () => { setP(await api(`comunidad/${p.id}/comentarios`, { texto })); setTexto(""); })}>Comentar</button>
      </div>}
      <ul>{p.comentarios.map((c: any) => <li key={c.id}><strong>{c.autor.nombre}</strong><p>{c.texto}</p></li>)}</ul>
    </>
  );
  return (
    <>
      <h1>Comunidad Rino</h1>
      <form className="acciones" onSubmit={(e) => { e.preventDefault(); buscar(1); }}>
        <input placeholder="Buscar" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}><option value="">Todo</option><option value="biblioteca">Bibliotecas</option><option value="plantilla">Plantillas</option><option value="proyecto">Proyectos</option></select>
        <button disabled={ocupado}>Buscar</button>
      </form>
      {estado}
      <ul>{r?.publicaciones.map((x: any) => <li key={x.id}><button className="enlace" onClick={() => abrir(x.id)}>{x.titulo}</button><p>{x.descripcion}</p><small>{x.tipo} · {x.autor.nombre} · {x.llevadas} llevadas</small></li>)}</ul>
      {r && !r.publicaciones.length && <p className="vacio">No hay publicaciones con esa búsqueda.</p>}
      {r && r.total > r.por_pagina && <div className="acciones">
        <button disabled={ocupado || pagina < 2} onClick={() => buscar(pagina - 1)}>Anterior</button>
        <button disabled={ocupado || pagina * r.por_pagina >= r.total} onClick={() => buscar(pagina + 1)}>Siguiente</button></div>}
    </>
  );
}
