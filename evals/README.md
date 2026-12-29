# Evaluation files

| File | Contents |
|---|---|
| `erp_headers.csv` | 64 field labels from two open-source ERPs, and the invoice field each should match |
| `rag_questions.csv` | Questions about the e-invoice rules, some with no answer in the sources |

## Licence of `erp_headers.csv`
The `header` column holds short field labels taken from:
- rows marked `erpnext`: [ERPNext](https://github.com/frappe/erpnext), Copyright Frappe Technologies Pvt. Ltd. and contributors, [GPL 3.0](https://www.gnu.org/licenses/gpl-3.0.html)
- rows marked `odoo`: [Odoo](https://github.com/odoo/odoo), Copyright Odoo S.A. and contributors, [LGPL 3.0](https://www.gnu.org/licenses/lgpl-3.0.html)

Those rows stay under the licences above. The file is test data: it is read by the evaluation and is not part of the service. This project is not connected to or approved by either owner.

The expected answers were matched by a language model and have not been reviewed by a person.
