# BijakVidhi (बीजक विधि)

**AI-assisted customer onboarding for e-invoicing.** Turns a messy invoice export into valid European e-invoices, with a person approving every change. *Bijak* means invoice and *vidhi* means method.

![The BijakVidhi website: columns from a German export matched to invoice fields](docs/images/home.png)

**The problem.** Some countries now require structured e-invoices between businesses. Every accounting system names its columns differently, so an implementation team has to map, clean and check each new customer's data.

**What it does**
```mermaid
flowchart LR
    A[Messy CSV or Excel] --> B[Suggest column mapping<br/>names, fuzzy match, LLM]
    B --> C{Confident?}
    C -- no --> D[Ask a person]
    C -- yes --> E[Build UBL invoice]
    D --> E
    E --> F{Official EU rules}
    F -- fail --> G[Repair agent proposes a fix<br/>RAG explains the rule]
    G --> D
    F -- pass --> H[Person approves]
    H --> I[Mock delivery and audit trail]
```

**Stack:** Python, FastAPI, PostgreSQL, Docker, a local LLM through Ollama, RAG, Next.js and TypeScript.

**Status:** a working portfolio project, tested on invented customers only. No real company has used it, and the delivery network is a mock.

## Results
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

**A second sealed test**, after two fixes: 78% of columns accepted without review, 1.1% of those wrong (3 of 269).

**What went wrong:** in the first test, 8 of 80 invoices passed the official rules but held a wrong fact in the draft. The second test had 0 of 80, but the repair agent then made 11 wrong drafts by using a code as a company name. A check now blocks that, and has not been measured on new files. [Full results and worst failures](docs/results.md).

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

## Test order
The test plan was committed before any AI result, and the sealed tests were each opened once.

## Third-party material
Downloaded sources keep their own licences: see [docs/sources.md](docs/sources.md), [evals/README.md](evals/README.md) and [web/public/licences.txt](web/public/licences.txt).

## More projects
- [Redline](https://github.com/KiranJadhav09/redline): finds and tests what companies change in their yearly risk reports
- [CareGap](https://github.com/KiranJadhav09/caregap): finds patients overdue for preventive care, without showing the AI any record
- [Highwater](https://github.com/KiranJadhav09/highwater): two-day outlook for which rivers may rise
