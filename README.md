# RinoGest (fases 1 y 2)
Para probar aprobaciones y varios usuarios, antes de uvicorn (CMD): set PLAN_INICIAL=profesional  (vale para empresas nuevas; solo pruebas)
Backend (desde backend/):   python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt && uvicorn app.main:app --reload
Frontend (desde frontend/): npm install && npm run dev   ->  http://localhost:5173
Pruebas (desde backend/):   python -m unittest discover -s tests

Fase 3: almacenes, compras, consumo, traslados, bajas y avance por ítem.
Fase 4: modificatorios, planillas de avance imprimibles, anticipo y cobros.
Fase 5: trabajadores, asistencia, adelantos, pago de jornales y subcontratos.
Fase 6: asistente con Gemini. Copia backend/.env.example como .env y arranca con: uvicorn app.main:app --reload --env-file .env
Fase 7: panel de obras, proyección de costo, flujo de 30 días y vencimientos.
Interfaz: menú lateral (barra inferior en celular), inicio con tarjetas y barras, obras por pestañas.
Hecho: cuentas, empresas separadas, roles, topes por plan, obras e ítems del presupuesto.
Falta de la fase 1: flujos y aprobaciones, roles propios, importar Excel/RinoCost, asignar roles por obra, migraciones Alembic.
Antes de producción: límite de intentos de ingreso, caducidad de sesiones, HTTPS.

v11
- Importar presupuesto desde Excel o RinoCost (Obras > obra > Presupuesto), con costo directo y APU.
- Equipo: editar, desactivar, contraseña y obras visibles. Quien no es gerente ni administrador solo ve sus obras asignadas.
- Sesiones de 30 días, cierre de sesión en el servidor y límite de intentos de ingreso.
- No se puede anular una entrada de dinero que ya se gastó. Los días sin pagar se pueden quitar.
- Requiere: pip install -r requirements.txt (openpyxl).

v12
- Pedidos y compras: pedido, aprobaciones configurables (por monto en el plan Empresa), entrega de dinero, compra y recepción parcial.
- El material entra al almacén al recibirlo. Camino urgente con regularización posterior.

v13
- El gasto real respeta los montos de aprobación. Aviso de dinero por devolver. Anular recepción antes de rechazar una compra.
- Diseño nuevo (frontend/src/tema.css).

v14
- Compra a crédito, devolución de obra e inventario físico (en Almacén).

v15
- Migraciones con Alembic y despliegue en VPS: tools/deploy/DESPLIEGUE.md.
