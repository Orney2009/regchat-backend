# --no-project : le script n'a besoin que de la bibliothèque standard, inutile de
# synchroniser tout l'environnement backend (lent, impossible hors ligne).
EXPORT = uv run --no-project python scripts/export_requirements.py

.PHONY: requirements requirements-check

requirements:
	$(EXPORT)

requirements-check:
	$(EXPORT) --check
