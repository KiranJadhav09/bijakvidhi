
.PHONY: run db stop
run: ## Start the app
	$(RUN) sh -c 'uvicorn fde_invoice_onboarding.app:app --reload --no-access-log --port $$APP_PORT'

db: ## Start the database
	docker compose up -d --wait

stop: ## Stop the database and keep its data
	docker compose down

.PHONY: data
data: ## Download official files, run their test cases and build the test customers
	uv run python -m fde_invoice_onboarding.sources
	uv run python -m fde_invoice_onboarding.official_cases
	uv run python -m fde_invoice_onboarding.generate

.PHONY: baselines
baselines: ## Score the simple methods without AI
	uv run python -m fde_invoice_onboarding.baselines

.PHONY: ai-estimate
ai-estimate: ## Estimate the cost of a run with a paid model. Sends nothing
	uv run python -m fde_invoice_onboarding.ai_eval --estimate

.PHONY: ai-eval
ai-eval: ## Compare the free local AI with simple methods. Needs `ollama serve`
	AI=local uv run python -m fde_invoice_onboarding.ai_eval

.PHONY: worker demo
worker: ## Send approved invoices to the mock network, with repeats
	$(RUN) python -m fde_invoice_onboarding.worker

demo: ## Walk one invented customer through every step. Needs `make db`
	$(RUN) python -m fde_invoice_onboarding.demo

.PHONY: key remove-key
key: ## Make an access key: make key CUSTOMER=acme PERSON=Asha
	@$(RUN) python -m fde_invoice_onboarding.access add "$(CUSTOMER)" "$(PERSON)"

remove-key: ## Remove a person's keys: make remove-key CUSTOMER=acme PERSON=Asha
	@$(RUN) python -m fde_invoice_onboarding.access remove "$(CUSTOMER)" "$(PERSON)"

.PHONY: attacks
attacks: ## Give files with planted instructions to the local AI. Needs `make db` and `ollama serve`
	$(RUN) python -m fde_invoice_onboarding.attacks

.PHONY: record web
record: ## Record real runs for the website. Needs `make db` and `ollama serve`
	$(RUN) python -m fde_invoice_onboarding.record

web: ## Open the website on this computer at http://localhost:3120
	cd web && npm run dev
