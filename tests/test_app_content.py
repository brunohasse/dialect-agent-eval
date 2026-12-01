"""Project metadata and academic copy shown in the app."""

from app import content

KEYS = ("titre", "sous_titre", "auteur", "direction", "institution", "annee", "contact", "statut")


def test_load_meta_defaults_missing_keys(tmp_path):
    p = tmp_path / "app.yaml"
    p.write_text("titre: X\nauteur: ''\nannee: 2026\n", encoding="utf-8")
    meta = content.load_meta(p)
    assert meta["titre"] == "X"
    assert meta["auteur"] == content.MISSING == "À compléter"  # empty counts as missing
    assert meta["annee"] == "2026"
    assert set(KEYS) <= set(meta)


def test_load_meta_missing_file(tmp_path):
    meta = content.load_meta(tmp_path / "absent.yaml")
    assert all(meta[k] == "À compléter" for k in KEYS)


def test_repo_meta_is_placeholder_until_filled():
    meta = content.load_meta()
    assert meta["auteur"] == "À compléter" and meta["titre"] != "À compléter"


def test_research_copy_is_complete():
    assert [q[0] for q in content.QUESTIONS] == ["QR1", "QR2", "QR3"]
    assert [h[0] for h in content.HYPOTHESES] == ["H1", "H2", "H3"]
    assert len(content.PROTOCOLE) == 4
    for text in (content.RESUME, content.REFERENCES, content.METHODOLOGIE, content.METRIQUES, content.LIMITES):
        assert len(text) > 80


def test_consent_does_not_prime():
    text = content.CONSENTEMENT.lower()
    for word in ("hypoth", "piège", "erreur", "mitaines", "tuque", "simulateur"):
        assert word not in text
    assert "{contact}" in content.CONSENTEMENT
