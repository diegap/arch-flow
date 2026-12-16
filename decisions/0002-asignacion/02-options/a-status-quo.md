---
option: A
title: "Status quo — operación actual 100/0 en us-east-1"
is_status_quo: true
---

# Opción A — Status quo: operación actual 100/0 en us-east-1

## Resumen

No es «no hacer nada» sino un **status quo endurecido localmente**: mantiene la operación 100/0 en us-east-1 (E5) con EventBridge y servicios serverless/distribuidos (E2), sin construir una plataforma cross-region nueva ni switch automático de publicación. us-east-2 queda como destino pasivo de recuperación manual si se decide mantenerlo. La inversión se concentra en controles locales: Outbox local, idempotencia y versionado por agregado, DLQ/Archive/Replay, Schema Registry, observabilidad, backups, runbooks y Game Days. Normal 100/0 se cumple de forma nativa; Canary 90/10 no se cumple si exige originar 10% en us-east-2 con home en us-east-1; el failover es manual y no garantiza «sin pérdida en tránsito ni corrupción» (E6, E7).

## Cómo funcionaría

- **Normal 100/0:** productores y consumidores activos en us-east-1; reglas cross-account same-region (E15). Publicación con `PutEvents` directo (A11) o, como mejora local, Outbox en la misma región. Consumidor standby de us-east-2 inactivo.
- **Canary:** sólo puede aproximarse un canary local (despliegue progresivo/feature flags) dentro de us-east-1; originar eventos en us-east-2 con home en us-east-1 exigiría el vínculo cross-region que la opción no construye (E6, E15).
- **Failover:** declaración manual, congelamiento de productores, re-despliegue desde IaC y restauración desde backups si existen copias cross-region; recuperación de DLQ/Archive sólo si sobreviven; reconciliación manual con idempotencia local. La vuelta a us-east-1 es otro procedimiento manual. RPO/RTO dependen del último backup, del runbook y de la pericia del equipo (A7, A14, A19, A21).
- **Mejoras locales:** Outbox local, dedupe/versión por `payment_id` (A4, A5), DLQ 14d/Archive 30d/replay idempotente (A14), Schema Registry backward (A15), KMS/mínimo privilegio/sin PII en metadata (A16), observabilidad y Game Days de restauración. Buses federados por cuenta (A18) pero sólo vínculos same-region.

## Costos

- **Run-rate cloud:** el menor de las opciones: una sola región activa, sin duplicar buses/consumidores ni replicación continua (E2, A13). Puede sumar standby pasivo mínimo, backups y Archive/DLQ.
- **Ingeniería y operación:** Outbox local, idempotencia, DLQ/Archive/Replay, Schema Registry, observabilidad y runbooks; toil manual de failover, revisión de DLQ y drills.
- **Costo de falla:** una caída regional puede detener Pagos y producir pérdida o duplicados durante la recuperación; si el negocio exige RPO/RTO estrictos (`A6`), ese costo domina el run-rate. Depende de la tolerancia real a fallas (A19, A21).

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación en A | Riesgo residual |
|---|---|---|---|
| Caída de us-east-1 | Interrupción de Pagos; estado/eventos inaccesibles | Backups, IaC, runbook, Game Days, standby pasivo | RTO/RPO no garantizados; probable incumplimiento de A6 |
| Pérdida de eventos en tránsito | Pagos o estados inconsistentes | Outbox local, Archive/Replay, reconciliación | Eventos fuera de Outbox/backup se pierden |
| Canary cross-region no disponible | Incumplimiento de E6 | Canary local y feature flags | E6 sin cumplir si exige tráfico real us-east-2 |
| Split-brain al recuperar us-east-1 | Doble procesamiento/corrupción | Congelamiento manual, single-active, runbook, idempotencia | Error humano; sin fencing/epoch automático |
| Duplicados/desorden | Efectos duplicados | Idempotencia, versión por agregado, DLQ/replay (A4, A5, A14) | Bugs de consumidor o eventos sin clave/versión |
| Acoplamiento a us-east-1 | Migración futura costosa | Contratos versionados, configuración por entorno | Lógica de negocio sigue conociendo región/bus |

## Capacidades y limitaciones

**Capacidades:** cumple Normal 100/0 (E5); costo actual moderado/bajo (E2); permite mejorar fiabilidad local sin migración; baja complejidad operativa; conserva us-east-2 pasivo, IaC y contratos versionados como puerta de salida.

**Limitaciones:** no cumple E6/E7 con garantías; sin Port neutral/epoch/replicación (A1, A8, A4); failover y split-brain manuales; productores/consumidores acoplados a us-east-1 (E3); observabilidad y reproceso dependen de la región activa; evolución a multi-región queda como proyecto posterior.

## Evidencia y supuestos

**Hechos:** E1-E7, E11-E15 (contexto, estados, preguntas guía y diagrama). **Supuestos existentes:** A4, A5, A6, A7, A8, A11, A13, A14, A15, A16, A17, A18. **Supuestos nuevos registrados en `01-evidence.md`:** A19 (tolerancia/SLA más laxos que A6), A20 (Canary cross-region no obligatorio o diferible), A21 (failover manual con pérdida potencial aceptable), A22 (mejoras locales suficientes y financiables), A23 (volumen/criticidad no justifican Active/Active), A24 (sin requisito de switch automático/Port/SDK cross-region; acoplamiento temporal aceptable).

## Steelman: la mejor versión a favor de la opción

1. **Proporcionalidad:** ~700.000 eventos/día y ~8 TPS con costo moderado/bajo (E2); construir replicación multi-región, doble publicación, resolución de conflictos y Port/SDK puede ser maquinaria desproporcionada para ese volumen. A concentra la inversión en fiabilidad local.
2. **Ataca fallas frecuentes sin nueva superficie:** Outbox local, idempotencia, versión por agregado, DLQ/Archive/Replay, Schema Registry y observabilidad resuelven pérdida de publicación, duplicados, desorden y mensajes venenosos sin sumar split-brain ni lag de réplica.
3. **Minimiza riesgo de migración:** no cambia el camino crítico ni obliga a migrar de golpe, alineado con E3.
4. **Preserva opcionalidad:** us-east-2 pasivo, IaC, backups y contratos versionados permiten migrar después con evidencia.
5. **Evita resolver un requisito no confirmado:** si A19/A20 se confirman, un status quo disciplinado con Game Days y reconciliación puede ser más barato y seguro que una plataforma cross-region operada por un equipo aún sin esa madurez.

## ¿Qué tendría que ser verdad para que esta opción gane?

- El compromiso real de RPO/RTO y la tolerancia a indisponibilidad son más laxos que A6 (A19); si exige RPO ≤5 min / RTO ≤15 min, A no cumple.
- Canary 90/10 cross-region no es obligatorio o admite canary local/diferible (A20).
- El failover manual con posible pérdida de eventos no cubiertos es aceptable y E7 admite reconciliación (A21).
- Las mejoras locales son suficientes y financiables sin frenar a Pagos (A22).
- Volumen y criticidad no justifican Active/Active en el horizonte (A23) y no hay requisito contractual/regulatorio de continuidad cross-region ni de switch automático/Port/SDK (A24).

## Objeciones: por qué podría ser descartada

1. **Incumple requisitos explícitos:** E6 (Canary 90/10) y E7 (failover sin pérdida/corrupción) no se garantizan; sólo hay aproximaciones locales y recuperación manual.
2. **RPO/RTO probablemente no alcanza A6:** sin replicación continua, sin Global Tables y con restauración manual, el RPO/RTO puede quedar muy por encima; Archive/DLQ en la región caída es un riesgo directo.
3. **Canary local no equivale al cross-region:** no valida latencia, routing, estado/home ni recuperación en us-east-2.
4. **Concentra riesgo en una región:** toda la operación expuesta a caída de us-east-1; sin techo de costo (A13), el impacto de un incidente puede superar el ahorro.
5. **No responde al desacoplamiento de E3:** productores/consumidores siguen conociendo la topología y la región; no hay Port/SDK/contrato de home/epoch.
6. **Split-brain y failback librados a humanos:** sin fencing automático ni epoch/replicación, un error de secuencia puede duplicar pagos o corromper estado.
7. **Deuda estratégica:** posterga trabajo obligatorio y acumula acoplamiento; un «status quo con mejoras» mal acotado puede volverse plataforma ad hoc sin gobierno.
