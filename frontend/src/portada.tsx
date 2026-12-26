import { useEffect, useState } from "react";
import { api } from "./comun";
import "./portada.css";

const BENEFICIOS = [
  ["Pedidos con aprobación", "Cada pedido dice en qué paso está y a quién le toca."],
  ["Dinero rendido", "Se ve cuánto se entregó, en qué se gastó y cuánto falta devolver."],
  ["Compras a crédito", "Cada deuda queda con su proveedor y su fecha de vencimiento."],
  ["Almacén al día", "Entradas, salidas, devoluciones de obra e inventario físico."],
  ["Personal y planillas", "Asistencia, adelantos y pagos de cada trabajador."],
  ["Avance y gasto", "Compara lo ejecutado con lo gastado en cada obra."],
];
const PASOS = [
  ["Pedido", "Desde la obra se pide lo que hace falta."],
  ["Aprobación", "Los pedidos que lo requieren pasan por el responsable."],
  ["Dinero", "Se entrega el monto a quien va a comprar."],
  ["Compra", "Se registra lo que costó de verdad."],
  ["Recepción", "El material llega y queda registrado."],
];

// El registro público está cerrado en el servidor. Solo se muestra con #registro (instalación nueva).
const NUEVO = location.hash === "#registro";

function Ingreso({ listo }: { listo: () => void }) {
  const [ver, setVer] = useState(false);
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);
  return (
    <section className="pt-tarjeta" aria-labelledby="t-ingreso">
      <h2 id="t-ingreso">{NUEVO ? "Crear cuenta" : "Iniciar sesión"}</h2>
      <form onSubmit={async (e) => {
        e.preventDefault(); setError(""); setEnviando(true);
        try {
          const d = Object.fromEntries(new FormData(e.currentTarget));
          localStorage.setItem("token", (await api(NUEVO ? "registro" : "ingreso", d)).token);
          listo();
        } catch (x: any) { setError(x.message); setEnviando(false); }
      }}>
        {NUEVO && <><label>Empresa<input name="empresa" required /></label><label>Tu nombre<input name="nombre" required /></label></>}
        <label>Correo<input name="correo" type="email" autoComplete="email" required /></label>
        <label htmlFor="clave">Contraseña</label>
        <div className="pt-clave">
          <input id="clave" name="clave" type={ver ? "text" : "password"} autoComplete={NUEVO ? "new-password" : "current-password"} required />
          <button type="button" aria-pressed={ver} onClick={() => setVer(!ver)}>{ver ? "Ocultar" : "Mostrar"}</button>
        </div>
        {error && <p className="pt-error" role="alert">{error}</p>}
        <button className="pt-entrar" disabled={enviando}>{enviando ? "Un momento…" : NUEVO ? "Crear cuenta" : "Entrar"}</button>
      </form>
      <p className="pt-ayuda">Usa tu cuenta Rino (se crea en casoval.com/apps). ¿Sin usuario? Pídelo al gerente de tu empresa.</p>
    </section>
  );
}

export default function Portada({ listo }: { listo: () => void }) {
  const [aviso, setAviso] = useState("");
  const unico = async () => { localStorage.setItem("token", (await api("ingreso-unico", undefined, "POST")).token); localStorage.removeItem("salio"); listo(); };
  // entra solo si ya hay sesión Rino, salvo que la persona haya pulsado Salir
  useEffect(() => { if (!localStorage.getItem("salio")) unico().catch((e) => { if (!/sesión Rino/.test(e.message)) setAviso(e.message); }); }, []);
  return (
    <div className="pt">
      <main>
        <section className="pt-hero">
          <div className="pt-caja pt-rejilla">
            <div>
              <div className="pt-marca"><img src="/logo.png" alt="" /><strong>RINO<span>GEST</span></strong></div>
              <h1>Tu obra, siempre bajo control.</h1>
              <p>Pedidos, dinero, almacén y personal en un solo lugar, para saber en qué se gasta en cada obra.</p>
            </div>
            <Ingreso listo={listo} />
            <p><button type="button" onClick={() => unico().catch((e) => setAviso(e.message))}>Continuar con mi cuenta Rino</button></p>
            {aviso && <p role="alert">{aviso}</p>}
          </div>
        </section>
        <section className="pt-caja pt-seccion">
          <h2>Lo que llevas al día</h2>
          <ul className="pt-beneficios">{BENEFICIOS.map(([t, x]) => <li key={t}><h3>{t}</h3><p>{x}</p></li>)}</ul>
        </section>
        <section className="pt-franja">
          <div className="pt-caja pt-seccion">
            <h2>El camino de cada compra</h2>
            <ol className="pt-pasos">{PASOS.map(([t, x]) => <li key={t}><h3>{t}</h3><p>{x}</p></li>)}</ol>
          </div>
        </section>
      </main>
      <footer className="pt-caja pt-pie">RinoGest es una plataforma de <a href="https://casoval.com">Casoval S.R.L.</a></footer>
    </div>
  );
}
