include Makefile.proviso

.PHONY: eval-holdout
eval-holdout:
	python -m experiments.final_review holdout final_holdout

.PHONY: smoke-product eval-clause-pairs
smoke-product:
	$(PYTHON) -m experiments.smoke_product
eval-clause-pairs:
	$(PYTHON) -m experiments.eval_clause_pairs

.PHONY: smoke-what-if
smoke-what-if:
	$(PYTHON) -m experiments.smoke_what_if

.PHONY: smoke-playbook
smoke-playbook:
	$(PYTHON) -m experiments.smoke_playbook

.PHONY: smoke-matter
smoke-matter:
	$(PYTHON) -m experiments.smoke_matter

.PHONY: smoke-ask
smoke-ask:
	$(PYTHON) -m experiments.smoke_ask

.PHONY: smoke-private-matters
smoke-private-matters:
	$(PYTHON) -m experiments.smoke_private_matters

.PHONY: smoke-uploaded-ask
smoke-uploaded-ask:
	$(PYTHON) -m experiments.smoke_uploaded_ask

.PHONY: smoke-amendment-ask
smoke-amendment-ask:
	$(PYTHON) -m experiments.smoke_amendment_ask

.PHONY: smoke-review-reports
smoke-review-reports:
	$(PYTHON) -m experiments.smoke_review_reports

.PHONY: smoke-pilot
smoke-pilot:
	$(PYTHON) -m experiments.smoke_pilot
