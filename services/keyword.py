from __future__ import annotations

from config import Settings
from services.cache import JsonCache
from services.google_ads import KeywordProvider


def normalize_keywords(text: str) -> list[str]:
    seen: set[str] = set()
    keywords = []
    for line in text.splitlines():
        keyword = " ".join(line.strip().split())
        key = keyword.casefold()
        if keyword and key not in seen:
            seen.add(key)
            keywords.append(keyword)
    return keywords


class KeywordResearchService:
    def __init__(self, provider: KeywordProvider, cache: JsonCache, settings: Settings) -> None:
        self.provider, self.cache, self.settings = provider, cache, settings

    def research(self, keywords: list[str], force_refresh: bool = False) -> list[dict]:
        saved: dict[str, dict] = {}
        needed = []
        for keyword in keywords:
            cached = None if force_refresh else self.cache.get("metrics", keyword.casefold(), self.settings.metrics_cache_days)
            if cached and ("metric_status" not in cached or cached["metric_status"] == "API返却なし"):
                cached = None  # Re-fetch legacy entries that did not preserve missing values.
            if cached:
                saved[keyword.casefold()] = cached
            else:
                needed.append(keyword)
        for start in range(0, len(needed), self.settings.batch_size):
            batch = needed[start:start + self.settings.batch_size]
            records = self.provider.fetch_metrics(batch)
            matches = {}
            for record in records:
                for alias in record.get("close_variants", []):
                    matches.setdefault(alias.casefold(), record)
            # Prefer an exact match over another result's variant.
            matches.update({record["keyword"].casefold(): record for record in records})
            for keyword in batch:
                key = keyword.casefold()
                record = matches.get(key)
                if record is None:
                    saved[key] = {
                        "keyword": keyword, "average_monthly_searches": None,
                        "competition": "不明", "competition_index": None,
                        "low_top_of_page_bid": None, "high_top_of_page_bid": None,
                        "monthly_volumes": [], "source": "取得結果なし",
                        "metric_status": "API返却なし", "representative_keyword": "",
                    }
                    # Preserve the row on reload, but retry it on the next search.
                    self.cache.set("metrics", key, saved[key])
                    continue
                result = {**record, "keyword": keyword,
                          "representative_keyword": record["keyword"],
                          "metric_status": "類似語と統合" if record.get("close_variants")
                          else "取得済み" if record.get("average_monthly_searches") is not None else "指標不明"}
                self.cache.set("metrics", key, result)
                saved[key] = result
        self.cache.save()
        return [{**saved[keyword.casefold()], "keyword": keyword} for keyword in keywords]

    def related(self, seed: str, is_url: bool = False, force_refresh: bool = False) -> list[str]:
        cache_key = f"{'url' if is_url else 'keyword'}:{seed.casefold()}"
        cached = None if force_refresh else self.cache.get("related", cache_key, self.settings.related_cache_days)
        if cached:
            return cached
        suggestions = self.provider.suggest_keywords(seed, is_url)
        unique = list(dict.fromkeys(keyword.strip() for keyword in suggestions if keyword.strip()))
        self.cache.set("related", cache_key, unique)
        self.cache.save()
        return unique
