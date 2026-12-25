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
