
.PHONY: run db stop
run: ## Start the app
	$(RUN) sh -c 'uvicorn fde_invoice_onboarding.app:app --reload --port $$APP_PORT'

db: ## Start the database
	docker compose up -d --wait

stop: ## Stop the database and keep its data
	docker compose down
