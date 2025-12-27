"""Search adapters for internal endpoint or Serper API."""
from __future__ import annotations

import json
import os
import logging
import urllib.request
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


class SearchAdapter:
    """Interface for search adapters."""

    def search(self, query: str, max_results: int = 10) -> List[Dict[str, str]]:
        raise NotImplementedError


class InternalSearchAdapter(SearchAdapter):
    def __init__(self, endpoint: str, timeout: float = 10.0) -> None:
        self.endpoint = endpoint
        self.timeout = timeout

    def search(self, query: str, max_results: int = 10) -> List[Dict[str, str]]:
        payload = json.dumps({"query": query, "size": max_results}).encode()
        try:
            req = urllib.request.Request(self.endpoint, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode())
                results = data.get("results", [])
        except Exception as exc:  # noqa: BLE001 - allow surfacing errors to caller
            logger.error("Internal search failed: %s", exc)
            return []

        normalized = []
        for item in results[:max_results]:
            normalized.append(
                {
                    "title": item.get("title", ""),
                    "link": item.get("link") or item.get("url", ""),
                    "snippet": item.get("snippet", item.get("description", "")),
                }
            )
        return normalized


class SerperSearchAdapter(SearchAdapter):
    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0) -> None:
        self.api_key = api_key or os.environ.get("SERPER_API_KEY", "")
        self.timeout = timeout
        if not self.api_key:
            logger.warning("SERPER_API_KEY not set; search will fail.")

    def search(self, query: str, max_results: int = 10) -> List[Dict[str, str]]:
        headers = {"X-API-KEY": self.api_key, "Content-Type": "application/json"}
        payload = json.dumps({"q": query, "gl": "cn", "hl": "zh-cn"}).encode()
        try:
            req = urllib.request.Request("https://google.serper.dev/search", data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode())
                results = data.get("organic", [])
        except Exception as exc:  # noqa: BLE001
            logger.error("Serper search failed: %s", exc)
            return []

        normalized = []
        for item in results[:max_results]:
            normalized.append(
                {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
                }
            )
        return normalized


def get_adapter(endpoint: Optional[str]) -> SearchAdapter:
    if endpoint:
        return InternalSearchAdapter(endpoint)
    return SerperSearchAdapter()
