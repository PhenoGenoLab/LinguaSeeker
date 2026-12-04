"""Authoritative PubMed metadata and open-access PMC archive locations."""

from __future__ import annotations

import json
import re
from urllib.parse import urlencode
from xml.etree import ElementTree

import httpx
from lit_acquisition import get_config
from lit_acquisition.net.download import secure_fetch

_PMC_ARCHIVE = "https://pmc-oa-opendata.s3.amazonaws.com/"


async def _get_public_bytes(url: str, *, timeout: float, max_bytes: int) -> bytes:
    proxy = get_config().network.resolve_proxy_for_url(url)
    async with httpx.AsyncClient(proxy=proxy, trust_env=False) as client:
        data, _, _ = await secure_fetch(client, url, timeout=timeout, max_redirects=0, max_bytes=max_bytes)
    return data


async def pubmed_summary(pmid: str, *, timeout: float) -> list[dict[str, object]]:
    """Fetch ESummary by primary key, without first performing a keyword search."""
    cfg = get_config().pubmed
    params = {"db": "pubmed", "id": pmid, "retmode": "json"}
    if cfg.api_key:
        params["api_key"] = cfg.api_key
    url = f"{cfg.base_url.rstrip('/')}/esummary.fcgi?{urlencode(params)}"
    data = json.loads(await _get_public_bytes(url, timeout=timeout, max_bytes=65536))
    record = data.get("result", {}).get(pmid)
    if record is None and "result" not in data:
        raise ValueError("Unexpected PubMed summary response")
    return [record] if isinstance(record, dict) and "uid" in record else []


async def pmc_archive_pdf(pmcid: str, *, timeout: float) -> str | None:
    """List version prefixes and address the latest article PDF, not a supplement."""
    query = urlencode({"list-type": "2", "prefix": f"{pmcid}.", "delimiter": "/", "max-keys": 100})
    listing_url = f"{_PMC_ARCHIVE}?{query}"
    data = await _get_public_bytes(listing_url, timeout=timeout, max_bytes=32768)
    root = ElementTree.fromstring(data)
    if root.findtext("{*}IsTruncated") != "false":
        raise ValueError("Incomplete PMC archive listing")
    versions = []
    for node in root.findall("{*}CommonPrefixes/{*}Prefix"):
        if match := re.fullmatch(rf"{re.escape(pmcid)}\.([0-9]{{1,9}})/", node.text or ""):
            versions.append(int(match[1]))
    if not versions:
        return None
    accession = f"{pmcid}.{max(versions)}"
    return f"{_PMC_ARCHIVE}{accession}/{accession}.pdf"
