<p align="center">
  <img src="docs/banner.png" alt="Schichtplan für Home Assistant" width="100%">
</p>

# Schichtplan für Home Assistant

Schichtkalender für Früh-, Mittel- und Spätschicht plus zwei Wochenend-Schichten. Du tippst im Monatskalender einen Tag an, wählst im Popup die Schicht, fertig. Namen und Zeiten der Schichten stellst du in den Optionen der Integration ein. Für jede Person legst du einen eigenen Plan an.

## Funktionen

- **Karte** `custom:schichtplan-card` mit Monatsansicht und Popup zur Schichtauswahl. Der Kartenname und der Plan (die Person) werden im visuellen Editor ausgewählt.
- **Kalender** `calendar.<name>`: jede Schicht als Termin mit echten Zeiten. Schichten über Mitternacht werden unterstützt. Der Trigger "Kalender-Termin beginnt/endet" funktioniert in Automationen.
- **Sensoren** "Schicht heute" und "Schicht morgen": Zustand `frueh`, `mittel`, `spaet`, `we1`, `we2`, `frei` oder `none`. Attribute: `shift_name`, `start`, `end`.
- **Mehrere Personen:** Die Integration kann mehrfach eingerichtet werden (z. B. "Ronny", "Tina"). Jeder Plan hat eigenen Kalender, eigene Sensoren, eigene Zeiten.
- **Service** `schichtplan.set_shift`: Tag oder Zeitraum setzen oder löschen.

## Installation

Ab Home Assistant 2026.11 heißt HACS **Marketplace** und ist fest eingebaut. Du findest ihn unter *Einstellungen → Marketplace*.

1. *Einstellungen → Marketplace → Add from link*, `Ronny-1979/schichtplan` eintragen, Typ *Integration*
2. Schichtplan installieren und Home Assistant neu starten
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Schichtplan*
4. Name (z. B. die Person) und die Zeiten der fünf Schichten eintragen. Die Namen sind frei wählbar. Die Wochenend-Schichten heißen standardmäßig "WE Früh" und "WE Spät". Alles ist später unter *Konfigurieren* änderbar.

Mit älterem HACS: *HACS → Benutzerdefinierte Repositories* mit der gleichen URL, Typ *Integration*.

Die Karte lädt sich automatisch, es ist keine Ressource einzutragen. Nach Installation und nach jedem Update: Home Assistant neu starten und die Seite mit Strg+F5 neu laden (in der App den Frontend-Cache zurücksetzen).

## Karte einrichten

Dashboard bearbeiten → *Karte hinzufügen* → "Schichtplan". Im visuellen Editor wählst du den Plan (die Person) aus einer Liste aus und kannst optional einen Titel setzen.

Per YAML:

```yaml
type: custom:schichtplan-card
entry_id: Tina            # Name oder ID des Plans, nötig bei mehreren Plänen
title: Schichtplan        # optional
colors:                   # optional
  frueh: "#f59e0b"
  mittel: "#14b8a6"
  spaet: "#8b5cf6"
  we1: "#ec4899"
  we2: "#3b82f6"
  frei: "#94a3b8"
```

Bedienung: Tag antippen, im Popup die Schicht wählen. "Leeren" löscht den Eintrag, "Frei" markiert den Tag als frei.

## Service

```yaml
action: schichtplan.set_shift
data:
  date: "2026-12-24"
  end_date: "2026-12-31"   # optional
  shift: frueh             # frueh | mittel | spaet | we1 | we2 | frei | clear
  entry_id: Tina           # nur bei mehreren Plänen
```

## Beispiele für Automationen

Erinnerung am Vorabend einer Frühschicht:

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
      message: "Morgen Frühschicht."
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

Die Entity-IDs hängen vom Namen des Plans ab, bitte unter *Geräte & Dienste* nachsehen.

## Hinweise

- Der Plan liegt lokal in `.storage/schichtplan.<id>` und wird beim Entfernen der Integration gelöscht. Er ist Teil der normalen Home-Assistant-Backups.
- Schichtzeiten gelten für alle Tage eines Plans gleichzeitig. Eine Änderung in den Optionen wirkt auch rückwirkend.
- Tests der Logik: `pip install pytest && pytest tests`
