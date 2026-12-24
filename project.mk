
.PHONY: run db stop
run: ## Start the app
	$(RUN) sh -c 'uvicorn fde_invoice_onboarding.app:app --reload --port $$APP_PORT'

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
ai-estimate: ## Estimate the cost of an AI run. Sends nothing
	uv run python -m fde_invoice_onboarding.ai_eval --estimate

.PHONY: ai-eval
ai-eval: ## Compare AI with simple methods. Costs money only if PAID_AI=yes
	uv run python -m fde_invoice_onboarding.ai_eval
