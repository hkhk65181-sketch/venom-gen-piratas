"""Base de conhecimento da wiki do Blox Fruits.

Resumos próprios e curtos, com link da página da wiki como fonte.
Nada de texto ou imagem copiado em massa da wiki.
Atualizar a base: `python scripts/update_wiki.py`.
"""
from __future__ import annotations

import json
from pathlib import Path

from .logic import normalize

WIKI_BASE = "https://blox-fruits.fandom.com/wiki/"


def wiki_url(title: str) -> str:
    return WIKI_BASE + title.replace(" ", "_")


class WikiBase:
    def __init__(self, entries: list[dict]):
        self.entries = entries

    @classmethod
    def load(cls, path: str | Path) -> "WikiBase":
        path = Path(path)
        if not path.exists():
            return cls([])
        payload = json.loads(path.read_text(encoding="utf-8"))
        return cls(payload.get("entries", []))

    def categories(self) -> list[str]:
        return sorted({e.get("category", "") for e in self.entries if e.get("category")})

    def by_category(self, category: str, limit: int = 25) -> list[dict]:
        return [e for e in self.entries if normalize(e.get("category", "")) == normalize(category)][:limit]

    SYNONYMS = {
        "codigo": "codes", "codigos": "codes", "raca": "race",
        "dragao": "dragon", "ilha": "island", "chefe": "boss chefao",
        "chefao": "boss", "espada": "sword espadas", "arma": "gun armas",
        "fruta": "fruit frutas", "onde": "", "fica": "", "como": "",
        "pega": "", "conseguir": "", "quero": "",
    }

    def search(self, query: str, limit: int = 5) -> list[dict]:
        q = normalize(query)
        q = " ".join(self.SYNONYMS.get(word, word) for word in q.split()).strip()
        q = " ".join(q.split())
        if not q:
            return []
        scored = []
        for entry in self.entries:
            title = normalize(entry.get("title", ""))
            keywords = normalize(" ".join(entry.get("keywords", [])))
            summary = normalize(entry.get("summary", ""))
            score = 0
            if q == title:
                score += 100
            if q in title:
                score += 50
            if title and title in q:
                score += 40
            for word in q.split():
                if len(word) < 3:
                    continue
                if word in title:
                    score += 10
                if word in keywords:
                    score += 6
                if word in summary:
                    score += 2
            if score:
                scored.append((score, entry))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [entry for _, entry in scored[:limit]]


def describe_entry(entry: dict) -> str:
    url = entry.get("url") or wiki_url(entry["title"])
    return (
        f"**{entry['title']}** ({entry.get('category', 'Wiki')})\n"
        f"{entry.get('summary', '')}\n"
        f"Fonte: {url}"
    )
