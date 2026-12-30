# Einrichtung

Nach der Installation steht in der Leiste von ERPNext der Eintrag „Briefbote“. Er öffnet den Arbeitsbereich „Geschäftspost“ mit den Einstellungen und den Belegen und Stammdaten, die die Druckformate lesen. Den Eintrag sehen Benutzer mit einer der Rollen Accounts User, Accounts Manager oder System Manager.

## Einstellungen Geschäftspost

Je Unternehmen gibt es einen Satz Einstellungen (DocType „Business Document Settings“, auf Deutsch „Einstellungen Geschäftspost“). Ohne ihn drucken die Formate mit den Vorgaben: Form B, leeres Papier, Falzmarken und Rücksendeangabe, ohne Logo, ohne Bankangaben. Die Einstellungen halten nur, was die Darstellung betrifft; die rechtlichen und steuerlichen Angaben des Unternehmens führt ERP-Germany, siehe [Angaben des Unternehmens aus ERP-Germany](#angaben-des-unternehmens-aus-erp-germany). Ändern dürfen die Einstellungen Accounts Manager und System Manager, lesen auch Accounts User.

| Feld | Wofür |
|---|---|
| Unternehmen | für welches Unternehmen die Einstellungen gelten |
| Anschrift des Unternehmens | Anschrift für Rücksendeangabe und Fuß; leer: die Hauptanschrift des Unternehmens |
| Briefform | Form B (Anschriftfeld 45 mm unter der Oberkante) oder Form A (27 mm), siehe [DIN 5008](din-5008.md) |
| Papier | „Leeres Papier“: die Formate drucken Briefkopf und Fuß mit den Angaben zum Unternehmen. „Vorgedrucktes Briefpapier“: beides bleibt frei, der Inhalt steht an den Stellen der Norm |
| Logo | Bild im Briefkopf auf leerem Papier: PNG, JPEG oder SVG; ein SVG mit viewBox oder mit Breite und Höhe, auch so, wie ein Zeichenprogramm es exportiert. Es druckt in der Höhe der Einstellung und so breit, wie seine Proportionen es verlangen, höchstens so breit wie der Informationsblock (75 mm). Das Logo druckt aus einer öffentlichen Datei oder aus einer privaten, die an den Einstellungen dieses Unternehmens hängt, wie das Hochladen im Formular sie anlegt; eine private Datei, die an einem anderen Dokument hängt, druckt nicht, gleich wer druckt. Ohne Logo, oder wenn sich die Datei nicht lesen lässt oder nicht drucken darf, steht dort der Name des Unternehmens; die Prüfung der Einstellungen warnt dann |
| Falz- und Lochmarken drucken | die kurzen Striche am linken Rand, auf jeder Seite eines Ausdrucks: zwei Falzmarken an den Stellen der Briefform und die Lochmarke in der Mitte des Blatts, siehe [DIN 5008](din-5008.md#umsetzung); aus: keine Seite trägt sie |
| Rücksendeangabe drucken | das Unternehmen in einer Zeile über der Anschrift |
| Akzentfarbe | Farbe der Linien und, wo sie gegen Weiß gut lesbar ist, der Tabellenköpfe, als `#RRGGBB`; leer oder ungültig: Schwarz. Eine helle Akzentfarbe mit einem Kontrast unter 4,5 : 1 gegen Weiß (WCAG 2.2) bleibt für Linien und Marken; kleine Schrift wie die Tabellenköpfe bekommt einen dunkleren Ton derselben Farbe, der den Kontrast erreicht (`text_colour` in `briefbote/layout/theme.py`) |
| Schrift | „Inter (eingebettet)“ druckt auf jedem Server gleich; „Serifenlose Schrift des Systems“ nimmt Nimbus Sans, Liberation Sans, Arial oder Helvetica, was der Server hat |
| Stellung des Logos, Höhe des Logos (mm) | Logo rechts (Vorgabe) oder links im Briefkopf; die Höhe reicht höchstens bis 4 mm über das Anschriftfeld, bei Form B also 29 mm, bei Form A 11 mm |
| Bankkonten | Bankkonten des Unternehmens (DocType Bank Account mit `is_company_account`) für den Fuß und die Zahlungsaufforderung; IBAN aus dem Konto, Name und BIC aus der Bank |

Die Einstellungen nehmen nur Bankkonten des eigenen Unternehmens an. Steuerfälle halten sie nicht, sie kommen aus Steuerbote, siehe [Steuerfälle aus Steuerbote](#steuerfälle-aus-steuerbote); Sitz, Register, Geschäftsführung, Steuernummer und den Status als Kleinunternehmer auch nicht, sie kommen aus ERP-Germany. Auch SEPA-Lastschrift halten sie nicht: Mandate, Gläubiger-Identifikationsnummer und die Zahlungsweisen, die per Lastschrift eingezogen werden, führt Forderungsbote, siehe [SEPA-Lastschrift](#sepa-lastschrift).

### Gestaltung im Erscheinungsbild

Akzentfarbe, Schrift und Logo passen die Ausdrucke an das Erscheinungsbild eines Unternehmens an, ohne eine Vorlage zu ändern. Den Fuß setzt Briefbote selbst, in festen Blöcken und Spalten, siehe [Geschäftsbrief](geschaeftsbrief.md#der-fuß). Die Werte gehen geprüft in das Stylesheet (`briefbote/layout/theme.py`): Eine Farbe, die keine Hexadezimalfarbe ist, wird Schwarz, eine Logohöhe außerhalb des Briefkopfs wird begrenzt. Die Pflichtangaben im Fuß bleiben, was die [Geschäftsbrief](geschaeftsbrief.md)-Seite verlangt: Was ERP-Germany für den Tag des Belegs führt, steht im Fuß.

### Warum eigene Einstellungen und kein Briefkopf

ERPNext kennt den „Briefkopf“ (Letter Head): freies HTML für Kopf und Fuß. Briefbote nutzt ihn nicht, aus drei Gründen. Die Stellen von Anschriftfeld, Informationsblock und Marken hängen an der Form des Briefs, nicht an einem Bild; die Pflichtangaben zum Unternehmen müssen vollständig und in der Sprache des Dokuments gedruckt werden, was nur aus einzelnen Feldern geht; und der Nachweis der CI kann einzelne Felder prüfen, freies HTML nicht. Wer einen Briefkopf in ERPNext gewählt hat, sieht ihn auf den Formaten von Briefbote nicht; Logo und Angaben kommen aus den Einstellungen.

### SEPA-Lastschrift

SEPA-Lastschrift richtet [Forderungsbote](https://github.com/encircle360-oss/forderungsbote) ein, die App der Familie für die Forderung nach der Rechnung; Briefbote liest von ihr, was eine Rechnung über die Lastschrift druckt ([Rechnung](rechnung.md#sepa-lastschrift)). In Forderungsbote:

1. **Zahlungsweise:** eine Zahlungsweise (Mode of Payment) für die Lastschrift, etwa „SEPA-Lastschrift“, Typ „Bank“, mit der Markierung „Einzug per SEPA-Lastschrift“ (`sepa_direct_debit`). Diese Markierung ist die eine Angabe, die jede App liest.
2. **Zahlungsbedingung und Vorlage:** eine Zahlungsbedingung (Payment Term) mit dieser Zahlungsweise und eine Zahlungsbedingungsvorlage (Payment Terms Template) mit ihr, beim Kunden eingetragen oder in der Rechnung gewählt. ERPNext übernimmt die Zahlungsweise in jede Zeile des Zahlungsplans.
3. **Gläubiger-Identifikationsnummer:** im Unternehmen (Company) im Feld „Gläubiger-Identifikationsnummer“ (`sepa_creditor_identifier`); Forderungsbote prüft Aufbau und Prüfziffern.
4. **Bankkonto und SEPA-Mandat des Kunden:** ein Bankkonto des Kunden mit IBAN und je Kunde das Mandat, das er dem Unternehmen erteilt hat (DocType „SEPA Mandate“), auch mehrere mit einem Standard.
5. **Mandat der Rechnung:** Das Feld „SEPA-Mandat“ (`sepa_mandate`) der Ausgangsrechnung nennt das Mandat, unter dem sie eingezogen wird; ein Entwurf ohne eigene Wahl bekommt beim Speichern das einzige oder das Standardmandat des Kunden. Mit eu_einvoice schreibt Forderungsbote die Lastschrift in die E-Rechnung einer Rechnung, die ganz per Lastschrift eingezogen wird.

Wie Forderungsbote das im Einzelnen tut, steht in seiner Dokumentation. Briefbote fragt beim Drucken Forderungsbote, ob die Zahlungsweise einer Rate per Lastschrift eingezogen wird (`forderungsbote.api.is_sepa_direct_debit`), und liest die Gläubiger-Identifikationsnummer des Unternehmens und das Mandat der Rechnung mit ihrem Namen aus Feld und DocType von Forderungsbote, so wie es Kunde, Anschrift und Bankkonto liest: Dieselbe Rechnung druckt für jeden gleich, der sie druckt, auch für einen Kunden im Portal. Fehlt die Nummer oder nennt die Rechnung kein Mandat, druckt sie die Ankündigung ohne diese Angaben mit einem Befund.

**Ohne Forderungsbote** wird keine Zahlungsweise per Lastschrift eingezogen: Jede Rechnung bittet um Überweisung und kündigt keine Lastschrift an, und die [Prüfung](#prüfen-was-fehlt) sagt das als Hinweis. Rechnungen, Angebote und alle anderen Belege drucken ohne Forderungsbote wie sonst.

#### Von einer früheren Version

Bis Version 0.4.1 führte Briefbote die SEPA-Mandate, das Feld „SEPA-Mandat“ der Rechnung, die Gläubiger-Identifikationsnummer und die Zahlungsweise für SEPA-Lastschrift selbst. Die Aktualisierung gibt sie in der Reihenfolge ab, die Forderungsbote vorschreibt. **Empfohlen ist, Forderungsbote zu installieren, bevor Briefbote aktualisiert wird**: Dann übernimmt Forderungsbote bei seiner Installation die Einstellungen, und die Aktualisierung von Briefbote übergibt DocType und Feld, ohne dass es eine Zeit ohne Lastschrift gibt.

- **Mit Forderungsbote:** Vor dem Abgleich der Dateien (`bench migrate`) bekommen der DocType SEPA Mandate und das Feld der Rechnung das Modul von Forderungsbote; die Mandate, ihre Versionen und die Verweise der Rechnungen bleiben, wie sie sind. Die Gläubiger-Identifikationsnummer jedes Unternehmens geht in das Feld des Unternehmens, wo es dort keine hat; hat es dort schon eine andere, bleibt diese, und die Aktualisierung nennt beide. Die Zahlungsweise für SEPA-Lastschrift bekommt die Markierung „Einzug per SEPA-Lastschrift“. Danach liefert Briefbote weder DocType noch Feld noch Hooks aus. Das gilt gleich, ob Forderungsbote vor oder nach Briefbote auf die Site kam. Ist das installierte Forderungsbote zu alt (es beschreibt die Schnittstelle 1 nicht), bricht die Aktualisierung ab und sagt, dass zuerst Forderungsbote zu aktualisieren ist.
- **Ohne Forderungsbote, mit Mandaten oder Lastschrift-Einstellungen:** Die Aktualisierung bricht ab und sagt, was zu tun ist: Forderungsbote installieren (`bench --site <site> install-app forderungsbote`), das die Mandate und Einstellungen übernimmt, dann `bench migrate` erneut. Die Daten bleiben dabei unverändert. Frappe kennt für diese Zeit aber keinen Wartungsmodus: Der neue Code von Briefbote läuft schon, und bis Forderungsbote installiert ist, bitten Rechnungen um Überweisung statt die Lastschrift anzukündigen.
- **Ohne Forderungsbote und ohne beides:** Das Feld „SEPA-Mandat“ der Rechnung entfällt; Spalte und leere Tabelle bleiben in der Datenbank, und ein später installiertes Forderungsbote findet sie.

**Eine Markierung für die ganze Site.** Die Zahlungsweise für SEPA-Lastschrift war eine Einstellung je Unternehmen; die Markierung an der Zahlungsweise gilt für alle Unternehmen der Site. Nutzt ein Unternehmen dieselbe Zahlungsweise in seinen Zahlungsbedingungen, ohne sie als seine Lastschrift genannt zu haben, kündigen seine Rechnungen von da an eine Lastschrift an. Die Aktualisierung nennt jedes solche Unternehmen in ihrer Ausgabe und im Fehlerprotokoll (Error Log, Titel „Briefbote: SEPA direct debit handed over to Forderungsbote“). Soll es nicht per Lastschrift einziehen, bekommt es eine eigene Zahlungsweise ohne die Markierung in seinen Zahlungsbedingungen.

Frappe behält die Spalten der entfallenen Felder der Einstellungen Geschäftspost in der Datenbank; Forderungsbote liest sie bei seiner Installation mit ihrem Namen. Weder `bench trim-tables` noch `bench trim-database` darf laufen, bevor Forderungsbote installiert ist und übernommen hat: Beide entfernen Spalten und Tabellen entfallener Felder und DocTypes und damit, was Forderungsbote noch übernehmen soll.

Die Mahnstufen der früheren Einstellungen (Titel, Text, Tage bis zur Zahlung, Stufen über der dritten) übernimmt Forderungsbote, wenn ein Unternehmen auf der Liste der Mahnarten „Deutsche Mahnstufen laden“ (Load German Levels) wählt; den automatischen Abruf des Basiszinssatzes schaltet die Aktualisierung von Briefbote in der Reihe von Forderungsbote ein, wo ein Unternehmen ihn eingeschaltet hatte. Was Forderungsbote nicht übernehmen kann, nennt seine Prüfung der Einstellungen. Auch deshalb darf keiner der beiden Befehle laufen, bevor jedes Unternehmen seine Stufen geladen hat.

#### Deinstallation

- **Briefbote entfernen** (`bench --site <site> uninstall-app briefbote`): Mandate, Gläubiger-Identifikationsnummern, Mahnstufen und Mahnungen gehören Forderungsbote und bleiben. Mit Briefbote geht das Feld „Verbraucher auf Verzug hingewiesen“ der Ausgangsrechnung; Forderungsbote bekommt dann auf seine Frage nach dem Hinweis an Verbraucher keine Antwort mehr und zählt die 30 Tage gegenüber Verbrauchern für keine Rechnung ([Mahnung](mahnung.md#der-hinweis-an-verbraucher)). Mahnungen druckt danach wieder ERPNexts eigenes Druckformat, das den Namen der Mahnart als Überschrift druckt; die Prüfung von Forderungsbote nennt das.
- **Forderungsbote entfernen:** Forderungsbote verweigert seine Deinstallation, solange es SEPA-Mandate oder Mahnungen mit Zinszeiträumen gibt, und nennt ihre Zahl; beides sind Unterlagen, die ein Unternehmen aufbewahren muss. Wer es trotzdem entfernt, exportiert sie vorher und setzt in der Site-Konfiguration `forderungsbote_remove_records` auf 1. Danach druckt Briefbote ohne Lastschrift, Mandat und Gläubiger-Identifikationsnummer, und eine Mahnung mit Zinsen oder Gebühr druckt einen Befund statt der Forderung ([Mahnung](mahnung.md#befunde-statt-einer-forderung)).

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

Die Werte der Auswahlfelder sind die englischen Werte der Tabelle oben („Blank paper“, „Pre-printed letter paper“, „Right“, „Left“, „Inter (embedded)“, „System sans-serif“, „With the invoice“, „Separate document“, „Not printed“, „Name“, „Initials“, „Role“, „None“); das Logo ist die Adresse einer Datei der Site (`file_url` eines File). Ändern geht mit `PUT /api/resource/Business%20Document%20Settings/<Unternehmen>`.

### Steuerfälle aus Steuerbote

Welcher Steuerfall eine Vorlage für Verkaufs- oder Einkaufssteuern ist, hält [Steuerbote](https://github.com/encircle360-oss/steuerbote) an der Vorlage selbst: im Feld „Steuerfall“ (`steuerbote_tax_case`) mit der Umsatzsteuerkategorie der E-Rechnung (`steuerbote_vat_category`) und dem Schlüssel des Pflichthinweises (`steuerbote_tax_notice`), die daraus folgen. Steuerbote bringt Vorgaben für die Vorlagen, die ERPNext für SKR03 und SKR04 anlegt, und prüft jede Vorlage in „Steuerbote einrichten“. Briefbote liest die drei Felder mit ihrem Namen und druckt den Hinweis zum Schlüssel in seinem Wortlaut, siehe [Rechnung](rechnung.md#steuerfälle-und-hinweise); den Grund der Steuerbefreiung einer Gutschrift liest es aus dem Feld `steuerbote_tax_exemption_reason` der Vorlage für Einkaufssteuern. Ohne Steuerbote fehlen die Felder: Jede Rechnung druckt die Steuer, die sie bucht, und keinen Hinweis eines Steuerfalls, und die Prüfung sagt, dass Steuerbote die Einordnung bringt (Warnung). Ist Steuerbote installiert, fehlen aber seine Felder, meldet die Prüfung das als Fehler und verlangt `bench migrate`.

Ob ein Unternehmen Kleinunternehmer ist (§ 19 UStG), fragt Briefbote beim Drucken ERP-Germany (`erp_germany.identity.is_small_business`, die Besteuerung des Unternehmens je Zeitraum), für den letzten Tag der Leistung, die der Beleg nennt, sonst für sein Datum; andere Apps fragt es nicht mehr, auch Steuerbote nicht, das den Status an ERP-Germany abgegeben hat. Kennt ERP-Germany für den Tag keine Zeile der Besteuerung, oder ist ERP-Germany nicht installiert, zu alt oder noch nicht eingerichtet, druckt die Rechnung wie die eines regelbesteuerten Unternehmens, aber mit dem Befund, dass der Status für diesen Tag fehlt und in ERP-Germany zu pflegen ist; ebenso Angebot, Auftragsbestätigung, Proforma-Rechnung und ein Lieferschein mit Preisen, deren Befund „Dieses Dokument ist unvollständig und darf so nicht versandt werden:“ überschreibt; die Prüfung der Einstellungen warnt, wenn er für heute fehlt.

### Angaben des Unternehmens aus ERP-Germany

Die rechtliche und steuerliche Identität eines Unternehmens führt [ERP-Germany](https://github.com/encircle360-oss/erp-germany) am Unternehmen selbst, auf dem Reiter „Recht und Steuern“: Rechtsform, Sitz, Register, Geschäftsführung, Vorstand und Aufsichtsrat mit ihrer Amtszeit, persönlich haftende Gesellschafter, steuerliche Registrierungen mit der eigenen USt-IdNr. und die Besteuerung je Zeitraum (Seite „Schnittstellen“ von ERP-Germany). Briefbote liest von dort, was es druckt, für den Tag des Belegs (Rechnungs-, Buchungs- oder Belegdatum), mit `erp_germany.identity.legal_block`: Eine alte Rechnung druckt die Geschäftsführung und die USt-IdNr., die an ihrem Tag galten. Gedruckt werden Sitz, Registergericht und Registernummer, Geschäftsführung, Vorstand (mit Vorsitz), persönlich haftende Gesellschafter mit ihren Angaben (§§ 125a, 177a HGB), Vorsitz des Aufsichtsrats, USt-IdNr. und Steuernummer (die für die Umsatzsteuer, sonst die für alle Steuern); Kapitalangaben druckt der Fuß nicht. Die USt-IdNr. im Informationsblock („Unsere USt-IdNr.“) kommt ebenso aus ERP-Germany für den Tag des Belegs. Briefbote importiert ERP-Germany nie und prüft beim Drucken mit `erp_germany.identity.describe()`, ob ERP-Germany Schnittstelle 1 der Identität mit `legal_block`, `vat_id` und `is_small_business` beschreibt und ihre Felder am Unternehmen schon hat (`briefbote/setup/identity_source.py`).

**Ein fehlender Sitz.** Nennt ERP-Germany keinen Sitz des Unternehmens, obwohl seine Rechtsform einen verlangt (jede außer Einzelunternehmen, GbR und „Other“) oder es eine Registernummer hat, steht derselbe Befund unter dem Kopf der ersten Seite.

**Ein Tag ohne Angabe.** Führt ERP-Germany Geschäftsführung, Vorstand oder persönlich haftende Gesellschafter des Unternehmens, aber niemanden davon am Tag des Belegs im Amt, etwa für einen Beleg vor der ersten Amtszeit, oder führt es USt-IdNr. oder Steuernummern, aber keine am Tag des Belegs gültige, steht unter dem Kopf der ersten Seite ein Befund, der das mit dem Tag nennt, statt eines still kürzeren Fußes. Eine Rechnung nennt die fehlende Nummer dann nur dort, nicht ein zweites Mal unter ihren eigenen Befunden; ebenso, wenn die Quelle fehlt.

**Ohne ERP-Germany, mit einem zu alten ERP-Germany** (jedes Release bis 16.64.1-4 hat die Identität noch nicht) **oder bevor ERP-Germany seine Felder angelegt hat**, druckt Briefbote weiter: Name, Anschrift und Kontakt des Unternehmens, die USt-IdNr. aus dem Feld `tax_id` von ERPNext, Registerart, Registernummer und Registergericht aus den Feldern des Unternehmens, wo erpnext_germany sie anlegt, und die Bankverbindung. Sitz, Geschäftsführung, Vorstand, Aufsichtsrat und Steuernummer fehlen dann, und unter dem Kopf der ersten Seite steht in einem rot umrahmten Befund, dass sie fehlen und warum: ERP-Germany installieren, aktualisieren oder `bench migrate` ausführen. Auf vorgedrucktem Briefpapier trägt der Briefbogen die Angaben, dort steht kein Befund. Jede Rechnung trägt dazu den Befund, dass der Kleinunternehmerstatus unbekannt ist, und die Prüfung der Einstellungen nennt die fehlende Quelle als Fehler.

**Von einer früheren Version: zuerst die Besteuerung eintragen.** Ab dieser Version kommt der Kleinunternehmerstatus nur noch aus ERP-Germany. Kennt ERP-Germany für einen Tag keine Besteuerung des Unternehmens, trägt jede Rechnung, jedes Angebot, jede Auftragsbestätigung, jede Proforma-Rechnung und jeder Lieferschein mit Preisen dieses Tags den Befund, dass der Status unbekannt ist, und darf so nicht versandt werden. Nach der Aktualisierung also am Reiter „Recht und Steuern“ jedes Unternehmens die Besteuerung eintragen (Kleinunternehmer ja oder nein, Soll- oder Ist-Versteuerung); eine Zeile ohne Ende genügt. Die Ausgabe von `bench migrate` nennt jedes Unternehmen, dem sie fehlt.

Bis Version 0.4.1 hielten die Einstellungen Sitz, Registergericht, Registernummer, Steuernummer, Geschäftsführer, Vorstand und Vorsitz des Aufsichtsrats selbst. Diese Felder gibt es dort nicht mehr; Frappe behält ihre Spalten, die Werte bleiben lesbar. Die Aktualisierung übergibt sie an ERP-Germany, wie ERP-Germany es für die Übernahme durch eine Schwester-App beschreibt: im Patch `briefbote.patches.hand_particulars_to_erp_germany` nach dem Abgleich der Dateien (`post_model_sync`), der vorher `erp_germany.install.ensure_identity_schema()` aufruft, damit die Felder im selben Lauf da sind, dann je Unternehmen in einem eigenen Savepoint das Unternehmen lädt, nur leere Felder setzt und Zeilen nur dort anhängt, wo die Tabelle für diese Funktion noch leer ist, und es mit allen Prüfungen von ERP-Germany speichert. Ist Steuerbote installiert und hat seine eigenen, reicheren Angaben (Gültigkeit, Bundesland, Finanzamt) noch nicht übergeben (Patch `steuerbote.patches.move_the_identity_to_erp_germany`), tritt der Patch zurück. Dieselbe Übergabe läuft nach jedem `bench migrate` noch einmal (Hook `after_migrate`) und nimmt, was danach noch leer ist, so dass auch eine Site, die ERP-Germany erst später installiert, die Werte mit ihrem nächsten `bench migrate` übergibt. Jede Angabe jedes Unternehmens geht genau einmal: Ein Standardwert von Frappe unter einem eigenen Elternschlüssel (`briefbote_identity_handover`), den Frappe an keine Sitzung eines Benutzers schickt, hält fest, dass sie übergegangen ist, schon da war, abwich oder abgelehnt wurde; ein späteres `bench migrate` lässt sie in Ruhe, auch wenn sie am Unternehmen gelöscht oder geändert wurde. Beim Entfernen von Briefbote gehen diese Einträge mit. Im Einzelnen:

- Sitz in das Feld Sitz; eine Registernummer wie „HRB 12345“ als Registerart und Registernummer, nur wenn sie mit einer Registerart von ERP-Germany beginnt; das Registergericht in ein Textfeld wie geschrieben, in die Liste der Registergerichte von erpnext_germany nur, wenn genau ein Eintrag dasselbe Gericht nennt (mit oder ohne „Amtsgericht“).
- Geschäftsführer als „Managing Director“, Vorstand als „Executive Board Member“ und, mit „(Vorsitz)“, „(Vorsitzender)“ oder „(Vorsitzende)“ hinter dem Namen, als „Executive Board Chair“, Vorsitz des Aufsichtsrats als „Supervisory Board Chair“, nur wenn das Unternehmen noch niemanden in dieser Funktion führt.
- Die Steuernummer als steuerliche Registrierung „Tax Number“ für alle Steuern, nur wenn das Unternehmen noch keine Steuernummer führt und die Prüfung von ERP-Germany (`erp_germany.tax_ids.validate`) ohne Bundesland nichts Blockierendes findet. Eine Steuernummer in der Form des Bescheids braucht ihr Bundesland, das die Einstellungen nie hatten; sie bleibt dann in den Einstellungen und ist am Unternehmen mit Bundesland einzutragen. Die 13-stellige Form nennt ihr Bundesland selbst.
- Geschäftsführung und Steuernummer brauchen einen ersten Tag; die Einstellungen hatten keinen. Er ist das Gründungsdatum des Unternehmens (Date of Establishment, ersatzweise Date of Incorporation), sonst der 1. Januar des Jahres des frühesten datierten Belegs, den Briefbote für das Unternehmen druckt (Angebot, Kundenauftrag, Lieferschein, Ausgangsrechnung, Bestellung, Mahnung, Zahlung, Geschäftsbrief), sonst der 1. Januar des Jahres, in dem das Unternehmen in ERPNext angelegt wurde, nie der Tag der Übergabe; Steuerbote nimmt dieselbe Regel. Der abgeleitete Tag steht in der Ausgabe von `bench migrate`, und jede so geschriebene Zeile trägt die Markierung „Erster Tag abgeleitet“ (`first_day_derived`) von ERP-Germany, wo dessen `describe()` sie anbietet; ERP-Germany listet sie zum Bestätigen, bis jemand die Markierung entfernt oder den ersten Tag ändert. Zeilen hängt die Übergabe nur an eine Tabelle an, die noch keine Zeile hat.

Was nicht übergeht, nennt die Übergabe in der Ausgabe von `bench migrate` und im Fehlerprotokoll („Briefbote: particulars of the company handed to ERP-Germany“), mit Unternehmen und Angabe, nie mit einem Wert: ein Feld, das schon einen anderen Wert hat (der bleibt), eine Registernummer ohne Registerart, ein Registergericht ohne passenden Eintrag, eine Steuernummer, die die Prüfung von ERP-Germany ablehnt, mit deren Code, und den ersten Tag, ab dem Geschäftsführung und Steuernummer übernommen sind. Lässt sich ein Unternehmen mit allen Angaben nicht speichern, geht jede Angabe für sich, so dass eine abgelehnte die übrigen nicht aufhält. Eine Angabe, die ERP-Germany ablehnt, nennt die Ausgabe ohne Wert; den Grund, den ERP-Germany nennt, schreibt die Übergabe ins Fehlerprotokoll („Briefbote: particular refused by ERP-Germany“). Dieser Grund kann den abgelehnten Wert enthalten; das Fehlerprotokoll lesen nur System Manager. Was in den Einstellungen steht und ERP-Germany nicht führt (Sitz, Register, Geschäftsführung, Steuernummer), zeigt die Prüfung der Einstellungen mit seinem Wert und sagt, wo es einzutragen ist. Ein zweiter Lauf ändert nichts und schreibt ins Fehlerprotokoll nur, was dort noch nicht steht. Bis zur Übergabe fehlen die Angaben im Fuß und der Befund steht, denn ohne ERP-Germany gibt es keine Quelle mehr, die Briefbote liest. Empfohlen ist, ERP-Germany mit seiner Identität vor dieser Version von Briefbote zu installieren. Wer Briefbote entfernt, bevor ERP-Germany die Angaben übernommen hat, verliert sie: Frappe löscht beim Entfernen die Tabelle der Einstellungen mit den alten Werten.

### Prüfen, was fehlt

`check` sagt, was einem Unternehmen für seine Ausdrucke fehlt: Einstellungen, Anschrift, USt-IdNr. oder Steuernummer, ERP-Germany, wo es die Identität nicht führt (Fehler), Sitz, Registergericht und -nummer, Geschäftsführung (am Reiter „Recht und Steuern“), Bankkonto, Angaben, die in einem Block des Fußes mehr als vier Zeilen brauchen, Verkaufsvorlagen ohne Steuerfall in Steuerbote oder, ohne Steuerbote, dass die Einordnung fehlt, Mahnstufen ohne Mahntext und Mahnarten ohne Stufe von Forderungsbote (Warnung), Logo, Einkaufsvorlagen ohne Steuerfall und, ohne Forderungsbote, dass keine Rechnung eine SEPA-Lastschrift ankündigt und keine Mahnung etwas fordert (Hinweis). Eine leere Liste heißt: nichts fehlt.

Im Formular der Einstellungen Geschäftspost führt die Schaltfläche „Einstellungen prüfen“ dieselbe Prüfung aus und zeigt ihre Befunde in einem Dialog.


```bash
curl -X POST https://<site>/api/method/briefbote.briefbote.setup.check \
  -H "Authorization: token <api-key>:<api-secret>" -d "company=Beispiel GmbH"
# {"message": [{"level": "warning", "message": "No bank account is chosen; invoices ask for payment without one."}]}
```

Beide Methoden verlangen die Rolle Accounts Manager oder System Manager und das Recht, das Unternehmen zu lesen: Wer über Benutzerberechtigungen (User Permission auf Company) auf einzelne Unternehmen beschränkt ist, prüft und richtet nur diese ein; für ein anderes Unternehmen lehnen beide ab, bevor sie etwas davon lesen. Die Meldungen kommen in der Sprache des Benutzers.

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
- **Steuerfall:** die Felder `steuerbote_vat_category` und `steuerbote_tax_notice` der Vorlage für Verkaufssteuern (`taxes_and_charges`), die Steuerbote setzt; **Kleinunternehmer** am Tag der Rechnung: `steuerbote.steuerbote.tax_cases.is_small_business`, zur Laufzeit aufgerufen, wo Steuerbote installiert ist.
- **Grund einer Steuerbefreiung:** das Feld `tax_exemption_reason`, das erpnext_germany aus der Vorlage für Verkaufssteuern in die Ausgangsrechnung holt.
- **Verbraucher:** Kunde mit der Markierung „Verbraucher“ (`consumer`) von Forderungsbote, ohne Forderungsbote ein Kunde mit `customer_type` „Individual“.
- **SEPA-Lastschrift:** `mode_of_payment` jeder Zeile des Zahlungsplans (`payment_schedule`), mit `forderungsbote.api.is_sepa_direct_debit` gefragt, das Mandat aus `sepa_mandate` und die Gläubiger-Identifikationsnummer aus `sepa_creditor_identifier` des Unternehmens, alle von Forderungsbote, siehe [Rechnung](rechnung.md#sepa-lastschrift).

## Mahnungen

Das Druckformat [Mahnung](mahnung.md) druckt Mahnungen (Dunning) von ERPNext, wie [Forderungsbote](https://github.com/encircle360-oss/forderungsbote) sie nach seinen Mahnstufen erstellt und berechnet. Empfohlen ist diese Einrichtung:

1. **Forderungsbote:** installieren; ohne Forderungsbote fordert keine Mahnung etwas.
2. **Mahnstufen:** In Forderungsbote „Load German Levels“ in der Liste der Mahnarten (Dunning Type) für jedes Unternehmen; das legt Zahlungserinnerung, 1. und 2. Mahnung für Unternehmen und Verbraucher mit Tagen, Zinsen, Pauschale und Mahntexten je Sprache an, benannt mit dem Kürzel des Unternehmens. Den gedruckten Titel (Feld „Printed Title“ des Mahntexts), den Mahntext (Dunning Letter Text, mit Anrede und Zahlungsfrist) und die Tage einer Stufe ändert man an ihrer Mahnart; die Mahnung druckt sie, wie sie sind. Die Prüfung der Einstellungen warnt vor einer Stufe ohne Mahntext und einer Mahnart ohne Stufe, weil deren Mahnungen nichts fordern.
3. **Basiszinssatz:** führt Forderungsbote als Reihe mit jedem veröffentlichten Satz und ruft ihn auf Wunsch von der Deutschen Bundesbank ab; Briefbote hat dafür nichts einzurichten.
4. **Standard-Druckformat:** „Mahnung“ als Default Print Format der Mahnung (Dunning), wie oben für die Rechnung beschrieben (Customize Form oder Property Setter). ERPNexts „Dunning Letter“ und Frappes „Standard“ drucken den Namen der Mahnart mit dem Kürzel des Unternehmens als Überschrift; die Prüfung von Forderungsbote nennt jedes Unternehmen mit Stufen, solange eines davon Standard ist, und schweigt, sobald „Mahnung“ es ist. Für den Payment Entry gibt es keinen Standard aus Briefbote: „Zahlungsbestätigung“ und „Quittung“ bestätigen nur einen gebuchten Zahlungseingang eines Kunden, „Zahlungsavis“ meldet nur einen gebuchten Zahlungsausgang an einen Lieferanten. Als Standard druckte jede andere Zahlung statt ihres Inhalts nur den Befund „Dieses Dokument bestätigt nichts:“ bzw. „Dieses Dokument meldet keine Zahlung:“. Man wählt das Format im Druckdialog der Zahlung, siehe [Zahlungsbestätigung](zahlungsbestaetigung.md#drucken).

Verzugszinsen und Pauschale rechnet Forderungsbote nach der Stufe; die Mahnung druckt sie mit ihren Zeiträumen, siehe [Mahnung](mahnung.md#was-gedruckt-wird).
