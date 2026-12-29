# Sources and licences

Checked on 25 December 2026. Not legal advice. `make data` downloads the files into `data/raw/` (not in Git) and compares them with `results/source_checksums.json`.

## Used
| Source | Use | Licence |
|---|---|---|
| [EU validation files](https://github.com/ConnectingEurope/eInvoicing-EN16931), release 1.3.17 | Rule check, test cases, samples, rule texts for RAG | EUPL 1.2: "use the Work in any circumstance and for all usage" |
| [XRechnung test suite](https://github.com/itplr-kosit/xrechnung-testsuite) | More valid samples | Apache 2.0 |
| [UBL 2.1](https://docs.oasis-open.org/ubl/os-UBL-2.1/UBL-2.1.html) | Field meanings for RAG | OASIS: "may be copied and furnished to others", provided its notice is kept |
| [European Commission pages](https://commission.europa.eu/legal-notice_en) | Background for RAG | CC BY 4.0 "unless otherwise indicated"; give credit and state changes. Check each page |

EUPL is a share-alike licence. Keep these files separate and unmodified, with their notices, and recheck its terms before publishing.

## Used in one test file
| Source | Note |
|---|---|
| [ERPNext](https://github.com/frappe/erpnext) (GPL 3) and [Odoo](https://github.com/odoo/odoo) (LGPL 3) field names | 64 field labels are in `evals/erp_headers.csv`, matched by a language model and not yet reviewed by a person. Kept as separate test data with credit and its original licences: see `evals/README.md` |

## Link only, never copy
| Source | Reason |
|---|---|
| CEN standard EN 16931 text | Not confirmed as free to reuse |
| [Peppol BIS Billing files](https://github.com/OpenPEPPOL/peppol-bis-invoice-3) | No licence found in the repository |
| [Belgian e-invoicing site](https://einvoice.belgium.be/en) | Reuse terms not found |

## Never used
Real invoices, real customer names, personal data.

`make data` also downloads 15 UBL 2.1 schema files from OASIS (docs.oasis-open.org), used to check XML structure.

It also downloads [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) (31 MB, MIT licence), a small model used to search by meaning.

The local language model is [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) (Apache 2.0), run with [Ollama](https://github.com/ollama/ollama) (MIT).
