# Guía de estilo de la documentación de búsqueda

## Términos

Usa los términos de `docs/glosario.md`.

## Forma de las instrucciones

Usa el imperativo de "tú": "Abre el archivo". No uses "usted" ni el infinitivo en los pasos.

## Avisos de riesgo

Usa solo estos dos tipos de aviso:

- `PELIGRO:` pérdida permanente de datos, riesgo para personas o una acción que no se puede deshacer
- `AVISO:` un daño que se puede reparar o una interrupción del servicio

No uses ADVERTENCIA ni PRECAUCIÓN. Escribe el aviso justo antes del paso al que se aplica.

## Runbooks

Cada runbook tiene estas secciones, en este orden:

1. Objetivo
2. Antes de empezar
3. Pasos
4. Comprobación
5. Vuelta atrás
6. Escalado

`docs/runbooks/renovar-certificado.md` es un ejemplo. Escribe los nombres de los nodos en formato de código, por ejemplo `busq-03`. En un comando, escribe `<nodo>` en lugar del nombre del nodo.
