# One-command workflows.  `make all` reproduces every number on the dashboard.
PY ?= python

.PHONY: install pipeline sample sql figures notebooks test serve all

install:      ## install Python dependencies
	$(PY) -m pip install -r requirements.txt

pipeline:     ## full 3.7M-row run -> docs/data/*.json, reports/metrics.json
	$(PY) scripts/run_pipeline.py

sample:       ## quick run on the bundled 20k-row sample (seconds)
	$(PY) scripts/run_pipeline.py --sample

sql:          ## SQL analytics layer (DuckDB) -> reports/sql/, cross-checked against Python
	$(PY) scripts/run_sql.py

figures:      ## README charts -> reports/figures/
	$(PY) scripts/make_figures.py

notebooks:    ## re-execute the analysis notebooks in place
	$(PY) -m jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

test:         ## unit tests
	$(PY) -m pytest -q

serve:        ## dashboard at http://localhost:8000
	$(PY) -m http.server 8000 -d docs

all: pipeline sql figures notebooks test
