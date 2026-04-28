# olla

> Pagos entre personas, con contexto. Reto técnico HabiCapital — practicantes 2026-Q2.

Le puse **olla** porque acá en Colombia "hacer la olla" es exactamente eso: que un grupo de gente ponga plata para algo común. La cena, el viaje, el arriendo. Es el mismo problema del brief — y el nombre es un guiño a que el sistema entiende ese contexto, no solo mueve plata como un banco.

---

## Qué hace

Implementa **el núcleo** que pidió el brief:

- Crear usuarios y cuentas
- Cargar saldo a una cuenta (simulado, sin pasarela)
- Transferir saldo entre cuentas (atómico, idempotente, sin saldos negativos)
- Consultar saldo
- Ver historial de movimientos

Y encima de eso construí **una sola feature, bien hecha**:

### Grupos con liquidación inteligente

Es el caso real de la cena de cumple, los roommates, los hermanos que le mandan a la mamá. Se crea un grupo, se cargan gastos diciendo quién pagó y cómo se divide (igual / exacto / por shares), y el sistema:

1. Calcula los netos de cada miembro (lo que pagó − lo que debe).
2. Genera el **plan de liquidación con menos transferencias posibles** (greedy: el acreedor más grande le paga al deudor más grande, en cascada).
3. Ejecuta el plan en una sola transacción atómica — si una transferencia falla, **todo** se revierte. Nunca dejamos un grupo a medio liquidar.

**Ejemplo del demo (`scripts/demo.py` — escenario "roommates"):**

```
3 gastos cruzados entre 4 roommates (arriendo, servicios, mercado).
- Liquidación naïve:        9 transferencias bancarias
- Liquidación inteligente:  3 transferencias  (-67%)
```

Esto es lo que un banco no puede hacer: el banco mueve plata, pero no sabe que esos 9 movimientos cancelan entre sí. Olla sí sabe — porque tiene el contexto del grupo.

---

## Cómo correrlo

```bash
# 1. crear venv e instalar
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. correr tests (27 tests, ~700ms)
.venv/bin/python -m pytest

# 3. levantar el servidor
.venv/bin/python -m uvicorn app.main:app --reload --port 8000

# 4. en otra terminal, correr el demo
.venv/bin/python scripts/demo.py
```

Docs interactivas: `http://localhost:8000/docs`.

---

## Decisiones clave (y por qué)

### Stack

**Python 3.12 + FastAPI + SQLAlchemy 2 + SQLite + pytest.**

- *Python + FastAPI* porque coincide con el stack de HabiCapital y, francamente, es donde un LLM tiene más training data — y el reto explícitamente dice que la IA es parte de la cultura. Quería mostrarme productivo en el ecosistema en el que voy a trabajar.
- *SQLite* en lugar de Postgres por simplicidad: 72 horas, una sola persona, no quería gastar tiempo levantando contenedores cuando lo importante son las **garantías** del sistema, no la base de datos. Todo el código habla con SQLAlchemy, así que mover a Postgres es cambiar la URL y nada más.
- *Sin frontend*: no me alcanzaba a entregar dos cosas bien hechas. Preferí tener un backend que aguanta, con tests serios y una API limpia, que un frontend bonito sobre algo frágil. Las docs de FastAPI sirven como UI suficiente para la entrevista.

### Plata como enteros, no decimales

Toda la plata vive como **`int` en COP enteros**. Nada de `float`, nada de `Decimal`. Razones:

1. En Colombia los productos financieros operan en pesos enteros — Bancolombia, Nequi, Daviplata, todos. No es una concesión, es la realidad del país.
2. Aritmética de enteros es exacta. No hay manera de que `0.1 + 0.2 != 0.3` me parta el día.
3. Si algún día se quiere soportar centavos o multi-currency, la migración es "multiplica por 100 al guardar y divide al mostrar" — es la convención estándar.

Esto me obligó a escribir `split_evenly()` y `split_by_shares()` que reparten centavos sobrantes peso a peso, garantizando que `sum(partes) == total` exacto, siempre. Hay tests para eso.

### Cómo protejo "no perder un peso"

Capas defensivas, de la más cercana al usuario a la más cercana al disco:

1. **Validación Pydantic**: rechazo montos ≤ 0 antes de tocar nada.
2. **Servicio (`app/services/ledger.py`)**: lock pesimista (`SELECT ... FOR UPDATE`) sobre las dos cuentas en orden determinístico (id menor primero) para evitar deadlocks. Verifico saldo antes de actualizar.
3. **Locking optimista**: cada `Account` tiene un `version`. El `UPDATE` verifica `version = X` y la incrementa; si otra transacción se le adelantó, la mía se rechaza.
4. **DB constraint**: `CHECK (balance >= 0)` a nivel de tabla. Si por alguna razón mi código tiene un bug que intenta dejar un saldo en negativo, **la base de datos se niega** y la transacción hace rollback. Es la red de seguridad final.
5. **Idempotencia**: `Idempotency-Key` header sobre top-ups y transfers. Si un cliente reenvía la misma petición (timeout, retry), no se duplica el cobro. Si reenvía la misma key con payload distinto, devuelvo 409.
6. **Atomicidad de la liquidación de grupo**: las N transferencias ocurren en una sola SQL transaction. Si una falla por saldo insuficiente, las anteriores se revierten. Nadie queda a medias.
7. **Test de conservación**: tras 200 transferencias aleatorias, valido que `sum(balances) == sum(top-ups)`. Si alguna vez se rompe, falla el test. Es la propiedad más importante del sistema.

### El algoritmo de liquidación

Greedy de "máximo acreedor paga máximo deudor". El problema general de **mínimas transferencias** es NP-hard (se reduce a subset-sum), pero greedy da en el peor caso `n − 1` transferencias y coincide con el óptimo en la enorme mayoría de casos reales — es el mismo enfoque que usa Splitwise. Para un MVP es la elección correcta; un algoritmo exacto sería sobre-ingeniería para un problema que casi siempre tiene la misma respuesta.

---

## Qué dejé por fuera (consciente)

- **Autenticación**. El brief no la pedía explícitamente y me iba a comer 4-5 horas haciendo JWT/OAuth bien hecho. Asumo que en producción habría un gateway que pone `X-User-Id` en el request.
- **Frontend / mobile**. Ver decisiones arriba.
- **Multi-currency**. Asumido COP. La columna `currency` está hardcoded en el config.
- **Webhooks / notificaciones**. "Te llegó plata" merece un sistema aparte (Temporal, colas, retries).
- **Roles dentro del grupo** (admin vs miembro). Hoy todo el mundo puede agregar gastos. En producción habría que pensar moderación.
- **Soft delete y auditoría avanzada**. Todo borrado es físico. La tabla `transactions` ya es un audit log natural — no se borra ni se modifica — pero no implementé un log separado de "X usuario hizo Y a las Z".
- **Rate limiting**. Para un sistema de plata real esto es crítico. Lo dejaría a un middleware (slowapi o el gateway).
- **Pagos parciales en la liquidación**. Hoy si alguien no tiene saldo, **toda** la liquidación se aborta. En producción podría tener sentido un modo "liquida lo que se pueda y deja pendiente lo demás" — pero eso necesita un modelo de "deudas pendientes" más rico.

Cada una de estas tendría sentido en producción. Las dejé fuera porque mi presupuesto eran 72 horas y quería que **lo que sí está, esté bien**.

---

## Qué haría distinto con más tiempo

1. **Tests de concurrencia reales** con `threading` o `asyncio.gather`, no solo el test secuencial actual. Quiero ver qué pasa con dos transferencias simultáneas sobre la misma cuenta — sé que el lock optimista debería protegerme, pero "debería" no es lo mismo que "lo verifiqué".
2. **Hypothesis** para property-based testing del settlement: que para *cualquier* combinación de pagos y deudas, el plan resultante balancee a todos en cero.
3. **Mover a Postgres** y usar `SELECT FOR UPDATE` de verdad. SQLite respeta `with_for_update()` con un noop pero el aislamiento real lo da el journal-mode WAL — no es lo mismo.
4. **Particionar el algoritmo de liquidación**: si un grupo tiene "subgrupos" (los que comparten arriendo entre los 4 + los que solo van a la cena entre 2), podría dar planes aún mejores resolviendo subgrupos por separado.
5. **Frontend mínimo en Next.js**, aunque sea una página de demo, para que la entrevista pueda mostrarse sin un cliente HTTP.
6. **Schema versioning con Alembic** en vez de `create_all`. Para producción es no-negociable; para 72 horas es ruido.
7. **Métricas Prometheus + tracing OpenTelemetry**. En un sistema de plata, observabilidad no es opcional.

---

## Supuestos

- **COP entero**. Sin centavos, sin centavos.
- **Una cuenta por usuario es suficiente para liquidar grupos**. La función `_primary_account` toma la primera cuenta del usuario por id. En producción debería ser explícita ("cuenta X es la del grupo Y").
- **Confianza dentro del grupo**: cualquier miembro puede crear un gasto y la liquidación obliga al débito. En producción esto debería pasar por una aprobación.
- **Top-up es simulado**. En producción esto sería un callback de la pasarela.
- **Una sola moneda por sistema**. No hay tasas de cambio, no hay corredores.
- **El servicio corre en un solo proceso**. Si se corre en N réplicas, el lock optimista basado en `version` sigue funcionando, pero el handling de idempotency-key necesita revisión (race entre dos réplicas leyendo "no existe" a la vez — habría que confiar en el `UNIQUE` de la tabla `idempotency_keys` y manejar el `IntegrityError`).

---

## Qué NO sé (en serio)

El brief lo pidió y va con honestidad:

- **Temporal**. No lo conozco. Vi el nombre en el stack y entiendo a alto nivel que es para workflows largos con retries y compensaciones — perfecto para liquidaciones que tocan sistemas externos. Pero nunca lo he tocado y no quise inventar uso para meterlo de adorno.
- **Aislamiento de transacciones a fondo**. Sé qué es REPEATABLE READ vs SERIALIZABLE en teoría, pero no sé exactamente qué nivel garantiza Postgres por defecto en una operación con `SELECT FOR UPDATE`. Mi estrategia de doble candado (pesimista + optimista) la hice por intuición conservadora, no porque pueda demostrar que es óptima.
- **El óptimo real del problema de mínimas transferencias**. Sé que es NP-hard, sé que greedy da n−1 en el peor caso, no sé cuál es el peor delta entre greedy y óptimo en términos prácticos. Splitwise vive con esto, así que asumí que está bien.
- **Comportamiento de SQLAlchemy 2 con sesiones reusadas en concurrencia real**. Lo que escribí pasa los tests, pero hay esquinas (autoflush, `expire_on_commit`) que sé que son fuente de bugs sutiles bajo carga.
- **Cómo escalaría esto a millones de cuentas**. La parte transaccional probablemente se mantenga; las consultas de "balance del grupo" hacen N+1 implícitos que se notarían bajo carga. No las optimicé.

---

## Cómo usé IA

La usé fuerte y a propósito, porque el brief dice que es requisito cultural — y porque sin IA no entrego este reto en el tiempo que me di.

**Herramienta**: un coding agent basado en LLM (los que están de moda hoy — el que más uso es uno con acceso a terminal y editor desde chat, que ejecuta y verifica lo que escribe). No quiero hacer un log de prompts; lo importante es la dinámica.

**Dinámica**:

- *Diseño*: la decisión de **qué construir como feature distintiva** la tomé yo — leí el brief dos veces y vi el patrón "los bancos no entienden contexto", de ahí salió la idea de grupos + simplificación de deudas. La IA me ayudó a explorar trade-offs (¿exact algorithm vs greedy?, ¿una cuenta por usuario o varias?) pero la dirección es mía.
- *Implementación*: la mayoría del código boilerplate (modelos SQLAlchemy, esquemas Pydantic, routers FastAPI) lo escribí en flujo con la IA — yo le decía la intención, ella escribía, yo revisaba y corregía. Donde **no** confié fue en la lógica del dinero: el `ledger.py`, el `split_evenly`, los tests de conservación. Esos los repasé línea por línea y los puse a prueba con casos extremos a mano.
- *Tests*: la IA es buena escribiendo tests felices. Los tests interesantes (el ataque de "20 transferencias seguidas para forzar saldo negativo", el de "idempotencia con payload distinto debe fallar") los pedí explícitamente porque sé qué es lo que quiero verificar.
- *Decisiones que tomé yo*: usar enteros en lugar de Decimal, dejar `auth` por fuera, qué subset del brief priorizar, el algoritmo de simplificación, el nombre del proyecto, el orden del README, qué *no* sé.

**Mi relación con la IA**: la trato como un colega rápido pero crédulo. Acelera, pero no reemplaza criterio. Si algo es plata, lo verifico dos veces.

---

## Qué aprendí en el reto

- **El locking en SQLite no es el de Postgres**. SQLAlchemy acepta `with_for_update()` en SQLite pero internamente es un noop — el aislamiento sale del journal-mode. Tuve que reforzar con locking optimista para que el código sea portable.
- **Repartir centavos sobrantes en un split es un mini-problema interesante**. La forma "obvia" (dar el sobrante al primero) sesga; lo correcto es distribuir uno-a-uno desde el más grande, igual que round-half-up vs banker's rounding.
- **El problema de minimum transactions** lo conocía como ejercicio de leetcode pero nunca lo había puesto en producción. Me sorprendió cuánto del valor del producto está en este algoritmo — más que en cualquier otra cosa que hice.
- **Pydantic v2 ya no necesita `Config`** para `from_attributes`; es `model_config = ConfigDict(...)`. Detalle pero me costó 10 min en el primer intento.
- **`EmailStr` rechaza `.local`** como dominio. Lo descubrí cuando los primeros tests fallaron. Pequeño, pero ese tipo de cosas son las que diferencian un MVP que "funciona en mi máquina" de uno que aguanta input real.

---

## Estructura del repo

```
app/
├── main.py              FastAPI app + bootstrap
├── config.py            settings
├── db.py                engine, session, pragmas SQLite
├── money.py             primitivas: split_evenly, split_by_shares
├── models/              SQLAlchemy: User, Account, Transaction, Group, Expense
├── schemas/             Pydantic in/out
├── services/
│   ├── ledger.py        topup + transfer atómicos con locking
│   ├── idempotency.py   cache de respuestas por key
│   ├── settlement.py    algoritmo greedy de min-transferencias
│   ├── expenses.py      group balances + plan
│   └── groups.py        ejecuta plan -> transferencias atómicas
└── routers/             users, accounts, transfers, groups
tests/                   27 tests pasando en <1s
scripts/demo.py          dos escenarios de demo en vivo
```

---

Gracias por leer hasta acá. Cualquier duda durante la entrevista, va a ser más fácil hablarla en pair-programming que escribirla acá.
