"""Target fields, with column names a customer might use for them.

Every third name in each list is "unseen": only locked customers may use it.
This tests whether a method copes with names it was not built on.
"""

# field: (level, EU term, {language: names})
FIELDS = {
    "invoice_number": ("invoice", "BT-1", {
        "en": ["Invoice Number", "Invoice No", "Document Number", "Bill No", "Doc Ref", "Voucher"],
        "de": ["Rechnungsnummer", "Rechnungs-Nr", "Belegnummer"],
        "fr": ["Numéro de facture", "N° facture", "Pièce n°"],
        "nl": ["Factuurnummer", "Factuurnr", "Documentnummer"]}),
    "type_code": ("invoice", "BT-3", {
        "en": ["Document Type", "Invoice Type", "Doc Class"],
        "de": ["Belegart", "Rechnungsart", "Dokumenttyp"],
        "fr": ["Type de document", "Type facture", "Nature pièce"],
        "nl": ["Documenttype", "Soort factuur", "Boekingstype"]}),
    "issue_date": ("invoice", "BT-2", {
        "en": ["Invoice Date", "Issue Date", "Billing Date", "Date", "Doc Date", "Posted On"],
        "de": ["Rechnungsdatum", "Datum", "Belegdatum"],
        "fr": ["Date de facture", "Date", "Émise le"],
        "nl": ["Factuurdatum", "Datum", "Boekdatum"]}),
    "due_date": ("invoice", "BT-9", {
        "en": ["Due Date", "Payment Due", "Pay By"],
        "de": ["Fälligkeitsdatum", "Fällig am", "Zahlbar bis"],
        "fr": ["Date d'échéance", "Échéance", "À payer avant"],
        "nl": ["Vervaldatum", "Vervaldag", "Te betalen voor"]}),
    "currency": ("invoice", "BT-5", {
        "en": ["Currency", "Currency Code", "Curr"],
        "de": ["Währung", "Währungscode", "WKZ"],
        "fr": ["Devise", "Code devise", "Monnaie"],
        "nl": ["Valuta", "Valutacode", "Munteenheid"]}),
    "buyer_reference": ("invoice", "BT-10", {
        "en": ["Buyer Reference", "Your Reference", "Client Ref"],
        "de": ["Käuferreferenz", "Ihre Referenz", "Ihr Zeichen"],
        "fr": ["Référence acheteur", "Votre référence", "Réf. client"],
        "nl": ["Referentie koper", "Uw referentie", "Uw kenmerk"]}),
    "order_reference": ("invoice", "BT-13", {
        "en": ["PO Number", "Purchase Order", "Order Ref"],
        "de": ["Bestellnummer", "Bestell-Nr", "Auftragsreferenz"],
        "fr": ["N° commande", "Bon de commande", "Réf. commande"],
        "nl": ["Bestelnummer", "Inkooporder", "Ordernummer"]}),
    "iban": ("invoice", "BT-84", {
        "en": ["IBAN", "Bank Account", "Remit To"],
        "de": ["IBAN", "Bankverbindung", "Kontonummer"],
        "fr": ["IBAN", "Compte bancaire", "Coordonnées bancaires"],
        "nl": ["IBAN", "Bankrekening", "Rekeningnummer"]}),
    "seller_name": ("invoice", "BT-27", {
        "en": ["Supplier Name", "Seller", "Company"],
        "de": ["Lieferant", "Verkäufer", "Firma"],
        "fr": ["Fournisseur", "Vendeur", "Société"],
        "nl": ["Leverancier", "Verkoper", "Bedrijf"]}),
    "seller_vat": ("invoice", "BT-31", {
        "en": ["Supplier VAT No", "Seller VAT ID", "Our VAT"],
        "de": ["USt-IdNr Lieferant", "Eigene USt-ID", "Unsere UID"],
        "fr": ["N° TVA fournisseur", "TVA vendeur", "Notre TVA"],
        "nl": ["BTW-nr leverancier", "BTW verkoper", "Ons BTW-nummer"]}),
    "seller_street": ("invoice", "BT-35", {
        "en": ["Supplier Address", "Seller Street", "Our Address"],
        "de": ["Straße Lieferant", "Adresse Verkäufer", "Unsere Anschrift"],
        "fr": ["Adresse fournisseur", "Rue vendeur", "Notre adresse"],
        "nl": ["Adres leverancier", "Straat verkoper", "Ons adres"]}),
    "seller_city": ("invoice", "BT-37", {
        "en": ["Supplier City", "Seller City", "Our Town"],
        "de": ["Ort Lieferant", "Stadt Verkäufer", "Unser Ort"],
        "fr": ["Ville fournisseur", "Ville vendeur", "Notre ville"],
        "nl": ["Plaats leverancier", "Stad verkoper", "Onze plaats"]}),
    "seller_postcode": ("invoice", "BT-38", {
        "en": ["Supplier Postcode", "Seller Zip", "Our Postal Code"],
        "de": ["PLZ Lieferant", "PLZ Verkäufer", "Unsere PLZ"],
        "fr": ["Code postal fournisseur", "CP vendeur", "Notre CP"],
        "nl": ["Postcode leverancier", "Postcode verkoper", "Onze postcode"]}),
    "seller_country": ("invoice", "BT-40", {
        "en": ["Supplier Country", "Seller Country", "Our Country"],
        "de": ["Land Lieferant", "Land Verkäufer", "Unser Land"],
        "fr": ["Pays fournisseur", "Pays vendeur", "Notre pays"],
        "nl": ["Land leverancier", "Land verkoper", "Ons land"]}),
    "buyer_name": ("invoice", "BT-44", {
        "en": ["Customer Name", "Bill To", "Client", "Buyer", "Customer", "Sold To Party"],
        "de": ["Kunde", "Kundenname", "Rechnungsempfänger"],
        "fr": ["Client", "Nom du client", "Destinataire"],
        "nl": ["Klant", "Klantnaam", "Afnemer"]}),
    "buyer_vat": ("invoice", "BT-48", {
        "en": ["Customer VAT No", "Buyer VAT ID", "Client Tax ID"],
        "de": ["USt-IdNr Kunde", "Kunden-USt-ID", "UID Empfänger"],
        "fr": ["N° TVA client", "TVA acheteur", "TVA intracom. client"],
        "nl": ["BTW-nr klant", "BTW koper", "BTW-nummer afnemer"]}),
    "buyer_street": ("invoice", "BT-50", {
        "en": ["Customer Address", "Billing Street", "Client Address"],
        "de": ["Straße Kunde", "Kundenadresse", "Anschrift Empfänger"],
        "fr": ["Adresse client", "Rue client", "Adresse destinataire"],
        "nl": ["Adres klant", "Straat klant", "Adres afnemer"]}),
    "buyer_city": ("invoice", "BT-52", {
        "en": ["Customer City", "Billing City", "Client Town"],
        "de": ["Ort Kunde", "Stadt Kunde", "Ort Empfänger"],
        "fr": ["Ville client", "Localité client", "Ville destinataire"],
        "nl": ["Plaats klant", "Stad klant", "Plaats afnemer"]}),
    "buyer_postcode": ("invoice", "BT-53", {
        "en": ["Customer Postcode", "Billing Zip", "Client Postal Code"],
        "de": ["PLZ Kunde", "Kunden-PLZ", "PLZ Empfänger"],
        "fr": ["Code postal client", "CP client", "CP destinataire"],
        "nl": ["Postcode klant", "PC klant", "Postcode afnemer"]}),
    "buyer_country": ("invoice", "BT-55", {
        "en": ["Customer Country", "Billing Country", "Client Country"],
        "de": ["Land Kunde", "Kundenland", "Land Empfänger"],
        "fr": ["Pays client", "Pays acheteur", "Pays destinataire"],
        "nl": ["Land klant", "Klantland", "Land afnemer"]}),
    "total_net": ("invoice", "BT-109", {
        "en": ["Net Total", "Total Excl VAT", "Subtotal"],
        "de": ["Nettobetrag", "Summe netto", "Gesamt netto"],
        "fr": ["Total HT", "Montant HT", "Net facture"],
        "nl": ["Totaal excl. btw", "Nettobedrag", "Subtotaal"]}),
    "total_tax": ("invoice", "BT-110", {
        "en": ["VAT Total", "Tax Amount", "VAT"],
        "de": ["USt-Betrag", "MwSt gesamt", "Steuerbetrag"],
        "fr": ["Total TVA", "Montant TVA", "Taxe totale"],
        "nl": ["Btw-bedrag", "Totaal btw", "Belasting totaal"]}),
    "total_gross": ("invoice", "BT-112", {
        "en": ["Grand Total", "Total Incl VAT", "Total", "Invoice Total", "Amount Due", "Payable"],
        "de": ["Bruttobetrag", "Gesamtbetrag", "Endsumme"],
        "fr": ["Total TTC", "Montant TTC", "Net à payer"],
        "nl": ["Totaal incl. btw", "Totaalbedrag", "Te betalen"]}),
    "exemption_reason": ("invoice", "BT-120", {
        "en": ["VAT Exemption Reason", "Exemption Note", "Tax Note"],
        "de": ["Befreiungsgrund", "Grund Steuerbefreiung", "Steuerhinweis"],
        "fr": ["Motif d'exonération", "Raison exonération", "Mention TVA"],
        "nl": ["Reden vrijstelling", "Btw-vrijstelling", "Btw-opmerking"]}),
    "line_id": ("line", "BT-126", {
        "en": ["Line No", "Line", "Item Seq"],
        "de": ["Position", "Pos", "Zeile"],
        "fr": ["N° ligne", "Ligne", "Rang"],
        "nl": ["Regelnr", "Regel", "Volgnummer"]}),
    "item_name": ("line", "BT-153", {
        "en": ["Item Name", "Description", "Product", "Item", "Service", "Particulars"],
        "de": ["Artikelbezeichnung", "Beschreibung", "Leistung"],
        "fr": ["Désignation", "Description", "Libellé"],
        "nl": ["Omschrijving", "Artikel", "Benaming"]}),
    "item_code": ("line", "BT-155", {
        "en": ["Item Code", "SKU", "Part No"],
        "de": ["Artikelnummer", "Artikel-Nr", "Materialnummer"],
        "fr": ["Code article", "Référence article", "Réf. produit"],
        "nl": ["Artikelcode", "Artikelnr", "Productcode"]}),
    "quantity": ("line", "BT-129", {
        "en": ["Quantity", "Qty", "Units Sold"],
        "de": ["Menge", "Anzahl", "Stückzahl"],
        "fr": ["Quantité", "Qté", "Nombre"],
        "nl": ["Aantal", "Hoeveelheid", "Stuks"]}),
    "unit": ("line", "BT-130", {
        "en": ["Unit", "UOM", "Measure"],
        "de": ["Einheit", "ME", "Mengeneinheit"],
        "fr": ["Unité", "Unité de mesure", "UM"],
        "nl": ["Eenheid", "Meeteenheid", "EH"]}),
    "unit_price": ("line", "BT-146", {
        "en": ["Unit Price", "Price", "Rate"],
        "de": ["Einzelpreis", "Preis", "Stückpreis"],
        "fr": ["Prix unitaire", "Prix", "PU HT"],
        "nl": ["Eenheidsprijs", "Prijs", "Stukprijs"]}),
    "line_net": ("line", "BT-131", {
        "en": ["Line Total", "Line Amount", "Amount"],
        "de": ["Positionsbetrag", "Zeilensumme", "Betrag"],
        "fr": ["Montant ligne", "Total ligne", "Montant"],
        "nl": ["Regeltotaal", "Regelbedrag", "Bedrag"]}),
    "tax_category": ("line", "BT-151", {
        "en": ["VAT Code", "Tax Code", "VAT Category"],
        "de": ["Steuerkennzeichen", "Steuercode", "MwSt-Kategorie"],
        "fr": ["Code TVA", "Catégorie TVA", "Régime TVA"],
        "nl": ["Btw-code", "Btw-categorie", "Btw-regime"]}),
    "tax_rate": ("line", "BT-152", {
        "en": ["VAT Rate", "VAT %", "Tax Percent"],
        "de": ["Steuersatz", "MwSt %", "USt-Satz"],
        "fr": ["Taux TVA", "TVA %", "% taxe"],
        "nl": ["Btw-tarief", "Btw %", "Tarief"]}),
}  # fmt: skip

# Columns that belong to no invoice field. The right answer is "leave it out".
EXTRA_COLUMNS = {
    "en": ["Salesperson", "Cost Centre", "Warehouse", "Created By", "GL Account", "Order Total"],
    "de": ["Sachbearbeiter", "Kostenstelle", "Lager", "Erfasst von", "Sachkonto", "Lieferdatum"],
    "fr": ["Commercial", "Centre de coût", "Entrepôt", "Créé par", "Compte", "Date livraison"],
    "nl": [
        "Verkoper code",
        "Kostenplaats",
        "Magazijn",
        "Ingevoerd door",
        "Grootboek",
        "Leverdatum",
    ],
}


def names(field: str, language: str, locked: bool) -> list[str]:
    pool = FIELDS[field][2][language]
    return pool if locked else [n for i, n in enumerate(pool) if i % 3 != 2]
