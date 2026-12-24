from datetime import datetime, timedelta

from cortes import rights
from cortes.models import Channel, License, Source, Video

NOW = datetime(2026, 12, 24, 12, 0)


def setup(s, **lic):
    ch = Channel(slug="c1", name="Canal 1")
    src = Source(platform="youtube", external_id="UCx", name="Fonte")
    s.add_all([ch, src]); s.flush()
    v = Video(platform="youtube", external_id="vid1", source_id=src.id)
    s.add(v); s.flush()
    if lic is not None and lic.get("_none") is None:
        base = dict(source_id=src.id, license_type="written_license", allow_reuse=True, allow_monetization=True,
                    allowed_platforms=["youtube", "tiktok"], allowed_channel_ids=[ch.id], evidence="email 2026-12-01",
                    people_consent=True, attribution_text="Créditos: Fonte", content_id_allowlisted=True)
        base.update(lic)
        s.add(License(**base)); s.flush()
    return ch, v


def ok(s, ch, v, platform="youtube", **kw):
    kw.setdefault("editorial_value", True)
    return rights.check_publication(s, v, ch, platform, now=NOW, **kw)


def test_no_license_is_denied(s):
    ch, v = setup(s, _none=True)
    d = ok(s, ch, v)
    assert not d and "nenhuma licença" in d.reasons[0]
    assert not rights.can_process(s, v, now=NOW)


def test_full_license_allows_and_returns_attribution(s):
    ch, v = setup(s)
    d = ok(s, ch, v, clip_seconds=45)
    assert d.allowed, d.reasons
    assert d.attribution == "Créditos: Fonte"
    assert rights.can_process(s, v, now=NOW)


def test_platform_channel_monetization_checks(s):
    ch, v = setup(s, allow_monetization=False)
    assert not ok(s, ch, v, platform="instagram")
    assert not ok(s, ch, v, monetized=True)
    assert ok(s, ch, v, monetized=False)
    other = Channel(slug="c2", name="Outro"); s.add(other); s.flush()
    assert not ok(s, other, v, monetized=False)


def test_revoked_and_expired_licenses_block(s):
    ch, v = setup(s, revoked_at=NOW - timedelta(hours=1))
    assert not ok(s, ch, v)
    s.query(License).delete(); s.flush()
    s.add(License(source_id=v.source_id, license_type="written_license", allow_reuse=True, allow_monetization=True,
                  allowed_platforms=["*"], allowed_channel_ids=["*"], evidence="x", people_consent=True,
                  attribution_text="c", valid_until=NOW - timedelta(days=1)))
    s.flush()
    assert not ok(s, ch, v)


def test_missing_evidence_or_attribution_blocks(s):
    ch, v = setup(s, evidence="")
    d = ok(s, ch, v)
    assert not d and any("evidência" in r for r in d.reasons)
    s.query(License).update({"evidence": "x", "attribution_text": ""}); s.flush()
    assert any("atribuição" in r for r in ok(s, ch, v).reasons)


def test_cc_by_needs_snapshot_hash(s):
    ch, v = setup(s, license_type="cc_by")
    assert not ok(s, ch, v)
    s.query(License).update({"evidence_sha256": "ab" * 32}); s.flush()
    assert ok(s, ch, v)


def test_youtube_over_60s_without_allowlist_blocked(s):
    ch, v = setup(s, content_id_allowlisted=False)
    assert ok(s, ch, v, clip_seconds=59)
    d = ok(s, ch, v, clip_seconds=75)
    assert not d and any("Content ID" in r for r in d.reasons)
    assert ok(s, ch, v, platform="tiktok", clip_seconds=75)


def test_monetized_requires_editorial_value(s):
    ch, v = setup(s)
    d = ok(s, ch, v, editorial_value=False)
    assert not d and any("valor editorial" in r for r in d.reasons)


def test_own_content_needs_no_external_evidence(s):
    ch, v = setup(s, license_type="own", evidence="", people_consent=False, requires_attribution=False,
                  attribution_text="", content_id_allowlisted=False)
    s.get(Source, v.source_id).owned = True; s.flush()
    assert ok(s, ch, v, clip_seconds=120, editorial_value=False)


def test_own_license_on_third_party_source_is_denied(s):
    # revisão: "own" numa fonte não marcada como nossa liberava tudo sem evidência
    ch, v = setup(s, license_type="own", evidence="", people_consent=False, requires_attribution=False,
                  attribution_text="", content_id_allowlisted=False)
    d = ok(s, ch, v, clip_seconds=300, editorial_value=False)
    assert not d and any("Source.owned" in r for r in d.reasons)


def test_paused_channel_blocks(s):
    ch, v = setup(s)
    ch.paused, ch.paused_reason = True, "strike recebido"
    d = ok(s, ch, v)
    assert not d and "strike" in d.reasons[0]


def test_video_specific_license_overrides_restrictive_source_license(s):
    ch, v = setup(s, allowed_platforms=["tiktok"])
    s.add(License(source_id=v.source_id, video_external_id="vid1", license_type="written_license", allow_reuse=True,
                  allow_monetization=True, allowed_platforms=["youtube"], allowed_channel_ids=[ch.id], evidence="x",
                  people_consent=True, attribution_text="c", content_id_allowlisted=True))
    s.flush()
    d = ok(s, ch, v)
    assert d.allowed and d.license_id is not None


def test_auto_mode_disabled_by_default(monkeypatch):
    monkeypatch.delenv("CORTES_ALLOW_AUTO", raising=False)
    assert rights.effective_mode(Channel(slug="x", name="x", mode="auto")) == "semi"
    monkeypatch.setenv("CORTES_ALLOW_AUTO", "1")
    assert rights.effective_mode(Channel(slug="x", name="x", mode="auto")) == "auto"


def _video_lic(s, v, ch, **kw):
    base = dict(source_id=v.source_id, video_external_id=v.external_id, license_type="written_license",
                allow_reuse=True, allow_monetization=True, allowed_platforms=["youtube"], allowed_channel_ids=[ch.id],
                evidence="x", people_consent=True, attribution_text="c", content_id_allowlisted=True)
    base.update(kw)
    lic = License(**base); s.add(lic); s.flush()
    return lic


def test_restrictive_video_license_is_not_overridden_by_broad_source_license(s):
    # revisão: a licença ampla da fonte passava por cima da restrição específica do vídeo
    ch, v = setup(s, allowed_platforms=["*"], allowed_channel_ids=["*"])
    _video_lic(s, v, ch, allow_monetization=False, allowed_platforms=["tiktok"])
    assert not ok(s, ch, v, clip_seconds=30)                       # youtube não está na específica
    assert not ok(s, ch, v, platform="tiktok", clip_seconds=30)   # monetização negada na específica
    assert ok(s, ch, v, platform="tiktok", clip_seconds=30, monetized=False)


def test_revoked_video_license_is_not_resurrected_by_source_license(s):
    ch, v = setup(s, allowed_platforms=["*"], allowed_channel_ids=["*"])
    _video_lic(s, v, ch, revoked_at=NOW - timedelta(hours=1))
    d = ok(s, ch, v, clip_seconds=30)
    assert not d and "nenhuma licença ativa" in d.reasons[0]
    assert not rights.can_process(s, v, now=NOW)


def test_unknown_duration_is_denied_where_duration_matters(s):
    # revisão: clip_seconds=None pulava a regra dos 60 s e o máximo da licença
    ch, v = setup(s, content_id_allowlisted=False)
    assert not ok(s, ch, v)                          # youtube sem allowlist exige duração
    assert ok(s, ch, v, platform="tiktok")           # sem limite na licença: duração não é exigida
    s.query(License).update({"max_clip_seconds": 0.0}); s.flush()
    assert not ok(s, ch, v, platform="tiktok")       # 0 é limite, não "sem limite"
    assert not ok(s, ch, v, platform="tiktok", clip_seconds=5)


def test_platform_is_normalized_and_validated(s):
    # revisão: "YouTube" escapava da regra dos 60 s
    ch, v = setup(s, allowed_platforms=["*"], content_id_allowlisted=False)
    assert not ok(s, ch, v, platform="YouTube", clip_seconds=120)
    assert ok(s, ch, v, platform=" YouTube ", clip_seconds=45)
    d = ok(s, ch, v, platform="myspace", clip_seconds=10)
    assert not d and "rede desconhecida" in d.reasons[0]


def test_cli_valid_until_parsing():
    from cortes.cli import parse_valid_until
    assert parse_valid_until("2027-01-31") == datetime(2027, 2, 1, 2, 59, 59)          # fim do dia em SP (UTC-3)
    assert parse_valid_until("2027-01-31T10:00:00-03:00") == datetime(2027, 1, 31, 13, 0)
    assert parse_valid_until("2027-01-31T10:00:00") == datetime(2027, 1, 31, 13, 0)    # sem fuso = SP


def test_consent_is_a_publication_rule_not_a_processing_rule(s):
    ch, v = setup(s, people_consent=False)
    assert rights.can_process(s, v, now=NOW).allowed  # análise interna não é uso público da imagem
    d = ok(s, ch, v, clip_seconds=45, monetized=True)
    assert not d and any(r.startswith("[oficial:consent_commercial]") for r in d.reasons)
    d = ok(s, ch, v, clip_seconds=45, monetized=False)
    assert not d and any("[projeto:consent_unmonetized]" in r for r in d.reasons)
    ch.settings = {"rights_policy": {"require_consent_unmonetized": False}}
    d = ok(s, ch, v, clip_seconds=45, monetized=False)
    assert d.allowed and any("consentimento" in w for w in d.warnings)
    assert not ok(s, ch, v, clip_seconds=45, monetized=True)  # a política não alcança a regra oficial


def test_project_policies_downgrade_to_warnings_but_license_terms_stay_hard(s):
    ch, v = setup(s, content_id_allowlisted=False, max_clip_seconds=90)
    d = ok(s, ch, v, clip_seconds=80)
    assert not d and any("[projeto:yt_short_claim_60s]" in r for r in d.reasons)
    ch.settings = {"rights_policy": {"youtube_allowlist_over_60s": False, "editorial_value_monetized": False}}
    d = ok(s, ch, v, clip_seconds=80, editorial_value=False)
    assert d.allowed and len(d.warnings) >= 2
    # duração ausente continua bloqueando (não dá para avaliar o risco), e o máximo da licença continua rígido
    assert not ok(s, ch, v, clip_seconds=None)
    d = ok(s, ch, v, clip_seconds=120)
    assert not d and any("[licenca:license_terms]" in r for r in d.reasons)
    # políticas desconhecidas em settings são ignoradas (não abrem brechas)
    ch.settings = {"rights_policy": {"no_license": False}}
    assert rights.channel_policy(ch) == rights.DEFAULT_POLICY


def test_meta_and_tiktok_originality_warnings(s):
    ch, v = setup(s, allowed_platforms=["*"])
    d = ok(s, ch, v, platform="instagram", clip_seconds=30)
    assert d.allowed and any("Meta" in w for w in d.warnings)
