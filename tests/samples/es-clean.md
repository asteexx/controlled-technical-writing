# Restaurar la base de datos `orders`

Este procedimiento restaura la base de datos `orders` desde la copia nocturna. La restauración dura aproximadamente 45 minutos.

| Dato | Valor |
|---|---|
| Copia | `s3://example-backups/orders/` |
| Hora de la copia | 02:00 UTC |
| Conservación | 14 días |

## Requisitos previos

- Tiene el rol `db-admin`.
- Está conectado a la VPN.

## Pasos

1. Detenga la API para que ningún cliente escriba datos:

   ```bash
   sudo systemctl stop orders-api
   ```

2. Descargue el archivo `orders.dump`.

   ADVERTENCIA: El paso siguiente elimina todos los datos posteriores a la copia. No puede recuperar estos datos.

3. Restaure la base de datos:

   ```bash
   pg_restore --clean --if-exists -d orders orders.dump
   ```

4. Compruebe si el esquema está actualizado: `orders-api migrate --check`.
5. Si el comando devuelve un error, avise al equipo de la plataforma.
6. Inicie la API. La API admite 1800 solicitudes por segundo.

El 18 % de las solicitudes falló durante la incidencia del 12 de noviembre de 2026. El equipo limitó el número de conexiones a 10 000.
