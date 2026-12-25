# RinoGest en el VPS de Hostinger (junto a RinoCost)
Todo por SSH como root. No toca RinoCost. Antes: en el panel DNS, registro A `rinogest` → IP del VPS.

    ss -ltnp | grep 8011          # no debe mostrar nada (puerto libre)
    useradd -r -m -d /opt/rinogest -s /usr/sbin/nologin rinogest
    chmod 755 /opt/rinogest
    sudo -u postgres createuser -P rinogest          # anota la clave (solo letras y números)
    sudo -u postgres createdb -O rinogest rinogest
    # si el repo es privado, configura antes una deploy key de GitHub
    sudo -u rinogest -H git clone https://github.com/casoval/rinogest /opt/rinogest/app
    cd /opt/rinogest/app/backend
    sudo -u rinogest -H python3 -m venv .venv
    sudo -u rinogest -H .venv/bin/pip install -r requirements.txt
    cp .env.example .env && nano .env
      # DATABASE_URL con tu clave, AUTO_CREATE_DB=0, REGISTRO_ABIERTO=1, PLAN_INICIAL=empresa, GEMINI_API_KEY
    chown rinogest: .env && chmod 600 .env
    sudo -u rinogest -H bash -c "set -a; . ./.env; set +a; .venv/bin/alembic upgrade head"
    sudo -u rinogest -H bash -c "cd ../frontend && npm ci && npm run build"
    cp ../tools/deploy/rinogest.service /etc/systemd/system/
    systemctl daemon-reload && systemctl enable --now rinogest
    cp ../tools/deploy/nginx-rinogest.conf /etc/nginx/sites-available/rinogest
    ln -s /etc/nginx/sites-available/rinogest /etc/nginx/sites-enabled/
    nginx -t && systemctl reload nginx
    certbot --nginx -d rinogest.casoval.com

**Enseguida:** crea tu cuenta en la web. Luego en `.env` pon `REGISTRO_ABIERTO=0`, borra `PLAN_INICIAL` y `systemctl restart rinogest`.

No añadas clave básica de nginx (auth_basic): choca con el inicio de sesión de RinoGest.

**Respaldo diario** (`crontab -e`): `0 3 * * * bash /opt/rinogest/app/tools/deploy/respaldo.sh`
Copia los respaldos fuera del servidor cada cierto tiempo.

**Restaurar:** `systemctl stop rinogest; sudo -u postgres pg_restore --clean --if-exists -d rinogest < ARCHIVO.dump; systemctl start rinogest`

**Actualizar:** `bash /opt/rinogest/app/tools/deploy/actualizar.sh`
