# BijakVidhi (बीजक विधि)

*Bijak* means invoice and *vidhi* means method.

Turns a messy invoice export into valid European e-invoices, with a person approving every change.

**Status:** Phase 2 done: official rule check and test data. The web app is still the starter template. No AI yet.

| Result | Source |
|---|---|
| 1,131 of 1,131 official UBL test cases behave as expected | `results/official_cases.json` |
| 240 of 240 invented invoices pass the official rules before damage | `results/test_data.json` |

- [Plan](docs/plan.md): scope, AI limits and test design
- [Interview kit](docs/discovery/interview_guide.md)
- [Sources](docs/sources.md): data and licences

## Start
```
make setup
make data   # downloads about 11 MB and builds the test customers
make test
```
To run the starter app, open Docker Desktop, then use `make db` and `make run`. It opens at http://localhost:8120.

**There is no login.** Use invented data only. This is not tax or legal advice.
