<p align="center">
  <img src="docs/banner.png" alt="Schichtplan für Home Assistant" width="100%">
</p>

# Schichtplan für Home Assistant

Schichtkalender mit frei definierbaren Schichten. Du tippst im Monatskalender einen Tag an, wählst im Popup die Schicht, fertig. Die Schichten (Name, Zeiten, Farbe) legst du pro Person direkt im visuellen Karten-Editor an, mit einem Plus-Knopf. Für jede Person gibt es einen eigenen Plan.

## Funktionen

- **Karte** `custom:schichtplan-card` mit Monatsansicht und Popup zur Schichtauswahl. Im visuellen Editor wählst du den Plan (die Person) und verwaltest dessen Schichten.
- **Orte ohne feste Zeiten:** zum Beispiel für einen Zweitjob. Du legst im Editor nur einen Namen und eine Farbe an. Beim Eintragen eines Tages wählst du den Ort und gibst nur den Beginn ein. Als Ende gilt standardmäßig 23:00 Uhr (pro Ort änderbar). Im Kalender steht der Ort als Terminort.
- **Mehrere Einträge pro Tag:** zum Beispiel erst der Hauptjob (Früh) und danach der Zweitjob (Ort ab 16:00). Eine Schicht ersetzt nur die bisherige Schicht, Orte bleiben erhalten. Im Kalender werden beide Einträge getrennt angezeigt. "Frei" ersetzt den ganzen Tag.
- **Eigene Schichten:** bis zu 12 pro Plan, jede mit Name, Beginn, Ende und Farbe. Neue Pläne starten mit Früh, Mittel, Spät, WE Früh und WE Spät, die du ändern, löschen oder ergänzen kannst.
- **Kalender** `calendar.<name>`: jede Schicht als Termin mit echten Zeiten. Schichten über Mitternacht werden unterstützt. Der Trigger "Kalender-Termin beginnt/endet" funktioniert in Automationen.
- **Sensor "Schicht aktuell":** zeigt, was gerade läuft. Zustand ist der Name der laufenden Schicht oder des Ortes, außerhalb der Arbeitszeit `frei`. Attribute: `period` (z. B. "05:30–13:30"), `start`, `end`, `remaining_minutes`, `color`, `place`, `shift_id`. Er schaltet jede Minute automatisch um, auch über Mitternacht.
- **Sensoren** "Schicht heute" und "Schicht morgen": Zustand ist der Name der Schicht oder `frei`. Ein Tag ohne Eintrag gilt automatisch als frei. Attribute: `shift_id`, `color`, `place` (true bei einem Ort), `start`, `end` (jeweils vom ersten Eintrag des Tages) und `entries` (alle Einträge des Tages).
- **Mehrere Personen:** Die Integration kann mehrfach eingerichtet werden (z. B. "Ronny", "Tina"). Jeder Plan hat eigenen Kalender, eigene Sensoren, eigene Zeiten.
- **Service** `schichtplan.set_shift`: Tag oder Zeitraum setzen oder löschen.

## Installation

Ab Home Assistant 2026.11 heißt HACS **Marketplace** und ist fest eingebaut. Du findest ihn unter *Einstellungen → Marketplace*.

1. *Einstellungen → Marketplace → Add from link*, `Ronny-1979/schichtplan` eintragen, Typ *Integration*
2. Schichtplan installieren und Home Assistant neu starten
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Schichtplan*
4. Name des Plans eintragen, zum Beispiel die Person. Die Schichten bearbeitest du danach im Karten-Editor (siehe unten).

Mit älterem HACS: *HACS → Benutzerdefinierte Repositories* mit der gleichen URL, Typ *Integration*.

Die Karte lädt sich automatisch, es ist keine Ressource einzutragen. Nach Installation und nach jedem Update: Home Assistant neu starten und die Seite mit Strg+F5 neu laden (in der App den Frontend-Cache zurücksetzen).

## Karte einrichten

Dashboard bearbeiten → *Karte hinzufügen* → "Schichtplan". Im visuellen Editor:

- **Schichtplan (Person):** Auswahl aus allen eingerichteten Plänen
- **Schichten:** Für den gewählten Plan siehst du alle Schichten. Mit **+ Schicht hinzufügen** legst du eine neue an, dann Name, Beginn, Ende und Farbe einstellen. Änderungen werden sofort im Plan gespeichert. Danach wird unten *Speichern* aktiv, damit du den Dialog gewohnt abschließen kannst. Mit dem Mülleimer löschst du eine Schicht, dabei werden alle Tage mit dieser Schicht geleert.
- **Orte:** darunter legst du Orte an (Name, Farbe, Standard-Ende). Im Kalender-Popup wählst du den Ort, trägst nur den Beginn ein und tippst auf *Speichern*. Ein Ort lässt sich mit einer Schicht am selben Tag kombinieren.
- **Titel:** optional

Das Ändern der Schichten ist Administratoren vorbehalten. Endet eine Schicht vor ihrem Beginn, läuft sie über Mitternacht.

Per YAML:

```yaml
type: custom:schichtplan-card
entry_id: Tina            # Name oder ID des Plans, nötig bei mehreren Plänen
title: Schichtplan        # optional
```

Bedienung: Tag antippen, im Popup die Schicht wählen. Bei einem Ort erscheint ein zweiter Schritt, in dem du nur die Startzeit einträgst (die zuletzt genutzte Zeit ist vorbelegt). "Leeren" löscht den Eintrag, "Frei" markiert den Tag als frei.

## Service

```yaml
action: schichtplan.set_shift
data:
  date: "2026-12-24"
  end_date: "2026-12-31"   # optional
  shift: Früh              # Name einer Schicht oder eines Ortes, frei oder clear
  start: "18:30"           # nur bei einem Ort nötig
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
- Liegt der Beginn eines Ortes nicht vor dem Ende (z. B. Beginn 23:30 bei Ende 23:00), dauert der Termin eine Stunde.
- Schichtzeiten gelten für alle Tage eines Plans gleichzeitig. Eine Änderung im Karten-Editor wirkt auch rückwirkend.
- Umbenannte Schichten behalten ihre eingetragenen Tage, ändern aber den Zustand des Sensors. Automationen, die auf den Namen prüfen, müssen dann angepasst werden.
- Update von einer älteren Version: Die bisherigen Schichten und Zeiten werden automatisch übernommen. Der Dialog *Konfigurieren* der Integration entfällt, die Schichten pflegst du jetzt in der Karte.
- Tests der Logik: `pip install pytest && pytest tests`
