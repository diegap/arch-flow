---
id: "0001"
title: "Plataforma de mensajería asíncrona multi-región para Pagos"
status: review
date: 2026-12-15
adr: "0001"
authors: [diego.perez]
---

# RFC-0001: Plataforma de mensajería asíncrona multi-región para Pagos

## Resumen

Este RFC desarrolla la decisión del ADR-0001: adoptar la Opción E (Híbrido: Active Routing + Outbox durable + replicación del bus activo al pasivo) como arquitectura objetivo propuesta para la comunicación asíncrona multi-región de Pagos en EventBridge. La plataforma expone un endpoint lógico de publicación, encapsula Outbox + CDC, mantiene una réplica del bus activo en la región pasiva, resuelve ownership/región activa con épocas y fencing, y permite a los squads publicar y consumir sin codificar topología. Para el requisito vigente, el Canary 90/10 es distribución del origen de eventos (90% us-east-1, 10% us-east-2) con home del consumidor principal en us-east-1, sin exigencia de procesamiento local en us-east-2 ni Active/Active literal del mismo dominio. La evolución a Cell/Home con ownership particionado por clave queda documentada como camino futuro condicionado a un cambio de requisito.

## Motivación

Pagos mueve ~700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos (E2), con requisitos de operación Normal 100/0 (E6), Canary 90/10 (E7) y Failover regional sin pérdida de eventos en tránsito ni corrupción de estado (E8). El objetivo de Tech Solutions es que Producers y Consumers operen en esos estados sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología (E3, R3). La evaluación comparativa de cinco opciones (`03-tradeoff.json`) dejó a E y D empatadas en el mayor ponderado (3.70) sobre Dual Publish (B, 3.45), Active Routing puro (C, 3.35) y status quo (A, 2.30), tras cerrar la definición de evento aceptado/RPO-RTO (A49, E31) y corregir C2/C1. E se adopta como etapa inicial por menor alcance para el requisito vigente, con D como evolución condicionada; ambas dependen de validaciones técnicas y PoCs.

La motivación central de E es cerrar el hueco principal de Active Routing puro —eventos ya aceptados por el bus activo que quedarían varados si la región falla antes de ser consumidos— sin pagar el dual-write no atómico de Dual Publish ni la publicación local obligatoria de Cell/Home en el estado vigente. La persona precisó que el ownership puede particionarse por clave dentro del dominio (cada pago con su home; por ejemplo 10% de las claves en us-east-2) y que Cell/Home con esa variante se activa solo si el requisito exige procesamiento local en us-east-2 o Active/Active (E29, E30, A8 validado, A51). Por eso E se documenta también como etapa desplegable inicial hacia Cell/Home.

Requisitos y evidencias habilitantes: cuentas AWS separadas para productores y consumidores (E24, A1), equipo de 5–6 developers Senior (E23), sin restricción regulatoria para replicar entre regiones (E28, A11), versionado por pago y evaluación selectiva de SQS FIFO (E26, A7, A12), trade-off Port cacheado vs. Global Endpoints + ARC (E27, A4), y outbox/CDC/idempotencia/observabilidad (E14–E18).

## Guía (explicación de alto nivel)

1. **Publicación:** la aplicación de Pagos escribe el cambio de estado y el evento en su Outbox dentro de la misma transacción. Un despachador CDC publica el evento en un endpoint lógico activo (Global Endpoints + ARC como referencia) y reintenta hasta la confirmación definida por dominio.
2. **Replicación:** la plataforma copia asíncronamente los eventos del bus activo al bus pasivo, sin bucles, con lag observable y DLQ propia. Esto cubre eventos ya aceptados por el bus activo que no fueron consumidos antes de una falla regional.
3. **Consumo:** un único consumidor activo por dominio (home) aplica los efectos de negocio. El consumidor de la región pasiva se mantiene tibio en modo sombra/observación. El Port de ownership resuelve home/región activa y época; cada conmutación incrementa la época y aplica fencing.
4. **Idempotencia y orden:** los consumidores deduplican por `paymentId` + `version`, aplican la última versión y usan idempotencia real de efecto. SQS FIFO por `paymentId` se reserva al subconjunto que exige orden estricto, con orden regional y ruptura documentada por DLQ.
5. **Standby verificado:** probes sintéticos continuos y switchovers programados en ventanas controladas verifican que us-east-2 procesa, deduplica y concilia, mitigando que el Canary 90/10 no ejercite el consumo real en us-east-2.
6. **Evolución:** si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal, se habilita publicación local por región y ownership particionado por clave (cada pago con home) reutilizando Outbox, SDK, Port, replicación, fencing y observabilidad.

## Diseño detallado

### Contratos y sobre del evento

El evento debe ser agnóstico a la topología y llevar el sobre mínimo de trazabilidad e idempotencia (E15, E17, E26):

- `payment_id`, `version`, `state`: identifican el agregado y permiten dedupe por última versión; la autoridad y monotonicidad de `version` entre regiones es un supuesto abierto (A50).
- `event_id` determinista y estable entre reintentos; `correlation_id` para trazas end-to-end.
- `source_region` y `origin_region` para auditoría y prevención de bucles de replicación; marcas de replicación (`replicated_from`) en la copia pasiva.
- `sequence_number`, `schema_version`, `occurred_at` e `ingested_at` para orden, evolución de contrato y medición de lag.
- `is_synthetic` y namespace aislado para probes sintéticos, con tablas/claves/DLQ separadas de datos reales.

Los contratos se gobiernan con Schema Registry y retrocompatibilidad (E18). Antes de publicar/consumir, el SDK valida el esquema; un cambio incompatible requiere nueva versión de contrato y plan de migración.

### Publicación con Outbox + CDC

- La persistencia concreta de Pagos está por confirmar (A5): si es DynamoDB, usar DynamoDB Streams; si es RDS/Aurora, usar CDC con EventBridge Pipes (E14). El Outbox se persiste atómicamente con el cambio de estado y se retiene hasta la confirmación definida (A40, A43).
- El despachador publica contra el endpoint lógico activo (EventBridge Global Endpoints + Route 53 ARC como referencia; ver A28) y reintenta con el mismo `event_id`. El ACK por defecto es el del bus activo; para dominios críticos se configura ACK de replicación, de modo que el Outbox no confirma hasta que el evento está durable en la región pasiva (A42). El ACK de consumidor puede usarse para conciliación, no como camino crítico. Definición confirmada (A49, E31): evento aceptado es el cambio de estado confirmado con el ACK del dominio; en tránsito abarca desde el commit en Outbox hasta el efecto en el consumidor home. Crítico (Pagos): ACK de replicación y RPO 0 para eventos aceptados tras esa confirmación, con latencia cross-region en la confirmación a medir; estándar: ACK de bus activo y RPO acotado al lag, con candidatos ≤ 5 min p99 y máximo ≤ 15 min a validar en PoC.
- Una falla de publicación permanente se envía a DLQ de publicación sin bloquear el resto de las particiones. La configuración de ACK, reintentos y retención es por dominio.
- Si el PoC de A28 muestra límites de ARC/Global Endpoints o se requieren reglas por dominio/porcentaje de Canary, el Port/Switch cacheado propio es la alternativa o complemento; debe operar con época monotónica, TTL corto, invalidación y escritura condicional (A29, A44).

### Replicación activo → pasivo

- Un replicador propiedad de la plataforma consume eventos del bus activo y los publica en el bus pasivo (mecanismo concreto a validar en PoC: regla cross-region, EventBridge Pipes o Archive + Replay; A41). No se asume replicación nativa de buses entre regiones.
- Cada evento replicado conserva `event_id`, `origin_region`, `source_region`, `sequence_number` y `schema_version`; el replicador ignora eventos ya replicados y solo existe un replicador activo por dirección. Al conmutar, la dirección se invierte bajo la misma época/fencing.
- Se mide lag por evento/partición con `sequence_number` y timestamps; hay alertas por SLO, backpressure y DLQ de replicación con reproceso. El Archive en ambas regiones habilita Replay posterior a una conmutación o incidente (E18).
- En Canary, los eventos originados en us-east-2 que se publican cross-region al bus activo en us-east-1 vuelven replicados a us-east-2: el «boomerang» debe medirse en latencia y costo (A48) y puede reducirse si en el futuro se habilita publicación local.

### Consumo single-active/home, ownership y fencing

- El Port de ownership expone conceptualmente la región home/activa y la época vigente por dominio (o por clave en la evolución futura). El SDK mantiene caché local con TTL acotado y política explícita ante estado no disponible (A24, A39, A44).
- Solo el consumidor home aplica efectos de negocio. El consumidor de la región pasiva se mantiene tibio en modo sombra/observación: actualiza proyecciones y verifica deduplicación/conciliación sin invocar efectos externos (A45); alternativamente puede operar en modo ack/descarte, con menor verificación del camino standby.
- Cada activación incrementa la época/lease. Las escrituras del consumidor llevan token de fencing y el almacén rechaza escrituras de épocas viejas. El mismo control coordina el routing del endpoint y el ownership del consumidor para evitar split-brain (A33, A34, A44).
- Idempotencia: se distingue la recepción (mismo `event_id`) del efecto de negocio; se aplica escritura condicional/versionada por `payment_id` y se descartan versiones viejas (E15, E26, A7). Para consumidores que exigen orden estricto se usa SQS FIFO por `payment_id` solo donde aplica, recordando que el orden es regional y que DLQ lo rompe (A12, A26).
- Estado y persistencia: si se usa DynamoDB Global Tables, se evalúa consistencia fuerte multi-región frente a eventual; mientras tanto el diseño base prefiere writer único/particionado y escrituras condicionales con fencing (E25, A5, A25, A34, A36).

### Escenarios operativos

- **Normal 100/0:** productores y consumidores activos en us-east-1; réplica continua hacia us-east-2; consumidor de us-east-2 en modo sombra; probes sintéticos recorren el camino completo.
- **Canary 90/10:** 90% de eventos originados en us-east-1 y 10% en us-east-2; el 10% publica cross-region al endpoint activo en us-east-1; el home sigue en us-east-1; la réplica devuelve eventos a us-east-2 y se mide el boomerang.
- **Failover regional:** detección con health checks/safety rules; fencing de la época anterior; conmutación del endpoint a us-east-2; activación del consumidor de us-east-2 con época nueva; drenaje de eventos replicados y reintento de Outbox no confirmados; Replay de huecos/DLQ; conciliación por `payment_id`/versión y auditoría de época.
- **Failback:** solo como switchover programado, con verificación de salud, lag aceptable, fencing de la época activa, conmutación de endpoint, activación de us-east-1 y conciliación.
- **Partición de red sin fallo total:** las safety rules deben impedir dos activos; si no pueden garantizarlo en todos los casos, se degrada a un lado fenced con decisión explícita por dominio a validar en Game Day.

### Tolerancias candidatas y plan de switchovers (E33)

Las siguientes tolerancias son **candidatas a validar en PoC** (A32, A48, A49, A52), no hechos:

- Publicación cross-region desde us-east-2 al endpoint activo en us-east-1 y boomerang de réplica: **p99 ≤ 2 s y máximo ≤ 5 s**.
- ACK de replicación para dominios críticos (Pagos): **p99 ≤ 5 s** en la confirmación al negocio.
- RPO: crítico **0** para eventos aceptados con ACK de replicación; estándar **≤ 5 min p99 y máximo ≤ 15 min** (A49).
- RTO de conmutación: **≤ 30 min** con standby tibio.
- Duplicados de efecto de negocio: **0**; eventos fuera de orden descartados por versión con conciliación completa.
- Costo del boomerang y de la réplica: dentro de `Δmax` acordado con FinOps (candidato inicial **≤ 10% del costo total mensual del escenario C**); si se supera sin reducir el riesgo esperado, revisar C o simplificar E.
- Si una PoC no alcanza estos candidatos, se ajustan con negocio o se activa el disparador de revisión correspondiente; no se asumen cumplidos.

**Switchovers programados y validación del standby (A45, A46):**

- **Frecuencia**: trimestral para dominios críticos (Pagos) y semestral para no críticos; al menos un switchover exitoso por dominio antes de declarar el failover operativo.
- **Ventana**: horario de bajo tráfico, timebox máximo de 2 horas, con aprobación registrada del Head de Tecnología/on-call de Plataforma y del dueño del dominio Pagos.
- **Prechecks automatizados**: lag de réplica dentro del SLO, sin backlog de DLQ, réplica de estado al día, contratos compatibles, health checks y safety rules verificados, plan de rollback disponible.
- **Ejecución**: conmutar ownership/endpoint a us-east-2 con época nueva; inyectar eventos sintéticos aislados (namespace, flag `is_synthetic`, tablas/claves/DLQ separadas, purga y alertas separadas) y, si el dominio lo permite, una porción controlada de tráfico real; verificar que us-east-2 procesa, deduplica, concilia y respeta el RTO; registrar métricas y resultado.
- **Probes sintéticos continuos**: candidatos cada 5 minutos por el mismo endpoint, bus, replicador y consumidor standby, verificando salud, lag, latencia y dedupe sin efectos de negocio.
- **Rollback**: si falla cualquier criterio de aceptación, volver a us-east-1 con nueva época, reconciliar y abrir postmortem; no avanzar de fase con un switchover fallido sin corrección.
- **Responsables**: Plataforma/SRE ejecuta y opera; dueño de Pagos valida procesamiento, deduplicación y conciliación; Seguridad/observabilidad valida aislamiento y auditoría; Head de Tecnología aprueba ventana y presupuesto.
- **Presupuesto estimado**: 1 ingeniero-semana de preparación + 2 h de ventana + 2 h de postmortem por switchover; validar con el equipo de 5–6 seniors (A46, A47).

### Seguridad, cuentas y despliegue

- Productores y consumidores operan en cuentas AWS separadas (E24, A1): las reglas/políticas cross-account, roles IAM de mínimo privilegio y controles de acceso a buses, Archives, DLQ y almacenes de estado deben definirse por IaC y validarse en PoC.
- El cifrado en reposo/tránsito y la auditoría de accesos son requisitos de diseño a confirmar con Seguridad/Cumplimiento; no se asumen controles existentes por la sola ausencia de restricción regulatoria (A11).
- SDK/middleware e IaC (Terraform/CDK) encapsulan Outbox, endpoint lógico, Port, idempotencia y validación de esquemas (E19, R19). Cada celda/región se despliega con pipeline propio y contratos retrocompatibles; los cambios se habilitan por feature flags y no bloquean la operación actual de Pagos (E20, A9).

### Observabilidad, errores y gobernanza

- Métricas y trazas: `correlation_id`, `source_region`, `sequence_number`, `schema_version`, lag de replicación por partición, edad de la caché de ownership, duplicados/versiones descartadas, conflictos de versión, eventos en DLQ, estado de replay y resultado de cada switch (E17, E18).
- Reproceso: DLQ de publicación y de replicación, EventBridge Archives en ambas regiones, Replay version-aware y Schema Registry compartido. Game Days periódicos y switchovers programados con prechecks, aprobación humana, timebox y rollback (A46).
- Costos: el volumen actual (~8 TPS promedio) hace que el bus sea de costo moderado/bajo (E2); el costo dominante es réplica, standby tibio, observabilidad y esfuerzo de ingeniería con 5–6 seniors. Se requiere modelo de costo con precios vigentes y datos de PoC (A3, A23, A47, A48).

## Modelo de costo relativo

El objetivo es comparar las opciones por sus **factores de costo** y no por cifras inventadas. A ~700.000 eventos/día y ~8 TPS promedio (E2), con picos desconocidos (A3), el costo variable de EventBridge es moderado/bajo, pero el costo total depende de variables fijas y de esfuerzo de ingeniería/operación que deben cotizarse con FinOps y medirse en PoC (A37, A47, A48, A52).

### Variables del modelo

| Variable | Descripción | Fuente / estado |
|---|---|---|
| `N` | Eventos/día y TPS promedio; picos `P` | E2 (~700.000/día, ~8 TPS), A3 (picos abiertos) |
| `S` | Tamaño promedio/máximo del evento y retención de Outbox/Archives/DLQ (`R`) | A37 (abierto) |
| `x_repl` | Cruces cross-region por evento: Normal 1× para réplica; Canary agrega 10% de boomerang; failover/replay según uso | A48 (abierto), E2 |
| `C_bus` | Costo de publicación/entrega por evento en EventBridge | E2, precios vigentes a cotizar (A52) |
| `C_repl` | Cómputo y transferencia del replicador y de Pipes/Streams/CDC | A41, A52 |
| `C_standby` | Cómputo/almacenamiento del consumidor standby tibio/sombra y estado replicado | A31, A45, A47 |
| `C_obs` | Trazas, métricas, logs, dashboards y alertas en dos regiones y dos cuentas | A47; candidato a superar al bus base |
| `C_route` | Costo fijo de ARC/Global Endpoints/health checks o del Port propio (desarrollo + operación) | A4, A28, A29 |
| `C_storage` | Almacenamiento de Archives, Outbox retenido, DLQ y registros de idempotencia (`R` días) | E18, A37 |
| `H_eng` / `H_ops` | Horas-persona de construir y operar tres planos, runbooks, Game Days y switchovers con 5–6 seniors | E23, A2, A46 |
| `Risk_exp` | Costo esperado de falla = probabilidad × impacto por dominio (o apetito de riesgo firmado) | A18, A14, A17 |

### Expresión relativa

```text
C_total(opción) ≈ N × (C_bus + x_repl × C_repl + C_storage)
                  + C_standby + C_obs + C_route + C_replay_DLQ
                  + (H_eng + H_ops) × tarifa_hora
                  + Risk_exp
```

El modelo debe usarse con **escenarios relativos** (1× base C, réplica+standby E/D, doble publicación B) y con rangos de precio cotizados, no con valores únicos sin fuente.

### Escenarios comparados

| Opción | Costos que paga | Costos que evita / no incluye | Peso relativo esperado |
|---|---|---|---|
| **A — Status quo** | 1 región, operación actual, backups/runbooks; `Risk_exp` no cuantificado | Sin réplica, standby, control plane ni réplica cross-region | Bajo en infraestructura; alto riesgo no medido (A18) |
| **B — Dual Publish** | 2× `C_bus` por doble PutEvents, consumo pasivo/sombra en ambas regiones, Archives/ledgers duplicados, dedupe global por consumidor | Sin réplicador bus-a-bus ni switch de publicación | Alto y permanente en estado Normal; C3=2 |
| **C — Active Routing** | 1× `C_bus` activo, `C_route` (ARC o Port), standby warm, publicación cross-region del 10% en Canary, operación del switch | Sin consumo pasivo duplicado ni réplica continua del bus | Medio; riesgo de eventos varados y standby no ejercitado |
| **D — Cell/Home** | 1× publicación local por productor, réplica activo→pasivo (`N × x_repl`), standby sombra, Port de ownership, observabilidad en dos celdas | Evita doble publicación por productor; puede usar el mismo Outbox/ACK de replicación que E | Alto en ingeniería y operación (C3=2) |
| **E — Híbrido** | 1× publicación contra endpoint lógico, réplica activo→pasivo, ARC/Port, replicador, standby sombra, tres planos y switchovers; boomerang del 10% en Canary | Evita dual-write de B y publicación local obligatoria de D en el requisito vigente; base reutilizable para D | Alto en ingeniería/operación; comparte escenario D con matiz de routing |

### Qué mueve la aguja y qué no

- **No domina a este volumen**: el costo variable unitario de EventBridge por los ~8 TPS promedio (E2); los picos (`P`) sí pueden afectar dimensionamiento de réplica/backpressure y deben modelarse (A3).
- **Candidatos a dominar**: observabilidad cross-region/cuenta (`C_obs`), horas-persona de ingeniería y operación (`H_eng`, `H_ops`, Game Days/switchovers), standby tibio (`C_standby`), costo fijo de ARC/Global Endpoints o Port propio (`C_route`) y transferencia cross-region/almacenamiento (`C_repl`, `C_storage`).
- **Ahorros de E/D frente a B**: no duplican la ingesta ni el consumo pasivo en estado Normal.
- **Costo de no decidir (A)**: `Risk_exp` debe estimarse con Riesgo/Negocio (A18); si se incluye, el C3=4 de A deja de ser automático.

### Umbrales y validación

- **Cotización**: precios unitarios vigentes de EventBridge, Pipes/Streams, Archives/DLQ, transferencia cross-region, observabilidad y ARC; horas-persona por rol (A52).
- **Medición en PoC**: bytes cross-region por evento, lag, volumen de trazas/métricas y costo de standby sombra (A47, A48).
- **Umbrales de pausa/decisión**: no pasar a Fase 2 si no hay capacidad asignada para operar tres planos y Game Days; si el costo total anualizado de E/D supera a C por más de `Δmax` (a fijar con FinOps/Head) sin reducción demostrable del riesgo esperado, revisar C; si el costo del boomerang o de la réplica supera el SLO/presupuesto acordado, revisar enrutamiento/publicación o la evolución a D/Cell.
- **Responsables**: FinOps/Arquitectura para el modelo y precios; Riesgo/Negocio para `Risk_exp`; SRE/Plataforma para `H_ops` y mediciones de PoC; revisión antes de Fase 2 y al cierre de las PoCs de A28/A41/A44.

## Diagramas

Modelo C4 fuente: [`../../models/pagos-multiregion/c4.json`](../../models/pagos-multiregion/c4.json). Diagramas generados con `python3 scripts/render_c4.py --system pagos-multiregion`:

- **Contexto — sistema, equipo de plataforma y aplicaciones de Pagos:**
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.excalidraw`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.excalidraw)
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.svg`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.svg)
- **Contenedores — SDK, Outbox/CDC, endpoint global, buses us-east-1/us-east-2, replicador, Port de ownership, observabilidad y Schema Registry:**
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.excalidraw`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.excalidraw)
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.svg`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.svg)
- **Componentes — Outbox + CDC:**
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.excalidraw`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.excalidraw)
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.svg`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.svg)
- **Componentes — Port de Ownership y Época:**
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-ownership-port.excalidraw`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-ownership-port.excalidraw)
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-ownership-port.svg`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-ownership-port.svg)
- **Componentes — Replicador Activo a Pasivo:**
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-replicator.excalidraw`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-replicator.excalidraw)
  - [`../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-replicator.svg`](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-replicator.svg)

Los `.excalidraw` se abren en excalidraw.com (Open o arrastrar); los `.svg` sirven de vista previa en GitHub. No se editan a mano: se regeneran desde el modelo JSON.

## Alternativas y drawbacks

- **A — Status quo:** mínimo costo y simplicidad, pero incumple por diseño Canary 90/10 y failover sin pérdida en tránsito (E7, E8); queda como línea base y fase 0, no como objetivo.
- **B — Dual Publish:** elimina el switch de publicación y mantiene regiones calientes, pero es un dual-write no atómico que duplica ingesta/consumo 2x y traslada idempotencia de efecto/dedupe global a cada consumidor, con riesgo de estados divergentes del mismo pago.
- **C — Active Routing puro:** simple y con un único consumidor activo, pero los eventos aceptados por el bus activo pueden quedar varados y el Canary no ejercita el standby; E lo subsume agregando Outbox durable y réplica activo→pasivo.
- **D — Cell/Home-based:** objetivo futuro válido, con publicación local y ownership por dominio/clave; en el requisito vigente no se exige procesamiento local ni Active/Active literal, por lo que su delta de complejidad (publicación local, Port de ownership, despliegue por celda desde el inicio) no se justifica todavía. D puede aplicar el mismo Outbox durable/ACK de replicación que E y empatar en la matriz si suma ownership particionado por clave (sensibilidad).
- **Drawbacks de E:** complejidad de tres planos coordinados (Outbox/CDC, routing ARC/Port, replicación/fencing), RPO no cero por defecto, replicador probablemente custom, dependencia de supuestos abiertos A28/A41–A48, costo de standby y observabilidad, boomerang de Canary y necesidad de switchovers periódicos que tocan producción. La ventaja sobre C en la matriz es estrecha (3.70 vs. 3.60) y puede revertirse según la sensibilidad.

## Estrategia de adopción y migración

Sin interrumpir la operación actual de Pagos (E20, A9), con dominio piloto Pagos y gates de adopción:

1. **Fase 0 — Preparación:** acordar contratos, versionado y Schema Registry; inventariar consumidores, requisitos de orden/idempotencia y persistencia de Pagos; validar en PoC los umbrales de evento aceptado/RPO/RTO y latencia del ACK de replicación confirmados en A49/E31 (A5, A7, A26); cerrar con Seguridad/Cumplimiento el gate de controles (IAM cross-account, KMS, auditoría, retención, alcance PCI) y con Riesgo/FinOps la revisión de lock-in, plan de salida y costo esperado de caída antes de pasar a Fase 2.
2. **Fase 1 — Outbox + SDK/IaC:** implementar Outbox + CDC en Pagos en dual-run con el flujo actual; validar que no se pierden eventos y que la publishing no cambia el contrato de negocio (A40, A43). Empezar por un dominio/productor piloto.
3. **Fase 2 — Híbrido E controlado:** habilitar endpoint lógico/ARC o Port, Outbox durable con ACK definido, réplica activo→pasivo, consumidor standby en sombra, probes sintéticos y observabilidad de lag; ejecutar PoCs de A28/A41/A44 y Game Days de switchover en ventana controlada.
4. **Fase 3 — Adopción squad-by-squad:** migrar consumidores al SDK con idempotencia real y dedupe por versión, gates de adopción y feature flags; habilitar Canary 90/10 de origen; medir boomerang y costo.
5. **Fase 4 — Switchovers programados y mejora continua:** ejecutar switchovers periódicos con aprobación humana, conciliación y postmortem; ajustar SLOs, costos y runbooks.
6. **Evolución condicionada a Cell/Home:** solo si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal (E29, E30), habilitar publicación local por región y ownership particionado por clave en el Port (cada pago con home), reutilizando la base construida; validar mapa de ownership, rebalanceo, fencing por clave y headroom de capacidad (A51).

**Compatibilidad y rollback:** cada fase es reversible con feature flags y dual-run; no se cambian contratos de negocio sin Schema Registry y período de convivencia; el rollback de routing/ownership usa una nueva época y reconciliación. La coexistencia de productores no migrados se documenta explícitamente (quedan fuera de cobertura de failover hasta migrar).

**Comunicación:** este RFC es para equipos de producto (Producers y Consumers), SRE/Plataforma, Seguridad y referentes de arquitectura. Los cambios de contrato, ventanas de switchover y resultados de Game Days se comunican por los canales habituales del equipo; este documento queda en estado `review` hasta incorporar los comentarios de los referentes.

## Preguntas abiertas

- ¿Los umbrales candidatos de A49/E31 (latencia del ACK de replicación en críticos; RPO estándar ≤ 5 min p99 y máximo ≤ 15 min; RTO 15–30 min) se sostienen en las PoCs y con el apetito de riesgo del negocio? (A6)
- ¿Cuál es la persistencia real de Pagos (DynamoDB o RDS/Aurora) y el mecanismo de CDC aplicable? (A5, E14)
- ¿EventBridge Global Endpoints + Route 53 ARC cumplen en cuentas separadas con el lag, cuotas, safety rules y costos requeridos? (A28, A4)
- ¿Qué mecanismo concreto de replicación activo→pasivo se validará y qué garantías de orden/entrega ofrece? (A41)
- ¿Cómo se gobierna la autoridad y monotonicidad de `version` por `paymentId` entre regiones? (A50)
- ¿Qué dominios requieren ACK de replicación y qué consumidores exigen orden estricto/FIFO? (A7, A12, A26)
- ¿Cómo se selecciona el 10% de eventos de us-east-2 y qué tolerancia hay al boomerang de réplica? (A8, A48)
- ¿Quién es dueño del riesgo de failover y con qué frecuencia/aprobación se hacen los switchovers programados? (A18, A46)
- ¿Cuáles son los picos reales, tamaño de payload y retención correcta para dimensionar lag, backpressure y costo? (A3, A37, A38)
- ¿La consistencia fuerte multi-región de DynamoDB es requisito o alcanza writer único + versiones/fencing? (E25, A34, A36)
- ¿En qué condiciones exactas se activa la evolución a Cell/Home con ownership particionado por clave y cómo se valida su rebalanceo? (E30, A51)
- ¿Qué controles de seguridad/cumplimiento cross-account se exigen aunque no haya restricción regulatoria a replicar? (A11, A1)
- ¿El Head de Tecnología y/o el autor del enunciado confirman formalmente el alcance vigente R1/R7 (sin Active/Active literal ni procesamiento local en us-east-2) y las tolerancias/plan de switchovers candidatos? (A53, E33)

## Referencias

- ADR dueño: `05-adr.md` (ADR-0001, `accepted`).
- Defensa: `07-defense.md`.
- Brief: `00-brief.md`.
- Evidencia y supuestos: `01-evidence.md` (E1–E33, A1–A53).
- Matriz y sensibilidad: `03-tradeoff.json`.
- Challenge: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Hojas de opción: `02-options/a-status-quo.md`, `b-dual-publish.md`, `c-active-routing-global-endpoints.md`, `d-cell-home.md`, `e-hybrid.md`.
- Modelo C4: `../../models/pagos-multiregion/c4.json`; diagramas en `../../diagrams/pagos-multiregion/`.
- Trail: `trail.jsonl`.
- Fuente original: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf` (SHA-256 registrado en `00-brief.md`, E22).
