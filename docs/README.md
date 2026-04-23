# Dossier des documents réglementaires

Placez ici les PDFs sources avant de lancer l'ingestion.

Convention recommandée:
- 1 PDF = 1 référence métier dans `documents.json`
- nom du fichier = `REFERENCE.pdf` (ex: `LOI-2017-15-BEN.pdf`)
- éviter les espaces et caractères spéciaux

Vérification rapide:

```bash
python ingest_batch.py --config documents.json --dry-run
```

Le `dry-run` valide:
- la présence des fichiers listés,
- la cohérence des métadonnées minimales,
- la capacité du pipeline à extraire/chunker/embed sans insertion en base.
