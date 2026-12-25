# BijakVidhi (बीजक विधि)

*Bijak* means invoice and *vidhi* means method.

Turns a messy invoice export into valid European e-invoices, with a person approving every change.

**Status:** Phase 8 done. The website runs on this computer and is not online yet. Its demo replays recorded runs of the real service. The service itself has access keys, upload, column review, questions, approval, an audit trail and a **mock** delivery network. Try it with `make db` and `make demo`.

| Result | Source |
|---|---|
| 1,131 of 1,131 official UBL test cases behave as expected | `results/official_cases.json` |
| 240 of 240 invented invoices pass the official rules before damage | `results/test_data.json` |
| With the right column mapping, no damaged invoice was finished with a wrong fact (160 build and tune invoices) | `results/baselines.json` |
| Fuzzy matching on names it does not know: accepts 36% of columns, and 32% of those are wrong | `results/baselines.json` |


### Does AI help? (locked test, 10 invented customers)
| Task | Without AI | With free local AI |
|---|---|---|
| Columns accepted without review | 66% (3 of 228 wrong) | 82% (2 of 283 wrong) |
| The same, for names the simple list does not have | 14% (2 of 13 wrong) | 74% (1 of 70 wrong) |
| Repairable invoices finished | 23 of 120 | 59 of 120 |
| Unanswerable rule questions refused | | 7 of 7 with sources, 3 of 7 without |

**What went wrong:** in this test, 8 of 80 invoices passed the official rules but held a wrong fact in the draft. After a fix, a second sealed test had 0 of 80, but the repair agent then made 11 wrong drafts by using a code as a company name. [Full results and worst failures](docs/results.md).

- [Runbook](docs/runbook.md) and [customer handover guide](docs/handover.md)
- [Security](docs/security.md): threats, attack tests and what is not covered
- [Deployment](docs/deployment.md): hosting choice, terms and steps
- [Plan](docs/plan.md): scope, AI limits and test design
- [Interview kit](docs/discovery/interview_guide.md)
- [Sources](docs/sources.md): data and licences

## AI safety
- AI runs on your own computer, so no data leaves it. A paid model is optional, off by default, and checked against a spending limit before every call.
- Cell values are masked before they are sent. Column names, values of up to three characters, and words that need a code (such as units) are not masked.
- The AI cannot approve, send, delete, choose a VAT code or type in a missing fact.
- The optional paid model may keep data for 30 days. Do not send it real customer data without checking the rules that apply.

## Start
```
make setup
make data   # downloads about 45 MB and builds the test customers
make baselines   # scores the simple methods
make test
```
To use the AI, install [Ollama](https://ollama.com), then:
```
ollama serve               # keep this running in its own window
ollama pull qwen3.5:9b     # 7.6 GB, once
make ai-eval               # about 30 minutes the first time
```
To run the starter app, open Docker Desktop, then use `make db` and `make run`. It opens at http://localhost:8120. Every customer needs a key: `make key CUSTOMER=acme PERSON=Asha`. In `/docs`, press "Authorize" to enter it.

## Website
```
cd web && npm ci && cd ..   # once, about 410 MB
make web                    # opens at http://localhost:3120
```
Needs Node.js. The demo files in `web/data/` come from `make record`, which runs three invented customers through the real workflow and the local AI. A simulated person gives the answers from the answer key. Pages read their numbers from `results/` when the site is built.

Use invented data only. This is not tax or legal advice.
