# Zahlungserinnerung und Mahnung

<a href="bilder/beispiele/mahnung.png"><img src="bilder/beispiele/mahnung.png" width="280" alt="Mahnung MZ-2026-0010 nach der deutschen Stufe von Forderungsbote, wie sie geladen wird: Zahlungsfrist, Anrede und Text der Stufe, eine offene Rechnung mit Datum, Fälligkeit, Betrag, Bezahltem, Offenem und Tagen seit Fälligkeit, Verzugszinsen nach § 288 BGB, Pauschale und Gesamtbetrag, die Berechnung der Verzugszinsen je Zeitraum und die Bankverbindung"></a>

Beispiel aus den erfundenen Daten des Nachweises: [Mahnung als PDF](beispiele/mahnung.pdf).

Das Druckformat „Mahnung“ druckt eine Mahnung (Dunning) von ERPNext als Brief nach DIN 5008: mit dem Titel ihrer Mahnstufe, der Zahlungsfrist, dem Text der Stufe, der Liste der offenen Rechnungen mit Datum, Fälligkeit, Betrag, Bezahltem, Offenem und Tagen seit Fälligkeit, ihrer Summe, den Verzugszinsen und der Pauschale, die die Mahnung trägt, der Berechnung der Zinsen je Zeitraum, der Bankverbindung, dem Tag, bis zu dem Zahlungen berücksichtigt sind, und dem Schluss des Textes.

Was eine Mahnung fordert, rechnet [Forderungsbote](https://github.com/encircle360-oss/forderungsbote), die App der Familie für die Forderung nach der Rechnung: Mahnstufen, Verzug, Verzugszinsen aus einem datierten Referenzzinssatz wie dem Basiszinssatz, Pauschale, Zahlungsfrist und Text. Forderungsbote speichert alles an der Mahnung; Briefbote druckt es, rechnet nichts nach und lehnt nichts ab, was Forderungsbote zugelassen hat. Wie Forderungsbote rechnet und welche Quellen es nennt, steht in seiner Dokumentation (Seiten „Dunning by level“ und „Reference interest rate and default interest“).

Das Lesen der Mahnung steht in `briefbote/briefbote/dunning.py` (`briefbote_dunning`), die Befunde in `briefbote/dunning/letter.py`, das Layout in `briefbote/briefbote/print_format/mahnung/mahnung.html` mit `dunning_letter.html`, dem gemeinsamen `findings.html` und den Regeln im gemeinsamen `style.html` unter `briefbote/templates/includes/briefbote/`. Briefbote ist keine Rechtsberatung: Ob und in welcher Höhe eine Forderung besteht, verantwortet, wer mahnt (siehe [Haftungsausschluss](haftungsausschluss.md)).

## Keine Rechnung

Eine Mahnung bezieht sich ausschließlich auf den Zahlungsverkehr und ist keine Rechnung, auch wenn sie alle Angaben des § 14 Abs. 4 UStG enthielte (UStAE 14.1 Abs. 1 Satz 5). Sie trägt deshalb keine Rechnungsnummer und keine Umsatzsteuer; die Rechnungen nennt sie mit Nummer und Datum.

## Was gedruckt wird

| Teil | Woher |
|---|---|
| Titel, Betreff und Fuß | der gedruckte Titel, den Forderungsbote an der Mahnung speichert (`letter_title`, aus dem Mahntext der Stufe in der Sprache der Mahnung, etwa „Zahlungserinnerung“, „Mahnung“, „Payment Reminder“), und die Nummer der Mahnung; ohne gedruckten Titel der Titel der Mahnart (Feld `dunning_type`), nie ihr Name, der das Kürzel des Unternehmens trägt; eine Mahnung ohne Mahnart heißt „Mahnung“ |
| Zahlungsfrist im Informationsblock | das Feld `payment_deadline` der Mahnung, das Forderungsbote aus dem Datum und den Tagen zum Zahlen der Stufe setzt |
| Text und Schluss | `body_text` und `closing_text` der Mahnung, die ERPNext aus dem Mahntext (Dunning Letter Text) der Mahnart in der Sprache der Mahnung übernimmt und Forderungsbote mit der Zahlungsfrist neu erzeugt; gedruckt in der Typografie des [Geschäftsbriefs](geschaeftsbrief-format.md), ohne Bilder. Die Anrede steht im Text; die deutschen Stufen von Forderungsbote beginnen mit „Sehr geehrte Damen und Herren,“ an Unternehmen und dem Namen an Verbraucher, und Briefbote fügt keine eigene hinzu |
| offene Rechnungen | die Zeilen der Mahnung (Overdue Payment) mit dem Datum ihrer Rechnung |
| Verzugszinsen | `total_interest` der Mahnung als „Verzugszinsen (§ 288 BGB) bis …“ |
| Pauschale | `dunning_fee` der Mahnung als „Pauschale (§ 288 Abs. 5 BGB)“ |
| Gesamtbetrag | `grand_total` der Mahnung, wo sie Zinsen oder Pauschale trägt |
| Berechnung der Verzugszinsen | die Zinszeiträume (`interest_periods`) mit Rechnung, Von, Bis, Tagen, geschuldetem Betrag, Zinssatz und Zinsen, darunter der Referenzzinssatz mit dem Titel, den Forderungsbote mit den Zeiträumen in der Sprache der Mahnung speichert (`series_title`, etwa „Basiszinssatz nach § 247 BGB“ oder „base rate under section 247 of the German Civil Code“), und der Zuschlag in Prozentpunkten; ein Zeitraum, der offene Kosten einer früheren Mahnung fortführt, nennt diese Mahnung und ihr Datum |

Eine Mahnung, deren Kosten Forderungsbote erlassen hat („Ohne Kosten“), trägt weder Zinsen noch Pauschale und druckt beides nicht.

Ein Entwurf oder eine stornierte Mahnung trägt auf jeder Seite die Markierung „ENTWURF“ oder „STORNIERT“ und druckt weder Text noch Bankverbindung noch Schluss.

## Sprache

Eine Mahnung druckt in einer Sprache, immer in ihrer eigenen. Titel, Text, Titel des Referenzzinssatzes und Schluss rendert Forderungsbote in der Sprache der Mahnung (Feld „Sprache“); Briefbote druckt Beschriftungen, Informationsblock, Fuß und Seitenzeile in derselben Sprache, gleich in welcher Sprache der Benutzer arbeitet oder die Druckansicht steht. Briefbote übersetzt dafür jeden Text mit der Sprache der Mahnung und ändert die Sprache des Aufrufs nicht: Werden mehrere Mahnungen verschiedener Sprachen oder nach einer Mahnung andere Belege gedruckt, druckt jeder Beleg in seiner Sprache. Wer eine Mahnung in einer anderen Sprache versenden will, stellt die Sprache der Mahnung um, bevor Forderungsbote sie rendert. Eine Mahnung ohne Sprache druckt in der Sprache des Drucks.

## Erinnerung ohne Zinsen und Gebühr

Eine Mahnung, die weder Zinsen noch eine Gebühr trägt, braucht keine Regel des Verzugs: Sie druckt ihren Text, die offenen Rechnungen, die Bankverbindung und die Bitte um Zahlung, auch ohne Forderungsbote und auch, wenn ihre Mahnart keine Stufe von Forderungsbote ist. Eine Zahlungsfrist im Informationsblock steht nur, wo die Mahnung eine trägt, also bei einer Stufe von Forderungsbote; sonst steht die Frist, wo der Mahntext sie nennt.

## Befunde statt einer Forderung

Kann das Schreiben nicht fordern, druckt es statt der Forderung einen rot umrahmten Befund unter „Dieses Schreiben fordert nichts, bis Folgendes geklärt ist:“, nur die offenen Rechnungen und ihre Summe, keinen Text, keine Zinsen, keine Pauschale und keine Bankverbindung. Eine solche Mahnung ist nicht zu versenden, sondern zu klären:

- **Kosten ohne Regel:** Die Mahnung trägt Zinsen oder eine Gebühr, aber Forderungsbote ist nicht installiert, oder ihre Mahnart ist keine Stufe von Forderungsbote; dann hat ERPNext die Zinsen von der Fälligkeit an mit dem festen Zinssatz der Mahnart gerechnet, keine Regel des Verzugs. Der Befund nennt die Mahnart; die Prüfung der Einstellungen nennt Mahnarten ohne Stufe als Hinweis.
- **Zinsen nicht berechenbar:** Der Grund, den Forderungsbote an der Mahnung einer Stufe nennt (`interest_problem`), etwa ein fehlender Referenzzinssatz; Forderungsbote lässt eine solche Mahnung nicht buchen, ein Entwurf zeigt ihn.
- **Kein Bankkonto:** „In den Einstellungen Geschäftspost ist kein Bankkonto gewählt …“ (englisch „… in the Business Document Settings …“); die Bitte um Zahlung könnte nicht sagen, wohin. Das gilt auch für eine Erinnerung ohne Kosten, denn auch sie bittet um Zahlung, und nicht jede Rechnung nennt ein Konto, etwa eine, deren Lastschrift zurückkam.
- **Kein Text:** Die Mahnung trägt keinen Text, weil ihre Mahnart keinen Mahntext in ihrer Sprache hat; die Prüfung der Einstellungen warnt vor jeder Stufe ohne Mahntext.

Gebühr gegenüber einem Verbraucher, Pauschale vor dem Verzug, Kosten einer Zahlungserinnerung oder Zinsen über dem gesetzlichen Satz prüft Briefbote nicht mehr: Forderungsbote rechnet sie nach seinen Regeln gar nicht erst.

## Der Hinweis an Verbraucher

Gegenüber einem Verbraucher zählen die 30 Tage des § 286 Abs. 3 Satz 1 BGB nur, wenn die Rechnung auf diese Folgen besonders hingewiesen hat. Ob sie das getan hat, weiß Briefbote: Das Druckformat [Rechnung](rechnung.md#steuerfälle-und-hinweise) druckt den Hinweis einem Verbraucher, wenn die Rechnung mindestens eine Rate hat, die er selbst überweist, und nie auf einer Rechnung, die ganz per SEPA-Lastschrift eingezogen wird. Beim Buchen speichert Briefbote an der Ausgangsrechnung im Feld „Verbraucher auf Verzug hingewiesen“ (`briefbote_consumer_notice`, nur lesbar), ob ihr Ausdruck den Hinweis trägt: ja, wenn „Rechnung“ das Standard-Druckformat ist, die Rechnung eine Rechnung ist (keine Korrektur, Storno- oder kaufmännische Gutschrift) und sie nach derselben Regel den Hinweis trägt, nach der das Druckformat ihn druckt. Verbraucher ist dabei, wen Forderungsbote im Feld „Verbraucher“ des Kunden markiert; ohne Forderungsbote ein Kunde vom Typ „Individual“.

Forderungsbote fragt über seinen Hook `forderungsbote_consumer_default_notice`; Briefbote antwortet mit `briefbote.briefbote.dunning.consumer_default_notice` aus diesem Feld, nicht aus den Daten von heute: Ein später geändertes Standard-Druckformat, eine später gesetzte Markierung „Verbraucher“ oder eine später als Lastschrift markierte Zahlungsweise ändern nicht, was die Rechnung gesagt hat. Eine Rechnung ohne gespeicherte Antwort hat nichts gesagt. Eine gebuchte Rechnung druckt den Hinweis aus demselben Feld, so dass Papier und Antwort nie auseinandergehen. Das Feld hält fest, was der Ausdruck mit dem Standard-Druckformat der Ausgangsrechnung zum Zeitpunkt des Buchens trug: Nur „Rechnung“ als Standard trägt den Satz. Wer die Rechnung in einem anderen Format druckt oder das Standard-Druckformat nach dem Buchen ändert, ändert die gespeicherte Antwort nicht; „Rechnung“ druckt den Satz dann, wenn das Feld ihn nennt. Für Rechnungen, die vor dieser Version gebucht wurden, füllt die Aktualisierung das Feld einmal nach der Regel, nach der sie gedruckt wurden (`briefbote.patches.store_consumer_notice_of_submitted_invoices`): Kunde vom Typ „Individual“, „Rechnung“ als Standard-Druckformat und mindestens eine Rate, deren Zahlungsweise nicht die Zahlungsweise für SEPA-Lastschrift der früheren Einstellungen Geschäftspost war.

## Von einer früheren Version

Bis Version 0.4.1 führte Briefbote eigene Basiszinssätze mit Abruf von der Deutschen Bundesbank, rechnete Verzug und Verzugszinsen nach und hatte eine Tabelle „Mahnstufen“ mit Titel, Text und Zahlungsfrist je Stufe. Das alles gehört jetzt Forderungsbote:

- **Basiszinssätze:** Forderungsbote führt den Basiszinssatz als Reihe mit jedem veröffentlichten Satz und ruft ihn auf Wunsch ab. Von Hand eingetragene Sätze der Einstellungen übernimmt es bei seiner Installation; war es schon installiert, übernimmt die Aktualisierung von Briefbote sie nach dem Abgleich der Dateien (`briefbote.patches.hand_base_rates_to_forderungsbote`): ein Satz zum 1. Januar oder 1. Juli zwischen −5 % und 15 %, den die Reihe nicht hat, nie einer, den sie schon hat. Jeden ausgelassenen Satz (ein anderer Tag, außerhalb des Bereichs, oder verschiedene Sätze der Unternehmen für einen Tag) nennt sie in ihrer Ausgabe und im Fehlerprotokoll.
- **Automatischer Abruf:** Hatte ein Unternehmen den Abruf von der Bundesbank eingeschaltet, schaltet Forderungsbote bei seiner Installation, die Aktualisierung von Briefbote sonst, den Abruf der Reihe ein; ausgeschaltet wird er nie.
- **Mahnstufen:** Stufen sind die Mahnarten von Forderungsbote. Wenn ein Unternehmen seine deutschen Stufen lädt („Load German Levels“ in der Liste der Mahnarten), übernimmt Forderungsbote je Stufe der Einstellungen die Tage zum Zahlen, den eigenen Text in jeder Sprache, einen eigenen Titel (einer der früheren Standardtitel wird zu den Titeln der Vorlage je Sprache) und Stufen über der dritten als „Letzte Mahnung“ / „Final Reminder“. Was es nicht übernehmen kann, nennt seine Prüfung der Einstellungen. Frappe behält die Tabellen der entfallenen DocTypes, so dass das auch nach der Aktualisierung geht.

## Seiten

Jede Seite nennt im Fuß „Mahnung MZ-2026-0010 · Seite 1 von 2“; der Kopf der Liste der Rechnungen kehrt auf jeder Seite wieder, die letzte Rechnung steht mit den Summen auf einer Seite. Die Berechnung der Verzugszinsen steht mit ihrer Überschrift, dem Kopf ihrer Spalten, allen Zeiträumen, Bankverbindung und Schluss zusammen auf einer Seite; nur eine Liste, die länger als eine Seite ist, bricht, und dann kehrt der Kopf ihrer Spalten auf jeder Seite wieder. Die Summen und die Zinsen stehen im Raster der Tabelle: jeder Betrag unter der Spalte „Offen“, die Tage unter „Tage“.

## Offen für die fachliche Prüfung

| Punkt | Was Briefbote tut | Frage |
|---|---|---|
| Verbraucherhinweis | angenommen, wenn „Rechnung“ das Standard-Druckformat ist und die Rechnung mindestens eine Rate ohne SEPA-Lastschrift hat | Genügt das als Nachweis des Hinweises? |
| Titel | der Titel der Mahnart, in jeder Sprache gleich; ERPNext hält ihn über alle Unternehmen der Site eindeutig, ein zweites Unternehmen braucht also eigene Titel | Genügt ein Titel je Stufe auch für Mahnungen in anderer Sprache und für mehrere Unternehmen? |
| Beschriftung | „Verzugszinsen (§ 288 BGB)“ und „Pauschale (§ 288 Abs. 5 BGB)“ | Passen die Verweise auch, wenn eine Stufe einen anderen Referenzzinssatz nutzt? |

## Nachweis

`briefbote/tests/print_documents_dunning.py` schreibt Rechnungen, Mahnarten mit den Feldern von Forderungsbote und Mahnungen mit dem, was Forderungsbote an ihnen speichert; die Zinszeiträume rechnet es mit der Funktion `forderungsbote.api.default_interest` aus dem Basiszinssatz. `briefbote/tests/print_proof_dunning.py` druckt und prüft sie mit beiden Generatoren:

- MZ-2026-0001: Zahlungserinnerung an ein Unternehmen, auf leerem und vorgedrucktem Papier;
- MZ-2026-0002: 1. Mahnung an ein Unternehmen mit drei Rechnungen in Verzug, die erste über den Wechsel des Basiszinssatzes am 01.07.2026, mit Zinsen, Zeiträumen und Pauschale, auf leerem und vorgedrucktem Papier;
- MZ-2026-0003: 1. Mahnung an eine Privatperson mit Zinsen zu 5 Prozentpunkten, ohne Pauschale;
- MZ-2026-0005: Mahnung einer Mahnart ohne Stufe, wie ERPNext sie mit 12 % ab Fälligkeit bucht: Befund statt Forderung;
- MZ-2026-0006: 2. Mahnung über 40 Rechnungen auf mehreren Seiten, ihre Kosten erlassen;
- MZ-2026-0007: englisch in die USA, mit dem englischen Titel „Reminder“;
- MZ-2026-0009: Erinnerung einer Mahnart ohne Stufe, ohne Zinsen und Gebühr: bittet um Zahlung ohne Befund;
- MZ-2026-0010 bis MZ-2026-0013: Mahnungen der deutschen Stufen von Forderungsbote, wie sie geladen werden, mit ihren Titeln und Mahntexten samt Anrede, nichts hinzugefügt: „Mahnung“ an ein Unternehmen mit Zinsen und Pauschale (das Beispiel oben), „Zahlungserinnerung“ an eine Privatperson mit „Guten Tag Erika Beispiel,“, „Second Reminder“ englisch an ein Unternehmen und „Reminder“ englisch an eine Privatperson, mit dem Titel des Basiszinssatzes in der Sprache des Briefs;
- MZ-2026-0014: Zahlungserinnerung mit einer Rechnungsnummer mit Bindestrichen, länger als die Spalte; die Spalte wird so breit, wie die Nummer braucht, höchstens 45 mm, sonst bricht die Nummer am Bindestrich um und läuft nie in das Datum;
- MZ-2026-0016 und MZ-2026-0015: eine Nummer ohne Bindestrich (`RE2026AUSLAND0001234`), allein und unter 40 Rechnungen am Übergang zur zweiten Seite; die Spalte gibt ihr Platz, statt sie mitten in der Nummer zu brechen. Erst eine Nummer, die breiter als 45 mm ist, bricht im Wort;
- MZ-2026-0008: „Freundliche Zahlungserinnerung“ eines Unternehmens ohne Bankkonto: Befund statt Forderung; die Mahnung hat keinen gedruckten Titel und druckt den Titel ihrer Mahnart.

Die Mahnarten des Nachweises heißen anders als die Titel, die ihre Mahnungen drucken („Stufe 2 Unternehmen“ druckt „1. Mahnung“), so wie Forderungsbote eine Stufe mit dem Kürzel des Unternehmens benennt und den Titel aus dem Mahntext druckt.

`briefbote/tests/test_dunning_printing.py` prüft, dass jede Mahnung genau die Zinsen, Pauschale, Zeiträume und Frist druckt, die sie trägt, die Befunde, und die Antwort an Forderungsbote zum Verbraucherhinweis. Der Job „Upgrade with Forderungsbote“ der CI ([Entwicklung](entwicklung.md#ci)) lässt Forderungsbote auf einer gebuchten Rechnung mit festen vergangenen Daten (`briefbote/tests/dunned_invoice.py`) eine Zahlungserinnerung und eine 1. Mahnung nach seinen deutschen Stufen erstellen und prüft, dass der Ausdruck deren Zinsen, Zeiträume, Pauschale und Frist zeigt.
