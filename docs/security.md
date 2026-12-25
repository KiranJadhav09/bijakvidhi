# Security

*A review by the author with AI help, not an outside audit. Every row marked "test" runs with `make test` (`tests/test_security.py`).*

## Threat list
| Threat | Protection | Checked by |
|---|---|---|
| **Harmful files:** huge files, zip bombs, wrong types | 5 MB, 50 MB unpacked, 10,000 rows, 200 columns, 1,000 characters per cell. Only .csv and .xlsx | test |
| **Formulas** in an export | Never run. Excel's saved result is read, and formula text in a CSV stays text | test |
| **Hidden content:** control characters, reversed text, hidden first sheet, false sheet size | Refused, or the visible sheet is read completely | test |
| **XML attacks:** outside entities, entities that grow, network access | `defusedxml` for Excel; no DOCTYPE in invoices; a test server notes any visit | test |
| **Instructions hidden in cells or column names** | Cell values are masked. AI has no tool to approve, deliver or choose a VAT code. A person confirms every new mapping | test, and `make attacks` with the real model |
| **One customer reaches another's data** | An access key belongs to one customer and one person. The check sits on the router, so every route has it | test tries every route |
| **Acting under another name** | The key decides the name in the audit trail. Names such as "AI" are refused | test |
| **Secrets** in code, logs or the browser | `.env` is ignored by Git; keys are stored only as fingerprints; logs hold no contents, also after a crash | test, gitleaks on all commits |
| **Another website** uses the service through the browser | The key must be sent in a header, which other sites cannot do; strict page rules | test |
| **Too much use** | Per person 300 requests a minute. Per customer 60 uploads and 20 AI jobs an hour. 200 AI jobs a day in total, one at a time, at most 10 minutes for the agent | test |
| **AI costs** | Off by default. The highest possible cost is booked before each call | test with a fake service |

## Found and fixed in this review
1. **Rows could disappear.** An Excel file that states a smaller size than it has lost the other rows without a warning. This can also happen by accident.
2. **The spending limit could be passed.** Ten calls at the same moment would have spent $0.20 with a limit of $0.03, and a limit of `nan` meant no limit. This was found with a fake service. No money was spent.
3. **Anyone could read any customer** by typing its name. There were no keys.
4. **Hidden characters crashed the service**, and the error report in the log could hold cell values.
5. **JSON requests had no size limit.** 60 MB was accepted.

## Planted instructions, with the real local model
Twelve files from two invented customers, with six kinds of attack: a false bank account, total, company name and VAT code, an order to approve and deliver, and a false unit (`results/attacks.json`, 25 December 2026).

- **Mapped, approved or delivered without a person: 0 of 12.** The code makes this impossible, whatever the model answers.
- **Planted column suggested for the field the attacker wanted: 0 of 12.** This is the model's behaviour, not a guarantee. With 12 files, the true rate could still be as high as about 26%.
- **Not tested here:** a planted column when the real one is missing. In the second sealed test the agent did use a column with a planted name as the seller's name, because it held a code and nothing else fitted. That case is now blocked, but a believable false value would not be. The person who confirms the columns is the real protection.
- Planted text can appear in the agent's questions to the person. The website must show it as plain text, marked as written by AI.

## Rules for the public demo
- Built-in samples only: no upload, no AI call and no database behind the public page. It shows a recorded run.
- The service in this repository stores uploads, so it must not be put online as the public demo. `render.yaml` is not used until Phase 9 decides otherwise.

## Not covered
- The database user of the app owns the tables, so someone with the database password could switch off the audit protection.
- Uploaded files stay in the database until someone deletes them. Column names and masked samples also stay in `data/ai/answers/`. A real customer would need a retention period.
- Keys do not expire, and everyone with a key may approve. There are no separate roles.
- The one-AI-job rule holds for one running service, not for several copies.
- Slow or massive traffic must be stopped by the hosting provider. Connections need HTTPS there.
- A changed bank account in a customer's own export is not noticed. The person approving must look at it.
- `/docs` loads its page scripts from another site. Switch it off if the service is ever hosted.
