# Pactá

> **Tu ahorro, tus metas, tu comunidad.**

**Pactá** es una plataforma de ahorro personal y grupal sobre la red **Solana** que reemplaza la confianza informal por reglas verificables: aportes auditables on-chain, retiros grupales con consenso unánime firmado con wallet y protección automática frente a caídas bruscas de precio.

---

## El problema

Ahorrar en grupo —para un viaje, una compra compartida o un fondo comunitario— suele depender de una sola persona que concentra el dinero, planillas manuales y acuerdos de palabra. Cuando algo sale mal, aparecen tres problemas recurrentes:

- **Falta de trazabilidad:** nadie tiene certeza real de cuánto aportó cada integrante ni del saldo acumulado.
- **Riesgo de abuso de confianza:** quien custodia el dinero puede retirarlo o gastarlo sin autorización del resto.
- **Conflictos por salidas anticipadas y volatilidad:** no hay reglas claras si alguien abandona la meta antes de tiempo, y ahorrar en criptomonedas expone el fondo a caídas repentinas del mercado.

## La solución: qué aporta Pactá

Pactá convierte una meta de ahorro en un acuerdo con reglas ejecutadas por software:

| Pilar | Qué resuelve para el usuario | Cómo funciona en Pactá |
| --- | --- | --- |
| **Identidad verificada con wallet** | Evita suplantación y vincula cada cuenta a una dirección real. | Al registrarse, el usuario acepta las Bases y Condiciones y firma un desafío con **Phantom** (sin costo ni transferencia de fondos). |
| **Ahorro personal y grupal** | Permite organizar objetivos propios o compartidos con monto y fecha límite. | Cada meta define un objetivo en **SOL** (almacenado en lamports) y una fecha de cierre; en metas grupales, otros usuarios se unen con el ID de la meta. |
| **Libro Mayor auditable** | Elimina dudas sobre aportes duplicados o saldos manuales. | Todos los aportes ingresan a una **Cuenta Maestra** (*Treasury Wallet*) y el backend solo los acredita en **Supabase** tras verificar on-chain su `hash_transaccion` de forma idempotente. |
| **Gobernanza unánime con no repudio** | Impide que una persona retire fondos grupales por su cuenta. | Toda extracción grupal exige **100% de aprobación** de los miembros activos; cada voto se valida mediante firma criptográfica de su wallet y se guarda como prueba de no repudio. |
| **Regla justa de abandono** | Permite retirarse sin paralizar al resto del grupo ni incentivar deserción. | Quien abandona una meta grupal recibe sus aportes completados menos una **comisión del 5%**, repartida en partes iguales entre quienes permanecen. Si sale el último integrante, la meta se cancela y recupera el **100% sin comisión**. |
| **Escudo Anti-Volatilidad (-10%)** | Resguarda el poder de compra del ahorro si cae el mercado. | Al crear la meta se registra un precio de referencia de SOL; un worker monitorea el precio y, ante una caída **≥ 10%**, dispara la conversión de **SOL a USDC** *(simulada en este MVP)*. |

---

## Cómo funciona (sin necesidad de demo)

Ejemplo de uso típico: **cuatro personas ahorran juntas para un viaje en SOL**.

1. **Registro verificable:** cada integrante crea su cuenta, acepta las Bases y Condiciones y firma un mensaje de desafío en Phantom para demostrar la propiedad de su wallet.
2. **Creación y adhesión:** un integrante crea una meta grupal (por ejemplo, `20 SOL` con fecha límite) y comparte el identificador; los demás se suman desde **Metas compartidas**.
3. **Aportes auditables:** cada participante envía su aporte en SOL a la Cuenta Maestra y registra el hash de la transacción. Pactá valida en Solana que la transferencia esté confirmada, que tenga como destino la Cuenta Maestra y que no haya sido acreditada antes, y actualiza el saldo en el Libro Mayor.
4. **Protección durante el ahorro:** mientras la meta está activa, el **Escudo** vigila el precio de SOL respecto al precio de referencia de la meta. Si cae un 10% o más, protege el saldo convirtiéndolo a USDC.
5. **Retiro con consenso o salida anticipada:**
   - **Retiro grupal:** se abre una solicitud de extracción; cada miembro activo firma su voto con su wallet y los fondos solo se liberan cuando se alcanza el 100% de aprobación.
   - **Abandono individual:** si alguien decide salir antes, su membresía pasa a `salio`, el quórum del grupo se recalcula automáticamente y se liquida su reembolso aplicando la regla del 5%.

---

## Estado actual del MVP

Este repositorio corresponde al MVP desarrollado para hackathon. La tabla resume qué funciona de punta a punta hoy y qué partes están simuladas o pendientes de conectar en la interfaz:

| Capacidad | Estado actual |
| --- | --- |
| Registro con verificación de wallet (Phantom) y login | **Implementado** (Frontend Flask/Jinja + Backend Flask + Supabase) |
| Creación, consulta y unión a metas personales y grupales | **Implementado** (Frontend + Backend + Supabase) |
| Verificación e idempotencia de aportes por `hash_transaccion` | **Implementado** en Backend y conectado en Frontend (en modo mock no requiere fondos reales; en modo real el usuario envía la tx y presenta el hash) |
| Gobernanza grupal (extracciones, votos firmados con no repudio, abandono con regla del 5%) | **Implementado** en Backend con pruebas unitarias; flujo completo en interfaz pendiente |
| Escudo Anti-Volatilidad (-10% SOL → USDC) | **Lógica, worker y registro implementados** en Backend; el swap a USDC está **simulado** en este MVP |
| Fondos, historial de transacciones y gráficos de mercado | **Datos demostrativos** en Frontend |

> En modo mock (`USE_MOCK_SOLANA=true`), la pantalla de meta advierte que **no se deben enviar fondos reales**. El frontend actual es una aplicación Flask/Jinja con CSS (no es todavía una aplicación React/PWA).

---

## Arquitectura y estructura

El backend sigue una arquitectura en capas (`routes` → `services` → `repositories` / `adapters`) sobre **Python / Flask**, **Supabase (PostgreSQL)** y **Solana**.

```text
.
├── pacta-backend/
│   ├── app/
│   │   ├── routes/       # Endpoints JSON de Flask
│   │   ├── services/     # Reglas de negocio (metas, pagos, gobernanza, escudo)
│   │   ├── repositories/ # Acceso a Supabase/PostgreSQL (Libro Mayor)
│   │   ├── adapters/     # Solana RPC, verificación de firmas y precios
│   │   └── workers/      # Monitoreo periódico del Escudo (-10%)
│   ├── supabase/
│   │   └── migrations/
│   ├── tests/
│   ├── schema.sql
│   ├── requirements.txt
│   └── run.py
└── pacta_frontend/
    ├── app.py            # Servidor web y proxy hacia el backend
    ├── pacta_frontend/   # Plantillas Jinja
    ├── static/css/
    ├── tests/
    └── requirements.txt
```

La arquitectura y las reglas de negocio detalladas están en
[pacta-backend/agents.md](pacta-backend/agents.md).

---

## Requisitos

- Python y PowerShell en Windows (los comandos siguientes usan el entorno
  virtual `.venv` ubicado en la raíz).
- Un proyecto Supabase para registro y persistencia de usuarios/metas.
- Phantom instalado en el navegador para firmar el desafío durante el registro.

## Instalación

Desde la raíz del repositorio:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pacta-backend\requirements.txt -r pacta_frontend\requirements.txt
```

### Configurar Supabase

1. Crea un proyecto Supabase.
2. En su **SQL Editor**, ejecuta el contenido completo de
   [pacta-backend/schema.sql](pacta-backend/schema.sql) sobre una base nueva.
   Esto crea tablas, tipos, funciones, trigger, RLS y permisos del rol
   `service_role`.
3. Ejecuta después
   [20261130000000_gobernanza_depositos.sql](pacta-backend/supabase/migrations/20261130000000_gobernanza_depositos.sql).
   La migración
   [20261129010000_permisos_service_role.sql](pacta-backend/supabase/migrations/20261129010000_permisos_service_role.sql)
   es idempotente y cubre instalaciones donde faltan esos permisos. La tabla de
   desafíos ya está en `schema.sql`; `20261129000000_desafio_wallet.sql` solo es
   necesaria si la base existente todavía no tiene esa tabla.
4. No apliques
   `20261128230000_pacta_repository_rpcs.sql` a la base del esquema actual: es
   una migración heredada de una versión anterior.
5. Crea `pacta-backend/.env` con las credenciales del servidor:

   ```dotenv
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=<clave-privada-del-proyecto>
   FLASK_ENV=development
   USE_MOCK_SOLANA=true
   PORT=5000
   ```

   Usa la clave privada `service_role` solo en el backend. Nunca la pongas en
   el frontend, en el navegador o en el repositorio. El `.env` está ignorado
   por Git.

Para probar transacciones reales se necesita una Cuenta Maestra configurada
solo en el backend, un RPC y una clave privada de tesorería con fondos de prueba
en el mismo cluster. Configura `USE_MOCK_SOLANA=false`,
`SOLANA_RPC_URL` y `TREASURY_PRIVATE_KEY`; `USDC_MINT` debe pertenecer al mismo
cluster. No uses fondos reales para una demostración. El MVP no construye una
transacción de aporte en el frontend: el usuario tendría que enviarla y luego
presentar su firma para que el backend la verifique.

## Ejecutar localmente

Se ejecutan dos procesos en terminales separadas, ambos desde la raíz:

```powershell
# Terminal 1: API backend
.\.venv\Scripts\python.exe pacta-backend\run.py
```

```powershell
# Terminal 2: frontend
.\.venv\Scripts\python.exe pacta_frontend\app.py
```

Abre el frontend en <http://127.0.0.1:5001/>. El backend escucha en
<http://127.0.0.1:5000>; su comprobación de salud es
<http://127.0.0.1:5000/api/health>. `GET /` en el backend no sirve una página y
puede responder `404`.

El frontend llama al backend desde su servidor Flask. Su URL predeterminada es
`http://127.0.0.1:5000`; para cambiarla, define `PACTA_API_URL` antes de iniciar
el frontend:

```powershell
$env:PACTA_API_URL = "http://127.0.0.1:5000"
$env:PACTA_FRONTEND_PORT = "5001"
.\.venv\Scripts\python.exe pacta_frontend\app.py
```

El backend se enlaza a `127.0.0.1` por defecto. No lo expongas en una red con
`debug` activado; el servidor integrado de Flask/Werkzeug es solo para
desarrollo. Si frontend y backend se despliegan en máquinas o contenedores
distintos, `PACTA_API_URL` debe ser una dirección alcanzable desde el proceso
del frontend, no necesariamente desde el navegador.

### Recorrido sugerido para el demo

1. Abre el frontend en un navegador con Phantom.
2. En **Crear cuenta**, conecta la wallet, completa usuario y contraseña,
   acepta los términos y firma el mensaje de verificación. La firma no es una
   transacción ni envía fondos.
3. Inicia sesión y crea una meta personal o grupal con monto en SOL y fecha
   futura.
4. Para probar una meta grupal, registra otro usuario con otra wallet e ingresa
   el ID de la meta en **Metas compartidas**.
5. En modo mock no intentes depositar fondos. Las tarjetas de fondos, historial
   y mercado son demostrativas.

## API disponible

Todas las respuestas siguen el formato `{"ok": ..., "data": ..., "error": ...}`.

| Método | Ruta | Función |
|---|---|---|
| `GET` | `/api/health` | Estado del backend |
| `POST` | `/api/auth/desafio-wallet` | Crear desafío para probar propiedad de wallet |
| `POST` | `/api/auth/registro` | Registrar usuario con firma y aceptación de términos |
| `POST` | `/api/auth/login` | Iniciar sesión con wallet y contraseña |
| `POST` | `/api/metas` | Crear meta personal o grupal |
| `GET` | `/api/metas/usuario/<id_usuario>` | Listar metas del usuario |
| `POST` | `/api/metas/<id_meta>/unirse` | Unirse a una meta grupal |
| `POST` | `/api/metas/<id_meta>/abandonar` | Solicitar abandono de una meta |
| `GET` | `/api/pagos/cuenta-maestra` | Obtener dirección pública y modo mock/real |
| `POST` | `/api/pagos/registrar` | Verificar y acreditar el hash de un aporte |
| `POST` | `/api/extracciones` | Crear solicitud de extracción |
| `GET` | `/api/extracciones/<id>/mensaje-voto` | Obtener mensaje canónico para firmar un voto |
| `POST` | `/api/extracciones/<id>/votar` | Registrar voto firmado |
| `POST` | `/api/extracciones/<id>/reintentar` | Reintentar una extracción elegible |

El frontend actual conecta autenticación, metas y registro de pagos. La
gobernanza/extracciones aún no tiene un flujo de interfaz completo.

## Pruebas

Desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s pacta-backend\tests -v
.\.venv\Scripts\python.exe -m unittest discover -s pacta_frontend\tests -v
```

Las pruebas usan mocks para Supabase y Solana; no sustituyen una prueba de
extremo a extremo con un proyecto Supabase, Phantom y una transacción en
Devnet.

## Estado de seguridad y producción

Este repositorio es un MVP de hackathon, no una plataforma lista para producción.
No publiques claves privadas ni la clave `service_role`; no envíes fondos reales
en modo mock. Antes de una exposición pública hacen falta, como mínimo,
autenticación/autorización robusta entre el frontend y todos los endpoints,
configuración de sesiones y secretos de producción, revisión de seguridad y
pruebas de transacciones en un entorno controlado. Mantén el servidor de
desarrollo de Flask limitado a localhost.
