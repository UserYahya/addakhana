"""MediaWiki Action API client for bd.wikimedia.org."""
from dataclasses import dataclass

import httpx
from django.conf import settings

from apps.core.logging import get_logger

log = get_logger("wikisync")


class WikiError(Exception):
    def __init__(self, code: str, info: str = ""):
        super().__init__(f"{code}: {info}")
        self.code = code
        self.info = info


@dataclass
class Page:
    title: str
    exists: bool
    revid: int | None = None
    timestamp: str = ""
    content: str = ""
    curtimestamp: str = ""


class WikiClient:
    def __init__(self, access_token: str | None = None, api_url: str | None = None):
        self.api_url = api_url or settings.WIKI_API
        headers = {"User-Agent": settings.USER_AGENT}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        self.client = httpx.Client(timeout=30, headers=headers)

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _call(self, method: str, params: dict) -> dict:
        params = {**params, "format": "json", "formatversion": "2"}
        try:
            if method == "GET":
                resp = self.client.get(self.api_url, params=params)
            else:
                resp = self.client.post(self.api_url, data=params)
        except httpx.HTTPError as exc:
            log.warning("Wiki API %s failed: %s", params.get("action"), exc)
            raise WikiError("http", str(exc)) from exc
        if resp.status_code != 200:
            log.warning("Wiki API %s HTTP %s", params.get("action"), resp.status_code)
            raise WikiError("http", f"HTTP {resp.status_code}")
        data = resp.json()
        if "error" in data:
            err = data["error"]
            log.info("Wiki API %s error %s", params.get("action"), err.get("code"))
            raise WikiError(err.get("code", "unknown"), err.get("info", ""))
        return data

    def page(self, title: str) -> Page:
        data = self._call(
            "GET",
            {
                "action": "query",
                "prop": "revisions",
                "rvprop": "ids|timestamp|content",
                "rvslots": "main",
                "titles": title,
                "curtimestamp": "1",
            },
        )
        pages = data.get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing") or pages[0].get("invalid"):
            return Page(title=pages[0].get("title", title) if pages else title, exists=False, curtimestamp=data.get("curtimestamp", ""))
        p = pages[0]
        rev = p["revisions"][0]
        return Page(
            title=p["title"],
            exists=True,
            revid=rev["revid"],
            timestamp=rev["timestamp"],
            content=rev["slots"]["main"]["content"],
            curtimestamp=data.get("curtimestamp", ""),
        )

    def parse(self, wikitext: str, title: str) -> str:
        data = self._call(
            "POST",
            {
                "action": "parse",
                "text": wikitext,
                "title": title,
                "contentmodel": "wikitext",
                "prop": "text",
                "disablelimitreport": "1",
                "disableeditsection": "1",
                "pst": "1",
            },
        )
        return data.get("parse", {}).get("text", "")

    def username(self) -> str:
        data = self._call("GET", {"action": "query", "meta": "userinfo"})
        info = data.get("query", {}).get("userinfo", {})
        return "" if info.get("anon") else info.get("name", "")

    def csrf_token(self) -> str:
        data = self._call("GET", {"action": "query", "meta": "tokens", "type": "csrf"})
        token = data.get("query", {}).get("tokens", {}).get("csrftoken")
        if not token or token == "+\\":
            # "+\\" is the anonymous token: the OAuth session is not logged in.
            raise WikiError("badtoken", "no CSRF token for this user")
        return token

    def edit(self, title: str, text: str, summary: str, *, assert_user: str, create: bool, base_revid=None, base_timestamp="", start_timestamp="") -> dict:
        params = {
            "action": "edit",
            "title": title,
            "text": text,
            "summary": summary,
            "assert": "user",
            "assertuser": assert_user,
            "token": self.csrf_token(),
        }
        if create:
            params["createonly"] = "1"
        else:
            params["nocreate"] = "1"
            if base_revid:
                params["baserevid"] = str(base_revid)
            if base_timestamp:
                params["basetimestamp"] = base_timestamp
        if start_timestamp:
            params["starttimestamp"] = start_timestamp
        data = self._call("POST", params)
        result = data.get("edit", {})
        if result.get("result") != "Success":
            raise WikiError("edit-failed", str(result)[:300])
        return result


def article_url(title: str) -> str:
    return settings.WIKI_ARTICLE_URL + title.replace(" ", "_")
