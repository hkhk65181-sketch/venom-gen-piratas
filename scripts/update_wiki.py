"""Atualiza data/wiki.json a partir da API pública da Blox Fruits Wiki.

Uso:
    python scripts/update_wiki.py            # atualiza resumos existentes
    python scripts/update_wiki.py --limit 20 # só as 20 primeiras (teste)

Regras: só fatos resumidos (primeiro parágrafo curto, cortado), sempre com
link da página como fonte. Nada de copiar texto ou imagem em massa.
Respeita a wiki: uma requisição por página, com pausa entre elas.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://blox-fruits.fandom.com/api.php"
BASE = Path(__file__).resolve().parents[1]
MAX_SUMMARY = 320


def fetch_extract(title: str) -> str | None:
    params = urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts",
        "exintro": "1",
        "explaintext": "1",
        "titles": title,
        "format": "json",
    })
    request = urllib.request.Request(
        f"{API}?{params}",
        headers={"User-Agent": "VenomBot/1.0 (Gen Piratas; atualizacao da base wiki)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    pages = data.get("query", {}).get("pages", {})
    for page in pages.values():
        extract = (page.get("extract") or "").strip()
        if extract:
            return extract
    return None


def shorten(text: str, limit: int = MAX_SUMMARY) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(". ", 1)[0]
    return (cut + ".") if cut else text[:limit] + "…"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--pause", type=float, default=1.0)
    args = parser.parse_args()

    path = BASE / "data" / "wiki.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get("entries", [])
    todo = entries[: args.limit] if args.limit else entries
    updated = 0
    for entry in todo:
        try:
            extract = fetch_extract(entry["title"])
        except Exception as exc:  # noqa: BLE001
            print(f"falhou {entry['title']}: {exc}")
            continue
        if extract:
            entry["summary"] = shorten(extract)
            entry["url"] = "https://blox-fruits.fandom.com/wiki/" + entry["title"].replace(" ", "_")
            updated += 1
            print(f"ok {entry['title']}")
        time.sleep(args.pause)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{updated} entrada(s) atualizada(s) em {path}")


if __name__ == "__main__":
    main()
