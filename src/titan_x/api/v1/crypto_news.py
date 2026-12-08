"""Public RSS headlines for the Titan X crypto workspace."""
from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/crypto-news", tags=["crypto-news"])

FEEDS = (
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
)


def _clean(value: str | None) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()


async def _feed(source: str, url: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=8, follow_redirects=True, headers={"User-Agent": "Titan-X-Crypto/1.0"}) as client:
        response = await client.get(url)
        response.raise_for_status()
    root = ET.fromstring(response.text)
    items = root.findall(".//item")
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")
    output = []
    for item in items[:15]:
        def field(name: str) -> str:
            node = item.find(name)
            if node is None:
                node = item.find("{http://www.w3.org/2005/Atom}" + name)
            return (node.text or "").strip() if node is not None and node.text else ""
        link = field("link")
        if not link:
            node = item.find("{http://www.w3.org/2005/Atom}link")
            link = node.attrib.get("href", "") if node is not None else ""
        title = _clean(field("title"))
        if not title or not link:
            continue
        output.append({
            "title": title,
            "summary": _clean(field("description") or field("summary"))[:500],
            "url": link,
            "published_at": field("pubDate") or field("published") or field("updated"),
            "source": source,
        })
    return output


@router.get("")
async def list_crypto_news():
    results = await asyncio.gather(
        *(_feed(source, url) for source, url in FEEDS),
        return_exceptions=True,
    )
    articles: list[dict[str, Any]] = []
    errors = []
    for (source, _), result in zip(FEEDS, results):
        if isinstance(result, Exception):
            errors.append(source)
        else:
            articles.extend(result)
    if not articles:
        raise HTTPException(502, "Crypto news feeds are temporarily unavailable")
    articles.sort(key=lambda item: item["published_at"], reverse=True)
    return {"provider": "public RSS", "articles": articles[:25], "sources_available": len(FEEDS) - len(errors)}
