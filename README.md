# BijakVidhi (बीजक विधि)

*Bijak* means invoice and *vidhi* means method.

Turns a messy invoice export into valid European e-invoices, with a person approving every change.

**Status:** Phase 4 done: AI suggestions, rule search and repair agent, using a free model on your own computer. These are tuning results. The locked test has not been opened. The web app is still the starter template.

| Result | Source |
|---|---|
| 1,131 of 1,131 official UBL test cases behave as expected | `results/official_cases.json` |
| 240 of 240 invented invoices pass the official rules before damage | `results/test_data.json` |
| With the right column mapping, no damaged invoice was finished with a wrong fact (160 build and tune invoices) | `results/baselines.json` |
| Fuzzy matching on names it does not know: accepts 36% of columns, and 32% of those are wrong | `results/baselines.json` |


### Does AI help? (tuning results)
| Task | Without AI | With local AI (Qwen3.5 9B) |
|---|---|---|
| Unknown column names accepted without review, 15 customers each held out | 2% | 85% |
| Wrong among those accepted | 2 of 8 | 4 of 428 |
| Repairable invoices finished | 7 of 96 | 71 of 96, none wrong |
| Rule questions answered with the right source | not possible | 15 of 22 |
| Unanswerable rule questions refused | not possible | 8 of 8 |

The agent matched 2 of 48 columns wrongly by swapping the seller's and buyer's country. A person must review its changes.

Source: `results/ai_comparison.json`. The customers are invented, and the repair files contain foreign words, which suits AI.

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
To run the starter app, open Docker Desktop, then use `make db` and `make run`. It opens at http://localhost:8120.

**There is no login.** Use invented data only. This is not tax or legal advice.
