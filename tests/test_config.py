from mfbot.config import (
    education_source,
    load_schemes,
    load_sources,
    scheme_by_key,
    settings,
    source_by_id,
)

SCHEME_KEYS = {"hdfc_large_cap", "hdfc_flexi_cap", "hdfc_elss", "hdfc_mid_cap"}


def test_nineteen_sources():
    assert len(load_sources()) == 19


def test_five_groww_pages_and_official_rest():
    sources = load_sources()
    groww = [s for s in sources if s.publisher == "Groww"]
    assert len(groww) == 5
    assert all(not s.official for s in groww)
    assert all(s.official for s in sources if s.publisher != "Groww")


def test_urls_are_https_and_unique():
    urls = [s.url for s in load_sources()]
    assert all(u.startswith("https://") for u in urls)
    assert len(urls) == len(set(urls))


def test_four_schemes():
    assert {s.key for s in load_schemes()} == SCHEME_KEYS


def test_every_source_scheme_is_known():
    for s in load_sources():
        assert s.scheme in SCHEME_KEYS | {"all"}, s.id


def test_every_scheme_has_groww_official_and_factsheet():
    for sch in load_schemes():
        for ref, kind in ((sch.groww_page, "groww_scheme"), (sch.official_page, "html"), (sch.factsheet, "pdf")):
            src = source_by_id(ref)
            assert src.kind == kind
            assert src.scheme == sch.key


def test_old_names_are_aliases():
    assert "hdfc equity fund" in scheme_by_key("hdfc_flexi_cap").aliases
    assert "hdfc mid cap opportunities" in scheme_by_key("hdfc_mid_cap").aliases
    assert "hdfc top 100" in scheme_by_key("hdfc_large_cap").aliases


def test_education_link_is_sebi():
    assert education_source().publisher == "SEBI"


def test_settings_defaults():
    assert settings.groq_model
    assert settings.top_k >= settings.context_chunks
    assert 0 < settings.min_score < 1
