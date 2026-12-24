"""Write an invoice as UBL, the XML format the official rules read."""

import xml.etree.ElementTree as ET

from .invoice import Invoice, Party

UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
CAC = f"{{{UBL}CommonAggregateComponents-2}}"
CBC = f"{{{UBL}CommonBasicComponents-2}}"
ET.register_namespace("cac", CAC[1:-1])
ET.register_namespace("cbc", CBC[1:-1])


def group(parent, tag):
    return ET.SubElement(parent, CAC + tag)


def value(parent, tag, text, **attributes):
    if text not in (None, ""):  # a missing fact stays missing; the rules will report it
        ET.SubElement(parent, CBC + tag, attributes).text = str(text)


def add_tax_category(parent, tag, category, rate, reason=""):
    node = group(parent, tag)
    value(node, "ID", category)
    value(node, "Percent", rate)
    value(node, "TaxExemptionReason", reason)
    value(group(node, "TaxScheme"), "ID", "VAT")


def add_party(root, tag, party: Party):
    node = group(group(root, tag), "Party")
    address = group(node, "PostalAddress")
    value(address, "StreetName", party.street)
    value(address, "CityName", party.city)
    value(address, "PostalZone", party.postcode)
    value(group(address, "Country"), "IdentificationCode", party.country)
    if party.vat:
        tax = group(node, "PartyTaxScheme")
        value(tax, "CompanyID", party.vat)
        value(group(tax, "TaxScheme"), "ID", "VAT")
    value(group(node, "PartyLegalEntity"), "RegistrationName", party.name)


def to_ubl(invoice: Invoice) -> str:
    credit = invoice.type_code == "381"
    kind = "CreditNote" if credit else "Invoice"
    ET.register_namespace("", f"{UBL}{kind}-2")
    root = ET.Element(f"{{{UBL}{kind}-2}}{kind}")
    currency = {"currencyID": invoice.currency}

    value(root, "CustomizationID", "urn:cen.eu:en16931:2017")
    value(root, "ID", invoice.number)
    value(root, "IssueDate", invoice.issue_date)
    if not credit:
        value(root, "DueDate", invoice.due_date)
    value(root, f"{kind}TypeCode", invoice.type_code)
    value(root, "DocumentCurrencyCode", invoice.currency)
    value(root, "BuyerReference", invoice.buyer_reference)
    if invoice.order_reference:
        value(group(root, "OrderReference"), "ID", invoice.order_reference)
    add_party(root, "AccountingSupplierParty", invoice.seller)
    add_party(root, "AccountingCustomerParty", invoice.buyer)

    payment = group(root, "PaymentMeans")
    value(payment, "PaymentMeansCode", "30")  # credit transfer
    if credit:
        value(payment, "PaymentDueDate", invoice.due_date)
    value(group(payment, "PayeeFinancialAccount"), "ID", invoice.iban)

    total = group(root, "TaxTotal")
    value(total, "TaxAmount", invoice.tax, **currency)
    for (category, rate), (net, tax) in invoice.taxes().items():
        subtotal = group(total, "TaxSubtotal")
        value(subtotal, "TaxableAmount", net, **currency)
        value(subtotal, "TaxAmount", tax, **currency)
        reason = invoice.exemption_reason if category == "E" else ""
        add_tax_category(subtotal, "TaxCategory", category, rate, reason)

    sums = group(root, "LegalMonetaryTotal")
    value(sums, "LineExtensionAmount", invoice.net, **currency)
    value(sums, "TaxExclusiveAmount", invoice.net, **currency)
    value(sums, "TaxInclusiveAmount", invoice.gross, **currency)
    value(sums, "PayableAmount", invoice.gross, **currency)

    for line in invoice.lines:
        node = group(root, f"{kind}Line")
        value(node, "ID", line.id)
        quantity = "CreditedQuantity" if credit else "InvoicedQuantity"
        value(node, quantity, line.quantity, unitCode=line.unit)
        value(node, "LineExtensionAmount", line.net, **currency)
        item = group(node, "Item")
        value(item, "Name", line.name)
        if line.code:
            value(group(item, "SellersItemIdentification"), "ID", line.code)
        add_tax_category(item, "ClassifiedTaxCategory", line.tax_category, line.tax_rate)
        value(group(node, "Price"), "PriceAmount", line.price, **currency)
    return ET.tostring(root, encoding="unicode")
