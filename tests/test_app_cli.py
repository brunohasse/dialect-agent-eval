import pytest

from app.main import parse_args


def test_defaults_are_local():
    a = parse_args([])
    assert a.share is False and a.host == "127.0.0.1" and a.port == 7860


def test_share_and_auth():
    a = parse_args(["--share", "--auth", "equipe:secret"])
    assert a.share and a.auth == "equipe:secret"


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("PORT", "8080")
    monkeypatch.setenv("APP_AUTH", "u:p")
    a = parse_args([])
    assert a.port == 8080 and a.auth == "u:p"


def test_bad_auth_is_rejected(monkeypatch):
    from app import main as m

    monkeypatch.setattr(m, "build_app", lambda: pytest.fail("must not launch"))
    with pytest.raises(SystemExit):
        m.main(["--auth", "sans-mot-de-passe"])


def test_mode_default_and_env(monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    assert parse_args([]).mode == "complet"
    monkeypatch.setenv("APP_MODE", "collecte")
    assert parse_args([]).mode == "collecte"
    assert parse_args(["--mode", "complet"]).mode == "complet"


def test_bad_mode_rejected(monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    with pytest.raises(SystemExit):
        parse_args(["--mode", "x"])
    monkeypatch.setenv("APP_MODE", "banca")
    with pytest.raises(SystemExit):
        parse_args([])


def test_consent_version_bumped_with_new_notice():
    from app import main as m

    assert m.CONSENT_VERSION == "consent-v2"


def test_collecte_without_contact_warns(monkeypatch, capsys):
    from app import content
    from app import main as m

    class Fake:
        def queue(self, **kw):
            return self

        def launch(self, **kw):
            pass

    monkeypatch.setattr(m, "build_app", lambda mode="complet": Fake())
    real = content.load_meta()
    monkeypatch.setattr(m.content, "load_meta", lambda: {**real, "contact": content.MISSING})
    m.main(["--mode", "collecte"])
    out = capsys.readouterr().out
    assert "contact" in out.lower() and "configs/app.yaml" in out
