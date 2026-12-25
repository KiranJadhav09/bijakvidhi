"""Run the official EU invoice rules. The rule file is used unmodified."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from lxml import etree
from saxonche import PySaxonProcessor

from .sources import RAW

RULES = RAW / "en16931/ubl/xslt/EN16931-UBL-validation.xslt"
SCHEMAS = RAW / "ubl-xsd/maindoc"
SVRL = "{http://purl.oclc.org/dsdl/svrl}"


def refuse_doctype(xml: str) -> None:
    """Without a DOCTYPE, XML cannot define entities that load files or grow without end."""
    if "<!DOCTYPE" in xml:
        raise ValueError("DOCTYPE is not allowed in an invoice")


@dataclass(frozen=True)
class Failure:
    rule: str
    level: str  # "fatal" makes an invoice invalid; "warning" does not
    message: str
    location: str


class RuleChecker:
    def __init__(self, rules: Path = RULES):
        self.saxon = PySaxonProcessor(license=False)
        self.schemas = {}
        compiler = self.saxon.new_xslt30_processor()
        self.sheet = compiler.compile_stylesheet(stylesheet_file=str(rules))

    def check(self, xml: str) -> list[Failure]:
        refuse_doctype(xml)
        report = self.sheet.transform_to_string(xdm_node=self.saxon.parse_xml(xml_text=xml))
        return [
            Failure(
                rule=item.get("id", ""),
                level=item.get("flag", "fatal"),
                message=" ".join("".join(item.itertext()).split()),
                location=item.get("location", ""),
            )
            for item in ET.fromstring(report).iter(f"{SVRL}failed-assert")
        ]

    def structure(self, xml: str) -> list[str]:
        """Check element names and order, which the business rules do not cover."""
        refuse_doctype(xml)
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        document = etree.fromstring(xml.encode(), parser)
        kind = etree.QName(document).localname
        if kind not in ("Invoice", "CreditNote"):
            return [f"{kind} is not an invoice or credit note"]
        if kind not in self.schemas:
            self.schemas[kind] = etree.XMLSchema(file=str(SCHEMAS / f"UBL-{kind}-2.1.xsd"))
        self.schemas[kind].validate(document)
        return [error.message for error in self.schemas[kind].error_log]

    def errors(self, xml: str) -> list[Failure]:
        return [f for f in self.check(xml) if f.level == "fatal"]
