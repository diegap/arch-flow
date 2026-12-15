---
option: B
title: "Dual Publish — publicación simultánea en ambas regiones"
is_status_quo: false
---

# Opción B — Dual Publish: publicación simultánea en ambas regiones

## Resumen

Con Dual Publish no existe un interruptor de publicación: **cada productor emite cada evento con `PutEvents` a los dos buses centrales** (us-east-1 y us-east-2) en cada publicación (E9). La replicación cross-region deja de ser un vínculo entre buses (el "cross-region: a definir" del diagrama, E21) y pasa a ser una responsabilidad del plano de publicación, resuelta por la plataforma (SDK/Outbox, E19) y no por la lógica de negocio (E3). Los consumidores están desplegados en ambas regiones y reciben el 100 % del flujo; cada dominio mantiene un **estado de región activa/home** (E9, A4) que el consumidor consulta para decidir si **procesa**, **descarta registrando progreso**, **deduplica** o **procesa en sombra**. La idempotencia real por evento y por versión (`paymentId`, `version`, estado) es condición existencial, no un adorno (E15, A7).

La consecuencia central es un intercambio explícito: **se elimina la conmutación de publicación y se acorta el failover de consumo, a cambio de duplicar tráfico, cómputo pasivo y complejidad de consistencia en todos los consumidores**.

## Cómo funcionaría

### 1. Plano de publicación (productores)

- **Dos `PutEvents` por evento**: uno al bus outbound de us-east-1 y otro al bus outbound de us-east-2, en la cuenta de productores (E24, A1), preservando las reglas cross-account same-region del diagrama (E21) entre bus outbound e inbound de cada región. En Dual Publish no se necesita un enlace bus-a-bus cross-region.
- **Outbox + CDC como mecanismo recomendado de publicación** (E14): la aplicación escribe el evento en su outbox local; un publicador (EventBridge Pipes / DynamoDB Streams / proceso dedicado) lee el outbox y ejecuta las dos publicaciones con reintentos. Así la latencia cross-region no cae sobre el request del usuario y el evento sobrevive a un fallo parcial (A21).
- **Publicación "remoto primero" (refinamiento propuesto)**: dentro del outbox, publicar primero a la región remota/pasiva y luego a la local. Si la publicación local falla, el productor sigue vivo y reintenta; si la región local muere, la copia remota ya está en la región de failover. Esto convierte un fallo parcial en atraso, no en pérdida, para el evento ya aceptado en outbox (A21).
- **Identidad y orden deterministas**: `eventId` determinista y estable entre reintentos (derivado de `paymentId`+`version` o hash equivalente), más metadata `correlation_id`, `source_region`, `sequence_number`, `schema_version` (E17). Si el publicador es directo desde la aplicación (sin Outbox), el SDK debe garantizar reintento idempotente y registro de "pendiente de segunda región" (ver riesgos).
- **Sin switch**: el productor no consulta el estado de región para publicar. Publica siempre a ambas regiones en Normal, Canary y Failover (E6, E7, E8, E9).

### 2. Plano de buses

- Buses outbound/inbound por región en las cuentas correspondientes (E21, E24, A1), con reglas cross-account same-region y targets de consumo (colas, Pipes, Lambda) por región.
- **EventBridge Archives en ambas regiones** (E18): cada bus guarda su propio archivo, habilitando Replay regional posterior a una conmutación o a un incidente de publicación parcial.

### 3. Plano de consumo y estado home

- **Estado home por dominio** (E9, A4): fuente de verdad multi-región (candidatas: DynamoDB Global Table, o Route 53 ARC readiness / Parameter Store, E25, E27) consultada a través de un **Port** en el SDK (E19) con caché local y TTL. La decisión "proceso / descarto / deduplico" queda encapsulada; la lógica de negocio no conoce regiones (E3).
- **Consumidor activo**: ejecuta el efecto de negocio. La idempotencia se implementa en dos capas (E15):
  1. *Idempotencia de recepción*: registro de `eventId` ya visto (evita reintentos de entrega).
  2. *Idempotencia de efecto*: escritura condicional por `paymentId`+`version` en un almacén multi-región (p. ej. DynamoDB Global Tables con condición de versión, A5/A25), de modo que una versión vieja o duplicada no sobreescriba una nueva. El orden se resuelve por versión, no por timestamp de reloj (E15, A7).
- **Consumidor pasivo (dos modos, con trade-off explícito)**:
  - *Descarte con registro de progreso*: no ejecuta el efecto, pero anota en un ledger/watermark compartido el `eventId`/versión y el punto hasta donde vio el flujo. Al activarse la región, el consumidor puede reprocesar la ventana de conmutación desde Archive/Replay (E18) sin depender de un descarte ciego.
  - *Procesamiento en sombra*: ejecuta la lógica sin efecto de negocio (o contra un almacén sombra) y compara resultados; útil para validar consumidores y Canary (A27), con mayor costo.
  - Un *descarte simple sin registro* es más barato, pero abre la "ventana de doble descarte" descripta en riesgos.
- **Orden**: el versionado por pago resuelve el desorden para la mayoría (E26, A7). Para el subconjunto que no soporta desorden, SQS FIFO agrupado por `paymentId`, con orden sólo a escala regional y ruptura por DLQ (E26, A12); Dual Publish añade la sutileza de que cada región tiene su propia cola FIFO y los reintentos pueden reordenar la llegada entre regiones, por lo que el consumidor debe seguir descartando versiones viejas.

### 4. Comportamiento por estado operativo

| Estado | Productores | Bus us-east-1 | Bus us-east-2 | Consumo |
|---|---|---|---|---|
| **Normal 100/0** (E6) | Todos en us-east-1; cada uno publica a R1 y R2 | Recibe 100 % | Recibe 100 % | Home us-east-1 procesa; us-east-2 pasivo (descarte con progreso o sombra) |
| **Canary 90/10** (E7, A8) | 90 % originado en us-east-1, 10 % en us-east-2; ambos publican a R1 y R2 | Recibe 100 % | Recibe 100 % | Home sigue en us-east-1; us-east-2 valida ruta de productor y consumidor standby con tráfico real |
| **Failover us-east-1 caído/degradado** (E8) | Tráfico de productores conmutado a us-east-2; publican "remoto primero" a R1 (reintento en segundo plano) y local a R2 | Degradado/caído | Recibe lo de us-east-2 y lo previo | Home pasa a us-east-2; consumidores ya calientes y con eventos en cola activan efecto; ventana de conmutación cubierta por versionado/dedupe + replay (E16) |

En Failover, el estado home se invierte y los consumidores de us-east-2 pasan a activos con colas ya pobladas, lo que reduce el tiempo de activación a la propagación del estado más el TTL de caché del SDK (A22). La conmutación del tráfico de productores hacia us-east-2 (entrada/API) queda **fuera de Dual Publish** y es precondición para que el estado Failover sea operativo (E8).

### 5. Control de conmutación y fencing

- La fuente del estado home debe ser legible durante la caída de us-east-1 (A24): o bien una tabla/param store replicado multi-región, o bien ARC readiness + estado cacheado en el Port (E27, A4).
- Para evitar split-brain, cada activación incrementa un **epoch/fencing token**; el consumidor activo incluye el epoch y la escritura condicional por versión rechaza efectos obsoletos. Regla determinista de desempate (p. ej. si el estado está stale más allá de un umbral, sólo la región de failover designada se autopromueve) evita que ambas regiones se crean activas o que ninguna lo haga.

### 6. Migración por fases (E20, A9)

1. **Fase 0 — Línea base**: inventario de productores/consumidores, requisitos de orden e idempotencia actual por squad.
2. **Fase 1 — Región pasiva en sombra**: desplegar buses inbound, consumidores y estado home en us-east-2 sin efecto de negocio; verificar que la plataforma puede operar dos regiones.
3. **Fase 2 — Adopción squad-by-squad de Outbox + Dual Publish + idempotencia**, mediada por SDK/middleware/Terraform/CDK (E19). Un productor sólo pasa a dual publish cuando sus consumidores son idempotentes y versionados (gate de adopción). Los productores aún no migrados siguen en su camino actual (A9) y quedan explícitamente fuera de la cobertura de failover hasta migrar.
4. **Fase 3 — Control plane y Game Days**: activar el estado home, ensayar failover por dominio (E18), medir RPO/RTO reales (E16) y ajustar TTL/fencing.
5. **Fase 4 — Canary permanente**: 10 % de productores en us-east-2 y sombra de consumidores como práctica continua (E7).

## Costos

Factores a validar (sin cifras en la evidencia; el volumen actual es ~700.000 eventos/día y ~8 TPS, con picos no especificados, E2/A3):

- **Duplicación de ingesta**: dos `PutEvents` por evento en todo momento (Normal incluido), por lo que se duplica el volumen facturable de EventBridge respecto de publicar una vez. E2 señala costo moderado/bajo en EventBridge al volumen actual, pero el costo crece linealmente con el volumen y con el número de regiones (A23).
- **Duplicación de consumo pasivo**: invocaciones/consumo de los consumidores de la región pasiva. El descarte temprano con registro de progreso es más barato que la sombra completa; la sombra multiplica el cómputo de negocio (A23, A27). La opción asume que ese costo es una fracción del consumo activo.
- **Almacenamiento y replicación**: Archives por región (E18), tablas de dedupe/versión replicadas multi-región (A5, A25), colas FIFO por región cuando aplique (A12), y transferencia de datos cross-region de las publicaciones.
- **Cómputo de plataforma**: SDK/middleware, Terraform/CDK multi-región, publicadores de Outbox/Pipes, job de reconciliación de divergencia, control plane de estado home y Game Days periódicos (E14, E16, E18, E19). Es trabajo de plataforma centralizado, no repetido por squad.
- **Costo evitado**: no se depende de un servicio/patrón de replicación bus-a-bus ni de un switch de publicación; y si se elige ARC/Global Endpoints para el estado, su costo es acotado por la alternativa (E27, A4). La opción es compatible con sumar ARC después, de modo que no es un costo hundido.
- **Simplicidad operativa**: conceptualmente hay "una sola regla" (publicar siempre a ambas), pero operativamente hay dos de todo y un monitoreo continuo de divergencia; para un equipo de 5–6 seniors (E23, A2) es carga real centralizada en plataforma.

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación | Respaldo |
|---|---|---|---|
| **Publicación parcial**: una región acepta y la otra no | Divergencia; evento disponible sólo en una región; ambas regiones pueden ejecutar el mismo pago con estados distintos si no hay convergencia | Outbox + reintentos idempotentes; publicación "remoto primero"; monitor de divergencia que reconcilia `eventId` entre Archives/buses; dedupe global por consumidor; política de consistencia fuerte o writer único con fencing y escritura condicional; DLQ de publicación | E9, E14, E17, E18, A21 |
| **Sin atomicidad entre regiones / duplicados por diseño** | Procesamiento doble o desordenado; estados divergentes del mismo pago | Idempotencia real de recepción y de efecto; dedupe global por `eventId` y `paymentId`/`version`; escritura condicional y descarte de versiones viejas; evaluar consistencia fuerte multi-región (E25) donde el conflicto de escrituras no se pueda evitar | E3, E15, E25, A7, A25 |
| **Ventana de doble procesamiento en la conmutación** (ambas se creen activas) | Doble efecto de negocio (p. ej. doble aplicación de estado) | Fencing token/epoch en la escritura condicional; estado home de fuente única; TTL de caché acotado; regla determinista de desempate | E15, E16, A22, A24 |
| **Ventana de doble descarte** (evento que llega en el borde y ninguna región procesa) | Evento "aceptado" que nunca tiene efecto de negocio | Consumidor pasivo con ledger de progreso/watermark (no descarte ciego) + Replay desde Archive al activar; verificación de reconciliación post-failover; game day que cuente aceptados vs. efectos | E8, E16, E18, A21 |
| **Caída de la fuente de estado home** (alojada en us-east-1) | Consumidor standby no sabe si activarse | Estado home replicado multi-región o ARC readiness; fallback con estado cacheado y umbral de staleness + autopromoción determinista de la región designada | E27, A4, A24 |
| **Consumidor no idempotente o squad que no adopta bien el SDK** | Pérdida de la garantía bajo failover | Gate de adopción productor↔consumidores idempotentes; SDK/middleware obligatorio con Port e idempotencia (E19); pruebas de caos de duplicados/desorden por consumidor | E15, E19, E20, A7 |
| **FIFO / DLQ rompe orden** | Consumidores estrictos procesan fuera de orden | Usar versionado como mecanismo primario; FIFO sólo para el subconjunto que lo necesita; reproceso controlado desde DLQ por región y monitoreo; aceptar límite de orden regional | E26, A12 |
| **Fallos parciales + reintentos reordenan dentro de FIFO** | Desorden en la cola FIFO de una región | Reintentos secuenciales por pago en el publicador; consumidor descarta versiones viejas aunque lleguen desordenadas | A7, A26 |
| **Requisitos del productor y Outbox no disponibles durante caída regional** | No se aceptan eventos nuevos en la región caída | La conmutación de tráfico de productores a us-east-2 se resuelve fuera de esta opción (E8); los eventos ya aceptados en outbox están cubiertos por "remoto primero" | E8, A21, A21 |
| **Deriva de esquema/versión de consumidor entre regiones** | Comportamiento distinto entre activo y standby | Schema Registry y retrocompatibilidad compartidos (E18); despliegue orquestado; sombra compara resultados antes de promover | E18, A27 |
| **Crecimiento de volumen o de regiones** | Costo 2× (o N×) y más latencia de publicación | Medir y dimensionar (E2, A23); descarte temprano en pasivo; si aparece tercera región o volumen alto, reevaluar el patrón (ver steelman) | E2, E13, A23 |
| **Complejidad operativa con equipo acotado** | Runbooks y plataforma subdimensionados | Plataforma centralizada en SDK/Terraform; runbooks de conmutación; game days periódicos; alcance limitado a dos regiones | E18, E19, E23 |
| **Productores no migrados quedan sin cobertura durante la transición** | Expectativa de failover incumplida | Inventario y seguimiento de adopción por squad; comunicación explícita del alcance; coexistencia documentada (A9) | E20, A9 |

## Capacidades y limitaciones

- **C1 Resiliencia y RPO/RTO (peso 0.25)**: con "remoto primero" y outbox, todo evento aceptado tiene copia en us-east-2 antes de darse por confirmado, lo que habilitaría un RPO candidato de cero eventos aceptados perdidos (A21), y el RTO queda dominado por la propagación de estado y el TTL de caché (candidato ≤ 5 min, A22). La limitación es la ventana de publicación parcial y la dependencia del plano de control del estado home; ambos requieren diseño y ensayo explícitos (E16). El failover de entrada de productores no lo resuelve esta opción (E8).
- **C2 Consistencia e idempotencia (peso 0.25)**: es la opción que **fuerza** idempotencia real en todo el ecosistema porque los duplicados son la norma (E9, E15). Si el versionado y las escrituras condicionales están bien hechos, maneja duplicados y desorden de forma robusta y sin acoplarse a la topología (E3, A7). Si algún consumidor no es idempotente, la opción falla en su promesa central.
- **C3 Costo total y simplicidad operativa (peso 0.15)**: debilidad relativa: se paga duplicación de ingesta y cómputo pasivo en el estado Normal, y se opera doble infraestructura más reconciliación. La publicación es simple ("siempre a ambas"), pero el consumo y el control plane concentran complejidad. Al volumen actual (E2/A3) el impacto sería moderado y validable (A23).
- **C4 Desacoplamiento, DX y time-to-market (peso 0.15)**: el productor no conoce estados ni regiones; el consumidor sólo conoce un Port de estado y un contrato de idempotencia. Encapsulando todo en SDK/middleware/Terraform/CDK (E19) la DX por squad es alta y la adopción es squad-by-squad (E20). Costo: el SDK debe construirse, versionarse y demostrarse confiable; el acoplamiento a "dos regiones" queda dentro de la plataforma, no de las apps.
- **C5 Observabilidad, reproceso y gobernanza (peso 0.10)**: los metadatos de E17 y el Replay/Archives de E18 encajan naturalmente; Dual Publish exige métricas específicas nuevas (divergencia de publicación por `eventId`, lag de replicación de estado/dedupe, tasa de duplicados descartados, conflictos de versión, efectos por epoch). La gobernanza de contratos y el Schema Registry compartido entre regiones (E18) son necesarios para que activo y standby se comporten igual. La comparación de sombra aporta un mecanismo de validación continua poco común.
- **C6 Evolutividad y migración progresiva (peso 0.10)**: la migración puede ser incremental por squad y dominio, con sombra y game days (E20, A9). El Canary 90/10 se implementa sin cambiar el mecanismo de publicación: sólo se despliegan productores en us-east-2. Evolutividad a futuro: es compatible con incorporar ARC/Global Endpoints para el estado (E27). Limitación: el patrón escala linealmente en costo y latencia por cada región nueva; está pensado para exactamente dos regiones.

## Evidencia y supuestos

**Hechos (E#)**
- E1, E6, E7, E8, E21: operación multi-región Active/Active y Active/Standby, estados Normal/Canary/Failover y topología de referencia con cuentas separadas y vínculo cross-region a definir. E9 define esta opción.
- E2, E23, E24: volumen ~700.000 eventos/día (~8 TPS), costo moderado/bajo en EventBridge, equipo 5–6 seniors, cuentas AWS separadas.
- E3, E4, E5, E12, E13: objetivos de no pérdida/no duplicados, entregable evaluativo y temas obligatorios (pros/contras, modos de falla, RPO/RTO, fases).
- E14, E15, E16, E17, E18, E19, E20: Outbox+CDC, idempotencia real y escrituras concurrentes/versiones en DynamoDB Global Tables, estimación de RPO/RTO, metadata de trazabilidad, DLQ/Archive/Replay/Game Days/Schema Registry, SDK/Terraform/CDK, migración progresiva.
- E25, E26, E27, E28: consistencia fuerte multi-región en DynamoDB, versionado por pago y SQS FIFO, trade-off Port cacheado vs. Global Endpoints + ARC, sin restricción regulatoria.

**Supuestos existentes citados (A#)**
- A1 (validado): cuentas separadas y reglas cross-account. A2: sin presupuesto/plazo numérico. A3: ~8 TPS promedio, picos no especificados. A4 (abierto): estado home vía Port cacheado vs. ARC/Global Endpoints. A5 (abierto): persistencia DynamoDB/RDS. A6 (en validación): RPO/RTO a proponer. A7 (en validación): no todos los consumidores requieren orden; dedupe por versión. A8 (abierto): significado del 90/10. A9 (abierto): operación actual sin corte durante migración. A10 (abierto): flechas cross-region ilustrativas. A11 (validado): sin restricción regulatoria. A12 (abierto): FIFO por paymentId con orden regional y ruptura por DLQ.

**Supuestos nuevos (registrados en `01-evidence.md`):** A21 (Outbox + publicación remoto primero con `eventId` determinista y RPO candidato de cero eventos aceptados perdidos), A22 (RTO candidato ≤ 5 min), A23 (costo de duplicación 2x aceptable), A24 (estado home replicado multi-región y legible durante caída de us-east-1), A25 (idempotencia de efecto con escrituras condicionales por versión sin consistencia fuerte transaccional), A26 (orden estricto minoritario atendible con versionado o FIFO regional), A27 (procesamiento en sombra viable a costo acotado).

## Steelman: la mejor versión a favor de la opción

La mejor versión de Dual Publish elimina el switch de publicación y el punto único lógico de fallo del plano de routing: cada evento existe en ambas regiones al momento de confirmarse (con Outbox y publicación remoto primero), el consumidor de us-east-2 ya está caliente y recibe tráfico continuo, y el failover de consumo es casi inmediato sin depender de un replicador bus-a-bus ni de cambiar el enrutamiento en plena crisis. Es descentralizada —no hay un bus primario ni un componente compartido de replicación que sea cuello de botella—, el Canary 90/10 ejercita ambas regiones sin diseño adicional, y el costo 2x es acotado al volumen actual (~8 TPS, donde EventBridge es barato). Con SDK/Port e idempotencia real, ofrece el RPO candidato más fuerte (cero eventos aceptados perdidos) y un RTO de minutos, y escala por dominio sin coordinación global.

## ¿Qué tendría que ser verdad para que esta opción gane?

1. **La idempotencia real de efecto es alcanzable para los consumidores** vía versión (`paymentId`, `version`) y escrituras condicionales, y la escritura multi-región fuerte no es un bloqueante (A7, A25, E25).
2. **Todo evento aceptado puede quedar copiado en us-east-2** mediante Outbox/CDC y publicación "remoto primero", con la latencia cross-region absorbida fuera del request del usuario (A21, A21).
3. **El estado home puede sobrevivir a la caída de us-east-1** y propagarse dentro del RTO, con un esquema de fencing que elimine el double-effect y el doble descarte (A22, A24).
4. **El costo de la duplicación permanente (ingesta 2×, consumidor pasivo, almacenamiento replicado) es aceptable** al volumen actual y al crecimiento previsto (A3, A23, A27).
5. **Sólo una minoría de consumidores exige orden estricto** y puede atenderse con versionado o FIFO regional asumiendo sus límites (A7, A12, A26).
6. **El equipo de 5–6 seniors puede construir y sostener el SDK/plataforma**, y las squads adoptan Outbox + idempotencia con el gate correspondiente sin frenar la migración (E19, E20, E23).
7. **El horizonte es de dos regiones** y el volumen no crece órdenes de magnitud.
8. **La evaluación valora fuertemente RPO y resiliencia de consumo** (C1+C2 = 0.50), **y tolera duplicación de costo y más piezas operativas** con peso menor en C3 (0.15), **valorando el desacoplamiento vía SDK y el Canary/sombra continuo** en C4 y C5.

## Objeciones: por qué podría ser descartada

El mejor argumento contra Dual Publish es que **es un dual-write clásico**: dos escrituras no atómicas a sistemas independientes, sin transacción ni orden global, con fallos parciales garantizados por diseño. En concreto, **un bus puede aceptar el evento y el otro no**; las regiones pueden divergir y, si ambas se consideran activas o no hay convergencia, **ambas pueden ejecutar el mismo pago con estados distintos**. Evitarlo exige **dedupe global e idempotencia de efecto en cada consumidor** y una política de consistencia/conflicto: consistencia fuerte multi-región donde aplique, o un único writer por pago con fencing y escrituras condicionales. La opción responde quitando el switch de publicación, pero traslada toda la complejidad a la consistencia: exige que **cada consumidor** tenga idempotencia real de efecto, versionado, escritura condicional y una fuente de estado home confiable. Un solo consumidor no idempotente, o un SDK con una fisura, convierte "sin duplicados desordenados" en una ilusión. Para una escuadra de 5–6 seniors (E23) con decenas de consumidores, garantizar eso en cada squad es un riesgo de gobernanza y de time-to-market mayor que resolver la replicación una sola vez en el plano de buses.

En segundo lugar, **se paga el peor caso todo el tiempo**: en Normal se duplica el 100 % de la ingesta, se mantienen consumidores pasivos invocándose todo el día y se almacenan Archives y ledgers en dos regiones, para un failover que ocurre poco. Si el volumen crece o se agrega una tercera región, el costo y la latencia de publicación crecen linealmente (N copias por evento) y el patrón se vuelve más frágil, mientras que una solución que replique el flujo centralizadamente escala sin tocar a cada productor.

Tercero, **el orden estricto y el FIFO no quedan resueltos de forma limpia**: con dual publish, cada región tiene su propia cola FIFO, los reintentos pueden reordenar la llegada entre regiones y el paso a DLQ rompe el orden (A12). Los consumidores que dependen de orden estricto igual necesitan reconciliación, y la promesa de "el orden es regional" puede ser insuficiente en una conmutación.

Cuarto, **las ventanas de la conmutación son sutiles**: sin un ledger de progreso y un epoch bien diseñados, el borde del flip produce doble efecto o doble descarte; la fuente de estado home puede caer justo con us-east-1. En cambio, un patrón que replique los eventos desde un único origen hacia la región standby concentra el problema cross-region en infraestructura compartida, deja a las squads publicar una sola vez y hace que el RPO/RTO dependan de un puñado de componentes gobernados por plataforma, no de la disciplina de cada consumidor. Es razonable descartar Dual Publish si se prioriza **costo en el estado Normal, escala a más regiones y reducción de la carga de idempotencia distribuida**, aceptando a cambio una conmutación de publicación (con su demora y su gestión de lag) que aquí se quiso evitar.
