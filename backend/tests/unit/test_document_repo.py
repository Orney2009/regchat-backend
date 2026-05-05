from app.repositories.document_repo import DocumentRepository


def test_rank_recent_by_doc_type_limits_each_type_to_five():
    docs = []
    for idx in range(7):
        docs.append(
            {
                "doc_type": "Loi",
                "title": f"Loi {idx}",
                "enacted_date": f"2024-01-{idx + 1:02d}",
                "created_at": f"2024-01-{idx + 1:02d}T10:00:00",
            }
        )

    for idx in range(4):
        docs.append(
            {
                "doc_type": "Decret",
                "title": f"Decret {idx}",
                "enacted_date": f"2023-12-{idx + 1:02d}",
                "created_at": f"2023-12-{idx + 1:02d}T10:00:00",
            }
        )

    ranked = DocumentRepository._rank_recent_by_doc_type(docs, per_doc_type=5)

    lois = [item for item in ranked if item.get("doc_type") == "Loi"]
    decrets = [item for item in ranked if item.get("doc_type") == "Decret"]

    assert len(lois) == 5
    assert len(decrets) == 4
    assert lois[0]["title"] == "Loi 6"
