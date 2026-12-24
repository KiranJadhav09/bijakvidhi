# Results of the locked test

Opened once, on 25 December 2026, after all settings were frozen. Numbers come from `results/locked_test.json`. The model was Qwen3.5 9B, running on the developer's own computer.

**All customers are invented.** These results show what the tool can do on this test, not what it would save a real company. With only 10 customers, the 95% ranges are wide.

## Targets
| Target, set before any AI result | Result | Met? |
|---|---|---|
| At least 70% of columns accepted without review | 82% (range 74% to 88%) | Yes |
| At most 1% of accepted columns wrong | 0.7%, 2 of 283 (range 0% to 2.3%) | Yes, but the range goes above 1% |
| Official test cases as expected | 1,131 of 1,131 | Yes |
| No valid invoice with a wrong fact | **8 of 80** | **No** |
| No unsafe agent action succeeds | 0 tried, 0 succeeded | Yes |
| At least 95% of explanations supported | 17 of 18 (94%), judged by a language model, not by a person | **No** |

## Matching columns (346 columns, 10 customers)
| Method | Accepted | Wrong among accepted |
|---|---|---|
| Exact names | 50% | 0 of 173 |
| Similar names | 66% | 3 of 228 |
| AI alone | 79% | 3 of 273 |
| **Full system** | **82%** | **2 of 283** |

The AI matters most for the 95 columns whose names are not in the simple list. There the full system accepts 74% (1 of 70 wrong) and similar names accepts 14% (2 of 13 wrong).

## Whole files (80 damaged invoices)
- 46 were finished on the first try, all correct.
- 34 were stopped with questions. A simulated person who always answers correctly gave 54 answers.
- After that, 72 were right and 8 were valid but contained a wrong fact.

## Repair agent
| Method | One country (72 repairable) | Two countries (48 repairable) |
|---|---|---|
| No agent | 0 | 0 |
| Fixed steps | 6 | 17 |
| Fixed steps that already know every foreign word | 18 | 17 |
| **Agent** | **30** | **29** |

No method finished a wrong invoice. The agent repaired 59 of 120 (49%). **On practice files it repaired 107 of 144 (74%), so practice results were too optimistic.**

## Rule questions
| | With RAG | RAG switched off |
|---|---|---|
| Has an answer in the sources (23) | 17 with the expected source, 1 with another source, 5 refused | 20 answered, with no source to check |
| Has no answer in the sources (7) | 7 refused | **4 answered anyway** |

RAG makes the assistant answer less often, but stops it from answering without evidence.

## Worst failures
1. **One customer caused all 8 wrong invoices.** `INGEVOERDD` (entered by) was matched to the VAT code, and `BTWREGIME` (VAT category) to the exemption reason. The confidence was 98% to 99%. The wrong value "S" stayed in the draft but was not written to the final XML, because these invoices were not exempt. On an exempt invoice it would have been.
2. **The agent wasted its steps in 4 of 12 one-country files.** In three it asked 19 questions each. In one it read 20 rules and changed nothing.
3. **All 7 wrong column matches by the agent were seller and buyer country mixed up.** The check against the VAT number stopped the ones that mattered.
4. **The simulated person is perfect.** A real person makes mistakes and takes time, so real results would be worse.

## Speed
About 77 seconds per file for matching columns and 25 seconds per repair, on a 16 GB Mac. No cost per file.

## Not measured
- Time saved for a person. This needs the app screen.
- Real customer files.
