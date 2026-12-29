# Gutschrift

<a href="bilder/beispiele/gutschrift.png"><img src="bilder/beispiele/gutschrift.png" width="280" alt="Gutschrift GS-2026-0001 an eine Unternehmensberatung mit ihrer Steuernummer im Informationsblock, einer Position, Umsatzsteuer 19 %, dem Hinweis auf das Gutschriftsverfahren nach § 14 Abs. 2 Satz 5 UStG und der Ankündigung der Überweisung"></a>

Beispiel aus den erfundenen Daten des Nachweises: [Gutschrift als PDF](beispiele/gutschrift.pdf).

Das Druckformat „Gutschrift“ druckt eine Eingangsrechnung (Purchase Invoice) als Gutschrift im Sinne des § 14 Abs. 2 Satz 5 UStG: Das Unternehmen rechnet eine Lieferung oder Leistung, die es empfangen hat, mit dem Lieferanten durch ein Dokument ab, das es selbst ausstellt. Das ist nur zulässig, wenn es vorher mit dem Lieferanten vereinbart wurde; widerspricht der Lieferant dem Dokument, verliert es die Wirkung einer Rechnung (§ 14 Abs. 2 Satz 6 UStG). Die Regeln stehen in `briefbote/invoice/self_billing.py`, das Lesen des Belegs in `briefbote_self_billing` in `briefbote/briefbote/printing.py`, das Layout in `briefbote/briefbote/print_format/gutschrift/gutschrift.html` mit denselben Teilen wie die [Rechnung](rechnung.md).

## Kennzeichen an der Eingangsrechnung

Briefbote gibt der Eingangsrechnung das Feld „Abrechnung im Gutschriftsverfahren“ (`self_billing`, nach „Ist Rückgabe“, auch nach dem Buchen änderbar). ERPNext 16 hat kein eigenes Kennzeichen dafür. Das Druckformat druckt nur eine so gekennzeichnete Eingangsrechnung; jede andere druckt statt der Gutschrift einen Satz, dass sie nicht gekennzeichnet ist. So wird eine Rechnung des Lieferanten nicht versehentlich zu einer Gutschrift des Unternehmens.

## Drucken

„Gutschrift“ wählt man im Druckdialog einer gekennzeichneten Eingangsrechnung (Druckansicht, Feld Druckformat). Es ist nie das Standard-Druckformat der Purchase Invoice: Die meisten Eingangsrechnungen einer Site sind gewöhnliche Rechnungen der Lieferanten, und jede davon druckte, wo ein Ausdruck ohne gewähltes Format entsteht, statt ihres Inhalts nur den Block „Dieses Dokument ist unvollständig …“ mit dem Satz „Diese Eingangsrechnung ist nicht als Gutschrift gekennzeichnet; das Druckformat „Gutschrift“ druckt nur so gekennzeichnete Belege.“ Ohne „Gutschrift“ als Standard druckt eine Eingangsrechnung im Standard, den ERPNext ihr gibt: Eine neue Site von ERPNext 16 bekommt „Purchase Invoice Classic“ (`set_default_print_formats` in `erpnext/setup/install.py`), sonst druckt Frappe das generische Format „Standard“. Wie man einen gesetzten Standard wieder entfernt, steht unter [Druckformat wählen](einrichtung.md#druckformat-wählen).

## Pflichtangaben

Eine Gutschrift ist eine Rechnung des Lieferanten und trägt alle Angaben des § 14 Abs. 4 UStG, siehe [Rechnung](rechnung.md#pflichtangaben). Was sich ändert:

| Angabe | Woher sie kommt | Wo sie steht |
|---|---|---|
| Name und Anschrift des leistenden Unternehmers, des Lieferanten (Nr. 1) | Lieferant und seine Anschrift (`supplier_address`) | Anschriftfeld |
| Name und Anschrift des Leistungsempfängers, des Unternehmens (Nr. 1) | Unternehmen und seine Anschrift | Rücksendeangabe und Fuß |
| Steuernummer oder USt-IdNr. des leistenden Unternehmers (Nr. 2) | `tax_id` der Eingangsrechnung, sonst des Lieferanten | Informationsblock „Ihre Steuernummer“ oder „Ihre USt-IdNr.“, je nachdem, ob die Nummer mit dem Kürzel eines Staats beginnt |
| Nummer (Nr. 4) | Name des Belegs, vom Unternehmen vergeben | Betreff, Informationsblock, Fuß jeder Seite |
| Steuersatz und Steuerbetrag (Nr. 8) | Steuerzeilen der Eingangsrechnung, die Steuer hinzufügen | Summen als „Umsatzsteuer 19 % auf …“ |
| „Gutschrift“ (Nr. 10) | – | Titel und Betreff, Fuß jeder Seite |

Fehlt die Steuernummer des Lieferanten, die Anschrift des Lieferanten oder bei einer im Inland steuerpflichtigen Leistung die Umsatzsteuer, druckt das Format oben den Block „Dieses Dokument ist unvollständig …“ mit dem, was fehlt, und kein leeres Feld „Ihre Steuernummer“ ([Unvollständige Dokumente](rechnung.md#unvollständige-dokumente)).

Die Steuer heißt „Umsatzsteuer“, nicht „Vorsteuer“: Es ist die Steuer, die der Lieferant schuldet; dass das Unternehmen sie als Vorsteuer abzieht, steht nicht auf dem Dokument. Die Beschreibung der Steuerzeile in ERPNext („Vorsteuer 19 %“) druckt das Format deshalb nicht. Statt „Gutschrift“ wäre auch die Bezeichnung einer anderen Amtssprache nach Art. 226 Nr. 10a der Mehrwertsteuer-Systemrichtlinie zulässig, etwa „Self-billing“ (UStAE 14.5 Abs. 24); die deutsche Gutschrift trägt „Gutschrift“, die englische „Self-Billing Invoice“.

Unter den Summen steht „Abrechnung durch den Leistungsempfänger im Gutschriftsverfahren (§ 14 Abs. 2 Satz 5 UStG).“ und, wenn der Beleg offen ist, „Den Betrag von … überweisen wir bis zum … auf Ihr Konto.“

## Steuerfälle im Einkauf

Den Steuerfall jeder Vorlage für Einkaufssteuern gibt Steuerbote ([Steuerfälle aus Steuerbote](einrichtung.md#steuerfälle-aus-steuerbote)): Die Gutschrift zeigt Umsatzsteuer in den Kategorien S und Z und ohne Einordnung und druckt den Hinweis zum Schlüssel der Vorlage.

| Steuerfall (Schlüssel des Hinweises) | Summen | Hinweis | Quelle |
|---|---|---|---|
| Im Inland steuerpflichtig (kein Schlüssel) oder ohne Einordnung | Umsatzsteuer je Satz mit Bemessungsgrundlage | keiner | § 14 Abs. 4 Satz 1 Nr. 8 UStG |
| § 13b UStG im Inland und aus dem Ausland (`reverse-charge`) | keine Steuer | „Steuerschuldnerschaft des Leistungsempfängers (Reverse Charge, § 13b UStG).“ | § 13b, § 14a Abs. 5 UStG |
| Lieferant ist Kleinunternehmer (`small-business`) | keine Steuer | „Gemäß § 19 UStG wird keine Umsatzsteuer berechnet (Steuerbefreiung für Kleinunternehmer).“ | § 19 Abs. 1 UStG, § 34a UStDV |
| Steuerfrei (`exempt`) | keine Steuer | „Steuerfreie Leistung: “ und der Grund aus dem Feld `steuerbote_tax_exemption_reason` der Vorlage für Einkaufssteuern; ohne Grund nennt der Befund des Belegs, dass er fehlt | § 14 Abs. 4 Satz 1 Nr. 8 UStG |

ERPNext bucht die Steuer nach § 13b UStG mit einer Vorlage, die sie hinzufügt und wieder abzieht. Das ist die Steuer des Unternehmens, nicht des Lieferanten; das Format druckt bei diesen Fällen keine Steuerzeile.

## Korrektur

Eine Rückgabe gegen eine Gutschrift druckt als „Korrektur der Gutschrift … zur Gutschrift … vom …“ oder, wenn sie die ganze Gutschrift aufhebt, als „Stornierung der Gutschrift“, mit Nummer und Datum der ursprünglichen Gutschrift (§ 31 Abs. 5 UStDV), ohne Zahlungssatz.

## Was das Druckformat nicht kann

- Gutschriften an Lieferanten in einem anderen Mitgliedstaat: Für sie gelten die Rechnungsvorschriften des Staats des Lieferanten (Art. 219a der Mehrwertsteuer-Systemrichtlinie). Briefbote hat dafür keine Steuerfälle.
- Gutschriften an Lieferanten im Drittland.
