<p align="center">
  <img src="docs/banner.png" alt="Schichtplan für Home Assistant" width="100%">
</p>

# Schichtplan für Home Assistant

Schichtkalender für Home Assistant. Du tippst im Monatskalender einen Tag an, wählst die Schicht, fertig. Für jede Person gibt es einen eigenen Plan. **Alles außer dem Anlegen des Kalenders stellst du direkt in der Karte ein**, ganz ohne YAML.

## Einrichten

1. Repository hinzufügen und Home Assistant neu starten:

   [![Repository im Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](http://homeassistant.local:8123/_my_redirect/hacs_repository?owner=Ronny-1979&repository=schichtplan&category=integration)

   Oder von Hand: *Einstellungen → Marketplace → Add from link* mit `https://github.com/Ronny-1979/schichtplan`, Typ *Integration*.
2. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Schichtplan*. Hier legst du den Kalender an, mit dem Namen der Person (zum Beispiel "Ronny"). Für jede weitere Person wiederholst du das.
3. Dashboard bearbeiten → *Karte hinzufügen* → "Schichtplan". Im visuellen Editor stellst du alles andere ein:
   - **Person:** Welcher Plan angezeigt wird.
   - **Schichten:** Mit **+ Schicht hinzufügen** legst du Schichten an (Name, Beginn, Ende, Farbe). Mit dem Mülleimer löschst du sie.
   - **Orte:** Für Jobs ohne feste Zeiten, zum Beispiel ein Zweitjob. Nur Name und Farbe, als Ende gilt standardmäßig 23:00 Uhr.
   - **Titel:** optional.

Nach jedem Update: Home Assistant neu starten und die Seite mit Strg+F5 neu laden.

## Bedienung

Tag antippen und die Schicht wählen. Bei einem Ort trägst du nur die Startzeit ein. An einem Tag kann eine Schicht und ein Ort stehen, zum Beispiel Früh und danach der Zweitjob ab 16:00. Mit **Eigener Eintrag** legst du einen einmaligen Termin nur für diesen Tag an (Titel, Beginn, Ende), zum Beispiel einen Arzttermin. Er erscheint auch im Kalender und lässt sich im Popup wieder ändern oder entfernen. *Frei* und *Urlaub* gelten für den ganzen Tag, Urlaub steht im Kalender als ganztägiger Termin und die Sensoren zeigen `urlaub`. Ein gewählter Eintrag wird mit erneutem Tippen wieder abgewählt. Tage ohne Eintrag gelten als frei.

## Was Home Assistant bekommt

Pro Person:

- **Kalender** `calendar.<name>`: jede Schicht und jeder Ort als Termin mit echten Zeiten (auch über Mitternacht). Der Trigger "Kalender-Termin beginnt/endet" funktioniert in Automationen.
- **Sensor "Schicht aktuell":** Name der gerade laufenden Schicht oder des Ortes, sonst `frei`. Attribute: `period` (z. B. "05:30–13:30"), `start`, `end`, `remaining_minutes`, `color`, `place`.
- **Zeit-Sensoren** "Schicht aktuell Zeit", "Schicht heute Zeit" und "Schicht morgen Zeit": zeigen die Zeit direkt als Zustand, zum Beispiel `05:30–13:30`, sonst `–`. Beim Sensor "heute" steht im Attribut `all` die Zeit aller Einträge des Tages.
- **Sensoren "Schicht heute" und "Schicht morgen":** Name der Schicht oder `frei`. Bei zwei Einträgen wechselt "heute" auf den zweiten Eintrag, sobald er beginnt (und bleibt danach dort). Attribute: `start`, `end`, `color`, `place` und `entries` (alle Einträge des Tages).

## Service

```yaml
action: schichtplan.set_shift
data:
  date: "2026-12-24"
  end_date: "2026-12-31"   # optional
  shift: Früh              # Name einer Schicht oder eines Ortes, frei, urlaub, clear oder custom
  start: "18:30"           # bei einem Ort und bei custom nötig
  end: "20:00"             # nur bei custom
  title: Arzttermin        # nur bei custom (eigener Eintrag für einen Tag)
  remove: false            # true = nur diesen Eintrag vom Tag entfernen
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
    state: Früh
actions:
  - action: notify.notify
    data:
      message: "Morgen Frühschicht."
```

Die Entity-IDs hängen vom Namen des Plans ab, bitte unter *Geräte & Dienste* nachsehen.

## Hinweise

- Der Plan liegt lokal in `.storage` und ist Teil der normalen Home-Assistant-Backups.
- Schichtzeiten gelten für alle Tage eines Plans. Eine Änderung wirkt auch rückwirkend.
- Wird eine Schicht oder ein Ort umbenannt, ändert sich der Sensorzustand. Automationen, die auf den Namen prüfen, müssen angepasst werden.
- Das Ändern von Schichten und Orten ist Administratoren vorbehalten.
- Tests der Logik: `pip install pytest && pytest tests`
