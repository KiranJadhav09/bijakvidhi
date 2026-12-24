# BijakVidhi (बीजक विधि)

*Bijak* means invoice and *vidhi* means method.

Turns a messy invoice export into valid European e-invoices, with a person approving every change.

**Status:** Phase 4 code is written and tested with a fake model. **No real AI result has been measured yet.** The web app is still the starter template.

| Result | Source |
|---|---|
| 1,131 of 1,131 official UBL test cases behave as expected | `results/official_cases.json` |
| 240 of 240 invented invoices pass the official rules before damage | `results/test_data.json` |
| With the right column mapping, no damaged invoice was finished with a wrong fact (160 build and tune invoices) | `results/baselines.json` |
| Fuzzy matching on names it does not know: accepts 36% of columns, and 32% of those are wrong | `results/baselines.json` |

| The same matcher, tuned to accept almost no mistakes: accepts 2% of columns | `results/ai_comparison.json` |
| Rule search finds the right passage in its top 6 for 19 of 22 tuning questions | `results/ai_comparison.json` |
| Fixed repair steps, no AI, finish 7 of 96 repairable invoices | `results/ai_comparison.json` |

These customers are invented. The last four rows are the scores the AI must beat or build on.

- [Plan](docs/plan.md): scope, AI limits and test design
- [Interview kit](docs/discovery/interview_guide.md)
- [Sources](docs/sources.md): data and licences

## AI safety
- AI is off unless `PAID_AI=yes`, and every call is checked against `AI_LIMIT_USD` first.
- Cell values are masked before they are sent. Column names, values of up to three characters, and words that need a code (such as units) are not masked.
- The AI cannot approve, send, delete, choose a VAT code or type in a missing fact.
- The default model needs 30-day data retention at the provider. Do not send real customer data without checking the rules that apply.

## Start
```
make setup
make data   # downloads about 45 MB and builds the test customers
make baselines   # scores the simple methods
make ai-estimate # price of an AI run, sends nothing
make test
```
To run the starter app, open Docker Desktop, then use `make db` and `make run`. It opens at http://localhost:8120.

**There is no login.** Use invented data only. This is not tax or legal advice.
