# Roadmap

Ziel von Briefbote sind Druckformate für alle Geschäftsdokumente, die ein deutsches Unternehmen aus ERPNext druckt oder versendet; der [Katalog](katalog.md) zählt sie auf. Diese Seite ordnet sie zu Schritten, nach dem, was ein kleines Dienstleistungs- oder Handelsunternehmen zuerst braucht.

## Wann ein Schritt fertig ist

Ein Druckformat ist fertig, wenn

1. seine Seite unter `docs/` die Rechtsgrundlage jeder Angabe mit Quelle nennt, eine Prüfliste der Pflichtangaben hat und sagt, was strittig ist und wie Briefbote es löst;
2. der Nachweis der CI es für Belege druckt, die jeden Fall der Seite und das Layout fordern (eine Position, viele Positionen über mehrere Seiten, lange Texte und Namen, Anschrift im Ausland), mit beiden PDF-Generatoren, auf leerem und auf vorgedrucktem Papier, und alle Prüfungen grün sind: Seitenzahlen, Ränder, nichts übereinander, Tabellenkopf wiederholt, Summen bei ihrer Tabelle, Pflichtangaben vorhanden, Anschrift im Fenster;
3. jemand jede Seite des Artefakts `printouts` angesehen hat;
4. es deutsch und englisch druckt, jeder Text in `de.csv`;
5. ein Mensch mit Fachkenntnis Pflichtangaben und Hinweise geprüft hat.

## Stand

- **Fundament:** App, Tests, CI, Regeln für Beiträge. Fertig.
- **Version 0.1.0:** Rechnung und Gutschrift, Gestaltung, Leistungsnachweis und Einrichtung, im Image ERP-Germany seit 16.60.0-16. Veröffentlicht.
- **Version 0.1.1:** „Drucken“ gibt das PDF des Generators, Logo jeder Form, Rücksendeangabe, die in das Fenster passt, Steuerzeilen mit Bemessungsgrundlage auch bei den deutschen Steuervorlagen, Befunde bei fehlenden Pflichtangaben, Entwurf und Storno auf jeder Seite markiert, eine rechte Kante und Spalten nach Inhalt. Veröffentlicht.
- **Version 0.2.0:** Angebot, Auftragsbestätigung, Lieferschein, Zahlungserinnerung und Mahnung, Zahlungsbestätigung und Quittung, Bestellung; Basiszinssätze, Mahnstufen und Optionen des Lieferscheins in den Einstellungen. Veröffentlicht.
- **Version 0.2.1:** neuer Fuß in festem Raster, Schlusstexte nie allein auf einer Seite, Summen von Mahnung und Zahlungsbestätigung unter ihren Spalten, ohne Bankkonto ein Befund statt der Bitte um Überweisung, Seitenleiste mit allen Belegen, „Einstellungen prüfen“ im Formular, Beispiele im README. Veröffentlicht.
- **Version 0.3.0:** Geschäftsbrief für den Business Letter von erpnext_germany, Schlussrechnung mit Anzahlungsrechnung und Proforma-Rechnung, Zahlungsavis, Anfrage, Lieferantenrücksendung und Packliste; „vom“ bleibt in jedem Text bei seinem Datum. Veröffentlicht.
- **Version 0.3.1:** Falz- und Lochmarken auf jeder Seite eines Ausdrucks statt nur auf der ersten, mit beiden PDF-Generatoren. Veröffentlicht.
- **Version 0.3.2:** Der Eintrag in der Leiste links von ERPNext heißt „Briefbote“, der Name der App; er öffnet weiter den Arbeitsbereich „Geschäftspost“. Veröffentlicht.
- **Version 0.3.3:** Die Einrichtung empfiehlt „Gutschrift“ nicht mehr als Standard-Druckformat der Eingangsrechnung und „Zahlungsbestätigung“ oder „Quittung“ nicht mehr als Standard des Payment Entry. Als Standard druckte jede gewöhnliche Eingangsrechnung nur den Satz, dass sie nicht als Gutschrift gekennzeichnet ist, und jeder Zahlungsausgang nur den Satz, dass das Dokument nichts bestätigt. Man wählt diese Formate im Druckdialog einer gekennzeichneten Eingangsrechnung bzw. eines Zahlungseingangs eines Kunden, siehe [Gutschrift](gutschrift.md#drucken) und [Zahlungsbestätigung](zahlungsbestaetigung.md#drucken). Veröffentlicht.
- **Version 0.3.4:** Der Block „Über Briefbote“ im Arbeitsbereich „Geschäftspost“ verlinkt die Community auf Matrix. Das README zeigt oben die Figur des Briefboten, Badges und Beispiele der Druckformate und nennt ERP-Germany, zu dem Briefbote gehört; die Dokumentation nennt die Distribution ERP-Germany. Kein Druckformat ist geändert. Veröffentlicht.
- **Version 0.3.5:** Briefbote beachtet die Benutzerberechtigungen auf Unternehmen: Die Einrichtung ohne Desk prüft und richtet nur Unternehmen ein, die der Benutzer lesen darf; ein Logo druckt nur aus einer öffentlichen Datei oder einer, die an den Einstellungen seines Unternehmens hängt; ein Bild im Geschäftsbrief nur aus einer öffentlichen Datei oder einer am Brief, an seiner Vorlage oder an einem Brief desselben Unternehmens; ein Brief ohne Unternehmen druckt die Angaben des Standardunternehmens nur für den, der es lesen darf; die Einstellungen nehmen auch bei den Steuerfällen für Einkauf nur Vorlagen des eigenen Unternehmens an. Kein Druckformat ist geändert. Veröffentlicht.
- **Version 0.3.6:** Eine Rechnung kündigt die SEPA-Lastschrift der Raten an, deren Zahlungsweise die neue Einstellung „Zahlungsweise für SEPA-Lastschrift“ nennt, statt um Überweisung zu bitten, und bittet bei einem gemischten Zahlungsplan nur für die übrigen Raten um Überweisung, siehe [Rechnung](rechnung.md#sepa-lastschrift). Ohne die Einstellung druckt jede Rechnung wie bisher. Gläubiger-Identifikationsnummer und Mandatsreferenz druckt sie noch nicht. Veröffentlicht.
- **Version 0.4.0:** SEPA-Mandate je Unternehmen und Kunde (neuer DocType „SEPA-Mandat“), auch mehrere mit einem Standard, das Mandat der Rechnung im neuen Feld „SEPA-Mandat“ der Ausgangsrechnung und die Gläubiger-Identifikationsnummer in den Einstellungen Geschäftspost. Die Ankündigung einer Lastschrift nennt Art der Lastschrift, Mandatsreferenz, Gläubiger-Identifikationsnummer, das maskierte Konto des Kunden und den Fälligkeitstag statt „frühestens am“; fehlt die Nummer oder nennt die Rechnung kein Mandat, druckt sie einen Befund. Mit eu_einvoice trägt die E-Rechnung einer ganz per Lastschrift eingezogenen Rechnung Code 59 mit Mandat, Nummer und Konto, siehe [Rechnung](rechnung.md#sepa-lastschrift). Veröffentlicht.
- **Gestaltungssystem:** ein Stylesheet und die Teile eines Briefs nach [DIN 5008](din-5008.md) (Form A und B, Anschriftfeld, Informationsblock, Marken, Fuß mit den [Angaben zum Unternehmen](geschaeftsbrief.md), „Seite n von N“), Positionstabelle mit wiederholtem Kopf, Summen bei der letzten Position; [Einstellungen Geschäftspost](einrichtung.md) je Unternehmen. Da.
- **[Gutschrift](gutschrift.md):** Gutschrift im Gutschriftsverfahren aus der Eingangsrechnung mit Kennzeichen, Steuerfällen im Einkauf und Korrektur. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **Gestaltung je Unternehmen:** Akzentfarbe, Stellung und Höhe des Logos, Spalten des Fußes, eingebettete Schrift oder Schrift des Systems in den Einstellungen Geschäftspost, siehe [Einrichtung](einrichtung.md#gestaltung-im-erscheinungsbild). Da.
- **[Leistungsnachweis](leistungsnachweis.md):** die Stunden einer Rechnung aus ihren Stundenzetteln als Anlage oder eigenes Dokument, mit Summen je Projekt und Person und dem Abgleich mit den Positionen. Da.
- **SEPA-Mandate:** Gläubiger-Identifikationsnummer in den Einstellungen, SEPA-Mandate je Unternehmen und Kunde, auch mehrere mit einem Standard, das Mandat im Feld „SEPA-Mandat“ der Rechnung; die Ankündigung einer Lastschrift nennt Art, Mandat, Nummer, das maskierte Konto und den Fälligkeitstag, die E-Rechnung einer ganz per Lastschrift eingezogenen Rechnung trägt Code 59 mit Mandat, Nummer und Konto, siehe [Rechnung](rechnung.md#sepa-lastschrift). Da; offen ist die Prüfung des Wortlauts durch einen Menschen mit Fachkenntnis.
- **Einrichtung ohne Oberfläche:** Einstellungen über die API, Steuerfälle nach Regel, Prüfung je Unternehmen, siehe [Einrichtung](einrichtung.md#einrichtung-ohne-oberfläche). Da.
- **[Angebot](angebot.md) und [Auftragsbestätigung](auftragsbestaetigung.md):** aus Angebot und Kundenauftrag, mit Alternativen, Preisen je Einheit, Umsatzsteuer nach Satz und Bemessungsgrundlage aus den deutschen Vorlagen, Annahmefrist, Lieferterminen und Zahlungsbedingungen. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Lieferschein](lieferschein.md):** an die Lieferanschrift, mit Datum und Lieferdatum, Seriennummern und Chargen, Preisen und Empfangsbestätigung nach den Einstellungen, Rücklieferschein. Da.
- **[Zahlungserinnerung und Mahnung](mahnung.md):** aus der Mahnung von ERPNext, Titel und Texte je Stufe, Verzug nach § 286 BGB, Verzugszinsen und Pauschale nur, wo sie rechtmäßig sind, sonst ein Befund; Basiszinssätze in den Einstellungen. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Zahlungsbestätigung und Quittung](zahlungsbestaetigung.md):** aus dem gebuchten Zahlungseingang eines Kunden, mit den angerechneten Belegen, Abzügen und dem nicht zugeordneten Rest. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Bestellung](bestellung.md):** an den Lieferanten mit Lieferterminen, Artikelnummern, Lieferanschrift und der Umsatzsteuer des Lieferanten. Da.
- **[Geschäftsbrief](geschaeftsbrief-format.md):** freie Korrespondenz aus dem Business Letter von erpnext_germany, nur wo die App installiert ist, mit Vorlagen für einen allgemeinen Brief, ein Anschreiben und die Reklamation beim Lieferanten. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Anfrage](anfrage.md):** an den Lieferanten, für den ERPNext sie druckt, mit Positionen ohne Preise, unserer und seiner Artikelnummer, Bedarfsterminen, Lieferbedingung und Lieferanschrift; ohne Lieferanten ein Befund. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Lieferantenrücksendung](lieferantenruecksendung.md):** die Rücksendung aus dem Wareneingang mit Bezug auf Wareneingang und Lieferschein des Lieferanten, Menge positiv, abgelehntem Teil, Seriennummern und Chargen, Abholanschrift und Übernahme durch den Frachtführer. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Packliste](packliste.md):** die Packzettel eines Lieferscheins mit Packstücken, Inhalt und Gewichten je Packstück und gesamt. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Zahlungsavis](zahlungsavis.md):** aus dem gebuchten Zahlungsausgang an einen Lieferanten, mit seinen Rechnungsnummern, Skonto je Rechnung, Abzügen und dem gezahlten Betrag. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis.
- **[Rechnung](rechnung.md):** Rechnung, Rechnungskorrektur, Stornorechnung und kaufmännische Gutschrift aus der Ausgangsrechnung. Da; offen ist die Prüfung durch einen Menschen mit Fachkenntnis (Schritt 5 oben).
- **[Anzahlungsrechnung](anzahlungsrechnung.md), [Schlussrechnung](rechnung.md#anzahlungen-und-schlussrechnung) und [Proforma-Rechnung](proforma-rechnung.md):** die Anzahlungsrechnung aus der Proforma-Rechnung von ERPNext 16 mit eigenem Nummernkreis, die Schlussrechnung, die jede Anzahlung vor der Leistung mit Entgelt und Steuer absetzt (§ 14 Abs. 5 Satz 2 UStG), und die Proforma-Rechnung ohne Steuerausweis. Da; offen sind die Prüfung durch einen Menschen mit Fachkenntnis und die Grenzen auf den Seiten (keine E-Rechnung für die Anzahlungsrechnung, keine Verbindung von Anzahlungsrechnung und Zahlung in ERPNext).

## Als Nächstes

1. **Eventualpositionen im Angebot**, wenn ERPNext sie abbildet.
2. **Kontoauszug und Offene-Posten-Liste** je Kunde, **Saldenbestätigung**.
3. **Einkauf und Lager:** Kommissionierliste. Nicht gebaut wird der Wareneingangsschein: Er ist intern und kein Geschäftsbrief und bräuchte einen Rahmen ohne Anschriftfeld; das Format „Lieferantenrücksendung“ druckt einen Wareneingang ohne Rücksendung nur als Befund.
4. **Buchhaltung und Personal:** Buchungsbeleg, Zahlungsbeleg, Anlagenkarte, Reisekosten- und Spesenabrechnung, Urlaubsantrag.

Zur Rechnung offen: der Hinweis auf die Aufbewahrungspflicht des Empfängers (§ 14 Abs. 4 Satz 1 Nr. 9 UStG), das innergemeinschaftliche Dreiecksgeschäft (§ 25b, § 14a Abs. 7 UStG), Rechnungen in Fremdwährung und Steuerfälle aus der Kontenzuordnung von Steuerbote, wenn Steuerbote installiert ist.

## Ideen für die Geschäftspost über Druckformate hinaus

Diese Punkte sind Ideen, nichts davon gibt es; ob und wie sie kommen, entscheidet sich, wenn die Druckformate stehen.

- **E-Mail-Vorlagen** für den Versand jedes Dokuments, deutsch und englisch, mit Anrede aus dem Kontakt und den Angaben zum Unternehmen in der Signatur, die § 35a GmbHG auch für E-Mails verlangt.
- **PDF und E-Rechnung zusammen versenden:** das PDF des Druckformats mit eingebettetem XML, wenn eine App für die E-Rechnung wie eu_einvoice da ist, oder beide als Anhänge einer E-Mail. Heute bettet eu_einvoice sein XML nur in PDFs ein, die über den PDF-Download von Frappe oder pdf_on_submit entstehen, nicht in Anhänge von E-Mails.
- **Archiv:** das versandte PDF unveränderlich am Beleg ablegen, damit es acht Jahre so reproduzierbar bleibt, wie es versandt wurde (§ 14b Abs. 1 UStG, § 147 AO).
- **Serienversand** von Mahnungen und Kontoauszügen.
- **Briefpapier-Vorlage:** ein PDF des Briefkopfs und Fußes zum Druck auf Vorrat, aus denselben Einstellungen.
