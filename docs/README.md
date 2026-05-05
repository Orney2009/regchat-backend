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

Reprise d'upload Storage pour les arrêtés déjà créés en base:

```bash
python repair_arrete_uploads.py --dry-run
python repair_arrete_uploads.py
```

Ce script ne réingère pas les documents. Il remet uniquement les PDFs `Arrete-*` dans le bucket `regulations` et met à jour `source_documents.storage_path` quand l'objet manque ou doit être réparé.
