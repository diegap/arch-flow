# Desacuerdos y puntos abiertos — challenge ronda 1 (dossier 0002)

## 1. Criterios, pesos y doble conteo

- **Punto**: los pesos C1+C2=0.50 ya deciden contra A antes de puntuar; C3 mezcla costo total y simplicidad operativa; hay posible doble conteo C1/C2 y C4/C6; C5 discrimina poco; faltan criterios de seguridad/PCI, latencia, lock-in y riesgo de supuestos abiertos; R14 y R13 no están trazados explícitamente.
- **Postura del challenger**: revisar criterios antes de puntuar y usar screening si E6/E7 son restricciones duras.
- **Respuesta del autor**: los criterios y pesos C1–C6 fueron confirmados por el humano en `frame_confirmed` (0.25/0.25/0.15/0.15/0.10/0.10); no se modifican unilateralmente en esta ronda. Se agrega rúbrica 1/3/5 y se documentan las limitaciones; se aplica haircut de supuestos abiertos en sensibilidad. Llevar a revisión humana si se quiere reabrir la ponderación.
- **Estado**: abierto (requiere decisión humana).

## 2. Status quo endurecido vs. estado actual real

- **Punto**: la hoja A incluye Outbox local, idempotencia, DLQ/Archive/Replay, Schema Registry y Game Days; no es el estado actual (A11 es supuesto) y recibe crédito en C2/C5 sin cargar todo el costo de adopción en C3/C4/C6.
- **Postura del challenger**: separar status quo puro y opción de hardening local, o cargar costo/tiempo de las mejoras en C3/C4/C6.
- **Respuesta del autor**: se baja C3 de A a 3 y C6 a 2 para reconocer el costo de las mejoras locales y la deuda de acoplamiento; A se mantiene como opción realista de no construir plataforma cross-region, no como descripción literal del estado actual.
- **Estado**: aceptado como riesgo / abierto.

## 3. A19–A24 y relajación de E6/E7

- **Punto**: A19–A21 relajan requisitos E6/E7 sin E que los sostenga; usarlos para puntuar A sería evasión.
- **Postura del challenger**: bajarlos a preguntas y no usarlos para puntuar hasta acta del sponsor.
- **Respuesta del autor**: A queda con C1=1 en la matriz base; A19–A21 sólo aparecen en sensibilidad (A19–A21 verdaderos) y permanecen como supuestos abiertos; si el sponsor los confirma, cambia el alcance del brief y se re-evalúa.
- **Estado**: abierto.

## 4. Reinterpretación del standby de la Opción C fuente (E10)

- **Punto**: E10 dice que el standby «hace ack o descarta si no es home»; D/E lo reinterpretan como ack con retención/no descarte destructivo (A3/A30). Es desviación de la opción fuente.
- **Postura del challenger**: declararlo explícitamente y pedir acuerdo del sponsor o tratarlo como opción nueva.
- **Respuesta del autor**: queda registrado como desviación explícita en las hojas D/E y en esta dissent; A3/A30 siguen abiertos y requieren validación del sponsor.
- **Estado**: abierto.

## 5. Definición de RPO 0 por nivel

- **Punto**: B/E declaran RPO 0 condicional y mezclan durabilidad en bus, efecto aplicado y estado/read-model replicado.
- **Postura del challenger**: definir RPO 0 por nivel y método de medición end-to-end.
- **Respuesta del autor**: agregado `A51` abierto; los rationales de C1 explicitan la condicionalidad y A6 es supuesto de comparación; falta taller con negocio y referentes.
- **Estado**: abierto.

## 6. Evidencia técnica externa, precios y mediciones

- **Punto**: no hay precios/capacidades verificadas de EventBridge, transferencia, ARC/Global Endpoints, Global Tables, Pipes/Streams, Archive/Replay, SQS FIFO, KMS; faltan datos reales de tamaño de evento, picos, estado actual de Pagos, squads/headcount e incidentes.
- **Postura del challenger**: consultar documentación oficial fechada y relevar datos reales antes de sostener C3 y capacidades de ARC/replicación.
- **Respuesta del autor**: no se inventan fuentes; A12/A13/A16/A32/A35/A40/A42/A49 permanecen abiertos y listados en preguntas abiertas; las cifras del brief están marcadas como no verificadas / a consultar documentación oficial.
- **Estado**: abierto.

## 7. Opciones faltantes (Active/Active por clave y replicación gestionada)

- **Punto**: no se evaluó Active/Active con ownership particionado por clave (sólo evolución en D/E) ni una alternativa de replicación gestionada si existe.
- **Postura del challenger**: evaluarlas o dejar escrita la razón de exclusión.
- **Respuesta del autor**: la evolución por clave queda documentada en D/E y como pregunta abierta; la replicación gestionada se mantiene bajo A49 abierto. No se agrega una sexta hoja en esta ronda; se registra la brecha.
- **Estado**: abierto / aceptado como riesgo.

## 8. Etiquetas fuente vs. dossier

- **Punto**: colisión entre opciones A/B/C de la fuente y letras de las hojas.
- **Respuesta del autor**: agregada tabla de correspondencia en `00-brief.md` y nombres explícitos en `03-tradeoff.json`.
- **Estado**: resuelto.
