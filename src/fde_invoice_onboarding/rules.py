"""Run the official EU invoice rules. The rule file is used unmodified."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from saxonche import PySaxonProcessor

from .sources import RAW

RULES = RAW / "en16931/ubl/xslt/EN16931-UBL-validation.xslt"
SVRL = "{http://purl.oclc.org/dsdl/svrl}"


@dataclass(frozen=True)
class Failure:
    rule: str
    level: str  # "fatal" makes an invoice invalid; "warning" does not
    message: str
    location: str


class RuleChecker:
    def __init__(self, rules: Path = RULES):
        self.saxon = PySaxonProcessor(license=False)
        compiler = self.saxon.new_xslt30_processor()
        self.sheet = compiler.compile_stylesheet(stylesheet_file=str(rules))

    def check(self, xml: str) -> list[Failure]:
        if "<!DOCTYPE" in xml:
            raise ValueError("DOCTYPE is not allowed in an invoice")  # blocks XML entity attacks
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

    def errors(self, xml: str) -> list[Failure]:
        return [f for f in self.check(xml) if f.level == "fatal"]
