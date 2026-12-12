---
titulo: Protocolo de alertas del centro de control (v2)
fuente: Documento interno del proyecto (docs/fuentes/protocolo-centro-control.md)
consultado: 2026-12-12
vigente: true
---

# Protocolo de alertas del centro de control (versión 2)

Documento interno de este proyecto. Define cómo clasifica el centro de control los retrasos y las
incidencias que llegan de las fuentes de datos.

## Niveles de alerta por retraso

- Verde: retraso de menos de 15 minutos. No requiere acción.
- Amarilla: retraso de 15 a 59 minutos. Vigilar el tren y revisar si hay incidencias en su línea.
- Roja: retraso de 60 minutos o más. Revisar la causa e informar a los viajeros de sus derechos de
  reembolso e indemnización.

## Niveles de las incidencias

Las incidencias de ADIF llegan con tres niveles:

- info: información general, por ejemplo cambios de horario u obras programadas.
- aviso: situación que puede causar retrasos.
- afecta: la incidencia afecta ya a la circulación (vía cortada, servicio interrumpido o
  transbordo por carretera).

Las incidencias de nivel "afecta" se muestran siempre primero en el panel del centro de control.

## Situaciones anómalas y acciones

El centro de control revisa en cada carga de datos cuatro tipos de situación anómala. Las acciones
son propuestas para la persona que opera: el asistente de IA no ejecuta ninguna.

## Situación anómala: retraso anómalo de un tren

Un tren está en alerta roja (60 minutos o más) o lleva más del doble del retraso típico de los
trenes de su mismo tipo. Acciones: comprobar si hay una incidencia activa en su línea, contactar
con el operador del tren para conocer la causa e informar a los viajeros de sus derechos de
reembolso e indemnización.

## Situación anómala: retraso que se propaga

El retraso del mismo tren crece 10 minutos o más entre cargas de datos seguidas: no es un retraso
puntual, va a peor. Acciones: vigilar el tren en las siguientes cargas, revisar los trenes que
circulan por detrás en la misma línea, comprobar incidencias de infraestructura y avisar al
operador para que valore regular la circulación.

## Situación anómala: retraso generalizado en un tipo de tren

Tres o más trenes del mismo tipo llevan 15 minutos o más de retraso a la vez. Puede haber una causa
común (infraestructura, meteorología, suministro eléctrico). Acciones: revisar las incidencias de
ADIF de las zonas afectadas, buscar el punto común de los trenes (línea, estación, región) y
preparar un aviso general para los viajeros.

## Situación anómala: incidencia que afecta a varios servicios

Una incidencia de nivel "afecta" nombra dos o más líneas o regiones, o una misma línea tiene varias
incidencias activas a la vez. Acciones: dar prioridad máxima a esa incidencia, identificar todos
los servicios afectados, valorar con el operador el transbordo por carretera y mantener informados
a los viajeros de todas las líneas implicadas.

## Calidad de los datos de posición

Cada posición de tren indica su origen: "gps" (posición real enviada por el tren) o "synthetic"
(posición estimada a partir del horario). Las posiciones "synthetic" son aproximadas y no deben
usarse para decidir sobre la seguridad.

## Qué no hace el asistente de IA

El asistente solo consulta datos: no puede modificar la base de datos, enviar avisos ni dar órdenes
a los trenes. Las decisiones las toma siempre una persona del centro de control.
