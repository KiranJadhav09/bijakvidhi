# Runbook: the five most likely failures

Logs are one JSON line per event. They hold file numbers and counts, never invoice contents. Use the file number to find the details in the database or with `/files/{id}/events`.

## 1. AI does not answer
**You see:** `ai` says "unavailable, so similar names were used", or the repair step returns 503.
**Effect:** more columns need a person. Everything else works.
**Do:** start Ollama (`ollama serve`) and check `AI=local` in `.env`. Files already uploaded can ask for suggestions again until their columns are confirmed.

## 2. A customer's export changed
**You see:** a warning with new or missing columns, or "the values changed in".
**Effect:** the saved mapping is not applied by itself. The file waits for a person.
**Do:** confirm the columns. This saves a new version. If a wrong version was saved, restore an older one with `/mappings/{version}/restore`. Files that already used the wrong version are not changed: confirm them again if nothing in them is approved yet.

## 3. Delivery keeps failing
**You see:** invoices in `failed`, with the reason in `last_error`.
**Do:**
- *Ran out of attempts (5):* check the network, then use `/invoices/{id}/retry`. The key stays the same, so the invoice cannot arrive twice.
- *Rejected:* trying again will not help. Correct the source and upload a new file. The invoice number is free again.

## 4. The database is not reachable
**You see:** answers with status 503.
**Effect:** nothing is half saved, because each step is one transaction.
**Do:** `make db`, then repeat the last step. Uploading the same file again is safe.

## 5. "This file changed in the meantime"
**You see:** status 409.
**Cause:** another person changed the file, or the button was pressed twice.
**Do:** load the file again, look at it and repeat the step if it is still needed.

## Also useful
- **401 or 403:** the key is missing, removed or belongs to another customer. Make a new one with `make key`.
- **429:** a use limit was reached or AI is busy. The message says how long to wait. The limits are in `access.py`.
- **A key was lost or shared:** `make remove-key CUSTOMER=... PERSON=...`, then make a new one.
- **"unexpected error" in the log:** it names the error type and the place in the code, never the contents.

## If a wrong invoice was delivered
Do not edit it. Read its events to see who or what set the wrong value. The seller corrects it with a credit note, following their own accountant's advice. Then add the case to the tests.
