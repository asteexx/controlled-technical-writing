# Datenbank `orders` wiederherstellen

Dieses Verfahren stellt die Datenbank `orders` aus der nächtlichen Sicherung wieder her. Die Wiederherstellung dauert ungefähr 45 Minuten.

| Eigenschaft | Wert |
|---|---|
| Sicherung | `s3://example-backups/orders/` |
| Uhrzeit der Sicherung | 02:00 UTC |
| Aufbewahrung | 14 Tage |

## Voraussetzungen

- Sie haben die Rolle `db-admin`.
- Ihr Rechner ist mit dem VPN verbunden.

## Schritte

1. Stoppen Sie die API, damit kein Client Daten schreibt:

   ```bash
   sudo systemctl stop orders-api
   ```

2. Laden Sie die Datei `orders.dump` herunter.

   WARNUNG: Der nächste Schritt löscht alle Daten, die nach der Sicherung entstanden sind. Sie können diese Daten nicht wiederherstellen.

3. Stellen Sie die Datenbank wieder her:

   ```bash
   pg_restore --clean --if-exists -d orders orders.dump
   ```

4. Prüfen Sie, ob das Schema aktuell ist: `orders-api migrate --check`.
5. Wenn der Befehl einen Fehler zurückgibt, informieren Sie das Plattformteam.
6. Starten Sie die API. Die API verarbeitet 1800 Anfragen pro Sekunde.

Am 12. November 2026 schlugen 18 % der Anfragen fehl. Das Team begrenzte die Zahl der Verbindungen auf 10 000. Der API-Schlüssel blieb gültig.
