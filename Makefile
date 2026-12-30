.PHONY: requirements requirements-check

requirements:
	uv run --project backend python scripts/export_requirements.py

requirements-check:
	uv run --project backend python scripts/export_requirements.py --check
