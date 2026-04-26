import io
from typing import Optional, Dict, Any
from app.clients.supabase_client import get_supabase_client


class SheetRepository:

    def create_sheet(
        self,
        title: str,
        subject: str,
        content_md: str,
        country_id: str,
        domain_id: Optional[str] = None,
        user_id: Optional[str] = None,
        sheet_type: str = "synthese",
    ) -> str:
        """Insère une fiche en base et retourne son ID."""
        sb = get_supabase_client()
        payload = {
            "title": title,
            "content_md": content_md,
            "sheet_type": sheet_type,
            "user_id": user_id,
        }
        # Les colonnes subject / country_id / domain_id sont optionnelles selon le schéma existant
        # On les injecte si elles existent (robustesse si la table ne les a pas encore)
        try:
            payload["subject"] = subject
            payload["country_id"] = country_id
            if domain_id:
                payload["domain_id"] = domain_id
        except Exception:
            pass

        result = sb.table("generated_sheets").insert(payload).execute()
        return result.data[0]["id"]

    def update_sheet_storage(self, sheet_id: str, storage_path: str) -> None:
        """Met à jour le chemin de stockage d'une fiche après upload."""
        sb = get_supabase_client()
        sb.table("generated_sheets").update({"storage_path": storage_path}).eq("id", sheet_id).execute()

    def get_sheet(self, sheet_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Retourne les métadonnées d'une fiche.
        Si user_id fourni, vérifie que la fiche appartient à cet utilisateur.
        """
        sb = get_supabase_client()
        query = sb.table("generated_sheets").select("*").eq("id", sheet_id)
        if user_id:
            query = query.eq("user_id", user_id)
        result = query.single().execute()
        return result.data or None

    def upload_sheet_pdf(self, pdf_bytes: bytes, sheet_id: str) -> str:
        """
        Envoie les octets PDF dans le bucket 'sheets' de Supabase Storage.
        Retourne le chemin de stockage.
        """
        from app.core.config import settings
        sb = get_supabase_client()
        bucket = settings.SHEETS_BUCKET
        storage_path = f"{sheet_id}.pdf"

        sb.storage.from_(bucket).upload(
            path=storage_path,
            file=io.BytesIO(pdf_bytes),
            file_options={"content-type": "application/pdf", "upsert": "true"},
        )
        return storage_path

    def get_download_url(self, storage_path: str, expires_in: int = 3600) -> str:
        """Génère une URL signée pour le téléchargement du PDF (valide `expires_in` secondes)."""
        from app.core.config import settings
        sb = get_supabase_client()
        result = sb.storage.from_(settings.SHEETS_BUCKET).create_signed_url(
            path=storage_path, expires_in=expires_in
        )
        return result.get("signedURL", "")
