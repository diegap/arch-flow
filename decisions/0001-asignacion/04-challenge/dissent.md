# Desacuerdos y puntos abiertos — challenge ronda 1 (dossier 0001)

## 1. Criterios, pesos y doble conteo C1/C2

- **Punto**: el challenger señala doble conteo de split-brain/corrupción de estado entre C1 y C2, criterios C4-C6 poco discriminantes, C3 mezclando costo y carga operativa, y ausencia de criterios o gates de lock-in, costo del riesgo y controles de seguridad cross-account.
- **Postura del challenger**: corregir criterios y pesos antes de asignar puntajes; usar proxies observables y rúbrica anclada.
- **Respuesta del autor**: los criterios y pesos C1-C6 fueron confirmados explícitamente por el humano en el gate `frame_confirmed` (C1 0.25, C2 0.25, C3 0.15, C4 0.15, C5 0.10, C6 0.10) y no se modifican unilateralmente. Se mantiene la matriz con esos criterios, se documentan las limitaciones en rationale/sensibilidad y se recomienda revisarlos con el humano antes del ADR.
- **Estado**: abierto (requiere decisión humana).

## 2. Objetivo común de RPO/RTO y definición de «evento aceptado» / «en tránsito»

- **Punto**: cada hoja usa una definición y un candidato de RPO/RTO distintos, por lo que C1 compara promesas heterogéneas.
- **Postura del challenger**: fijar con negocio la definición de evento aceptado y en tránsito y un objetivo común antes de puntuar C1.
- **Respuesta del autor**: no hay definición validada por negocio; se registra como supuesto abierto `A49`. La matriz puntúa cobertura estructural de E7/E8 y explicita en cada rationale el candidato y los supuestos de los que depende; probar el objetivo común en futuras sensibilidades.
- **Estado**: abierto.

## 3. Variantes ocultas en Opción C (Port vs. Global Endpoints + ARC) y configuración de Opción E

- **Punto**: la hoja C contiene dos diseños con costos y riesgos distintos; la hoja E combina modos y niveles de ACK sin fijar una configuración puntuable.
- **Postura del challenger**: separar C-Port y C-ARC y fijar una única configuración de E antes de puntuar.
- **Respuesta del autor**: para esta matriz se puntúa una configuración de referencia declarada en el nombre de la opción: C con Global Endpoints + ARC como referencia y Port cacheado como alternativa; E con ARC por defecto, ACK de bus con confirmación de replicación para críticos y standby en modo sombra. El riesgo de variante queda registrado y los scores de C no se presentan como válidos para C-Port sin revisión.
- **Estado**: aceptado como riesgo (con configuración de referencia explícita); separar variantes queda para iteración futura.

## 4. Origen e independencia de la Opción E

- **Punto**: el challenger afirma que E fue redactada por el agente principal sin `option-explorer` independiente.
- **Postura del challenger**: dejar constancia del posible sesgo y no usar supuestos propios como evidencia.
- **Respuesta del autor**: corrección factual: E sí fue explorada por un subagente `option-explorer` independiente en contexto fresco y read-only; la lente fue definida por la persona a partir de la revisión humana y el agente principal solo pasó su salida a la hoja. Se acepta el riesgo de sesgo de encuadre y se aplica descuento explícito en C1/C3 y en las sensibilidades, sin tratar los supuestos abiertos A41-A48 como hechos.
- **Estado**: resuelto (con riesgo de sesgo registrado).

## 5. Evidencia técnica externa y modelo de costo

- **Punto**: no hay evidencia externa de ARC/Global Endpoints, DynamoDB Global Tables, SQS FIFO, Pipes ni replicación bus a bus; no hay modelo de costo cuantitativo.
- **Postura del challenger**: obtener documentación fechada o PoCs y modelo de costo antes de sostener puntajes altos.
- **Respuesta del autor**: no se inventan fuentes; los supuestos afectados permanecen `abierto` y se listan en las preguntas abiertas. Los puntajes superiores a 3 en C1/C2/C3 se limitan y se condicionan explícitamente a validación; la matriz no pretende ser una aprobación final de la solución.
- **Estado**: abierto.
