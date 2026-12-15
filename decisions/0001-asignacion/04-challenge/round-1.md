# Ronda de challenge 1 — dossier 0001

> Generado por el subagente `challenger` en contexto fresco y read-only a partir de `00-brief.md`, `01-evidence.md`, `02-options/` y `03-tradeoff.json` (revisión 2026-12-15). El informe se conserva sin suavizar; las respuestas del autor se agregan al final.

## Alcance revisado

Revisé completos, en su versión vigente al 2026-12-15:

- `decisions/0001-asignacion/00-brief.md` (brief confirmado el 2026-12-14; `brief_confirmed` en `trail.jsonl` línea 4).
- `decisions/0001-asignacion/01-evidence.md` (E1–E28, A1–A48).
- `decisions/0001-asignacion/03-tradeoff.json` (criterios C1–C6 con pesos confirmados el 2026-12-14 vía `frame_confirmed`, línea 7 del trail: C1 0.25, C2 0.25, C3 0.15, C4 0.15, C5 0.10, C6 0.10; `options: []`, `scores: {}`, `sensitivity: []`).
- Las cinco hojas de opción en `02-options/`: `a-status-quo.md` (A), `b-dual-publish.md` (B), `c-active-routing-global-endpoints.md` (C), `d-cell-home.md` (D), `e-hybrid.md` (E).
- `templates/challenge-round.md` y `AGENTS.md` para estructura y reglas del flujo.

Observaciones de alcance que condicionan todo lo que sigue:

1. **La matriz no tiene opciones ni puntajes todavía.** Este informe ataca criterios, pesos y los supuestos que harían frágil cada puntaje; no hay puntaje existente que refutar.
2. **Colisión de letras entre el brief y las hojas.** El brief llama «Opción A» a Dual Publish (R9), «Opción B» a Active Routing (R10) y «Opción C» a Cell/Home (R11); las hojas renumeran A=status quo, B=Dual Publish, C=Active Routing, D=Cell/Home, E=Híbrido. Cualquier referencia cruzada a R9–R11 es ambigua y va a inducir errores en el ADR y en el RFC. Debe fijarse una convención (p. ej. citar siempre «Opción B (hoja) = Dual Publish = Opción A de la fuente») antes de puntuar.
3. **La Opción E no tiene origen independiente.** El trail (línea 10) muestra que E la escribió el agente principal después de la revisión humana, no un `option-explorer` con lente separada. E estructuralmente hereda y combina C y D y responde a observaciones del revisor; su diversidad es menor y su encuadre puede estar sesgado hacia «una opción que corrige lo que el revisor señaló».
4. **Los supuestos A13–A48 fueron creados por las propias hojas de opción**, no por evidencia externa. Esto importa para el puntaje (ver sección 6).
5. No hay evidencia externa técnica en E1–E28: todo proviene del PDF fuente o de respuestas de la persona. Ninguna afirmación sobre comportamiento, cuotas, precios o semántica de DynamoDB Global Tables, EventBridge Global Endpoints, Route 53 ARC, EventBridge Pipes o SQS FIFO tiene fuente verificable más allá de un supuesto `abierto`.

## Supuestos atacados

### S-01 — Ambigüedad de «evento aceptado» y «sin pérdida de eventos en tránsito» (A21, A30, A35, A42; E8, R8)

- **Supuesto implícito:** cada hoja mide el RPO contra un «evento aceptado» distinto: B lo cuenta como evento confirmado en Outbox tras publicación «remoto primero» (A21), C/E como evento en Outbox durable o aceptado por el bus (A30, A42), D como evento en Outbox local hasta que se replica (A35), A como último backup (A14). Nadie define quién emite el ACK al usuario ni qué significa «en tránsito».
- **Si es falso que la definición sea uniforme:** los RPO/RTO de las cinco opciones no son comparables y C1 (peso 0.25) se puntúa con varas distintas. Si «en tránsito» incluye «aceptado por el bus y aún no consumido», C, D y E incumplen E8 salvo con confirmación de replicación (A42), y B solo lo cumple si acepta acoplar la confirmación del pago a la escritura remota — lo que contradice «latencia cross-region absorbida fuera del request» (A21, hoja B, línea 20). Si «en tránsito» es solo el tramo productor→bus, todas las opciones con Outbox lo cumplen y la diferencia de C1 se achica.
- **Cómo se detecta:** al escribir los scores de C1 aparecen frases como «RPO 0 para aceptados» (B) junto a «RPO ≤ 5 min» (D, E) y «RPO horas» (A) sin una definición común; y B usa a la vez «remoto primero» y «confirmación rápida fuera del request» (A21 + hoja B §Costos).
- **Qué lo validaría:** una definición de negocio de «evento aceptado» (¿respuesta 2xx al pagador? ¿commit del Outbox? ¿ACK del bus? ¿ACK de consumo?) y de «en tránsito», fijada antes de puntuar C1.

### S-02 — «Remoto primero» da RPO 0 en Dual Publish (A21, A22; Opción B)

- **Supuesto:** que todo evento aceptado queda copiado en us-east-2 porque se publica primero a la región remota (hoja B, línea 21).
- **Si es falso:** existe una ventana entre el commit del dominio/Outbox en us-east-1 y el éxito del `PutEvents` remoto. Si us-east-1 se pierde en esa ventana, el evento está solo en el Outbox local; si el Outbox local no está replicado, se pierde. Para cerrarla hay que (a) confirmar el pago solo después del ACK remoto —lo que pone a us-east-2 en el camino crítico de la publicación normal y contradice el supuesto de latencia fuera del request— o (b) replicar el Outbox de forma asíncrona, con el mismo lag y el mismo hueco que se critica a D y E (A35, A42, A43). Además, con «remoto primero», una caída parcial de us-east-2 en estado Normal 100/0 agrega timeouts/reintentos al camino de todos los productores de us-east-1: B acopla la salud de la región pasiva al estado Normal.
- **Cómo se detecta:** B declara a la vez RPO 0 (A21) y RTO ≤ 5 min dominado por TTL de caché (A22), y en Riesgos admite «publicación parcial» como fallo garantizado por diseño. Ambas cosas no pueden ser «RPO 0 sin excepciones».
- **Qué lo validaría:** PoC de caída de us-east-1 en cada punto del ciclo (antes del commit, entre commit y put remoto, entre put remoto y put local, antes del consumo) midiendo eventos aceptados vs. presentes en us-east-2, con la definición de S-01.

### S-03 — Idempotencia de efecto multi-región con escrituras condicionales (A25, A34; R15, R23)

- **Supuesto:** que una condición por `paymentId`+`version` en un almacén multi-región (p. ej. DynamoDB Global Tables) evita que una versión vieja sobrescriba una nueva (hoja B, líneas 35 y 81; A25) sin consistencia fuerte multi-región.
- **Si es falso:** en réplica asíncrona/eventual, una escritura condicional en una región se evalúa contra la vista local; dos regiones pueden aceptar condiciones concurrentes y la resolución de conflicto del almacén decide. Entonces B pierde su promesa central de C2 y C/D/E quedan expuestas a conflictos en la ventana de Canary/failover (que D reconoce en línea 46, pero B y E lo dan por resuelto con fencing). No hay E# que documente la semántica de escritura condicional entre regiones ni el comportamiento de conflicto de Global Tables; A34 dice explícitamente «la consistencia fuerte multi-región no se asume».
- **Cómo se detecta:** un score de C2 ≥ 4 para B o E apoyado en A25 sin PoC; la ausencia de evidencia externa sobre R23.
- **Qué lo validaría:** PoC con dos escritores concurrentes sobre el mismo `paymentId` en ambas regiones, con y sin escritura condicional, y evidencia documental fechada del modo de consistencia y resolución de conflictos de Global Tables (y de si «strong consistency multi-region» cumple R23 con qué latencia y costo).

### S-04 — La «minoría» de consumidores que exige orden estricto (A7, A12, A26; R21–R22)

- **Supuesto:** que solo un subconjunto minoritario y conocido de consumidores necesita orden estricto y que el versionado por `paymentId` cubre al resto (A7 en_validación, A26 abierto). No existe inventario de consumidores en el dossier.
- **Si es falso:** si muchos consumidores necesitan todas las transiciones en orden o tienen efectos laterales no idempotentes, B, C, D y E dependen de SQS FIFO por `paymentId` en cada región activa, con orden solo regional, ruptura por DLQ y un desorden estructural en el failover/replay; C2 cae para todas las opciones por igual y el costo de C3 sube. También cae el argumento «el versionado resuelve la mayoría» que sostiene la simplicidad de todas las hojas.
- **Cómo se detecta:** las hojas usan A26 con redacciones distintas (A26 «abierto» en 01-evidence; hoja D lo lista también como supuesto nuevo, línea 185), señal de que no hay dato duro.
- **Qué lo validaría:** inventario por dominio de consumidores con requisito de orden (todas las transiciones vs. solo último estado), estado actual de idempotencia y existencia de efectos externos no idempotentes.

### S-05 — Disponibilidad, comportamiento y costo de EventBridge Global Endpoints + ARC (A4, A28, A33, A44; R10, R24; Opciones C y E)

- **Supuesto:** que Global Endpoints + ARC enrutan publicación y eventos entre cuentas separadas, replican hacia la región secundaria con lag/costo compatibles, impiden dos activos con safety rules y pueden gobernar el fencing de consumidores (A28, A33, A44).
- **Si es falso:** la variante C2 de C y el «default» de E (hoja E, línea 35) pierden su principal argumento de C3 (menos código propio) y de C1 (replica de eventos); E queda con un replicador custom (A41) más un routing que hay que construir, empeorando C3 y C6. La hoja E ya admite que ARC «no resuelve por sí solo el fencing del consumidor ni la propiedad del dominio» (línea 35), lo que reduce la ventaja frente al Port propio.
- **Cómo se detecta:** ningún E# documenta comportamiento, límites, cuotas ni precio de Global Endpoints/ARC; A28 es «abierto» y su validación es una PoC pendiente. La hoja C mezcla dos variantes (C1 Port, C2 ARC) sin fijar cuál se puntúa.
- **Qué lo validaría:** PoC en cuentas sandbox separadas (como pide A28) o documentación AWS fechada y con cita, más una estimación de costo fijo de ARC y health checks.

### S-06 — Rol del Port/Switch cacheado propio y consistencia de su estado en fallo regional (A4, A24, A29, A39; R24)

- **Supuesto:** que un Port propio con época monotónica, TTL corto, invalidación y escritura condicional evita split-brain y productores desactualizados (A29), y que su fuente de verdad sobrevive la caída de us-east-1 (A24).
- **Si es falso:** «cero split-brain» pasa a «split-brain mitigado por runbook»; el fencing del consumidor (D, E) y el routing (B, C) dependen de un estado que puede estar stale justo en la conmutación. Para un dominio de pagos, un doble efecto por split-brain tiene impacto financiero directo. Ninguna hoja cuantifica la probabilidad ni el costo de un split-brain; todas lo tratan como un riesgo mitigable.
- **Cómo se detecta:** dependencia en A39 (abierto) en cinco opciones; ausencia de un protocolo concreto de promoción y de qué autoridad incrementa la época.
- **Qué lo validaría:** diseño explícito del protocolo de época/promoción y prueba de caos con partición de red, doble activación inducida y fallo del plano de control.

### S-07 — Apoyo del negocio al riesgo del status quo (A13, A14, A17, A18, A19; Opción A)

- **Supuesto:** que existe tolerancia a RPO de horas y RTO de horas a un día, backups/restores probados, capacidad en us-east-1, y que el impacto esperado de una caída regional es menor que el costo de la plataforma (A14, A18).
- **Si es falso:** A no solo incumple E7/E8 por diseño (hecho), sino que también cae a 1 en C1 y pierde el argumento de «aceptación de riesgo informada»; si la caída de us-east-1 es catastrófica para Pagos, la comparación de costo de todas las opciones cambia. Al revés: si A14/A18 se confirman, la brecha de costo entre A y las demás crece y C3 debe reflejarlo con un modelo de costo real, no cualitativo.
- **Cómo se detecta:** los cinco supuestos son «abiertos» y ninguno tiene dueño con firma; la hoja A los lista bajo «¿Qué tendría que ser verdad…» pero no hay evidencia de que el negocio los haya dicho.
- **Qué lo validaría:** acuerdo escrito de RPO/RTO del status quo, inventario de backups, matriz de recuperación y un simulacro de restore cronometrado.

### S-08 — Picos, tamaño de payload y retención (A3, A16, A37, A38; R2)

- **Supuesto:** que ~8 TPS promedio describen la operación y que los picos no cambian el diseño (A3), que us-east-1 alcanza (A16) y que payload/retención permiten replicar a costo aceptable (A37).
- **Si es falso:** 700.000 eventos/día son ~8,1 TPS promedio, pero un pico concentrado de Pagos (p. ej. cierre de mes, reintentos masivos, replay tras failover) puede multiplicar el TPS. En todos los diseños, el lag de replicación, el backpressure y la capacidad del replicador/standby se dimensionan por pico, no por promedio (A38, A48). Un pico alto convierte RPO ≤ 5 min (A35, A42) en un valor no sostenible y encarece el standby tibio.
- **Cómo se detecta:** afirmaciones como «los picos no cambian el diseño porque el volumen es moderado» (A3) sin métrica; ninguna hoja modela un pico concreto.
- **Qué lo validaría:** distribución horaria y p99/pico de EventBridge y consumidores de Pagos, tamaño promedio/máximo de evento y retención requerida por dominio.

### S-09 — Semántica del Canary 90/10 y alcance de Active/Active (A8, A15; R1, R7)

- **Supuesto:** que el 90/10 se refiere a eventos originados y que el consumidor principal sigue con home en us-east-1 (A8), y que el escenario Canary es diferible o sustituible por canary lógico (A15, solo en hoja A).
- **Si es falso:** si el 90/10 exige además validar procesamiento real en us-east-2 o si «Active/Active» de R1 es un requisito literal, entonces C (single-active) y E quedan expuestas a incumplimiento explícito; A falla múltiples requisitos; B y D cumplen mejor «procesar en ambas regiones» (B siempre, D solo tras promoción). La hoja C admite el punto (líneas 123 y 180) y la E también (línea 224).
- **Cómo se detecta:** las cinco hojas interpretan 90/10 de formas ligeramente distintas y ninguna resuelve qué debe demostrar el Canary (¿camino de publicación?, ¿consumo standby?, ¿capacidad en us-east-2?).
- **Qué lo validaría:** confirmación del autor del enunciado o del Head de Tecnología sobre qué debe ejercitarse en Canary y si «Active/Active» es intencional.

## Premortem: cómo podría fallar la decisión

1. **Doble efecto de pago por split-brain en la conmutación** (aplica a B, C, D, E).
   - Causa: caché de estado home/ownership stale o safety rule mal configurada; consumidor viejo sigue escribiendo mientras el nuevo se activa con época nueva; la escritura condicional no cruza regiones de forma consistente (S-03).
   - Señal temprana: logs de dos épocas activas, escrituras rechazadas por fencing, dos escrituras de negocio para el mismo `paymentId` en un período corto, alertas de conciliación.
   - Impacto: débito, captura o notificación aplicada dos veces; corrección financiera manual; pérdida de confianza; incidente regulatorio/auditoría.

2. **Hueco de eventos aceptados no replicados en la caída de us-east-1** (aplica a C, D, E; a B si S-02 es falsa).
   - Causa: caída regional abrupta dentro de la ventana de lag de replicación (A35, A42) o con el Outbox local no replicado (A30).
   - Señal temprana: lag de replicación por encima del SLO, backlog de no replicados creciente, alertas de antigüedad de Outbox.
   - Impacto: pagos aceptados que nunca se consumen; reconciliación posterior imposible si la región no vuelve; incumplimiento directo de E8 en la lectura estricta.

3. **«Boomerang» de Canary degrada el camino normal** (C, E).
   - Causa: 10% de eventos originados en us-east-2 cruzan a us-east-1 y vuelven replicados a us-east-2 (A48); reintentos del Outbox duplican cruces.
   - Señal temprana: p99 de latencia de publicación desde us-east-2, bytes cross-region por evento, lag de réplica en horas de Canary, reintentos encolados.
   - Impacto: RPO real mayor al candidato, sobrecosto variable, presión para desactivar el Canary y quedarse sin validación.

4. **El Standby no procesa nunca y falla el día del failover** (C, D, E; parcialmente B).
   - Causa: el Canary 90/10 no ejercita al consumidor de us-east-2 (las hojas C, D, E lo admiten); diferencias de permisos/IaC, estado atrasado o lógica no probada.
   - Señal temprana: switchovers programados que fallan o se posponen, divergencias en sombra, probes sintéticos sin conciliación.
   - Impacto: el RTO prometido (A22, A31, A35, A42) se incumple en el primer failover real; incidente en el peor momento.

5. **Un consumidor o un squad no adopta el SDK/idempotencia y rompe la promesa global** (B sobre todo; también C, D, E por el Port).
   - Causa: gate de adopción débil, publicación/consumo por fuera del SDK, efecto externo no idempotente en un consumidor crítico.
   - Señal temprana: consumidores que no pasan pruebas de contrato, duplicados originados en un dominio, excepciones en el middleware.
   - Impacto: «sin duplicados» deja de ser garantía de plataforma y pasa a depender de disciplina de cada squad; retraso del rollout.

6. **Costo de operación e ingeniería consume al equipo de 5–6 seniors y erosiona el time-to-market** (todas menos A).
   - Causa: tres planos a construir y operar (Outbox/CDC, routing/ARC, replicación/fencing) más observabilidad en dos cuentas y dos regiones; ARC o Port propio; game days recurrentes.
   - Señal temprana: ninguna squad migrada al cierre de la fase 2; backlog de Pagos empujado; incidentes operativos por cambios de plataforma; costo de observabilidad comparable al del bus (hoja E, línea 93).
   - Impacto: la plataforma queda a medias —con dos regiones que nadie opera bien— y además se retrasa el roadmap de Pagos.

7. **Falsa tranquilidad del DR del status quo** (A).
   - Causa: backups nunca restaurados, copia cross-region manual no probada, runbook desactualizado (A13, A19).
   - Señal temprana: simulacro de restore que excede el RTO o falla; antigüedad del último ejercicio.
   - Impacto: caída prolongada de Pagos con RPO de horas y pérdida de eventos en tránsito; el «riesgo aceptado» resultó ser «riesgo no medido».

8. **Colisión de versiones por productores en dos regiones** (B, C, D, E).
   - Causa: en Canary o failover dos productores/regiones emiten cambios de estado del mismo `paymentId` y ambos asignan la misma `version` (o versiones no monotónicas); el consumidor descarta una transición legítima por «versión vieja».
   - Señal temprana: colisiones de versión detectadas, pagos detenidos en un estado intermedio, alertas de saltos de versión.
   - Impacto: corrupción lógica de estado de pago que el dedupe no detecta porque confía en la versión (A7 da por supuesta la monotonicidad por `paymentId` sin validar quién la garantiza entre regiones).

## Evidencia faltante o débil

1. **Cero evidencia técnica externa (bloqueante para C1, C2 y C3).** E1–E28 son PDF o respuestas de la persona. Las afirmaciones determinantes de varias opciones no tienen fuente ni fecha:
   - Comportamiento de EventBridge Global Endpoints + Route 53 ARC con cuentas separadas, replicación de eventos, cuotas y costos (A28, A4, E27): solo supuesto abierto.
   - Semántica de DynamoDB Global Tables: resolución de conflictos, escrituras condicionales entre regiones, latencia/costo de consistencia fuerte multi-región (A5, A25, A34, R23): sin fuente.
   - Mecanismo de replicación bus a bus activo→pasivo (A41; hoja E, línea 40 admite que «el dossier no afirma replicación nativa de buses entre regiones»).
   - Límites de SQS FIFO por `MessageGroupId` y ruptura de orden por DLQ (A12): tratado como hecho en las hojas pero registrado como supuesto abierto.
   - Precios/cuotas de EventBridge, Pipes, Archives, observabilidad cross-account: sin dato.
   - Hace falta: referencias documentales fechadas o evidencia de PoC para cada punto, antes de puntuar C1/C2/C3.

2. **No hay modelo de costo cuantitativo.** E2 solo dice «costo moderado/bajo»; sin tamaño de evento, retención, horas de standby, costo de ARC ni de observabilidad. C3 pesa 0.15 y no es puntuable con evidencia; cualquier score de C3 será opinión. A23, A37, A47 y A48 reconocen el hueco pero no lo cierran. Hace falta un modelo con supuestos explícitos y sensibilidad, aunque sea relativo (p. ej. 1x vs 2x vs réplica).

3. **No hay inventario de consumidores ni de requisitos de orden/idempotencia** (A7, A26, A40). C2 y C4 dependen de esto; sin él, el argumento «la minoría se maneja con versionado/FIFO» de todas las hojas es no verificado.

4. **No hay perfil de tráfico ni tamaño de payload** (A3, A16, A37, A38). ~8 TPS promedio es insuficiente para dimensionar lag, backpressure y standby.

5. **No hay objetivo común de RPO/RTO ni definición de «aceptado»** (S-01, S-07). Las hojas proponen candidatos divergentes —RTO ≤ 5 min (A22), 15–30 min (A31), ≤ 60 min (A35), horas a un día (A14); RPO 0 para aceptados (A21), ≤ 5 min (A35, A42), ≤ 30 s (hoja C línea 15), horas (A14)— y cada una se autoasigna el suyo. Esa es la debilidad más grave para C1: la matriz estaría comparando promesas distintas, no desempeño contra un mismo requisito.

6. **Contradicciones entre hojas y supuestos:**
   - A21/A22 se definen como específicos de B en la hoja B, pero hojas C y E los citan como base compartida; A26 aparece como supuesto existente y también como «supuesto nuevo registrado» en la hoja D (línea 185).
   - La hoja B escribe «A21, A21» duplicado (líneas 88 y 124) y «RPO 0» apoyado en A21 mientras la hoja C describe RPO acotado para eventos aceptados por el bus; no hay reconciliación.
   - La hoja E mezcla dos modos (sombra vs. ack/descarte) y tres niveles de confirmación (ACK bus / ACK réplica / ACK consumidor) sin fijar cuál es el objeto puntuable.
   - La hoja C no elige variante (C1 Port vs. C2 ARC) y deja que el Port oculte el backend (línea 42): la opción es en realidad dos opciones con costos y riesgos distintos.
   - La hoja A incluye mejoras (Outbox, versionado, DLQ, Schema Registry) que también están en las demás; si A se puntúa como «status quo puro» y las otras con sus mejoras, hay doble estándar. Debe quedar explícito si A se puntúa con las mismas mejoras habilitadas o no.

7. **Fuente de las respuestas humanas (E23–E28):** son válidas como evidencia de decisión, pero no hay acta ni confirmación escrita; para un ADR defendible conviene registrar la pregunta/respuesta enlazada.

8. **Ambigüedad del diagrama (A10) y de las flechas cross-region** sigue abierta, y la lectura de que el hexágono es «estado global» es interpretación (brief, sección «Lectura del diagrama»), no transcripción. La opción C y E heredan esa interpretación.

## Contraargumentos por opción

**Opción A — Status quo (hoja `a-status-quo.md`)**
El mejor argumento contra A: incumple el encargo por diseño, no por falta de presupuesto. R1/E1 pide operación multi-región Active/Active y Active/Standby; E7/R7 fija Canary 90/10 entre regiones; E8/R8 exige failover sin pérdida de eventos en tránsito. A no puede cumplir E7 ni E8 sin construir el camino cross-region que explícitamente no construye, y el «canary lógico en us-east-1» no valida ni productores ni consumidores en us-east-2 (hoja A, línea 19). Además, su defensa de costo se apoya en supuestos no medidos (A13, A14, A17, A18, A19 confirmados por nadie): «aceptación de riesgo» sin dueño firmante no es decisión de arquitectura, es omisión. La opción tampoco evita el trabajo difícil: idempotencia, versionado, DLQ, gobernanza y observabilidad siguen siendo obligatorios si mañana se migra, y hacerlos ahora sin multi-región deja la mitad de los requisitos abiertos. Deriva a medio plazo: cada mes en A hace más caro el salto, porque crecen los consumidores no idempotentes y los contratos sin metadata de trazabilidad cross-region.

**Opción B — Dual Publish (hoja `b-dual-publish.md`)**
El mejor argumento contra B: es un dual-write clásico sin atomicidad entre regiones, y su ventaja de C1 («RPO 0») depende de un truco contable —el «remoto primero»— que o bien mete latencia y disponibilidad cross-region en el camino normal (si us-east-2 falla en estado Normal, los productores de us-east-1 reintentan contra una región caída), o bien deja una ventana de pérdida entre el commit del Outbox y el `PutEvents` remoto, igual que D/E, pero con más carga (2× ingesta, consumidor pasivo todo el día) en C3. Traslada toda la corrección de C2 al último eslabón: exige que **cada** consumidor tenga idempotencia de efecto, versionado, escritura condicional y dedupe global. Un solo consumidor o un SDK con una fisura convierte «sin duplicados desordenados» en ilusión, y no hay inventario que diga cuántos consumidores son (S-04). Con 5–6 seniors y decenas de consumidores potenciales, gobernar idempotencia squad por squad es más riesgo de ejecución que resolver la replicación una vez en plataforma. Además, B «paga el peor caso todo el tiempo»: duplica costo y tráfico en Normal para un failover que ocurre rara vez, y escala linealmente en costo/latencia con cada región o producto nuevo (hoja B, línea 136). Los FIFO por región agregan desorden estructural que el versionado debe volver a tapar (A12, línea 138).

**Opción C — Active Routing / Global Endpoints (hoja `c-active-routing-global-endpoints.md`)**
El mejor argumento contra C: traslada el punto único lógico de fallo de la región a la capa de routing y al momento de la conmutación; no lo elimina. El switch no recupera los eventos ya aceptados que quedaron varados en el bus activo (línea 182), la ventana de caché/split-brain existe y la variante Port propio es un plano de control distribuido hecho a medida (caché, invalidación, épocas, fencing, SDK, pruebas de split-brain) que consume exactamente el tiempo-to-market que prometía ahorrar (línea 184). La variante ARC terceriza parte, pero agrega dependencia de un servicio cuyos límites cross-account, behavior de replicación y costo no están validados (A28). El Canary 90/10 no ejercita al consumidor standby de us-east-2, así que la HA puede quedar «en el papel» si no se hacen game days frecuentes (línea 180). C es, además, una sola opción nominalmente pero dos diseños distintos (Port vs. ARC) con perfiles de costo y riesgo diferentes: puntuarla como una sola oculta el peor de sus casos o premia el mejor, según conveniencia. Y si R1/E1 exige Active/Active literal, C es single-active y no lo cumple.

**Opción D — Cell / Home-based (hoja `d-cell-home.md`)**
El mejor argumento contra D: debilita la garantía de no pérdida que el enunciado pone como objetivo central. Por construcción, la replicación es asíncrona y asume el lag: un evento aceptado en us-east-1 que no llegó a replicarse se pierde si la región se destruye (línea 69 y 207), lo que choca con E8/R8 en su lectura literal. El Outbox local solo ayuda si la región sobrevive; no es seguro contra destrucción regional (línea 207). Además, D no resuelve escrituras concurrentes —lo admite (línea 46, A36)— y la celda standby quema capacidad sin procesar negocio en Normal, o crece el RTO si se enfría (línea 211). La recuperación exige republicación idempotente y fencing, y el Canary no prueba la celda que después debe asumir el failover (línea 215). Su ventaja de Canary natural se paga con un RPO candidato más débil (A35: p95 ≤ 5 min, RTO ≤ 60 min) y más complejidad de ownership que C o E; frente a E, D agrega publicación local y un replicador propio sin cerrar el hueco de no-replicados.

**Opción E — Híbrido (hoja `e-hybrid.md`)**
El mejor argumento contra E: es la opción más cargada en supuestos no validados —A41, A42, A43, A44, A45, A46 más A28, A29, A31, A38, A39— y la que más depende de que todos salgan bien: operar Outbox/CDC, routing global con health checks/safety rules, replicación activo→pasivo con DLQ/bucles/backpressure y fencing de consumidor, todo con 5–6 seniors (línea 220). El RPO sigue sin ser cero; «RPO ≤ 5 min» en Pagos puede ser inaceptable, y forzar confirmación de replicación en todos los eventos la convierte en una arquitectura casi sincrónica con peor latencia y disponibilidad (línea 221). La replicación activo→pasivo no es nativa y hay que construirla (A41; línea 40), con lo que E hereda los costos de C (routing) y de D (replicador) y suma los propios; su Canary encarece el camino normal con el boomerang (A48, línea 224). Por su bajo grado de compromiso —tres niveles de ACK, dos modos de standby, ARC «por defecto» y Port «como complemento»— E puede parecer superior en cada criterio porque en cada criterio se elige la variante más favorable; eso no es una opción, es un menú. Y su mismo sheet admite que si Archive/Replay alcanza para recuperar eventos varados, el replicador puede ser redundante (línea 227), lo que deja abierta la pregunta de si E es C+replay con otro nombre.

## Ataques al puntaje

La matriz está vacía; por tanto ataco criterios, pesos y las condiciones que harían cada score indefendible.

**Problemas de estructura de criterios y pesos**

1. **Doble conteo de split-brain / corrupción de estado entre C1 y C2 (0.50 del peso).** C1 incluye «sin corrupción de estado» y «comportamiento seguro en la ventana de conmutación»; C2 incluye «escrituras concurrentes/split-brain» y «protección real del efecto secundario». Un mismo fallo (doble activo en la conmutación) resta en los dos criterios más pesados. Sumado a que C1 y C2 son correlacionales (la resiliencia durante el failover se manifiesta como duplicados/orden), el 0.50 efectivo está sobrerrepresentando una sola dimensión. Propuesta: quitar split-brain de C1 y dejarlo solo en C2, o fusionar C1/C2 en un criterio «corrección y continuidad bajo fallo» con vocabulario único.

2. **Los pesos de C1 y C2 no distinguen requisito de calidad de implementación.** El brief pide explícitamente «sin perder eventos, sin procesar duplicados desordenados» (E3, E8). Como C1 y C2 miden eso y casi todas las hojas dicen cumplirlo «con Outbox + versión + fencing», los scores tenderán a 4–5 en todas y las diferencias reales quedarán en supuestos, no en el diseño. Hace falta una rúbrica anclada (ver punto 6) o la matriz no discrimina.

3. **C1 usa objetivos RPO/RTO propios de cada opción, no un objetivo común.** A14 (horas), A22 (≤5 min), A31 (15–30 min), A35 (≤60 min), A42 (≤5 min) son candidatos distintos. Si se puntúa a cada opción contra su propio candidato, C1 premia al que prometió menos y castiga al honesto; si se puntúa contra un objetivo común, hay que fijarlo antes y probar sensibilidad. **Debe fijarse un objetivo de referencia único** (p. ej. fila base: RPO ≤ 5 min y RTO ≤ 30 min para eventos aceptados) y moverlo en sensibilidad.

4. **Los criterios citan supuestos específicos de algunas opciones**, lo que sesga el encuadre: C1 cita A4/A5/A6; C2 cita A4/A5/A7/A12 y el clause de consistencia fuerte multi-región (R23), que solo aplica si la persistencia es DynamoDB (A5, no confirmada); C3 cita A2/A3. Los criterios deben ser option-neutral y referenciar E#/R#, no A# de una hoja. En particular, si A5 se resuelve en RDS/Aurora, el clause DynamoDB de C2 queda vacío y el criterio cambia de peso sin que nadie lo decida.

5. **C3 mezcla costo monetario y simplicidad operativa** en un solo 0.15. Son dimensiones diferentes: una opción puede ser progresivamente barata en infraestructura y carísima en personas, o al revés. Además introduce el tamaño del equipo (5–6 seniors) dentro del criterio, que es una restricción del proyecto, no una propiedad de la opción. Propuesta: separar «costo total (infraestructura + operación)» de «carga operativa / capacidad del equipo», o dejar la restricción de equipo fuera del score y usarla como filtro de viabilidad.

6. **C4, C5 y C6 tienen poca capacidad de discriminación.** R17–R20 obligatorios (metadata, DLQ/Archive/Replay, Schema Registry, SDK/IaC, rollout por fases) aparecen en **todas** las hojas, porque toda hoja que no los incluyera incumpliría el brief. Si se puntúa «¿la opción los incluye?» todas empatan en 5; la diferencia real es la calidad de diseño, que no existe todavía (el SDK es una promesa, no un artefacto). Hay que convertir los criterios en proxies observables: p. ej. C4 = número de squads que deben cambiar su código/contratos, número de conceptos nuevos que cada squad debe entender, existencia de un contrato estable; C5 = métricas existencia de lag/divergencia requeridas y mecanismo concreto de replay; C6 = número de pasos/cortes antes de que un dominio gane cobertura de failover. Sin proxies, C4/C5/C6 son puntuables a gusto del autor.

7. **Criterios faltantes:**
   - **Costo de falla / riesgo transferido:** C1 mide capacidad técnica, no consecuencia de negocio de un failover fallido ni si el negocio acepta el RPO/RTO. La decisión de A es de apetito de riesgo (A18) y eso no se puntúa en ninguna parte.
   - **Reversibilidad / costo de salida / lock-in:** depende de ARC/Global Endpoints o de un Port propio; cambiarse después tiene costo. Ninguna opción se penaliza por quedar atrapada en una variante (p. ej. ARC con comportamientos no confirmados, o Port propio de alto mantenimiento).
   - **Cumplimiento y seguridad de datos cross-account/cross-region:** solo existe A11 (sin restricción regulatoria); faltan segregación de cuentas, IAM cross-account, cifrado, auditoría y acceso a datos de pago (aunque A11 lo cubra, la evidencia de controles no está).
   - **Cobertura literal de Active/Active vs single-active:** R1/E1 la pide; C y E son single-active, D es activo/standby por dominio y B sí despliega consumo activo/pasivo en ambas regiones. Hoy está disuelto en C1, pero puede ser un criterio de cumplimiento de requisitos o un gate (no un score).
   - **Capacidad y foco del equipo (operación de dos regiones):** disuelto en C3; con 5–6 seniors es un factor de primer orden y no una nota al pie.

8. **Los supuestos creados por cada hoja no pueden validar esa misma hoja.** A21/A22/A23/A25/A27 las creó B; A28–A34 las creó C; A35–A40 las creó D; A41–A48 las creó E. Si la matriz cita «evidence: A21» para justificar un 5 en C1 de B, se está puntuando con supuestos que la propia opción definió para sostenerse. Regla propuesta: un score no puede apoyarse en un supuesto `abierto` cuya validación no existe y que fue generado en la hoja de la misma opción; esos supuestos se tratan como no validados (haircut) y la matriz debe registrar cuántos supuestos críticos abiertos sostienen cada score. Esto es el ataque más fuerte contra las opciones B, C y E, que son las que más supuestos propios tienen.

**Fragilidad por opción (dónde caería cada score)**

- **A:** C1 en 1 por incumplir E7/E8 (hecho); **pero** C2 no debería ser castigado por no tener failover: la idempotencia local es evaluable (A7, A20) y si se le baja en C2 por no cubrir multi-región se está penalizando dos veces el mismo incumplimiento. Fragilidad en C3: si el modelo de costo incluye el costo esperado del riesgo (A18), A deja de ser la más barata; si no lo incluye, A parece artificialmente barata. Fragilidad en C4/C6: la hoja A vende «mantener interfaces desacopladas» sin artefacto; es una promesa igual que las de B–E.
- **B:** C1 es un 4–5 **solo si** A21/A22/A24 se sostienen; si se evalúa la ventana del Outbox antes del put remoto (S-02), o si us-east-2 en Normal agrega latencia/reintentos, cae a 3. C2 es 5 **solo si** A25/A34 se validan; sin eso cae a 3–4 igual que el resto, y el gate de «todo consumidor idempotente» sugiere que el score debería reflejar riesgo de ejecución, no diseño ideal. C3 2–3; C4/C5 4–5 sobre promesas de SDK/sombra no construidos; C6 4 pero con tensión no puntuada: los productores no migrados quedan fuera de cobertura (hoja B, línea 61), lo que en time-to-market real puede ser un 3.
- **C:** C1 frágil: si A28/A30/A33 no se validan (ARC no replica, Outbox no durable), baja de 4 a 2–3. C2 probablemente sube por escritor único, pero ese bonus se lo lleva por *diseño*, no por *verificación*: la hoja C misma dice que la consistencia multi-región no está resuelta (A34, línea 129). C3: el score depende de qué variante se puntúe; **la matriz debe separar C-Port de C-ARC o el score será la media de dos cosas distintas**. C4 depende de que el Port se construya; C6 razonable.
- **D:** C1 estructuralmente acotado por A35 y por el hueco de no replicados (E8 literal) — si E8 se lee estricto, D no puede pasar de 2; si se acepta RPO = lag, 3. C2 frágil por A36 (writer único / conflicto) y por versiones colisionando en Canary; si A7/A36 fallan, cae a 2–3. C3 baja por Port propio + standby + replicador; C4/C5 buenas sobre promesas; C6 buena pero A40 (Outbox sin reescritura mayor) no está validado.
- **E:** es la opción con **más supuestos propios abiertos** por score (A41–A48 + heredados A28, A29, A31, A38, A39). Si los supuestos se toman al pie de la letra, E gana cómodo; si se aplica el haircut por supuesto no validado, C1 y C3 bajan apreciablemente y E puede quedar por debajo de B o C. **Antes de puntuar a E hay que fijar qué variante se evalúa** (ARC vs Port; sombra vs ack/descarte; qué nivel de ACK; migración). El RPO ≤ 5 min (A42) es un candidato del propio autor de la hoja y se usa para puntuar C1 como si fuera un hecho. También debe explicitarse que E es la única opción que el autor principal redactó después de la revisión humana; sin control, la matriz tenderá a premiar la opción más reciente y alineada con las observaciones del revisor.

**Sensibilidades que la matriz debe probar (mínimo 6, hoy hay 0)**

1. **Objetivo común estricto vs. holgado:** fijar C1 con RPO 0 para eventos aceptados por el bus y RTO ≤ 5 min, y luego RPO ≤ 5 min y RTO ≤ 30 min. Ver qué opción cambia: B sube en el estricto solo si A21 se valida; C/D/E caen; A queda fija en 1.
2. **Peso de C3 +20% y C1 −20%** (y al revés, C1 +20%): con C1/C2 = 0.50 el ranking puede estar decidido; probar si con C3 en 0.25 cambia A/B/E.
3. **Si A7/A26 es falso** (mayoría de consumidores exige orden estricto): recalcular C2 y C3 para B, C, D, E; ver si B deja de ser viable y si D/E se derrumban por FIFO selectivo.
4. **Si A25/A34 es falso** (no hay escritura condicional consistente entre regiones sin consistencia fuerte): recalcular C2 de B y E; ver si C (escritor único) pasa a liderar.
5. **Si A28/A41 es falso** (ARC no replica o el replicador custom no sostiene lag): recalcular C1/C3 de C y E; ver si D o B pasan a liderar.
6. **Si A5 = DynamoDB Global Tables vs. RDS/Aurora**: recalcular C2/C3 (costos de Pipes/replica y consistencia fuerte multi-región).
7. **Si A8 significa que el Canary debe procesar en us-east-2**: penalizar C y E en C6/C1 y ver si B o D suben.
8. **Si pico = 10× promedio** (A3): recalcular lag/backpressure/RPO de C/D/E y costo de standby.
9. **Pesos iguales (1/6 cada uno)** y **quitar C5/C6 renormalizando** (si se confirma que no discriminan): ver si el ranking cambia.
10. **Costo del riesgo incluido en C3** (si A18 se modela como costo esperado de caída): A cae y las demás suben.

## Preguntas para el equipo humano

Las más difíciles que haría el Head of Architecture / los referentes:

1. **«Sin pérdida de eventos en tránsito» (R8/E8): ¿qué significa exactamente?** ¿Eventos aceptados por el bus y aún no consumidos? ¿Eventos con commit en Outbox? ¿Pagos ya respondidos al pagador? ¿Quién emite el ACK y qué se le promete al usuario? Sin esta respuesta, C1 no se puede puntuar y ninguna hoja tiene el mismo RPO que otra.
2. **¿Qué RPO/RTO acepta el negocio para Pagos y quién lo firma?** ¿Es aceptable RPO ≤ 5 min (A35, A42) para un pago? ¿RTO de 15–30 min? ¿Horas a un día (A14)? ¿Cuál es el costo de una hora de indisponibilidad de Pagos y quién asume el riesgo si elegimos la Opción A (A18)?
3. **¿El requisito Active/Active de R1/E1 es literal?** Si sí, ¿por qué C y E (single-active) serían elegibles y cómo se puntúa su incumplimiento? Si no, ¿por qué no se registra como no-objetivo y se ajusta el encuadre?
4. **¿Canary 90/10 es obligatorio en el horizonte y qué debe demostrar?** ¿Solo origen de eventos en us-east-2 o también procesamiento real en us-east-2? ¿Aceptan que en C/D/E el consumidor de us-east-2 no se ejercite en Canary y que el standby se valide solo con game days/switchovers?
5. **¿Alguien verificó las capacidades reales de EventBridge Global Endpoints + Route 53 ARC, DynamoDB Global Tables y SQS FIFO?** Concretamente: ¿ARC enruta y replica eventos con cuentas separadas de productores y consumidores? ¿Global Tables ofrece escritura condicional entre regiones o resolución de conflictos que respete versiones? ¿Existe «strong consistency multi-region» (R23) utilizable y a qué costo/latencia? ¿O todo esto es supuesto (A28, A34)?
6. **¿Cuál es la persistencia real de Pagos (DynamoDB o RDS/Aurora)?** ¿Hay Outbox hoy? ¿Podemos adoptar Outbox+CDC sin reescritura mayor (A40) o es una reescritura encubierta?
7. **¿Quién garantiza la monotonicidad de `version` por `paymentId` cuando dos regiones producen cambios del mismo pago (Canary, failover)?** ¿Quién es el dueño del contador de versión? Si dos productores emiten versiones iguales o cruzadas, ¿cómo lo evita el diseño?
8. **¿Cuántos consumidores hay, cuáles exigen orden estricto y de todas las transiciones, y qué squads se comprometen a idempotencia de efecto?** ¿Con qué capacidad humana (5–6 seniors, E23) se construye el SDK/Port y a la vez se migran los squads y se opera la plataforma?
9. **¿Quién es el dueño del riesgo si falla el failover?** Para B/C/D/E: ¿quién responde por un split-brain o un hueco de replicación en Pagos? ¿Hay un dueño de on-call para dos regiones y dos cuentas?
10. **Si E usa ARC y un replicador custom, ¿qué pasa cuando el replicador falla o se atrasa?** ¿Cuál es el mecanismo concreto aceptado —regla cross-region, Pipes, Archive+Replay—, quién opera su DLQ y cómo se prueba que no hay bucles ni pérdida en la dirección inversa tras el failover?
11. **¿Cuál es la opción de salida si los supuestos centrales resultan falsos?** Si A28 (ARC), A25 (escritura condicional) o A41 (replicación) no se validan, ¿qué opción queda de pie y cuánto se pierde de la inversión? ¿Por qué no hay una opción «C sin replicador (solo Archive/Replay)» o «D con confirmación de replicación» que permita comparar sin las variantes escondidas?
12. **¿Por qué el status quo no incluye un dueño firmante del riesgo residual y por qué no se cuantifica el costo esperado de una caída regional (A18) antes de excluirlo?**

## Qué cambió después de esta ronda

Al ser la primera pasada, **no corresponde declarar cambios en el dossier**; el agente principal debe responder punto por punto y actualizar artefactos. Lo que debería cambiar antes de que la matriz reciba puntajes:

1. **Antes de puntuar, fijar los conflictos de encuadre que hoy invalidan C1:**
   - Definir «evento aceptado» y «sin pérdida en tránsito» con el negocio y registrarlo como E# (no como A# abierto).
   - Fijar un objetivo común de referencia de RPO/RTO en C1 (p. ej. fila base RPO ≤ 5 min / RTO ≤ 30 min) y tratar los candidatos por opción (A14, A22, A31, A35, A42) como variantes de sensibilidad, no como evidencia de score. A14/A22/A31/A35/A42 deben dejar de puntuarse como supuestos compartidos.
   - Decidir si R1/E1 se toma literal (Active/Active) y si Canary debe ejercitar consumo en us-east-2; registrarlo como restricción o no-objetivo del brief.
2. **Corregir los criterios en `03-tradeoff.json`:**
   - Quitar el doble conteo de split-brain/corrupción de estado entre C1 y C2.
   - Quitar de las descripciones de C1/C2/C3 las citas a A# específicos de una hoja; referenciar E#/R#.
   - Separar C3 en costo y carga operativa/equipo, o redefinirla para no mezclar dimensiones; sacar el tamaño de equipo de la definición del criterio (usarlo como filtro de viabilidad).
   - Añadir criterio (o gate) de reversibilidad/lock-in y de costo del riesgo/aceptación de riesgo; añadir controles de seguridad/cumplimiento cross-account como mínimo documental.
   - Definir proxies observables para C4/C5/C6 (p. ej. squads que cambian código, conceptos nuevos por squad, componentes nuevos a operar, número de operaciones críticas) porque hoy todas las hojas los cumplen en el papel.
   - Añadir una rúbrica 1–5 anclada por criterio (qué significa 1, 3, 5) antes de asignar scores; sin anclas, los scores son arbitrarios.
3. **Arreglar la estructura de las opciones:**
   - Separar variantes que hoy están escondidas: C-Port vs. C-ARC (y decidir qué se puntúa); E en su configuración concreta (ARC o Port; sombra o ack/descarte; nivel de ACK por defecto). Una opción debe ser puntuable sin elegir la variante favorable en cada criterio.
   - Reconciliar en la hoja B la promesa RPO 0 (A21) con la latencia fuera del request y con la dependencia de us-east-2 en Normal; o bien aclarar la definición de «aceptado» y aceptar la ventana de pérdida, o bien reconocer que el RPO 0 exige confirmación remota síncrona y que eso cambia C1/C3.
   - Hacer explícita la posición de C, D y E frente a E8 («sin pérdida en tránsito») en su lectura literal, no solo en «limitaciones».
   - Evaluar si falta una opción «C + Archive/Replay sin replicador custom» o «D con confirmación de replicación» que separe los componentes que E combina y permita testear la objeción de redundancia que la propia E plantea (hoja E, línea 227).
   - Unificar la nomenclatura A/B/C/D/E con las Opciones A/B/C de la fuente (R9–R11) para que el ADR no cite letras ambiguas.
4. **Registrar en `01-evidence.md`:**
   - Evidencia técnica externa (documentación AWS fechada y con cita, o resultados de PoC) para: Global Endpoints + ARC (cross-account, replicación, costos, límites), DynamoDB Global Tables (conflictos, escrituras condicionales, consistencia fuerte multi-región), SQS FIFO (límites por MessageGroupId, DLQ), EventBridge Pipes y replicación bus a bus. Sin ellas, A25, A28, A34, A41 y A12 no pueden sostener scores ≥ 4.
   - Modelo de costo con supuestos explícitos (tamaño de evento, retención, horas de standby, observabilidad) y su sensibilidad; hoy C3 no es puntuable con evidencia.
   - Inventario de consumidores y requisitos de orden/idempotencia (A7, A26, A40), perfil de picos (A3, A16, A37, A38) y acuerdo de RPO/RTO del status quo con firmante (A14, A17, A18).
   - Marcar A21–A48 con alcance («solo sostiene la Opción X») y regla anti-ciclo: un score no se justifica con un supuesto abierto generado por la misma hoja. A26 duplicado en A# existente y nuevo debe corregirse.
5. **Sensibilidades obligatorias:** la matriz debe incluir al menos las seis primeras de la sección 6 (objetivo RPO/RTO estricto; peso C1/C3 ±; A7 falso; A25/A34 falso; A28/A41 falso; A5 DynamoDB vs. RDS), y la de pesos iguales; hoy `sensitivity` está vacío y `options`/`scores` también.
6. **Trazabilidad de la independencia:** dejar constancia en `trail.jsonl` de que E no tuvo `option-explorer` independiente y que se redactó a partir de observaciones humanas; al puntuar E, el agente principal debe declarar el posible sesgo y no usar sus propios supuestos como evidencia.

---

## Respuesta del autor (ronda 1)

1. **Nomenclatura**: se fija la convención en `03-tradeoff.json`: hoja A = Status quo; hoja B = Dual Publish (= «Opción A» de la fuente, R9); hoja C = Active Routing / Global Endpoints (= «Opción B» de la fuente, R10); hoja D = Cell / Home-based (= «Opción C» de la fuente, R11); hoja E = Híbrido (variante de la revisión humana). Se usará esta correspondencia en ADR/RFC.
2. **Sobre el origen de E**: corrección factual; la Opción E sí fue explorada por un `option-explorer` independiente en contexto fresco y read-only, con la lente definida por la persona tras la revisión humana; el agente principal solo redactó la hoja a partir de su salida. Se acepta el posible sesgo de encuadre y se registra como riesgo de la matriz; no se usan los supuestos abiertos de E como hechos.
3. **Definiciones de «evento aceptado» / «en tránsito» / objetivo común RPO-RTO**: aceptado como riesgo abierto y registrado en `A49`; la matriz puntúa cobertura estructural de E7/E8 con una rúbrica cualitativa y no trata RPO 0 como hecho. Se recomienda fijar la definición y el objetivo común con negocio antes de aprobar el ADR.
4. **Criterios y pesos**: los criterios y pesos C1–C6 están confirmados por el humano en `frame_confirmed`; no se modifican sin pedido explícito. Las propuestas del challenger (doble conteo C1/C2, separar costo/carga operativa, criterios de lock-in/riesgo/cumplimiento, proxies observables) quedan registradas como mejoras abiertas en `04-challenge/dissent.md` y para la revisión humana.
5. **Variantes C-Port/C-ARC y configuración de E**: la matriz puntúa una configuración de referencia explícita —C con Global Endpoints + ARC como mecanismo de referencia y Port cacheado como alternativa; E con ARC por defecto, ACK de bus con confirmación de replicación para críticos, standby en modo sombra— y lo aclara en el nombre/rationale de cada opción. La variante de Port sigue siendo un riesgo declarado.
6. **Regla anti-ciclo**: los puntajes no se justifican como hechos con supuestos abiertos propios de la opción; los supuestos se citan indicando su condición y se descuentan en rationale y sensibilidad (C2/C1 no alcanzan 5 justamente por A21/A25/A34/A41–A44/A28). Se agregan `A49` y `A50` a `01-evidence.md` y se corrigen referencias duplicadas (p. ej. B `A21, A21` ya quedó como `A21`; D lista `A26` solo en la sección de supuestos nuevos).
7. **Sensibilidad**: se incluyen 9 sensibilidades (peso C3 alto, pesos iguales, A7/A26 falso, A25/A34 falso, A28/A41 falso, A8 estricto, R1 literal, A21 falso, A5 RDS/Aurora), con la opción ganadora y el ranking resultante.
8. **Evidencia técnica externa y modelo de costo**: no se inventan fuentes; A5/A12/A25/A28/A34/A41/A47/A48 permanecen `abierto` y se listan entre las preguntas abiertas y el trabajo de validación previo a la decisión final.
