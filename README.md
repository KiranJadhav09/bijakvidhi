# BijakVidhi (बीजक विधि)

*Bijak* means invoice and *vidhi* means method.

Turns a messy invoice export into valid European e-invoices, with a person approving every change.

**Status:** Phase 3 done: the core engine works without AI. The web app is still the starter template.

| Result | Source |
|---|---|
| 1,131 of 1,131 official UBL test cases behave as expected | `results/official_cases.json` |
| 240 of 240 invented invoices pass the official rules before damage | `results/test_data.json` |
| With the right column mapping, no damaged invoice was finished with a wrong fact (160 build and tune invoices) | `results/baselines.json` |
| Fuzzy matching on names it does not know: accepts 36% of columns, and 32% of those are wrong | `results/baselines.json` |

These customers are invented. The last row is the score the AI must beat.

- [Plan](docs/plan.md): scope, AI limits and test design
- [Interview kit](docs/discovery/interview_guide.md)
- [Sources](docs/sources.md): data and licences

## Start
```
make setup
make data   # downloads about 11 MB and builds the test customers
make baselines   # scores the simple methods
make test
```
To run the starter app, open Docker Desktop, then use `make db` and `make run`. It opens at http://localhost:8120.

**There is no login.** Use invented data only. This is not tax or legal advice.
