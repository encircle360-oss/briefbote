# Einrichtung

Nach der Installation steht in der Leiste von ERPNext der Eintrag „Briefbote“. Er öffnet den Arbeitsbereich „Geschäftspost“ mit den Einstellungen und den Belegen und Stammdaten, die die Druckformate lesen. Den Eintrag sehen Benutzer mit einer der Rollen Accounts User, Accounts Manager oder System Manager.

## Einstellungen Geschäftspost

Je Unternehmen gibt es einen Satz Einstellungen (DocType „Business Document Settings“, auf Deutsch „Einstellungen Geschäftspost“). Ohne ihn drucken die Formate mit den Vorgaben: Form B, leeres Papier, Falzmarken und Rücksendeangabe, ohne Logo, ohne Register- und Bankangaben. Ändern dürfen die Einstellungen Accounts Manager und System Manager, lesen auch Accounts User.

| Feld | Wofür |
|---|---|
| Unternehmen | für welches Unternehmen die Einstellungen gelten |
| Anschrift des Unternehmens | Anschrift für Rücksendeangabe und Fuß; leer: die Hauptanschrift des Unternehmens |
| Briefform | Form B (Anschriftfeld 45 mm unter der Oberkante) oder Form A (27 mm), siehe [DIN 5008](din-5008.md) |
| Papier | „Leeres Papier“: die Formate drucken Briefkopf und Fuß mit den Angaben zum Unternehmen. „Vorgedrucktes Briefpapier“: beides bleibt frei, der Inhalt steht an den Stellen der Norm |
| Logo | Bild im Briefkopf auf leerem Papier: PNG, JPEG oder SVG; ein SVG mit viewBox oder mit Breite und Höhe, auch so, wie ein Zeichenprogramm es exportiert. Es druckt in der Höhe der Einstellung und so breit, wie seine Proportionen es verlangen, höchstens so breit wie der Informationsblock (75 mm). Ohne Logo, oder wenn sich die Datei nicht lesen lässt, steht dort der Name des Unternehmens; die Prüfung der Einstellungen warnt dann |
| Falz- und Lochmarken drucken | die kurzen Striche am linken Rand, auf jeder Seite eines Ausdrucks: zwei Falzmarken an den Stellen der Briefform und die Lochmarke in der Mitte des Blatts, siehe [DIN 5008](din-5008.md#umsetzung); aus: keine Seite trägt sie |
| Rücksendeangabe drucken | das Unternehmen in einer Zeile über der Anschrift |
| Akzentfarbe | Farbe der Linien und, wo sie gegen Weiß gut lesbar ist, der Tabellenköpfe, als `#RRGGBB`; leer oder ungültig: Schwarz. Eine helle Akzentfarbe mit einem Kontrast unter 4,5 : 1 gegen Weiß (WCAG 2.2) bleibt für Linien und Marken; kleine Schrift wie die Tabellenköpfe bekommt einen dunkleren Ton derselben Farbe, der den Kontrast erreicht (`text_colour` in `briefbote/layout/theme.py`) |
| Schrift | „Inter (eingebettet)“ druckt auf jedem Server gleich; „Serifenlose Schrift des Systems“ nimmt Nimbus Sans, Liberation Sans, Arial oder Helvetica, was der Server hat; „Schrift des Unternehmens“ nimmt die Schrift der beiden Dateien darunter, siehe [Schrift des Unternehmens](#schrift-des-unternehmens) |
| Schriftdatei normal, Schriftdatei fett | der normale und der fette oder halbfette Schnitt der Schrift des Unternehmens, je eine TrueType- oder OpenType-Datei (.ttf, .otf) bis 1 MB; sichtbar, wenn die Schrift des Unternehmens gewählt ist |
| Stellung des Logos, Höhe des Logos (mm) | Logo rechts (Vorgabe) oder links im Briefkopf; die Höhe reicht höchstens bis 4 mm über das Anschriftfeld, bei Form B also 29 mm, bei Form A 11 mm |
| Sitz, Registergericht, Registernummer, Geschäftsführer, Vorstand, Vorsitz des Aufsichtsrats | die Angaben nach § 35a GmbHG, § 80 AktG, §§ 37a, 125 HGB, siehe [Geschäftsbrief](geschaeftsbrief.md) |
| Steuernummer | die Steuernummer vom Finanzamt; die USt-IdNr. kommt aus dem Feld `tax_id` des Unternehmens |
| Bankkonten | Bankkonten des Unternehmens (DocType Bank Account mit `is_company_account`) für den Fuß und die Zahlungsaufforderung; IBAN aus dem Konto, Name und BIC aus der Bank |
| Kleinunternehmer (§ 19 UStG) | jede Rechnung sagt, dass keine Umsatzsteuer berechnet wird |
| Steuerfälle | je Vorlage für Verkaufssteuern ihr Steuerfall und bei „Steuerfrei“ der Grund der Befreiung, siehe [Rechnung](rechnung.md#steuerfälle-und-hinweise) |

Die Einstellungen nehmen nur Bankkonten des eigenen Unternehmens und Vorlagen des eigenen Unternehmens an, jede Vorlage einmal.

### Gestaltung im Erscheinungsbild

Akzentfarbe, Schrift, auch die eigene des Unternehmens, und Logo passen die Ausdrucke an das Erscheinungsbild eines Unternehmens an, ohne eine Vorlage zu ändern. Den Fuß setzt Briefbote selbst, in festen Blöcken und Spalten, siehe [Geschäftsbrief](geschaeftsbrief.md#der-fuß). Die Werte gehen geprüft in das Stylesheet (`briefbote/layout/theme.py`): Eine Farbe, die keine Hexadezimalfarbe ist, wird Schwarz, eine Logohöhe außerhalb des Briefkopfs wird begrenzt. Die Pflichtangaben im Fuß bleiben, was die [Geschäftsbrief](geschaeftsbrief.md)-Seite verlangt: Was im Unternehmen und in den Einstellungen steht, steht im Fuß.

### Schrift des Unternehmens

Wer eine Hausschrift hat, wählt unter Schrift „Schrift des Unternehmens“ und lädt zwei Dateien hoch: den normalen Schnitt und den fetten oder halbfetten, in dem Überschriften, Tabellenköpfe und Summen stehen. Briefbote bettet beide in jeden Ausdruck ein, wie es Inter einbettet; kein Ausdruck lädt die Dateien von der Site oder aus dem Netz.

- **Lizenz:** Briefbote liefert keine weitere Schrift mit. Ob die Lizenz einer Schrift das Einbetten in Dokumente erlaubt, die an Dritte gehen, und den Betrieb auf einem Server, klärt, wer sie hochlädt; viele Lizenzen für den Schreibtisch decken beides nicht. Die Dateien als private Dateien hochladen, damit die Site sie nicht öffentlich ausliefert. Sagt eine Datei selbst, dass sie nicht eingebettet werden darf (OS/2 fsType), warnt die Prüfung der Einstellungen.
- **Dateien:** TrueType (.ttf) und OpenType (.otf), je bis 1 MB, denn jeder Ausdruck trägt beide Dateien in seinem Stylesheet. Webfonts (WOFF, WOFF2), Sammlungen (.ttc) und variable Schriften mit einer Datei für alle Schnitte liest Briefbote nicht als solche: Eine variable Schrift druckt in ihrem Grundschnitt. Eine Schrift mit weniger Zeichen als nötig lässt sich oft als Untermenge mit dem vollen deutschen Zeichensatz neu exportieren.
- **Maße:** Die Breiten der Spalten, die Zeilen des Fußes und die Rücksendeangabe rechnet Briefbote aus den Breiten der hochgeladenen Schrift (`briefbote/layout/font.py`, `metrics.py`), nicht aus denen von Inter. Eine breiter laufende Schrift füllt den Fuß früher: Die Prüfung der Einstellungen misst ihn mit der gewählten Schrift und nennt einen Block, der mehr als vier Zeilen braucht.
- **Was die Prüfung meldet:** eine fehlende Datei, eine Datei über 1 MB, eine Datei, die keine Schrift ist, und eine Schrift, der Zeichen fehlen, die die Ausdrucke brauchen (Buchstaben, Ziffern und Satzzeichen von ASCII, ÄÖÜäöüß, €, §, „“, – und ·), mit den fehlenden Zeichen. In jedem dieser Fälle drucken die Ausdrucke vollständig in Inter, nie mit Kästchen oder einer Schrift des Servers. Fehlt einer brauchbaren Schrift ein selteneres Zeichen, etwa ein Buchstabe einer anderen Sprache im Namen eines Kunden, setzt Inter dieses eine Zeichen.
- **Ziffern:** Beträge stehen rechtsbündig in ihrer Spalte. Untereinander stehen ihre Ziffern nur, wenn die Ziffern der Schrift gleich breit sind (Tabellenziffern). Hat die Schrift von sich aus Ziffern verschiedener Breite, warnt die Prüfung; die Ausdrucke bleiben richtig, die Spalten wirken unruhiger. Briefbote schaltet die Tabellenziffern nicht über ein Schriftfeature ein, weil wkhtmltopdf keins anwendet und die beiden Generatoren dann verschieden druckten: Wer Tabellenziffern will, lädt einen Schnitt hoch, der sie als Standard hat.
- **Ligaturen:** Manche Schriften ersetzen „Nr.“ durch „№“ oder setzen andere Buchstabenfolgen als ein Zeichen. Briefbote schaltet für die Schrift des Unternehmens die Features aus, die Buchstabenfolgen ersetzen (liga, clig, dlig, hlig, calt, rlig), in beiden Generatoren; damit entfallen auch gewöhnliche Ligaturen wie „fi“. Nicht ausgeschaltet sind die Features, die Glyphen zusammensetzen und an die Sprache anpassen (ccmp, locl) und die Unterschneidung: Eine Schrift, die dort Buchstaben ersetzt, druckt, was sie vorsieht.
- **Zeilenhöhe:** Die Höhen der Zeilen setzt das Stylesheet, nicht die Schrift. Eine Schrift mit ungewöhnlich hohen Ober- und Unterlängen kann in engen Zeilen wie dem Fuß dichter wirken; ein Ausdruck auf Papier zeigt es.

### Warum eigene Einstellungen und kein Briefkopf

ERPNext kennt den „Briefkopf“ (Letter Head): freies HTML für Kopf und Fuß. Briefbote nutzt ihn nicht, aus drei Gründen. Die Stellen von Anschriftfeld, Informationsblock und Marken hängen an der Form des Briefs, nicht an einem Bild; die Pflichtangaben zum Unternehmen müssen vollständig und in der Sprache des Dokuments gedruckt werden, was nur aus einzelnen Feldern geht; und der Nachweis der CI kann einzelne Felder prüfen, freies HTML nicht. Wer einen Briefkopf in ERPNext gewählt hat, sieht ihn auf den Formaten von Briefbote nicht; Logo und Angaben kommen aus den Einstellungen.

## Einrichtung ohne Oberfläche

Wer eine Site mit Skripten einrichtet, setzt Briefbote über die REST-API von Frappe. Jedes Feld der Einstellungen ist über die API setzbar; die Tabellen gehen als Listen mit:

```bash
curl -X POST https://<site>/api/resource/Business%20Document%20Settings \
  -H "Authorization: token <api-key>:<api-secret>" -H "Content-Type: application/json" \
  -d '{
    "company": "Beispiel GmbH",
    "letter_form": "B",
    "stationery": "Blank paper",
    "logo": "/files/logo.svg",
    "accent_color": "#0B6E99",
    "font": "Inter (embedded)",
    "logo_position": "Right",
    "logo_height": 18,
    "registered_office": "Musterstadt",
    "register_court": "Amtsgericht Musterstadt",
    "register_number": "HRB 99999",
    "managing_directors": "Erika Mustermann\nMax Mustermann",
    "tax_number": "12/345/67890",
    "bank_accounts": [{"bank_account": "Geschäftskonto - Beispielbank"}],
    "timesheet_annex": "With the invoice",
    "person_display": "Name",
    "time_unit": "Hour"
  }'
```

Die Werte der Auswahlfelder sind die englischen Werte der Tabelle oben („Blank paper“, „Pre-printed letter paper“, „Right“, „Left“, „Inter (embedded)“, „System sans-serif“, „Company font“, „With the invoice“, „Separate document“, „Not printed“, „Name“, „Initials“, „Role“, „None“); das Logo und die Schriftdateien (`font_regular`, `font_bold`) sind Adressen von Dateien der Site (`file_url` eines File). Ändern geht mit `PUT /api/resource/Business%20Document%20Settings/<Unternehmen>`.

### Steuerfälle nach Regel

`apply_tax_cases` gibt jeder Steuervorlage des Unternehmens, die noch keinen Steuerfall hat, den Fall, den die Regel für ihren Titel kennt, und legt die Einstellungen an, wo es keine gibt; vorhandene Zeilen bleiben, wie sie sind:

```bash
curl -X POST https://<site>/api/method/briefbote.briefbote.setup.apply_tax_cases \
  -H "Authorization: token <api-key>:<api-secret>" -d "company=Beispiel GmbH"
```

Die Regel (`briefbote/setup/tax_cases.py`) kennt die Titel, die der Einrichtungsassistent von ERPNext 16 einem Unternehmen in Deutschland gibt, für SKR03, SKR04 und den Standard-Kontenrahmen gleich (`erpnext/setup/setup_wizard/data/country_wise_tax.json`):

| Vorlage für Verkaufssteuern | Steuerfall |
|---|---|
| Lieferung oder sonstige Leistung im Inland | Im Inland steuerpflichtig |
| Lieferung an Unternehmen in der EU | Innergemeinschaftliche Lieferung |
| Sonstige Leistung an Unternehmen in der EU | Leistung an Unternehmen in einem anderen EU-Staat |
| Lieferung oder sonstige Leistung an nicht-Unternehmen in der EU | Im Inland steuerpflichtig |
| Lieferung in Drittland | Ausfuhrlieferung |
| Sonstige Leistung an Unternehmen in Drittland | Leistung an Unternehmen außerhalb der EU |
| Sonstige Leistung an nicht-Unternehmen in Drittland | Im Inland steuerpflichtig |
| Bauleistungen nach § 13b UStG | Steuerschuldnerschaft des Leistungsempfängers im Inland |

| Vorlage für Einkaufssteuern | Steuerfall |
|---|---|
| Lieferung aus dem Inland | Im Inland steuerpflichtig |
| Sonstige Leistung aus dem Inland | Im Inland steuerpflichtig |
| Bauleistungen nach § 13b UStG | Steuerschuldnerschaft des Leistungsempfängers im Inland |

Bewusst ohne Fall bleiben „Nullsteuersatz nach § 12 Abs. 3 UStG“ (ein steuerpflichtiger Umsatz zum Satz von 0 %, dessen Rechnung den Satz nennen muss; Briefbote druckt diesen Fall noch nicht eigens) und die Einkäufe aus der EU und aus Drittländern (eine Gutschrift an einen Lieferanten im Ausland folgt den Vorschriften seines Staats). Eine eigene Vorlage bekommt ihren Fall als Zeile der Einstellungen.

### Prüfen, was fehlt

`check` sagt, was einem Unternehmen für seine Ausdrucke fehlt: Einstellungen, Anschrift, USt-IdNr. oder Steuernummer (Fehler), Sitz, Registergericht und -nummer, Geschäftsführung, Bankkonto, Angaben, die in einem Block des Fußes mehr als vier Zeilen brauchen, Steuervorlagen ohne Fall, eine Schrift des Unternehmens, deren Dateien fehlen, sich nicht verwenden lassen, Ziffern verschiedener Breite haben oder das Einbetten untersagen (Warnung), Logo, Einkaufsvorlagen ohne Fall (Hinweis). Eine leere Liste heißt: nichts fehlt.

Im Formular der Einstellungen Geschäftspost führt die Schaltfläche „Einstellungen prüfen“ dieselbe Prüfung aus und zeigt ihre Befunde in einem Dialog.


```bash
curl -X POST https://<site>/api/method/briefbote.briefbote.setup.check \
  -H "Authorization: token <api-key>:<api-secret>" -d "company=Beispiel GmbH"
# {"message": [{"level": "warning", "message": "No bank account is chosen; invoices ask for payment without one."}]}
```

Beide Methoden verlangen die Rolle Accounts Manager oder System Manager; die Meldungen kommen in der Sprache des Benutzers.

## Druckformat wählen

Die Druckformate von Briefbote stehen in der Liste „Druckformat“ mit dem Modul Briefbote: „Rechnung“ und „Leistungsnachweis“ für die Ausgangsrechnung, „Gutschrift“ für die Eingangsrechnung, „Angebot“ für das Angebot (Quotation) und „Auftragsbestätigung“ für den Kundenauftrag (Sales Order) und „Lieferschein“ für den Lieferschein (Delivery Note); ob der Lieferschein Preise und eine Empfangsbestätigung druckt, steht im Abschnitt „Lieferschein“ der Einstellungen, siehe [Lieferschein](lieferschein.md#einstellungen). Briefbote macht sich nicht von selbst zum Standard. Im Desk setzt man das Standard-Druckformat über „Customize Form“ des DocTypes, etwa der Sales Invoice (Feld Default Print Format). Ohne Oberfläche legt man dafür einen Property Setter an, wie es auch „Customize Form“ tut:

```bash
curl -X POST https://<site>/api/resource/Property%20Setter \
  -H "Authorization: token <api-key>:<api-secret>" -H "Content-Type: application/json" \
  -d '{"doctype_or_field": "DocType", "doc_type": "Sales Invoice", "property": "default_print_format",
       "property_type": "Data", "value": "Rechnung"}'
```

„Gutschrift“ wird nie das Standard-Druckformat der Purchase Invoice. Es druckt nur eine Eingangsrechnung, die als Abrechnung im Gutschriftsverfahren gekennzeichnet ist, und jede Site hat daneben gewöhnliche Eingangsrechnungen, die Rechnungen der Lieferanten. Wäre „Gutschrift“ der Standard, druckte jede gewöhnliche Eingangsrechnung, wo immer ein Ausdruck ohne gewähltes Format entsteht (Druckansicht, „PDF“, ein Anhang beim Versand, eine App, die den Beleg als PDF zeigt), statt ihres Inhalts nur den Block „Dieses Dokument ist unvollständig …“ mit dem Satz, dass sie nicht als Gutschrift gekennzeichnet ist. Man wählt „Gutschrift“ deshalb im Druckdialog einer gekennzeichneten Eingangsrechnung, siehe [Gutschrift](gutschrift.md#drucken). Dasselbe gilt für die Formate der Zahlung am Payment Entry, siehe Punkt 4 unter [Mahnungen](#mahnungen): Ein Format, das manche Belege seines DocTypes verweigert, wird nie dessen Standard. Hat eine Site „Gutschrift“ als Standard gesetzt, setzt man im Feld Default Print Format über „Customize Form“ der Purchase Invoice wieder ein Format, das jede Eingangsrechnung druckt, etwa „Purchase Invoice Classic“ von ERPNext, oder leert das Feld, dann druckt Frappe das generische Format „Standard“. In einer App oder einem Skript auf der Site selbst tut es `frappe.make_property_setter({"doctype": "Sales Invoice", "doctype_or_field": "DocType", "property": "default_print_format", "value": "Rechnung", "property_type": "Data"})`. In der Druckansicht schaltet die Auswahl des Briefkopfs zwischen leerem und vorgedrucktem Papier um: „Kein Briefkopf“ (`no_letterhead`) druckt das Format wie auf vorgedrucktem Briefpapier, aber nur, wenn die Site Briefköpfe zur Auswahl hat. Hat sie keinen, ist das Feld leer und Frappe meldet trotzdem „Kein Briefkopf“; dann bleibt es beim Papier der Einstellungen, und Vorschau, PDF und Druck zeigen Logo und Angaben zum Unternehmen.

Der PDF-Generator ist der der Druckeinstellungen von Frappe; die Formate von Briefbote drucken mit wkhtmltopdf und mit dem Generator auf Chromium-Basis denselben Inhalt; nur lange Tabellen können mit wkhtmltopdf anders umbrechen (siehe [Architektur](architektur.md#die-beiden-pdf-generatoren)). Das Druckbild der Referenz ist das des Generators auf Chromium-Basis.

### Drucken aus der Druckansicht

„Drucken“ in der Druckansicht (auch Strg+P dort und das Druckersymbol im Formular, das die Druckansicht öffnet) druckt bei den Formaten von Briefbote dasselbe PDF wie der Knopf „PDF“: mit Seitenumbrüchen, dem Tabellenkopf auf jeder Seite und „Seite n von N“. Während der Generator rechnet, zeigt der Desk „Das PDF wird für den Druck vorbereitet …“; dann öffnet sich der Druckdialog des Browsers. Es öffnet sich kein neues Fenster, ein Pop-up-Blocker greift also nicht. Gelingt der Druck nicht, sagt der Desk, dass man das PDF mit „PDF“ herunterladen und von dort drucken kann. Ein Druckserver und der Rohdruck in den Druckeinstellungen gehen vor und bleiben, wie Frappe sie vorsieht. Die Vorschau am Bildschirm zeigt keine Seitenzeile; Seitenzahlen gibt es erst auf Papier. Welche Wege es gibt und welche nachgewiesen sind, steht in der [Architektur](architektur.md#wege-aufs-papier).

## Was die Rechnung aus dem Beleg liest

- **Leistungszeitraum:** `from_date` und `to_date` der Ausgangsrechnung (Abschnitt „Subscription“) oder `service_start_date` und `service_end_date` je Position; sonst Lieferschein oder Rechnungsdatum, siehe [Rechnung](rechnung.md#leistungsdatum).
- **Bestellnummer des Kunden:** `po_no` und `po_date`.
- **Kundennummer:** die ID des Kunden, wenn sie vom Namen abweicht.
- **Sprache:** das Feld `language` der Ausgangsrechnung.
- **Grund einer Steuerbefreiung:** aus der Zeile des Steuerfalls; fehlt er dort, das Feld `tax_exemption_reason`, das erpnext_germany der Ausgangsrechnung gibt.
- **Verbraucher:** Kunde mit `customer_type` „Individual“.

## Mahnungen

Das Druckformat [Mahnung](mahnung.md) druckt Mahnungen (Dunning) von ERPNext. Empfohlen ist diese Einrichtung:

1. **Mahnarten ohne Zinsen und Gebühr:** In jeder Mahnart (Dunning Type) Zinssatz (Rate of Interest) und Mahngebühr (Dunning Fee) auf 0. Dann bucht ERPNext keine Zinsen ab der Fälligkeit, die über die Verzugszinsen des § 288 BGB hinausgehen könnten, und jede Mahnung erinnert nur an die offenen Rechnungen. Briefbote druckt die Stufen trotzdem als „Zahlungserinnerung“, „Mahnung“, „2. Mahnung“ und „Letzte Mahnung“.
2. **Basiszinssätze:** Die Tabelle „Basiszinssätze“ der Einstellungen Geschäftspost bringt die bis zum 25.11.2026 veröffentlichten Sätze mit. Zum 1. Januar und 1. Juli den neuen Satz der Bundesbank eintragen; `check` warnt, wenn er fehlt.
3. **Texte und Fristen:** Wer andere Titel, Texte oder Zahlungsfristen will, trägt sie je Stufe in die Tabelle „Mahnstufen“ ein; `{deadline}` im Text steht für den Tag, bis zu dem zu zahlen ist.
4. **Standard-Druckformat:** „Mahnung“ als Default Print Format der Mahnung (Dunning), wie oben für die Rechnung beschrieben. Für den Payment Entry gibt es keinen Standard aus Briefbote: „Zahlungsbestätigung“ und „Quittung“ bestätigen nur einen gebuchten Zahlungseingang eines Kunden, „Zahlungsavis“ meldet nur einen gebuchten Zahlungsausgang an einen Lieferanten. Als Standard druckte jede andere Zahlung statt ihres Inhalts nur den Befund „Dieses Dokument bestätigt nichts:“ bzw. „Dieses Dokument meldet keine Zahlung:“. Man wählt das Format im Druckdialog der Zahlung, siehe [Zahlungsbestätigung](zahlungsbestaetigung.md#drucken).

Wer Verzugszinsen oder die Pauschale von 40 Euro gegenüber Unternehmen fordern will, bucht sie in einer Mahnung, deren Rechnungen schon in Verzug sind, und höchstens in der Höhe, die die Seite [Mahnung](mahnung.md#verzugszinsen) beschreibt; Briefbote druckt sonst einen Befund statt der Forderung.
