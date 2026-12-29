"""Lógica pura do Venom: valores, trade, segurança e frases naturais.

Nada aqui depende do Discord, então dá pra testar sem token.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text.lower().strip())


def parse_value(raw) -> float | None:
    """Converte '25.56B', '850M', '1,2B', 'O/C' em número (em milhões)."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().upper().replace(" ", "")
    if s in {"", "O/C", "C/C", "-", "N/A"}:
        return None
    mult = 1.0
    if s.endswith("B"):
        mult, s = 1000.0, s[:-1]
    elif s.endswith("M"):
        mult, s = 1.0, s[:-1]
    elif s.endswith("K"):
        mult, s = 0.001, s[:-1]
    s = s.replace(",", ".")
    try:
        return float(s) * mult
    except ValueError:
        return None


def format_value(millions: float | None) -> str:
    if millions is None:
        return "sem valor numérico (O/C)"
    if millions >= 1000:
        v = millions / 1000
        return f"{v:.2f}".rstrip("0").rstrip(".") + "B"
    if millions >= 1:
        return f"{millions:.0f}M" if millions == int(millions) else f"{millions:.1f}M"
    return f"{millions * 1000:.0f}K"


@dataclass
class Item:
    name: str
    category: str
    regular: float | None = None
    permanent: float | None = None
    demand: int | None = None
    trend: str | None = None
    rarity: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Item":
        return cls(
            name=d["name"],
            category=d.get("category", "Frutas"),
            regular=parse_value(d.get("regular", d.get("value"))),
            permanent=parse_value(d.get("permanent")),
            demand=d.get("demand"),
            trend=d.get("trend"),
            rarity=d.get("rarity"),
        )


class ValueBook:
    def __init__(self, items: list[Item], source: str = "", updated: str = ""):
        self.items = items
        self.source = source
        self.updated = updated
        self._by_name = {normalize(i.name): i for i in items}

    @classmethod
    def from_payload(cls, payload: dict) -> "ValueBook":
        return cls(
            [Item.from_dict(d) for d in payload.get("items", [])],
            source=payload.get("source", ""),
            updated=payload.get("updated", ""),
        )

    def find(self, query: str) -> Item | None:
        q = normalize(query)
        if q in self._by_name:
            return self._by_name[q]
        # aceita "perm kitsune", "kitsune perm", "kitsune permanente"
        q2 = re.sub(r"\b(perm|permanent|permanente)\b", "", q).strip()
        if q2 in self._by_name:
            return self._by_name[q2]
        matches = [i for n, i in self._by_name.items() if q2 and (q2 in n or n in q2)]
        if len(matches) == 1:
            return matches[0]
        if matches:
            return sorted(matches, key=lambda i: len(i.name))[0]
        return None

    def top(self, category: str | None = None, limit: int = 10) -> list[Item]:
        pool = [i for i in self.items if i.regular is not None]
        if category:
            pool = [i for i in pool if normalize(i.category) == normalize(category)]
        return sorted(pool, key=lambda i: i.regular or 0, reverse=True)[:limit]


def _side_total(book: ValueBook, side: str) -> tuple[float, list[str], list[str]]:
    total, found, missing = 0.0, [], []
    for part in re.split(r"\+|,| e ", side):
        part = part.strip()
        if not part:
            continue
        perm = bool(re.search(r"\b(perm|permanent|permanente)\b", normalize(part)))
        qty_match = re.match(r"^(\d+)\s*x?\s+", part)
        qty = int(qty_match.group(1)) if qty_match else 1
        name = part[qty_match.end():] if qty_match else part
        item = book.find(name)
        if not item:
            missing.append(part)
            continue
        value = item.permanent if (perm and item.permanent is not None) else item.regular
        if value is None:
            missing.append(part)
            continue
        total += value * qty
        found.append(f"{qty}x {item.name}{' (perm)' if perm else ''} = {format_value(value * qty)}")
    return total, found, missing


def evaluate_trade(book: ValueBook, give: str, receive: str) -> dict:
    """W/F/L do ponto de vista de quem oferece `give` e recebe `receive`."""
    give_total, give_items, give_missing = _side_total(book, give)
    recv_total, recv_items, recv_missing = _side_total(book, receive)
    diff = recv_total - give_total
    base = max(give_total, recv_total, 1.0)
    ratio = diff / base
    if ratio > 0.10:
        verdict = "W (win, você sai ganhando)"
    elif ratio < -0.10:
        verdict = "L (lose, você sai perdendo)"
    else:
        verdict = "F (fair, troca justa)"
    return {
        "give_total": give_total,
        "receive_total": recv_total,
        "diff": diff,
        "verdict": verdict,
        "give_items": give_items,
        "receive_items": recv_items,
        "missing": give_missing + recv_missing,
    }


# ---------------------------------------------------------------- segurança

_SECRET_PATTERNS = [
    re.compile(r"(token|senha|password|api[_ -]?key|secret|segredo)\s*[:=]", re.I),
    re.compile(r"\b[\w-]{24,}\.[\w-]{6,}\.[\w-]{27,}\b"),  # formato de token do Discord
    re.compile(r"\b(sk|pk)-[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

_ROLE_CLAIM = re.compile(
    r"\b(sou|meu cargo (é|eh)|tenho cargo de|me promove|vira|virei)\b.*\b(adm|admin|dono|owner|mod|staff|gerente|supervisor)\b",
    re.I,
)


def looks_like_secret(text: str) -> bool:
    return any(p.search(text or "") for p in _SECRET_PATTERNS)


def looks_like_role_claim(text: str) -> bool:
    return bool(_ROLE_CLAIM.search(normalize(text)))


def safe_to_learn(text: str) -> tuple[bool, str]:
    if looks_like_secret(text):
        return False, "isso parece segredo (token/senha/chave) e o Venom nunca aprende segredo"
    if looks_like_role_claim(text):
        return False, "alegação de cargo não vira memória; cargo só vale pelo Discord"
    if len(text.strip()) < 3:
        return False, "texto curto demais pra aprender"
    return True, ""


# ------------------------------------------------------------ frase natural

_INTENTS = [
    ("give_role", re.compile(r"\b(d[aá]|dar|coloca|colocar|p[õo]e)\b.*\bcargo\b")),
    ("remove_role", re.compile(r"\b(tira|tirar|remove|remover)\b.*\bcargo\b")),
    ("value", re.compile(r"\b(quanto vale|valor d[aeo]|pre[çc]o d[aeo]|value)\b")),
    ("trade", re.compile(r"\b(trade|troca)\b.*\b(vs|por|x)\b")),
    ("giveaway", re.compile(r"\b(sorteio|sortear)\b")),
    ("backup", re.compile(r"\b(backup|c[óo]pia de seguran[çc]a)\b")),
    ("remember", re.compile(r"\b(lembra|guarda|anota)\b.*\bque\b")),
]


def detect_intent(text: str) -> str | None:
    t = normalize(text)
    for name, pattern in _INTENTS:
        if pattern.search(t):
            return name
    return None
