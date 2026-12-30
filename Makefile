# --no-project : le script n'a besoin que de la bibliothèque standard, inutile de
# synchroniser tout l'environnement backend (lent, impossible hors ligne). Sans
# projet, uv ignore requires-python : la borne est redonnée ici.
EXPORT = uv run --no-project --python ">=3.11" python scripts/export_requirements.py

.PHONY: requirements requirements-check

requirements:
	$(EXPORT)

requirements-check:
	$(EXPORT) --check
