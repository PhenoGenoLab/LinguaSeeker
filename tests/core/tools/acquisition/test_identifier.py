"""Consumer regressions for exact identifier requests and PDF handoff."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pymupdf
import pytest
from lit_acquisition.models import OnlineAcquisitionGatewayResult

from src.core.tools.acquisition import AcquisitionSource, DocumentAcquisitionRequest, DocumentAcquisitionService
from src.core.tools.acquisition import identifier as module
from src.core.tools.acquisition import providers
from src.pipeline.skills.acquisition.service import AcquisitionSkill

_TITLE = "Characterization of a splice-site mutation in the tumor suppressor gene FLCN"
_ROW = {"pmid": "28499369", "pmcid": "PMC5429543", "doi": "10.1186/s12881-017-0416-5", "title": _TITLE}


def _response(*items, success=True):
    return OnlineAcquisitionGatewayResult(provider="europepmc", success=success, items=list(items), warnings=[])


@pytest.fixture(autouse=True)
def no_variant_case_screening(monkeypatch):
    """Keep identifier identity/fallback tests independent of the dev config."""
    monkeypatch.setattr("src.core.tools.acquisition.screening.screening_enabled", lambda cfg: False)


@pytest.fixture(autouse=True)
def no_unpaywall(monkeypatch):
    monkeypatch.setattr(module, "get_config", lambda: SimpleNamespace(unpaywall=SimpleNamespace(email="")))
    monkeypatch.setattr(module, "pmc_archive_pdf", AsyncMock(return_value=None))
    monkeypatch.setattr(module, "pubmed_summary", AsyncMock(return_value=[]))
    monkeypatch.setattr(module, "run_relevance_gate", AsyncMock(side_effect=AssertionError("No topic relevance gate")))
    monkeypatch.setattr(
        "lit_acquisition.multilingual_acquisition_workflow", AsyncMock(side_effect=AssertionError("No query translation")),
    )


def _pdf(directory, stem, text):
    path = Path(directory) / f"{stem}.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), text, fontsize=9)
        doc.save(path)
    return str(path)


@pytest.mark.asyncio
@pytest.mark.parametrize(("query", "identifiers", "expected"), [
    ("PMID 28499369", ["28499369"], {"pmid": "28499369"}),
    ("https://pubmed.ncbi.nlm.nih.gov/28499369/", None, {"pmid": "28499369"}),
    (None, ["https://doi.org/10.1186/S12881-017-0416-5"], {"doi": "10.1186/s12881-017-0416-5"}),
    ("PMCID: PMC5429543", None, {"pmcid": "PMC5429543"}),
])
async def test_resolves_only_requested_identity(monkeypatch, query, identifiers, expected):
    async def search(provider, **kwargs):
        assert provider == "europepmc"
        assert kwargs["identifiers"] == expected
        return _response({"title": "Related but wrong article", "pmid": "42"}, _ROW)

    monkeypatch.setattr(module, "search_provider", search)
    result = await DocumentAcquisitionService().acquire(DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE, action="search", query=query, identifiers=identifiers,
    ))
    assert [item.title for item in result.items] == [_TITLE]
    assert result.audit is not None
    assert [row.identity_match for row in result.audit.candidates] == [False, True]


@pytest.mark.asyncio
async def test_wrong_pdf_is_not_handed_off_and_mirror_can_succeed(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "search_provider", AsyncMock(return_value=_response(_ROW)))
    seen = []

    async def download(url, directory, stem):
        seen.append(url)
        # A correction may repeat the original title; it is not the article.
        title = f"Correction to: {_TITLE}" if len(seen) == 1 else _TITLE
        return _pdf(directory, stem, title), url + "?format=never-persist-this", []

    monkeypatch.setattr(module, "download_file_from_url", download)
    agent = SimpleNamespace(reply=AsyncMock(side_effect=AssertionError("Exact acquisition must not use a model")))
    result = await AcquisitionSkill(agent=agent).acquire(DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE, action="download", query="an unrelated topic", identifiers=["28499369"],
        download_path=str(tmp_path),
    ))
    [entry] = result.downloads
    [pdf] = tmp_path.glob("*.pdf")
    assert pdf == Path(entry.file_path)
    assert "pmc.ncbi.nlm.nih.gov" in entry.pdf_url
    assert result.audit is not None
    assert [a.outcome for a in result.audit.attempts] == [
        "matched", "no_location", "identity_unverified", "identity_verified",
    ]
    assert "never-persist-this" not in result.audit.model_dump_json()


@pytest.mark.asyncio
async def test_provider_outage_uses_exact_pubmed_record(monkeypatch):
    calls = []

    async def search(provider, **kwargs):
        calls.append(provider)
        return _response(success=False)

    async def summary(pmid, *, timeout):
        calls.append("pubmed")
        assert pmid == "28499369"
        return [{"title": _TITLE, "uid": pmid, "articleids": [
            {"idtype": "pmc", "value": "PMC5429543"},
            {"idtype": "pmcid", "value": "pmc-id: PMC5429543;"},
        ]}]

    monkeypatch.setattr(module, "search_provider", search)
    monkeypatch.setattr(module, "pubmed_summary", summary)
    result = await DocumentAcquisitionService().acquire(DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE, action="search", identifiers=["28499369"],
    ))
    assert [item.title for item in result.items] == [_TITLE]
    assert calls == ["europepmc", "pubmed"]
    assert result.items[0].identifiers["pmcid"] == "PMC5429543"
    assert result.audit is not None
    assert [attempt.outcome for attempt in result.audit.attempts] == ["provider_failed", "matched"]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 429, 503])
async def test_retries_only_transient_download_failure(monkeypatch, tmp_path, status):
    row = {"doi": "10.1234/example", "title": _TITLE}
    monkeypatch.setattr(module, "search_provider", AsyncMock(return_value=_response(row)))
    urls = []

    async def download(url, directory, stem):
        urls.append(url)
        if len(urls) == 1:
            return None, None, [f"download_error:{url}:Server error '{status} Service Unavailable'"]
        return _pdf(directory, stem, _TITLE), url, []

    monkeypatch.setattr(module, "download_file_from_url", download)
    result = await DocumentAcquisitionService().acquire(DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE, action="download", identifiers=[row["doi"]], download_path=str(tmp_path),
    ))
    assert result.success == (status != 403)
    assert len(urls) == (1 if status == 403 else 2)
    if status == 403:
        assert result.error_code == "fulltext_unavailable"
        assert not result.downloads


@pytest.mark.asyncio
async def test_unmatched_records_never_download(monkeypatch):
    monkeypatch.setattr(module, "search_provider", AsyncMock(return_value=_response({"pmid": "42", "title": _TITLE})))
    monkeypatch.setattr(module, "download_file_from_url", AsyncMock(side_effect=AssertionError("Wrong identifier")))
    result = await DocumentAcquisitionService().acquire(DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE, action="download", identifiers=["28499369"],
    ))
    assert not result.downloads
    assert result.error_code == "identifier_not_found"
    assert result.audit is not None
    assert [attempt.outcome for attempt in result.audit.attempts] == ["no_exact_record", "no_exact_record"]


@pytest.mark.asyncio
async def test_archive_uses_highest_exact_article_version(monkeypatch):
    async def list_objects(_client, url, **kwargs):
        assert "prefix=PMC5429543." in url
        return b"""<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
          <IsTruncated>false</IsTruncated>
          <CommonPrefixes><Prefix>PMC5429543.9/</Prefix></CommonPrefixes>
          <CommonPrefixes><Prefix>PMC5429543.10/</Prefix></CommonPrefixes>
          <CommonPrefixes><Prefix>PMC54295431.99/</Prefix></CommonPrefixes>
          <Contents><Key>PMC5429543.10/supplement.pdf</Key></Contents>
        </ListBucketResult>""", url, "application/xml"

    monkeypatch.setattr(providers, "secure_fetch", list_objects)
    url = await providers.pmc_archive_pdf("PMC5429543", timeout=1)
    assert url == "https://pmc-oa-opendata.s3.amazonaws.com/PMC5429543.10/PMC5429543.10.pdf"
