import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./estilo.css";
import "./tema.css";
import { api, Campo, Formulario, Modal } from "./comun";
import Equipo from "./equipo";
import Pedidos from "./pedidos";
import Dinero from "./dinero";
import Almacen from "./almacen";
import Obras from "./obras";
import Personal from "./personal";
import Agente from "./agente";
import Panel from "./panel";

function Acceso({ listo }: { listo: () => void }) {
  const [nuevo, setNuevo] = useState(false);
  const base: Campo[] = [["correo", "Correo", "email"], ["clave", "Contraseña (mínimo 8)", "password"]];
  return (
    <main className="acceso">
      <img src="/logo.png" alt="" />
      <h1>RINO<span>GEST</span></h1>
      <p>Tu obra, siempre bajo control</p>
      <Formulario key={String(nuevo)} boton={nuevo ? "Crear cuenta" : "Ingresar"}
        campos={nuevo ? [["empresa", "Empresa"], ["nombre", "Tu nombre"], ...base] : base}
        enviar={async (d) => { localStorage.setItem("token", (await api(nuevo ? "registro" : "ingreso", d)).token); listo(); }} />
      <button className="enlace" onClick={() => setNuevo(!nuevo)}>{nuevo ? "Ya tengo cuenta" : "Crear cuenta gratis"}</button>
    </main>
  );
}

const ICONOS: Record<string, string> = {
  pedidos: "M7 18a2 2 0 100 4 2 2 0 000-4zm10 0a2 2 0 100 4 2 2 0 000-4zM1 2v2h3l3.6 7.6-1.3 2.4c-.7 1.3.3 3 1.7 3h11v-2H8l1.1-2h7.4a2 2 0 001.8-1l3.6-6.5L20.2 4H5.2L4.3 2z",
  panel: "M3 13h8V3H3zm0 8h8v-6H3zm10 0h8V11h-8zm0-18v6h8V3z",
  obras: "M3 21V9l9-6 9 6v12h-6v-7H9v7z",
  dinero: "M2 6h20v12H2zm10 3a3 3 0 100 6 3 3 0 000-6z",
  almacen: "M12 2l9 5v10l-9 5-9-5V7zm0 2.3L6 7.6l6 3.3 6-3.3z",
  personal: "M12 12a5 5 0 100-10 5 5 0 000 10zm-9 10c0-5 4-8 9-8s9 3 9 8z",
  asistente: "M9 3h6v10a3 3 0 01-6 0zM5 11h2a5 5 0 0010 0h2a7 7 0 01-6 6.9V22h-2v-4.1A7 7 0 015 11z",
  equipo: "M8 11a4 4 0 100-8 4 4 0 000 8zm9 0a3 3 0 100-6 3 3 0 000 6zM1 21c0-4 3-7 7-7s7 3 7 7zm16 0c0-3-1-5-2-6 4-1 8 2 8 6z",
};
const NOMBRES: Record<string, string> = { panel: "Inicio", obras: "Obras", pedidos: "Pedidos", dinero: "Dinero", almacen: "Almacén", personal: "Personal", asistente: "Asistente", equipo: "Equipo" };

function App() {
  const [yo, setYo] = useState<any>(null);
  const [lista, setLista] = useState<any[]>([]);
  const [equipo, setEquipo] = useState<any[]>([]);
  const [dentro, setDentro] = useState(!!localStorage.getItem("token"));
  const [vista, setVista] = useState("");
  const [pendientes, setPendientes] = useState(0);
  const contar = () => api("pedidos").then((r) => setPendientes(r.pedidos.filter((p: any) => p.me_toca).length)).catch(() => {});
  const salir = () => { api("salir", undefined, "POST").catch(() => {}); localStorage.removeItem("token"); setYo(null); setEquipo([]); setVista(""); setDentro(false); };
  const cargar = async () => {
    const u = await api("yo"); setYo(u); setLista(await api("proyectos"));
    if (u.rol === "gerente" || u.rol === "administrador") setEquipo((await api("equipo")).filter((x: any) => x.activo));
  };
  useEffect(() => { if (dentro) cargar().then(() => contar()).catch(salir); }, [dentro]);
  if (!dentro) return <Acceso listo={() => setDentro(true)} />;
  if (!yo) return <p className="cargando">Cargando…</p>;
  const gerente = yo.rol === "gerente";
  const jefe = gerente || yo.rol === "administrador";
  const tecnico = jefe || yo.rol === "residente";
  const menu = [jefe && "panel", "obras", yo.rol !== "contratista" && "pedidos", "dinero", yo.rol !== "contratista" && "almacen", tecnico && "personal",
    yo.rol !== "contratista" && "asistente", gerente && "equipo"].filter(Boolean) as string[];
  const v = vista || menu[0];
  return (
    <div className="app">
      <aside>
        <div className="marca"><img src="/logo.png" alt="" /><strong>RINO<span>GEST</span></strong></div>
        <nav aria-label="Menú principal">{menu.map((m) => <button key={m} aria-current={v === m ? "page" : undefined} onClick={() => setVista(m)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONOS[m]} /></svg>{NOMBRES[m]}{m === "pedidos" && pendientes > 0 && <b className="globo">{pendientes}</b>}</button>)}</nav>
      </aside>
      <div className="cuerpo">
        <header>
          <div><strong>{yo.empresa}</strong><small>Plan {yo.plan}</small></div>
          <div><span className="avatar">{yo.nombre[0].toUpperCase()}</span><div><strong>{yo.nombre}</strong><small>{yo.rol}</small></div>
            <Modal titulo="Contraseña" clase="enlace" campos={[["actual", "Contraseña actual", "password"], ["nueva", "Nueva (mínimo 8)", "password"]]}
              enviar={async (d) => { await api("mi-clave", d); alert("Contraseña cambiada."); }} />
            <button className="enlace" onClick={salir}>Salir</button></div>
        </header>
        <main>
          {v === "panel" && <Panel />}
          {v === "pedidos" && <Pedidos yo={yo} cambio={contar} />}
          {v === "dinero" && <Dinero yo={yo} obras={lista} equipo={equipo} />}
          {v === "almacen" && <Almacen yo={yo} obras={lista} />}
          {v === "personal" && <Personal yo={yo} obras={lista} />}
          {v === "asistente" && <Agente />}
          {v === "obras" && <Obras yo={yo} cambio={cargar} />}
          {v === "equipo" && gerente && <Equipo yo={yo} obras={lista} cambio={cargar} />}
        </main>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
