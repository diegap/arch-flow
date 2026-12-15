---
option: A
title: "Status quo — operación actual 100/0 en us-east-1"
is_status_quo: true
---

# Opción A — Status quo — operación actual 100/0 en us-east-1

## Resumen

La Opción A mantiene la operación actual de Pagos: productores y consumidores activos en us-east-1 (hecho E6; E1), con EventBridge y servicios serverless/distribuidos (hecho E2), cuentas AWS separadas para productores y consumidores (hecho E24; supuesto validado A1) y vínculos same-region por reglas cross-account (E21; A1). No se construye una plataforma cross-region nueva: no hay replicación multi-región de plataforma, ni switch automático de publicación, ni una nueva capa de EventBridge Global Endpoints + Route 53 ARC o Port cacheado cross-region como mecanismo de continuidad (E27; A4).

No es «no hacer nada»: admite mejoras operativas acotadas dentro de us-east-1 y para recuperación manual, como backups y restores probados, runbooks de DR, DLQs, EventBridge Archives, Replay, Schema Registry y controles de idempotencia/versionado en la aplicación (E14, E15, E18, E26). La opción conserva lo que hoy funciona en Normal 100/0, evita el costo y la complejidad de operar dos regiones y concentra al equipo de 5–6 seniors (E23; A2) en la operación y evolución de Pagos. Su límite es explícito: no cumple por sí sola el Canary 90/10 (E7) ni el failover regional sin pérdida de eventos en tránsito (E8).

## Cómo funcionaría

**Normal 100/0 (E6).** Sin cambios de topología: productores publican en el bus outbound de us-east-1, los consumidores con home en us-east-1 consumen desde el bus inbound de us-east-1 mediante reglas cross-account same-region (E21; A1). Pueden adoptarse mejoras locales: Outbox + CDC para publicar de forma confiable desde la aplicación (E14), versionado de eventos por pago (`paymentId`, `version`, `estado`) y dedupe por última versión (E15; E26; A7), DLQ, Archives, Replay y Schema Registry (E18), y metadata de trazabilidad (E17).

**Canary 90/10 (E7).** No se soporta como está definido: originar 10% de los eventos en productores de us-east-2 y procesarlos con el dominio consumidor principal en us-east-1 exige un camino cross-region que esta opción no construye (E7; E21). Como mitigación parcial puede hacerse un canary lógico dentro de us-east-1 (porcentaje de tráfico o feature flags), pero eso no valida productores ni consumidores en us-east-2 y no satisface E7.

**Failover regional (E8).** El procedimiento sería manual: detectar la degradación o caída de us-east-1, declarar incidente, restaurar el estado desde el último backup consistente en us-east-2 —si existe copia allí o se implementa como mejora acotada (A13; A19)—, redirigir productores y consumidores mediante configuración/despliegue manual, reconciliar eventos en tránsito y duplicados, operar en modo degradado y planificar el retorno. Si existe un consumidor standby modelado en us-east-2 (E21), no hay vínculo cross-region definido («a definir», E21) ni replicación continua que lo alimente. Tampoco hay switch automático de publicación ni descubrimiento dinámico de región activa: si el mecanismo de «estado de región activa / home Port cacheado» existe hoy (A4 abierto; E21), permanece apuntando a us-east-1 y su cambio sería manual. Los eventos que estén sólo en buses, colas o archives de us-east-1 al momento de la caída no están replicados y se pierden, salvo que hayan sido copiados o que el productor los retenga y reintente (E8; E16; A19).

**Continuidad y gobierno.** La opción se apoya en backups con pruebas de restore, Game Days y runbooks (E18; A13), DLQ/Replay para recuperación lógica (E18), contratos versionados y retrocompatibles (E18), idempotencia de recepción y de efecto de negocio (E15) y observabilidad dentro de la región activa (E5; E17). Nada de esto convierte la operación en multi-región.

## Costos

- **Costo recurrente actual:** el volumen es ~700.000 eventos/día, ~8 TPS promedio (hecho E2; supuesto A3), con costo moderado/bajo en EventBridge (hecho E2). No hay cifras de presupuesto ni plazo en el brief (hecho E23; supuesto A2).
- **Costos que evita:** no incorpora réplica multi-región de estado ni de mensajería, capacidad standby activa en us-east-2, transferencia de datos cross-region, Global Tables, Route 53 ARC/Global Endpoints, ni el diseño, construcción y operación de una plataforma cross-region (E25; E27).
- **Costos acotados que sí asume:** almacenamiento de backups y eventual copia cross-region, simulacros de restore y Game Days, runbooks, observabilidad, Schema Registry, Outbox + CDC local y trabajo de idempotencia/versionado (E14, E15, E18, E19). No hay montos en la evidencia; deben estimarse.
- **Costo de oportunidad:** preserva la capacidad del equipo de 5–6 seniors (E23) para la entrega de Pagos en lugar de destinarla a plataforma.
- **Costo de riesgo no evitado:** una caída prolongada de us-east-1 puede interrumpir pagos y perder eventos en tránsito; no está cuantificado y depende del apetito de riesgo (supuesto A18). No se afirma que esta opción sea «más barata» en términos totales: sólo evita costos de plataforma y traslada el riesgo a la operación.

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación en esta opción | Límite de la mitigación |
|---|---|---|---|
| Caída o degradación de us-east-1 (E8; E16) | Indisponibilidad de Pagos y pérdida potencial de eventos en tránsito y de estado desde el último backup | Backups con restore probado, copia cross-region manual si se implementa, runbooks y Game Days (E18; A13; A19) | No cumple E8 («sin pérdida de eventos en tránsito»); RPO/RTO dependen de cadencia de backup y recuperación manual |
| Canary 90/10 no realizable (E7) | Incapacidad de validar tráfico en us-east-2 y de ensayar el camino cross-region | Canary lógico dentro de us-east-1 | No cubre fallas regionales ni productores/consumidores en us-east-2 |
| Duplicados y desorden al consumir (E15; E26) | Corrupción de estado o doble efecto de negocio si no se controla | Versionado por `paymentId`, dedupe por última versión, idempotencia de recepción vs. efecto, DLQ/Replay y pruebas de concurrencia (E15; E26; A7; A20) | La opción no lo resuelve por topología; SQS FIFO ordena sólo a escala regional y la DLQ rompe el orden (A12) |
| Contratos y esquemas divergentes | Integraciones rotas entre squads (E5; E18) | Schema Registry, retrocompatibilidad, metadata (`correlation_id`, `source_region`, `sequence_number`, `schema_version`) (E17; E18) | Sin gobierno cross-region ni replication lag que observar |
| Picos o cuotas no dimensionados en us-east-1 (A3) | Degradación por capacidad | Monitoreo y ajuste de cuotas | Depende de validar A16 |
| Backups no probados | Falsa sensación de recuperabilidad; RTO/RPO peores de lo esperado | Simulacros periódicos y medición de restore | Requiere disciplina operativa sostenida (A13) |
| Migración futura bajo presión | Mayor costo y riesgo si luego se exige multi-región (E13; E20) | Mantener contratos, Port e idempotencia desacoplados de la topología para facilitar evolución (E3; E19; E20) | No entrega capacidades cross-region en el horizonte actual |
| Concentración en una región/proveedor | Exposición a falla regional o de servicio | Backups y DR manual | No elimina la dependencia de us-east-1 |

## Capacidades y limitaciones

| Dimensión | Comportamiento de la Opción A |
|---|---|
| Normal 100/0 (E6) | **Cumple.** Es el estado actual; no requiere cambios de topología. |
| Canary 90/10 (E7) | **No cumple.** Sólo permite canary lógico en us-east-1; no hay productores ni consumidores activos en us-east-2. |
| Failover regional (E8) | **No cumple** el objetivo de conmutar sin pérdida ni corrupción. Ofrece DR manual con restauración y redirección manual; no hay replicación continua ni switch automático. |
| RPO/RTO (E16; A6) | No fijados. Bajo esta opción, el RPO queda acotado por el último backup/archive consistente y el RTO por el procedimiento manual. Candidato tentativo a validar (A14): RPO de horas y RTO de horas a un día, no medido ni acordado. |
| Idempotencia y orden (E15; E26) | No son provistos por la topología; deben resolverse en la aplicación. Versionado por pago y dedupe por última versión son viables localmente (A7; A20); SQS FIFO sólo donde haga falta y con orden regional (A12). |
| Costo y simplicidad operativa | **Fortaleza.** Un solo plano operativo, tecnologías conocidas, costo actual moderado/bajo en EventBridge (E2) y sin operación dual. |
| Desacoplamiento, DX y time-to-market (E3; E19) | Mantiene el acoplamiento actual; puede mejorar con SDK/middleware/Port local sin introducir topología cross-region, pero no resuelve el «sin acoplar lógica a la topología» a nivel multi-región porque la topología multi-región no existe. |
| Observabilidad, reproceso y gobernanza (E5; E18) | Permite DLQ, Archives, Replay, Schema Registry y metadata en la región activa; no hay métricas de replication lag ni trazabilidad cross-region. |
| Evolutividad y migración (E13; E20) | Puede actuar como fase 0/base si se mantienen contratos e interfaces desacoplados; no ofrece rollout progresivo cross-region ni failover gestionado. |
| Descubrimiento de servicios (E5) | Estático respecto de us-east-1; el cambio de región en un incidente es manual. |
| Equipo (E23; A2) | Consistente con 5–6 seniors y ausencia de presupuesto/plazo numérico; evita cargar al equipo con una plataforma nueva. |

## Evidencia y supuestos

**Hechos utilizados (E#):**
- E1: se plantea operación multi-región Active/Active y Active/Standby us-east-1/us-east-2 para HA, resiliencia y Canary 90/10.
- E2: Pagos mueve ~700.000 eventos/día (~8 TPS promedio) con EventBridge y servicios serverless/distribuidos; costo moderado/bajo en EventBridge.
- E3: objetivo de plataforma y patrones cross para 100/0, 90/10 y failover sin perder eventos, sin duplicados desordenados y sin acoplar lógica de negocio a la topología.
- E4: entregable de evaluación comparativa y arquitectura objetivo ante Head de Tecnología y referentes.
- E5: cobertura exigida de trade-offs, idempotencia/orden, contratos, costos, failover con RPO/RTO, descubrimiento, observabilidad y rollout por fases.
- E6, E7, E8: definición de Normal 100/0, Canary 90/10 y failover regional sin pérdida ni corrupción de estado.
- E12: analizar modos de falla, tiempos de replicación, demoras y consistencia.
- E13: arquitectura objetivo o evolución por fases justificada por complejidad, costos, RPO y RTO.
- E14: Outbox + CDC y el problema que resuelve frente a publicar directo desde la aplicación.
- E15: idempotencia real, escrituras concurrentes, orden fuera de secuencia y versiones.
- E16: estimar RPO/RTO por enfoque y evitar pérdida/duplicación en la ventana de conmutación.
- E17: metadata de trazabilidad (`correlation_id`, `source_region`, `sequence_number`, `schema_version`).
- E18: DLQs, Archives, Replay, Game Days y Schema Registry/retrocompatibilidad.
- E19: encapsular Port, idempotencia, publicación y validación en SDK/middleware/IaC para adopción squad-by-squad.
- E20: migración progresiva sin interrumpir la operación actual de Pagos.
- E21: diagrama de referencia con buses en ambas regiones, consumidor home en us-east-1, standby en us-east-2, vínculos same-region cross-account y cross-region «a definir», y «estado de región activa / home Port cacheado».
- E23, E24: equipo de 5–6 seniors sin presupuesto/plazo numérico; cuentas AWS separadas.
- E25: evaluar persistencia; si DynamoDB, evaluar strong consistency multi-región; RPO/RTO a proponer.
- E26: no todos los consumidores requieren orden; versionado por pago y dedupe; evaluar SQS FIFO por `paymentId`.
- E27: evaluar Port/estado cacheado vs EventBridge Global Endpoints + Route 53 ARC.
- E28: sin restricción regulatoria que impida replicar entre us-east-1 y us-east-2.

**Supuestos existentes utilizados (A#):** A1 (cuentas separadas y reglas cross-account, validado), A2 (sin restricción numérica de presupuesto/plazo), A3 (~8 TPS promedio; picos no especificados), A4 (decisión de mecanismo de región activa abierta), A5 (persistencia no confirmada), A6 (RPO/RTO a validar), A7 (no todos requieren orden; versionado y dedupe, en validación), A8 (significado del 90/10 abierto), A9 (operación actual puede mantenerse durante migración, abierto), A11 (sin restricción regulatoria, validado), A12 (SQS FIFO con orden regional y rotura por DLQ, abierto).

**Supuestos nuevos registrados en `01-evidence.md` (A#):** A13 (backups, snapshots y runbooks probados), A14 (tolerancia a RPO de horas y RTO de horas a un día), A15 (Canary 90/10 diferible o canary lógico), A16 (capacidad suficiente en us-east-1), A17 (sin SLA multi-región inmediato), A18 (costo/impacto de falla menor que el de plataforma o tolerado), A19 (copia y restore cross-region manual viables), A20 (idempotencia y orden resolubles en us-east-1).

## Steelman: la mejor versión a favor de la opción

La mejor versión de la Opción A no es «no hacer nada», sino una estrategia de contención de riesgo y foco: a ~700.000 eventos/día y ~8 TPS, un solo plano operativo en us-east-1 evita duplicar buses, consumidores, estado y control plane; con 5–6 developers Senior y sin presupuesto ni plazo fijados, concentra al equipo en entregar Pagos y en endurecer lo que ya funciona (Outbox local, idempotencia, versionado, DLQs, Archives, Schema Registry, backups probados y runbooks). Es la única opción con costo incremental mínimo y sin riesgo de regresión por migración; deja contratos e interfaces desacoplados para evolucionar después. Si el apetito de riesgo acepta RPO/RTO de horas y el Canary 90/10 es diferible, A maximiza simplicidad y time-to-market con el menor costo de coordinación.

## ¿Qué tendría que ser verdad para que esta opción gane?

- El failover regional de us-east-1 puede tolerar un RPO de horas y un RTO de horas a un día, y el negocio acepta el riesgo de perder eventos en tránsito durante una caída (A14; A18). Si E8 es no negociable, esta opción no puede ganar.
- El Canary 90/10 entre regiones no es obligatorio en el horizonte evaluado o puede diferirse, y un canary lógico en us-east-1 satisface temporalmente la necesidad de despliegue progresivo (A15; E7).
- Existen o se implementan con esfuerzo acotado backups, copias cross-region y runbooks probados, y los simulacros demuestran el RPO/RTO acordado (A13; A19).
- No hay SLA contractual ni expectativa externa que exija continuidad multi-región inmediata (A17).
- La capacidad de us-east-1 alcanza para el volumen y los picos actuales y proyectados (A16; A3).
- La idempotencia, el dedupe y el orden se resuelven en la aplicación con versionado y, donde corresponda, SQS FIFO, sin exigir orden global (A7; A12; A20).
- El costo, la complejidad y el riesgo de construir y operar la plataforma cross-region superan el costo/impacto esperado de una caída regional, o el equipo de 5–6 seniors está mejor asignado a la entrega de Pagos que a plataforma (A18; E23; A2).
- El brief y los stakeholders aceptan que esta opción sea una fase 0 o una decisión transitoria de aceptación de riesgo, no la arquitectura objetivo multi-región (E13; E20).
- Se prioriza simplicidad operativa y time-to-market sobre resiliencia multi-región inmediata, y se mantienen contratos e interfaces desacoplados para poder evolucionar después (E3; E19; E20).

## Objeciones: por qué podría ser descartada

El mejor argumento contra la Opción A es que el propio encargo la contradice: se pide operación multi-región Active/Active y Active/Standby (E1), Canary 90/10 (E7) y failover regional sin pérdida de eventos en tránsito ni corrupción de estado (E8). Sin replicación cross-region ni switch automático, la opción no puede cumplir E7 ni E8 por diseño, y tampoco puede ofrecer un RPO/RTO competitivo: el RPO queda atado al último backup consistente y el RTO a un procedimiento manual (E16; A14). En un dominio de pagos, esa ventana implica riesgo de interrupción, pérdida o doble procesamiento de pagos, con impacto en clientes, negocio y confianza, aunque no exista una restricción regulatoria a replicar (A11 sólo elimina un bloqueo, no la necesidad de resiliencia).

Además, el volumen es moderado (~700.000 eventos/día, ~8 TPS promedio; E2; A3) y el brief no fija presupuesto ni plazo (E23; A2), por lo que el argumento de ahorro puede ser débil frente al costo de una caída. El equipo de 5–6 seniors podría abordar una evolución por fases (E13; E20) y encapsular Port, idempotencia y validación en SDK/middleware (E19). La Opción A tampoco evita los problemas difíciles: idempotencia, orden, gobernanza de contratos, observabilidad y DLQ/Replay siguen siendo necesarios (E15; E18; E26) y postergarlos no los elimina. Un DR manual no probado bajo tráfico real puede fallar justo cuando se necesita; sin tráfico en us-east-2 no se desarrolla experiencia operativa ni se valida la topología. Si el Head de Tecnología y los referentes de arquitectura esperan una arquitectura objetivo que responda explícitamente a cross-region, RPO/RTO y Canary (E4; E5; E12), el status quo queda como aceptación de riesgo o fase 0, no como respuesta suficiente.
