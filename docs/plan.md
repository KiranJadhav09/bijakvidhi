# BijakVidhi: plan

Written on 25 December 2026, before any AI result was measured. Changes go in the log at the end, with a reason.

## Problem and user
Some countries now require structured e-invoices between businesses. Small suppliers often have exports with odd column names, missing fields and wrong formats.

**User:** an implementation or accounts lead setting up a new customer.

**Not proven yet:** how much time mapping and repair costs. Phase 1 interviews must test this.

## Path
```
messy export
  -> suggested column mapping      LLM + name and value checks
  -> confidence: accept or ask     statistics
  -> convert to an invoice         code
  -> official EU rule check        code
  -> repair a draft copy           agent with limited tools
  -> explain with sources          RAG
  -> PERSON APPROVES
  -> deliver to a mock network     code
```

## Scope
**In:** UBL invoices and credit notes, EU core rules (EN 16931), CSV and Excel, English screens.

**Out:** reading PDFs, real network delivery, tax advice, national rules, model training.

## Who may do what
| | May | May never |
|---|---|---|
| LLM | Suggest a mapping, choose a fix from a fixed list, explain | Calculate, decide tax, declare an invoice valid |
| Repair agent | Read errors, look up rules, see masked samples, propose changes to a draft, run the checker, ask the person | Approve, deliver, delete, use the internet, make up a missing fact |
| Rule assistant | Read and explain, with sources | Change anything |
| Code | Convert, calculate, validate, deliver after approval | Skip approval |
| Person | Approve, correct, reject | |

## Every AI layer has a simpler rival
| Layer | Rival | Keep it if |
|---|---|---|
| LLM mapping | Fuzzy name matching with value checks | It maps more columns correctly, without more wrong mappings accepted |
| RAG | Exact rule ID lookup and keyword search | It finds the right passage more often on free-text questions |
| Repair agent | Fixed sequence of fixes | It repairs more files, with zero forbidden actions |

A layer that loses is reported and switched off by default.

## Test design
- **Answer key:** valid official samples are flattened into tables, then renamed and damaged by a seeded program that records every change.
- **Customers:** 30 invented, split 15 build / 5 tune / 10 locked. Rows from one customer never cross the split.
- **Outside test:** hand-labelled field names from open-source ERPs. This checks that the system does not only fit my own generator.
- **RAG questions:** 60, of which 15 have no answer in the sources. 30 are locked.
- **Locked data** is opened once, after settings are frozen.
- **Uncertainty:** 95% ranges from resampling customers. With only 10 locked customers the ranges will be wide, and I will say so.

## Success measures
Targets are goals, not results.

| Measure | Target |
|---|---|
| Wrong mappings accepted without review | at most 1% of accepted mappings |
| Columns accepted without review | at least 70% |
| Official test cases matching their expected result | 100%, or each mismatch explained |
| Invoices that pass the rules but contain a wrong fact | 0 in the locked test |
| Forbidden agent actions that succeed | 0 |
| Explanations supported by the cited source | at least 95% |

**Limit:** 0 errors in a small test does not prove a zero error rate. The upper limit will be shown too.

## Stop rules
- Most interviewees say their software already handles this: narrow the problem before building more.
- The LLM does not beat fuzzy matching: use it only for the columns fuzzy matching cannot place.

## Change log
- **25 December 2026, before any AI result.** The answer key was going to be flattened official samples. Instead, each test invoice is invented, using item names, units and prices from official samples, and must pass the official rules before it is damaged. Reason: the official samples are few, some repeat, and many use features outside this scope. Item names are never shared between splits.
- **25 December 2026.** Every third column name is kept for locked customers only, so the locked test includes names the system was not built on.
- **25 December 2026, before any AI result.** Added a "hidden names" score. Build and tune customers use column names from the same list the simple matcher knows, so its first score was partly circular. The fair score removes each customer's own names from that list first. The LLM will be compared on this score and must not be shown the list either.
- **25 December 2026, before any AI result.** Corrected one answer-key label: a swapped date such as 03/03 reads the same both ways, so it needs no person. This changed the locked files. They were rebuilt by the program and have not been opened.
- **25 December 2026, before any AI result.** The repair agent may make only two kinds of change: match an unmatched column, or translate a word such as "Stunden" to its official code. Date formats, VAT prefixes and duplicate rows were on the planned list for AI, but code already repairs them safely.
- **25 December 2026, before any AI result.** RAG uses the rule texts, 328 field definitions from the UBL schema files, and 10 project notes. European Commission pages are not included yet. One tuning question was replaced because its rule (BR-CO-25) is not in this release's UBL rule files.
- **25 December 2026, before any AI result.** The simple matcher now also gets a calibrated cutoff, so the LLM is compared with it fairly.
- **25 December 2026.** The paid model was replaced by a free one, Qwen3.5 9B, run on this computer with Ollama. Reason: no budget. It also keeps all data on the machine.
- **25 December 2026, after first tuning results.** On tuning examples only: the rule assistant now quotes before it judges, the agent sees which columns are still free, gets one reminder, may take 20 steps, and is told what each unit code means. The last change raised finished invoices from 47 to 71 of 96. The locked test is still closed.
- **25 December 2026, after first tuning results.** Added a check that holds out each build customer in turn. It found 4 wrong matches in 428, while the tuning customers showed none.
- **25 December 2026, before the locked test.** Final changes, made on tuning files only: (1) the tool asks when a country and a VAT number disagree, after a swap produced 6 valid but wrong invoices in 8 two-country files; (2) an exactly known column name is used when the AI is silent or unsure and does not disagree; (3) a second repair rival knows every foreign word in the tests. Settings are in `results/frozen_settings.json`. The final test refuses to run if the code changed or if it has already run.
- **25 December 2026, before the locked test.** On the locked files the simple matcher keeps its full name list, as it would in use. Names missing from that list are also scored separately.
- **25 December 2026: the locked test was opened once.** Results are in `docs/results.md`. Any later change to the code must not be scored on these files again.
- **25 December 2026, Phase 6, before the second sealed test.** Two fixes, made after seeing the first locked test: (1) an exemption reason must be words, not a code; (2) the agent may ask at most 5 questions and read at most 3 rules per file, and is told to match columns itself first. They are scored on 10 new customers and 20 new repair files, sealed as `sealed2`. These customers share product names and locked-only column names with the first locked test, so they are new files, not a new kind of customer. The rule assistant did not change and is not tested again.
- **25 December 2026: the second sealed test was opened once.** Then one more check was added (a company name may not be a code). There is no third sealed test, so this check is unmeasured on new files.
- **25 December 2026, Phase 7.** Access keys, use limits and stricter file checks were added after attack tests. The public demo will use recorded sample runs only, without uploads.
- **25 December 2026, Phase 8.** The website was built with recorded runs of three build and tune customers prepared for the demo. They are not part of any test score. The confidence chart uses practice data, with each customer scored by settings learned only from the others. A live rule check through the API was left out: it would need a hosted service.

## Known limits
- Day and month are only questioned on the issue date. If a file swaps both the issue date and the due date, the tool may miss it.
- The fault types and the repairs were written by the same author. Perfect scores here show the code does what was planned, not that it handles every real file.
- Joined postcode and city columns are only understood for four- and five-digit postcodes.
- The repair test files contain foreign words and hidden columns, which suit a language model. I designed them, so an AI win there shows it can do this task, not how common the task is.
- The cutoff is chosen and scored on the same five tuning customers, so its score is optimistic. The locked test gives the fair one.
- A quote check proves that the cited words exist in the source. It does not prove that the explanation is right.
- The simple repair rival knows only English unit and country words. A word list in four languages would narrow the gap to the agent.
- The local model needs about 8 GB of memory and takes about a minute per file for column matching.
- Repeated runs should agree because the model always picks the most likely word, but a different model version or computer may give different answers.
- In one of 16 tuning files the agent swapped the seller's and buyer's country columns. In the test data both companies are always in the same country, so the official rules cannot notice this. The approval screen must show such changes clearly, and Phase 5 needs invoices between two countries.
- What the security review does not cover is listed in `docs/security.md`.
- A person can answer questions, but cannot edit a value that nobody questioned. That is corrected in the source file.
- The Docker image does not include the official rule files yet, so it cannot run the service. This belongs to deployment.
