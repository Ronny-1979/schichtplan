# Schichtplan für Home Assistant

Schichtkalender mit Früh-, Mittel- und Spätschicht sowie zwei Wochenend-Schichten (WE Früh, WE Spät). Im Monatskalender tippst du einen Tag an und trägst die Schicht ein. Die Zeiten der drei Schichten stellst du in den Optionen der Integration ein.

## Was du bekommst

- **Karte** `custom:schichtplan-card`: Monatsansicht. Tag antippen, im Popup die Schicht auswählen (oder "Leeren")
- **Kalender** `calendar.<name>`: jede Schicht als Termin mit echten Zeiten (Schichten über Mitternacht werden unterstützt). Trigger "Kalender-Termin beginnt" funktioniert in Automationen.
- **Sensoren** `Schicht heute` und `Schicht morgen`: Zustand `frueh`, `mittel`, `spaet`, `we1`, `we2`, `frei` oder `none`. Attribute: `shift_name`, `start`, `end`.
- **Service** `schichtplan.set_shift`: Tag oder Zeitraum setzen/löschen (für Automationen oder Skripte)

## Installation

1. HACS → Integrationen → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Ronny-1979/schichtplan`, Typ **Integration**
2. Schichtplan installieren, Home Assistant neu starten
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Schichtplan**
4. Name und Zeiten der fünf Schichten eintragen (Namen frei wählbar, die Wochenend-Schichten heißen standardmäßig "WE Früh" und "WE Spät") (später änderbar unter *Konfigurieren*)

Die Karte wird automatisch geladen, es ist keine Ressource einzutragen. Einmal Browser-Cache leeren (Strg+F5), falls sie nicht auftaucht.

## Karte

Beim Anlegen der Karte im Dashboard gibt es einen visuellen Editor: Dort wählst du den Schichtplan (die Person) aus einer Liste aus und kannst optional einen Titel setzen. YAML geht weiterhin:

```yaml
type: custom:schichtplan-card
title: Schichtplan        # optional
entry_id: Schichtplan     # optional, nur bei mehreren Plänen (ID oder Name)
colors:                   # optional
  frueh: "#f59e0b"
  mittel: "#14b8a6"
  spaet: "#8b5cf6"
  we1: "#ec4899"
  we2: "#3b82f6"
  frei: "#94a3b8"
```

## Service

```yaml
action: schichtplan.set_shift
data:
  date: "2026-12-24"
  end_date: "2026-12-31"   # optional
  shift: frueh             # frueh | mittel | spaet | we1 | we2 | frei | clear
```

## Beispiele für Automationen

Wecker-Licht, wenn morgen Frühschicht ist:

```yaml
triggers:
  - trigger: time
    at: "20:00:00"
conditions:
  - condition: state
    entity_id: sensor.schichtplan_schicht_morgen
    state: frueh
actions:
  - action: notify.notify
    data:
      message: "Morgen Frühschicht, Wecker ist gestellt."
```

Heizung 30 Minuten vor Schichtende hochfahren:

```yaml
triggers:
  - trigger: calendar
    event: end
    entity_id: calendar.schichtplan
    offset: "-0:30:0"
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.wohnzimmer
    data:
      temperature: 21
```

Die Entity-IDs hängen vom gewählten Namen ab, bitte unter *Geräte & Dienste* nachsehen.

## Hinweise

- Der Plan liegt lokal in `.storage/schichtplan.<id>` und wird beim Entfernen der Integration gelöscht. Er ist Teil der normalen HA-Backups.
- Schichtzeiten gelten für alle Tage gleichzeitig. Eine Änderung in den Optionen wirkt auch rückwirkend.
- Tests der Logik: `pip install pytest && pytest tests`
