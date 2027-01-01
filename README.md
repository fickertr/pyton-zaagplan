# Pyton Zaagplan

Een Nederlandstalige Python-applicatie voor het verdelen van rechthoekige onderdelen over standaard platen. De applicatie maakt strokenindelingen met rotatie en zaagbreedte, en exporteert een PDF met een schaaltekening en een concrete zaaglijst voor de zagerij.

## Mogelijkheden

- Grafische interface met Tkinter; geen externe Python-packages nodig.
- Onderdelen toevoegen, bewerken en verwijderen met naam, breedte, lengte, dikte, aantal en rotatie-instelling.
- Meerdere standaard plaatmaten en meerdere plaatdiktes in één plan.
- CSV importeren en exporteren, inclusief een invulsjabloon.
- Instelbare zaagsnede tussen onderdelen en tussen stroken, plus een vrije kantlijn rondom.
- Prijs per plaat en automatische berekening van de totale plaatprijs.
- Optimalisatie voor minimale plaatoppervlakte of voor het minste aantal platen.
- PDF met platenoverzicht, onderdelenlijst, schaaltekeningen en een genummerde platenzaagvolgorde met uitsluitend volledige kant-tot-kant snedes.
- Ook als headless CLI te gebruiken, bijvoorbeeld op een server zonder grafische omgeving.

## Snel starten

Gebruik Python 3.10 of nieuwer. Op Windows en macOS zit Tkinter normaal bij Python. Op Linux installeer je het systeempakket voor Tkinter, bijvoorbeeld op Ubuntu/Debian:

```bash
sudo apt install python3-tk
```

Start de applicatie vanuit de projectmap:

```bash
python3 main.py
```

Of installeer het project in een virtuele omgeving:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
pyton-zaagplan
```

## Werkwijze in de GUI

1. Gebruik bovenaan **Plaatlengte**, **Plaatbreedte**, **Dikte** en **Prijs per plaat** om snel een maat toe te voegen. Open **Plaatmaten** om de volledige standaardlijst te bewerken. Gebruik aparte maten voor iedere benodigde dikte.
2. Open **Onderdelen** en voeg de te zagen delen toe. **Lengte** is de afmeting in de Y-richting; bij rotatie worden breedte en lengte verwisseld.
3. Importeer eventueel een CSV-bestand via **CSV importeren**. Bij een bestaande lijst kun je kiezen tussen vervangen en toevoegen.
4. Stel de **zaagsnede** in, bijvoorbeeld 4 mm, en eventueel een vrije **kantlijn rondom**.
5. Kies het optimalisatiedoel:
   - **Minimale plaatoppervlakte**: eerst zo weinig mogelijk totaal plaatoppervlak en restverlies, daarna minder platen en stroken.
   - **Minimaal aantal platen**: eerst minder platen, daarna minder plaatoppervlak en stroken.
6. Klik op **Print zaagplan / PDF opslaan** en kies de uitvoerlocatie.

De PDF is bedoeld om rechtstreeks aan de medewerker van de zagerij te geven. X- en Y-coördinaten zijn vanaf linksboven gemeten. `[R]` in de tekening betekent dat een onderdeel 90 graden is geroteerd. Elke plaat heeft een genummerde zaagstappenlijst met het werkstuk, de snedepositie en het volledige bereik van iedere snede.

## CSV-formaat

Het voorbeeld staat in [`examples/onderdelen.csv`](examples/onderdelen.csv). Gebruik bij voorkeur een puntkomma als scheidingsteken; komma's en tabs worden ook herkend. Decimale kommas en de suffix `mm` worden geaccepteerd.

```csv
label;breedte;lengte;dikte;aantal;roteren
Kastzijde;600;2200;18;2;ja
Plank;500;800;18;4;ja
Achterwand;1200;600;12;1;nee
```

Verplichte kolommen: `label`, `breedte`, `lengte` en `dikte`. `aantal` is optioneel en standaard 1. `roteren` is optioneel en standaard `ja`; gebruik `ja`/`nee`, `true`/`false` of `1`/`0`.

De koppen `naam` en `onderdeel` zijn aliassen voor `label`, `hoogte` is een alias voor `lengte`, en `plaatdikte` is een alias voor `dikte`. Met **CSV-sjabloon** in de GUI maak je een nieuw voorbeeldbestand.

## CLI zonder GUI

Dezelfde rekenkern en PDF-export zijn via de commandoregel beschikbaar:

```bash
python3 -m zaagplan.cli examples/onderdelen.csv \
  --plaat 1220x2440x18 \
  --plaat 1220x3050x18 \
  --plaat 1220x2440x12 \
  --zaagbreedte 4 \
  --kantlijn 0 \
  --prijs-per-plaat 0 \
  --doel material \
  --output zaagplan.pdf
```

Herhaal `--plaat` voor elke beschikbare standaardmaat. De vorm is `BREEDTExLENGTExDIKTE`, bijvoorbeeld `1220x2440x18` voor een plaat van 1220 mm breed en 2440 mm lang. `--doel sheets` kiest voor het minste aantal platen. `--kantlijn` reserveert een vrije rand rondom en `--prijs-per-plaat` kent dezelfde prijs toe aan elk gebruikt blad voor de totaalberekening.

## Platenzaag: volledige snedes

De planner is beperkt tot guillotine-/kant-tot-kant-bewerkingen. Voor iedere plaat genereert de applicatie een gevalideerde volgorde: eerst eventueel de kantlijn, daarna volledige stroken over de huidige plaatbreedte, vervolgens volledige kolommen over de strookhoogte en tot slot zo nodig een volledige trimsnede om een onderdeel op lengte te brengen. Elke snede loopt volledig door het op dat moment genoemde werkstuk; inzinkingen of gedeeltelijke snedes zijn niet nodig.

De PDF toont per stap het werkstuk, de X- of Y-positie en het volledige bereik. Onderdeelposities per strook staan daarna als extra controle in dezelfde zaaglijst.

## Hoe de optimalisatie werkt

Onderdelen worden eerst per plaatdikte gegroepeerd. Voor elke dikte vergelijkt de optimizer de geschikte plaatmaten met vijf sorteervolgordes en twee rotatievoorkeuren. Onderdelen worden in horizontale stroken geplaatst; bestaande stroken en eerdere platen worden opnieuw benut voordat een nieuwe strook of plaat wordt geopend.

Dit is een deterministische heuristiek voor praktische zaagplannen, geen garantie op een wiskundig optimaal snijplan. Per dikte wordt één plaatmaat voor het volledige deelplan gekozen; verschillende diktes kunnen wel ieder een eigen plaatmaat krijgen. Er is geen rekening gehouden met zaagrichting van houtnerf of een beperkte voorraad platen. De plaatprijs wordt opgeteld maar is geen optimalisatiedoel.

**Rest- en zaagverlies** in de PDF is de volledige onbenutte plaatruimte: zaagsnedes, kantlijn en reststukken. De opgegeven zaagbreedte wordt tussen plaatsingen en stroken gereserveerd. Bij **kantlijn rondom** blijft de ingestelde rand aan alle vier de plaatkanten vrij; X- en Y-coördinaten blijven vanaf de buitenkant van de plaat gemeten.

## Tests

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q main.py zaagplan tests
```

De tests controleren onder meer plaatsingen binnen de plaat en kantlijn, overlappen, zaagruimte, rotatie, aantallen, meerdere diktes, plaatprijzen, volledige platenzaagsnedes, CSV-fouten, CLI-uitvoer en de PDF-structuur.

## Projectstructuur

- `zaagplan/models.py`: plaat-, onderdelen- en zaagplandata.
- `zaagplan/optimizer.py`: strokenheuristiek en plaatkeuze.
- `zaagplan/panel_saw.py`: validatie en stappenlijst voor volledige kant-tot-kant snedes.
- `zaagplan/csv_io.py`: CSV-import, -export en sjabloon.
- `zaagplan/pdf_export.py`: zelfstandige PDF-generator.
- `zaagplan/gui.py`: Tkinter-interface.
- `zaagplan/cli.py`: headless commandoregelinterface.
- `tests/`: automatische tests.
