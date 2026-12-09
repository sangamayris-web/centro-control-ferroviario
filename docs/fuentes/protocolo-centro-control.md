---
titulo: Protocolo de alertas del centro de control (v2)
fuente: Documento interno del proyecto (docs/fuentes/protocolo-centro-control.md)
consultado: 2026-12-09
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

## Calidad de los datos de posición

Cada posición de tren indica su origen: "gps" (posición real enviada por el tren) o "synthetic"
(posición estimada a partir del horario). Las posiciones "synthetic" son aproximadas y no deben
usarse para decidir sobre la seguridad.

## Qué no hace el asistente de IA

El asistente solo consulta datos: no puede modificar la base de datos, enviar avisos ni dar órdenes
a los trenes. Las decisiones las toma siempre una persona del centro de control.
