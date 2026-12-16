# Ronda de challenge 1 — dossier 0002

> Informe del subagente `challenger` en contexto fresco y read-only (2026-12-16), conservado sin suavizar; las respuestas del autor se agregan al final.

## Alcance revisado

`00-brief.md` (R1–R20, análisis de intake, cifras, preguntas), `01-evidence.md` (E1–E16, A1–A50; luego A51 agregado por el autor), `03-tradeoff.json` (criterios C1–C6 con pesos 0.25/0.25/0.15/0.15/0.10/0.10, sin opciones/scores aún), las cinco hojas `02-options/a-status-quo.md` a `e-hybrid.md`, `templates/challenge-round.md`, `AGENTS.md` y la skill `architecture-decision`. No se revisó `trail.jsonl` ni se re-verificó E1–E16 contra el PDF. Se usan letras del dossier (A=status quo, B=Dual Publish, C=Active Routing, D=Cell/Home, E=Híbrido) y se alerta la colisión con las letras de la fuente (fuente A=B, fuente B=C, fuente C=D).

## Supuestos atacados

- **Defaults sesgados del intake**:
  - `A2` (Canary como ventana temporal por región productora): si es permanente o por evento, el ruteo/replicación inversa pasan a costo fijo 24x7; señala inconsistencia entre «se originan» (E6) y «ventana de deploy». Debe confirmarse con sponsor.
  - `A4` (single-writer por agregado, Global Tables para lectura): si se exige multi-writer o RPO 0 por agregado, A y C quedan insuficientes; B/E suben; D necesita ownership por clave. No hay E del almacén real.
  - `A6` (RPO ≤5 min / RTO ≤15 min): inventado como supuesto de trabajo; si exige RPO 0, B/E Nivel 2 suben y C/D pierden comodidad; si tolera horas, A deja de estar lejos y D/E sobreingeniería. Todos los puntajes C1 dependen de este número elegido.
  - `A3` (standby no descarta destructivamente): contradice el texto literal E10 («ack o descarta»); es una desviación de la opción fuente, no solo un supuesto; D/E deben declararlo y pedir bendición del sponsor.
  - `A11` (Pagos hoy single-region, `PutEvents` directo, sin Outbox): no hay E de arquitectura actual; es omisión convertida en supuesto que penaliza a D/E y favorece A/B. Si es falso, D/E suben.
  - `A8` (replicación bidireccional activo/pasivo): tensión con Canary 10% en sentido inverso; costo 2x depende de si es transitoria o permanente.
  - `A12`/`A40` (evento ≤64 KB vs tamaño real): factor ~60x en transferencia cross-region; con 64 KB D/E pueden ver dominado el run-rate y E afirma «barato» sin sustento.
  - `A13` (`lo variable no mueve la aguja`): contradice parcialmente A40 si el payload pesa decenas de KB; no hay precios verificados.
  - `A18` (buses federados): si hub central, cambian reglas, replicación y costos; única fuente E15.
  - `A17`/`A22` (capacidad organizacional y mejoras locales suficientes): sin E de headcount/madurez; si plataforma es de 2–3 personas, D/E fracasan por capacidad.
- **Supuestos nuevos A19–A50**:
  - `A19`, `A20`, `A21` vacían requisitos E6/E7 sin E que los sostenga; usarlos para puntuar A sería evasión; deben quedar como preguntas/sensibilidad hasta acta del sponsor.
  - `A25` (lease/fencing/epoch en almacenes) pilar de B/D/E; si falso, C1/C2 se caen y queda disciplina humana.
  - `A31` (fail-closed): decisión de negocio no validada con Pagos; fail-open permite dos activos.
  - `A26`/`A27` (registro durable dual y envelope estándar en todos, incluso legados): si falso, el RPO 0 de B es retórico y D/E pierden dedupe/control de bucles.
  - `A28`/`A29` (dedupe replicado ≥30d y efectos externos idempotentes): si A29 falso, ninguna opción cumple «sin duplicados»; A28 falso rompe B/D/E en failover.
  - `A30`/`A50` (standby retiene/valida sin descarte y sombra con costo aceptado): sin capacidad/costo, D/E caen en el dilema del standby y B pierde validación del standby.
  - `A33`/`A35` (Canary por rutas/tenants/flags y ARC/Port expresan partición/home/epoch): no hay E ni documento oficial de que ARC soporte pesos/partición/epoch; C podría terminar pagando ARC+Port.
  - `A34`/`A39`/`A48`/`A49` (replicación de aceptados/replicador propio con lag ≤1min p95/máx ≤5min a pico 3x): central en D/E; sin evidencia de replicación nativa ni fuente oficial; si el replicador no es financiable, E y D se descartan.
  - `A41`/`A37` (estado/Global Tables promovible con lag ≤5min): si falso, RPO de efecto y RTO >15min.
  - `A43` (Outbox+CDC adoptable en Pagos sin impacto): si falso, D/E pierden atomicidad evento-pago y la migración es proyecto aparte.
  - `A44`/`A47` (runbook dentro de RTO y retención Outbox): si falso, A6 no se cumple y la complejidad operativa es costo real.

## Premortem

1. **Failover con pérdida silenciosa por lag/backlog no replicado** (A6/A39/A48): alarma de lag creciendo, conteo de aceptados no procesados no cierra en Game Day; pagos perdidos, incumple E7.
2. **Split-brain por caché de Port vencida o consumidor legado** (A1/A25/A31): rechazos por epoch en cero con dos regiones aplicando efectos; pagos duplicados, peor fallo para pagos.
3. **Outbox sobre Pagos se vuelve reescritura del camino crítico** (A11/A43): pico de latencia de escritura, backlog Outbox, retraso de squads; incidente o D/E a medio construir.
4. **Standby sombra diverge y no sirve al promover** (A50/A38): divergencia read-models, errores de probes, permisos/secretos ausentes; RTO incumplido en failover real.
5. **Costo de transferencia se dispara con payload real** (A12/A40): GB/mes 10–60x el supuesto; se revierte/limita garantías con deuda pagada y el argumento «barato a 8 TPS» queda refutado.
6. **Canary 90/10 permanente o por evento** (A2 falso): costo fijo 24x7 de ruta inversa/replicación; A eliminada, C/D/E con costo 24x7.
7. **Control plane (Port/ARC) se cae o particiona** (A46/A35): fail-closed bloquea consumo o fail-open arriesga dos activos; el mecanismo de resiliencia es punto único de falla.
8. **Legados no adoptan SDK/envelope** (A27 falso): tráfico sin event_id/version/origin_region; duplicados, bucles de réplica o desorden; E3 no se cumple para toda la operación.
9. **Se evalúa con supuestos que relajan el enunciado** (A19–A21): el Head pregunta por E6/E7 y la justificación «si el negocio tolera…» suena a evasión; riesgo de descalificación.
10. **Falsa confianza de RPO 0 en B/Nivel 2 E** (A26): doble escritura no atómica/crash entre llamadas o confirmación sólo de llegada al bus sin estado/read-model; RPO declarado incumplido.
11. **Game Day/runbook no cabe en 15 min** (A44/A45): secuencia manual detección→decisión→epoch→TTL→drenaje; RTO real de horas.
12. **Desacoplamiento en el papel**: excepciones de squads consultando bus directamente o hardcodeando endpoint; E3 no se cumple, acoplamiento movido al SDK.

## Evidencia faltante o débil

- **Cero precios/capacidades verificadas**: PutEvents, transferencia cross-region/cross-account, Pipes/Streams, Global Tables (costo/latencia/condicionales), Archive/Replay, Global Endpoints/ARC, SQS FIFO, KMS multi-región. Todo C3 sobre A42/A13; E afirma «infraestructura barata» sin fuente y contradice su propia advertencia de 64 KB.
- **Capacidades AWS no verificadas**: ARC/Global Endpoints para pesos/partición/epoch (A35); replicación nativa cross-region (A49) negada sin documentación; límites PutEvents (A12); KMS multi-región (A16).
- **Mediciones reales ausentes**: tamaño de evento (A40), pico/estacionalidad (A10), duplicados/desorden actuales, lag Global Tables, tiempos Game Days, cantidad productores/consumidores/squads (A17), incidentes. Las cifras son aritmética sobre supuestos.
- **Estado actual de Pagos no relevado**: A11 es supuesto, no hecho. La hoja A es un status quo **endurecido** con Outbox, idempotencia, DLQ, Schema Registry y Game Days: no es el estado actual y recibe crédito en C2/C5 sin cargar todo su costo en C3/C4/C6.
- **Desviación de la opción fuente sin marcar formalmente**: D redefine standby de «ack o descarta» (E10) a «ack con retención»; D/E cambian alcance de la opción fuente; requiere acuerdo del sponsor o nueva opción.
- **Colisión de letras fuente vs. dossier**: faltaba tabla de correspondencia en brief/matriz; toda cita «Opción B/C» era ambigua.
- **Imprecisiones**: «RPO 0» en B/E mezcla durabilidad en bus, efecto aplicado y estado/read-model; «defensa en profundidad» se presenta como virtud y objeción; A presume backups/IaC/runbook sin E de copias cross-region; R14/Outbox+CDC no mapeado explícitamente a criterios; R13 justificación por RPO/RTO diluida en C6; faltan criterios de seguridad (A16), latencia (atributo de calidad), lock-in y riesgo de supuestos abiertos.

## Contraargumentos por opción

- **A — Status quo endurecido**: incumple E6/E7 por diseño; toda su competitividad depende de A19–A21 sin E; «endurecido» no es el estado actual (Outbox, idempotencia, DLQ, Schema Registry cuestan tiempo y no se cargan completos en C3/C4/C6); la caída de us-east-1 detiene Pagos y sin techo de costo (A13) no se compara ahorro vs. impacto; acoplamiento a us-east-1 contradice E3. Si se construyen los mismos mecanismos locales, la diferencia con D/E es menor que la etiqueta «status quo».
- **B — Dual Publish**: el switch no desaparece, se mueve al consumo (lugar más peligroso); TTL 5–30 s + lease/fencing no validado; escritura dual no atómica, RPO 0 condicional y puede ser falso si falla una región o crash entre llamadas; costo duplicado permanente (2x eventos, sombra, DLQ/Archive, transferencia ~1.34 TB/mes a 64 KB); Canary no prueba consumidor us-east-2; no resuelve falla de productores de la región caída; «sin switch» es virtud parcial de presentación porque el consumidor debe entender rol/lease/dedupe/doble copia.
- **C — Active Routing**: el enrutamiento no da durabilidad a eventos ya aceptados; `PutEvents` exitoso en R1 puede quedar varado; necesita A34 (replicar aceptados/Outbox replicado/Archive+forwarder) para E7 y entonces converge a E; Canary cross-region depende de vínculo punteado E15 y no prueba consumo local us-east-2; ARC no acreditado para partición/home/epoch, probable pagar ARC+Port; standby ocioso no prueba failover y cuesta 24x7; SQS FIFO regional no replicado; estructuralmente insuficiente si exigen Active/Active o RPO 0 por agregado.
- **D — Cell/Home**: complejidad desproporcionada para ~8 TPS (Outbox+CDC, replicador propio, retención 14–30d, Port, epoch/fencing, réplica estado, Game Days); toca transacción de escritura de Pagos (A11/A43), el cambio más riesgoso sobre el camino crítico que no debe interrumpirse; split-brain depende de confirmación humana y de que todos los almacenes honren epoch; RPO≈0 exige ACK replicado con latencia cross-region y posible bloqueo si región par no responde; costo recurrente Normal visible (replica 100% para standby que no procesa, retención hasta 30d); home único concentra y 10% Canary paga latencia; carga cognitiva DX.
- **E — Híbrido**: tres planos, replicador propio y RPO 0 elusivo; replicador se solapa con Archive/Replay, agrega punto de falla, transferencia y falsa seguridad si lag/DLQ no se miran; Nivel 2 confirma llegada al bus pasivo, no efecto aplicado ni estado replicado; split-brain depende de runbook manual/A25/A37, no consenso fuerte; sombra no prueba efectos reales; exige Outbox+CDC a productores críticos y crea flujos de primera/segunda garantía; es la opción con más supuestos críticos abiertos y más mecanismos prometidos; cobertura de mecanismos puede premiarse más que evidencia de que funcionen; si A2 es ventana breve/A6 holgado puede ser sobreingeniería; si no hay replicación nativa y el replicador no es financiable, pierde; «infraestructura barata a 8 TPS» sin precios/tamaño contradice su propia advertencia.
- **Transversal**: todas las hojas B–E agregan SDK/Port/envelope/fencing y supuestos; A incorpora mejoras locales y A19–A24; hay que comparar riesgo residual tras mitigaciones de forma homogénea, no cantidad de mecanismos descritos.

## Ataques al puntaje

- **Los pesos ya deciden contra A**: C1+C2=0.50, C3=0.15, C4=0.15, C5=0.10, C6=0.10; A incumple E6/E7 y su techo en C1 es 1–2; parece no poder ganar nunca bajo estos pesos aunque se relajen requisitos (se confirmó en sensibilidad). Si E6/E7 son restricciones duras, A debería quedar fuera por screening; si se relajan, C1 no puede premiar cumplimiento de E6/E7. Mezcla cobertura de requisitos con calidad de diseño.
- **50% del peso sobre supuestos no validados**: C1 depende de A6/A25/A26/A34/A39/A44/A48; C2 de A25/A27/A28/A29/A37/A4. No hay criterio que penalice riesgo de supuestos abiertos: E/D pueden puntuar alto por describir mecanismos y A bajo por admitir incumplimiento; se premiaría tesis, no evidencia. Recomienda exigir confianza y haircut.
- **C3 mezcla costo total y simplicidad operativa**; sin precios (A42) es proxy de cantidad de componentes (favorece «menos piezas»).
- **Doble conteo**: C1/C2 comparten fencing/conmutación segura; C4/C6 comparten SDK/plantillas/Outbox/Port; A43 mueve cuatro criterios; C5 mismo paquete DLQ/Archive/Schema Registry en todas y peso 0.10 quizá decorativo; C3/C5 comparten operación/on-call.
- **Criterios faltantes/no trazados**: R14 Outbox+CDC no mapeado explícito; R13 justificación por complejidad/costos/RPO/RTO recortada a C6; seguridad/PCI (A16) sin criterio; latencia atributo de calidad sin criterio; costo de salida/lock-in no explícito; fidelidad a E6/E7 y opciones fuente; riesgo de entrega/capacidad organizacional (A17).
- **Ambigüedad «5 = mejor cumplimiento»**: premia declarar RPO/RTO optimista (B/E) vs. cumplir con probabilidad; falta rúbrica.
- **Fragilidad por opción**: A frágil en C1/C2 y C3 si se cobra hardening y costo de caída; B frágil en C1/C2 por A26/A27/A25/A29 y C3 2x; C frágil en C1 sin A34 y con A35 (ARC+Port); D frágil en C1 por RPO>0/RTO, C3 por transferencia/retención, C4 por carga cognitiva, C6 por tocar escritura Pagos; E frágil en C1/C2/C5 por A49/A48/A39/A41/A25, C3 tres planos, sesgo de cobertura de mecanismos.
- **Sensibilidades propuestas**: C3 al 0.30; A6→RPO 0 y A6→horas; A2 falso; A19–A21 verdaderos; A11 falso; A4 falso; A40 falso; A49 falso; A25/A31 falsos; A17 recortado; C5=0; criterio nuevo riesgo de supuestos/seguridad; frecuencia de failover; R14/latencia; regla de que toda diferencia ≤0.3 se explique con sensibilidad.

## Preguntas para el equipo humano

1. ¿El enunciado exige Active/Active real de escritura en ambas regiones o un solo home con failover? (R1/E1)
2. ¿E6 Canary 90/10 es ventana transitoria, estado permanente o split por evento; puede reemplazarse por canary local? (A2/A20/A33)
3. ¿E7 «sin pérdida en tránsito» es no negociable; qué significa exactamente «en tránsito» y se acepta reconciliación con pérdida acotada? (A21/A34)
4. ¿RPO/RTO de negocio y quién los firma; RPO 0 es requisito o deseo; qué se prefiere entre RTO corto/RPO minutos y RPO 0 con latencia cross-region? (A6/A19)
5. ¿Qué significa RPO 0: durabilidad en bus, efecto de negocio aplicado o estado/read-model consistente? (A51)
6. ¿Qué evidencia se acepta de que Global Endpoints+ARC soporta pesos 90/10, routing por dominio/partición y epoch? (A35/A49)
7. ¿El diagrama (dos cuentas, buses federados) es mandato o ilustración; hay hub central en la landing zone? (A18/E15)
8. ¿Se exigen exactamente A/B/C fuente o se aceptan híbridos/status quo/ownership por clave? (A9/E8–E10)
9. ¿Cómo se evalúa «sin acoplar a topología»: código, configuración o contrato; un Port/SDK propio cumple? (E3)
10. ¿Outbox+CDC obligatorio en todos o sólo críticos; qué problema concreto de Pagos resuelve hoy? (R14/A11/A43)
11. ¿La idempotencia es de plataforma o de cada consumidor; los efectos externos aceptan idempotency keys; se exige multi-writer? (A4/A29/R15)
12. ¿La standby de la Opción C fuente debe «ack o descarta» literalmente o se acepta «ack con retención»? ¿Qué requisitos sí son reinterpretables? (A3/A30)
13. ¿Fail-closed o fail-open si Port/lease no frescos; quién firma? (A31)
14. ¿Se aceptan legados en lane de menor garantía? (A27)
15. ¿Qué lag se exige y cómo se mide end-to-end sin desfase de reloj; retención/owner de reproceso? (A14/A48/E13)
16. ¿Game Days/switchovers y su financiamiento/on-call; último Game Day real y RTO medido? (A7/A44/A17)
17. ¿Gobierno de contratos: Schema Registry, registry corporativo, Avro/Protobuf; dueño productor o comité? (A15)
18. ¿Cuál es el estado real de Pagos: región, PutEvents vs. Outbox, motor de datos, tamaño p50/p95/máx, pico, crecimiento, número de squads? (A10/A11/A17/A40)
19. ¿Se acepta reescritura de escritura de Pagos (Outbox) o la migración debe ser no invasiva; qué significa «sin interrumpir» en latencia/ventana/rollback? (R20/A43)
20. ¿Hay capacidad para tres planos + replicador + Port HA + Game Days, o plataforma de 2–3 personas? (A17/R13)
21. ¿Requisitos PCI/PII/residencia/KMS multi-región que hagan riesgoso replicar a us-east-2? (A16)
22. ¿Techo presupuestario mensual y quién paga; se acepta ~1.3 TB/mes por dirección si evento 64 KB? (A13/A40/A42)
23. ¿Costo de salida aceptable (lock-in ARC, replicador propio, formato Outbox, acoplamiento us-east-1) y costo total de propiedad incluyendo mejoras locales del status quo endurecido? (R13)

## Qué cambió después de esta ronda (recomendaciones del challenger)

1. Tabla de correspondencia de etiquetas fuente↔dossier en brief y matriz; poblar `options`.
2. Separar status quo real de status quo endurecido (o cargar su costo/tiempo en C3/C4/C6); declarar explícitamente la reinterpretación de standby de E10.
3. Bajar A19–A24 a preguntas/no usarlos para puntuar hasta acuerdo del sponsor; A19–A21 no pueden relajar E6/E7 y presentarse como cumplimiento.
4. Cerrar evidencia de precios/capacidades con documentación oficial fechada o marcar no verificado con responsable; no afirmar «barato» sin número.
5. Relevar datos reales: tamaño evento, pico/crecimiento, estado actual Pagos, squads/madurez, incidentes/Game Days.
6. Aclarar concepto de RPO (evento en bus vs. efecto aplicado vs. estado/read-model).
7. Ajustar criterios antes de puntuar: separar costo/simplicidad; frontera C1/C2; trazabilidad R14/R13; evaluar seguridad/latencia/lock-in/riesgo de supuestos; decidir si E6/E7 son screening.
8. Completar matriz con honestidad condicional y sensibilidades (A2, A4, A6 ambos extremos, A11, A19–A21, A40, A49, C3, criterio nuevo); explicar toda diferencia ≤0.3.
9. Evaluar opciones faltantes: Active/Active con ownership por clave y alternativa de replicación gestionada; si se excluyen, justificarlo.
10. Registrar en trail/respuesta y dissent; actualizar brief con correspondencia y nota de requisitos reinterpretados.

---

## Respuesta del autor (ronda 1)

1. **Correspondencia de etiquetas**: agregada en `00-brief.md` y en los nombres de `03-tradeoff.json` (A=status quo, B=Dual Publish=fuente A, C=Active Routing=fuente B, D=Cell/Home=fuente C, E=Híbrido). Las citas de ahora en más usan letras del dossier.
2. **Status quo endurecido vs. puro**: aceptada la crítica de asimetría; A se puntúa más bajo en C3 (3 en vez de 4) y C6 (2) para reconocer el costo de las mejoras locales y la deuda de acoplamiento; se mantiene como opción realista de «no construir plataforma cross-region» y no como estado actual literal.
3. **A19–A24**: no se usan como hechos; A queda con C1=1 en la matriz base porque incumple E6/E7; A19–A21 solo aparecen en sensibilidad y quedan como supuestos abiertos sujetos a acta del sponsor. Si el sponsor los confirma, cambia el alcance del brief y se re-evalúa.
4. **Desviación de standby E10**: aceptada como desviación explícita de la opción fuente; D/E la tratan como ack con retención (A3/A30) y se requiere validación del sponsor; queda registrado en `04-challenge/dissent.md`.
5. **RPO por nivel**: agregado `A51` (definición de RPO 0 por nivel: bus, efecto, estado) abierto; los puntajes y rationales de C1 reconocen que B/E declaran RPO 0 condicional y que D/C/D/E dependen de supuestos de replicación/estado. `A6` es supuesto de comparación, no compromiso.
6. **Evidencia de servicios/precios**: no se inventan fuentes; todos los supuestos de precios/capacidades permanecen abiertos (A12/A13/A16/A32/A35/A40/A42/A49) y se listan en preguntas abiertas; las cifras derivadas del brief están marcadas como no verificadas / a consultar documentación oficial.
7. **Criterios y pesos**: los criterios C1–C6 y pesos fueron confirmados en `frame_confirmed` y no se reabren unilateralmente; se agrega rúbrica 1/3/5 en la matriz, las descripciones ya son option-neutral (heredadas del scaffold) y las limitaciones de doble conteo/falta de criterios de seguridad/latencia/lock-in quedan en `dissent.md` como puntos abiertos para el humano. Se aplica un haircut de supuestos abiertos en sensibilidad.
8. **Matriz y sensibilidades**: completada con 5 opciones (30 scores), rationale/evidence por score y 13 sensibilidades (C3 alto, pesos iguales, A6 estricto/laxo, A19–A21, A2 falso, A25/A31 falsos, A40 falso, A49 falso, A11 falso, A17 recortado, haircut de supuestos abiertos, C4=4 en D/E). Resultado base: **C 3.60, E 3.55, D 3.20, B 2.95, A 2.15**; C lidera por 0.05 sobre E, con múltiples sensibilidades que invierten el liderazgo (A6 estricto→E; A2 falso→E; A49 falso→E; C4=4 en D/E→E; haircut→C se despega). La decisión debe presentarse como condicional y con sensibilidad, no como ganador robusto.
9. **Opciones faltantes**: Active/Active con ownership particionado por clave queda registrada como evolución en D/E y como pregunta abierta; la alternativa de replicación gestionada se mantiene como A49 abierto. No se agrega una sexta hoja en esta ronda; se documenta la brecha en `dissent.md`.
10. **Trail y dissent**: registrado el evento de challenge y creado `04-challenge/dissent.md` con puntos abiertos (criterios/pesos, status quo endurecido, A19–A21, standby E10, evidencia/precios, opciones faltantes).
