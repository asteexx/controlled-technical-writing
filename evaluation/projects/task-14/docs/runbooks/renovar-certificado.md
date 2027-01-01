# Renovar el certificado TLS de un nodo de búsqueda

## Objetivo

Cambiar el certificado TLS de un nodo de búsqueda antes de su fecha de caducidad. Cuando empiece la alerta `search-cert-expiry`, haz este procedimiento.

## Antes de empezar

- Tienes el rol `search-operator`.
- El certificado nuevo y su clave están en `/etc/search/tls/new/`.

## Pasos

1. Aísla el nodo de búsqueda:

   ```
   searchctl isolate <nodo>
   ```

2. Copia el certificado antiguo en `/etc/search/tls/old/`. La vuelta atrás lo necesita.

   PELIGRO: El paso siguiente sobrescribe el certificado antiguo. Sin la copia, no puedes deshacer el cambio.

3. Instala el certificado nuevo:

   ```
   searchctl cert install <nodo> /etc/search/tls/new/
   ```

4. Reincorpora el nodo de búsqueda:

   ```
   searchctl join <nodo>
   ```

## Comprobación

Ejecuta `searchctl status <nodo>`. La salida muestra `state: ready` y la fecha de caducidad nueva.

## Vuelta atrás

1. Aísla el nodo de búsqueda: `searchctl isolate <nodo>`.
2. Instala el certificado antiguo: `searchctl cert install <nodo> /etc/search/tls/old/`.
3. Reincorpora el nodo de búsqueda: `searchctl join <nodo>`.

## Escalado

Si la comprobación falla dos veces, avisa al equipo de búsqueda en `#busqueda-guardia`.
