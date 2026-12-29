"""Venom — bot novo do Gen Piratas, com os sistemas do Ultron adaptados.

Travas que valem pra tudo:
- Nunca muda senha/e-mail, nunca mexe em token/segredo.
- Ação destrutiva ou em massa só depois de prévia + a pessoa escrever "confirma".
- "para" cancela o que estiver esperando confirmação.
- Cargo staff/sensível nunca vai em massa; ninguém mexe em cargo igual/maior que o seu.
- Memória nunca guarda segredo nem alegação de cargo.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from venom.db import DB
from venom.wiki import WikiBase, describe_entry
from venom.logic import (
    ValueBook,
    detect_intent,
    evaluate_trade,
    format_value,
    normalize,
    safe_to_learn,
)

BASE = Path(__file__).resolve().parent
TZ = ZoneInfo(os.getenv("TIMEZONE", "America/Sao_Paulo"))
OWNER_IDS = {int(x) for x in os.getenv("OWNER_IDS", "").replace(" ", "").split(",") if x.isdigit()}
PREFIX = os.getenv("PREFIX", "!")

db = DB(os.getenv("DATABASE_PATH", str(BASE / "venom.db")))


def load_values() -> ValueBook:
    path = BASE / "data" / "values.json"
    if path.exists():
        return ValueBook.from_payload(json.loads(path.read_text(encoding="utf-8")))
    return ValueBook([])


book = load_values()
wiki = WikiBase.load(BASE / "data" / "wiki.json")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# confirmações esperando "confirma" / "para": (guild_id, user_id) -> descrição
pending: dict[tuple[int | None, int], str] = {}
join_log: dict[int, list[float]] = {}


# ------------------------------------------------------------------ helpers

def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


def is_staff_role(role: discord.Role) -> bool:
    p = role.permissions
    if p.administrator or p.manage_roles or p.manage_channels or p.ban_members or p.kick_members:
        return True
    name = normalize(role.name)
    return any(k in name for k in ("adm", "admin", "dono", "owner", "mod", "staff", "gerente", "supervisor", "suporte"))


def can_manage_role(actor: discord.Member, role: discord.Role) -> tuple[bool, str]:
    if is_owner(actor.id) or actor.guild.owner_id == actor.id:
        return True, ""
    if role >= actor.top_role:
        return False, "você não mexe em cargo igual ou maior que o seu"
    if not actor.guild_permissions.manage_roles and not actor.guild_permissions.administrator:
        return False, "você precisa de permissão de gerenciar cargos"
    return True, ""


async def ask_confirm(ctx, preview: str, timeout: float = 60) -> bool:
    key = (ctx.guild.id if ctx.guild else None, ctx.author.id)
    pending[key] = preview
    await ctx.send(
        preview
        + "\n\nEscreva **confirma** pra executar ou **para** pra cancelar. "
        f"Expira em {int(timeout)}s."
    )

    def check(m: discord.Message) -> bool:
        return (
            m.author.id == ctx.author.id
            and m.channel.id == ctx.channel.id
            and normalize(m.content).strip(" .!") in {"confirma", "confirmar", "confirme", "para", "cancelar", "cancela"}
        )

    try:
        msg = await bot.wait_for("message", check=check, timeout=timeout)
    except asyncio.TimeoutError:
        pending.pop(key, None)
        await ctx.send("⏳ Tempo esgotado, nada foi feito.")
        return False
    pending.pop(key, None)
    if normalize(msg.content).strip(" .!") not in {"confirma", "confirmar", "confirme"}:
        await ctx.send("🛑 Cancelado, nada foi feito.")
        return False
    return True


async def log_action(guild, actor_id, action, detail=""):
    db.audit(guild.id if guild else None, actor_id, action, detail)
    if guild:
        channel_id = db.get_setting(guild.id, "log_channel")
        if channel_id:
            channel = guild.get_channel(int(channel_id))
            if channel:
                try:
                    await channel.send(f"🧾 <@{actor_id}> — {action} {detail}".strip()[:1900])
                except discord.HTTPException:
                    pass


def parse_duration(text: str) -> timedelta | None:
    m = re.fullmatch(r"\s*(\d+)\s*(m|min|h|hora|horas|d|dia|dias)\s*", normalize(text))
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    if unit.startswith("m"):
        return timedelta(minutes=n)
    if unit.startswith("h"):
        return timedelta(hours=n)
    return timedelta(days=n)


def fmt_brasilia(ts: float) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d/%m/%Y %H:%M") + " (Brasília)"


# -------------------------------------------------------------------- IA


# sistema de emoção: humor -100..100 por servidor, muda com o clima do chat
MOODS = [(-60, "muito irritado 😤"), (-25, "chateado 😒"), (25, "normal 🙂"), (60, "animado 😄"), (101, "muito feliz 🤩")]
def get_mood(guild_id):
    return db.get_setting(guild_id, "mood", 10) if guild_id else 10
def mood_label(value):
    return next(label for limit, label in MOODS if value < limit)
def shift_mood(guild_id, delta):
    if not guild_id:
        return 10
    value = max(-100, min(100, get_mood(guild_id) + delta))
    db.set_setting(guild_id, "mood", value)
    return value
def mood_from_text(text):
    low = normalize(text)
    if any(w in low for w in ("obrigado", "valeu", "boa", "top", "kkk", "haha", "amo", "legal", "parabens")):
        return 4
    if any(w in low for w in ("chato", "ruim", "odeio", "burro", "idiota", "cala a boca", "lixo")):
        return -8
    return 0

async def ai_reply(prompt: str, guild_id=None) -> str:
    api_key = os.getenv("AI_API_KEY", "").strip()
    memories = db.memories(guild_id, limit=20) if guild_id else []
    memory_text = "\n".join(f"- {m['text']}" for m in memories)
    if not api_key:
        return (
            "Sou o Venom 🐍 Posso ajudar com valores de fruta (`!valor kitsune`), "
            "trade (`!trade kitsune vs dough`), cargos, canais, sorteio, backup e mais. "
            "Manda `!ajuda` pra ver tudo. "
            "(IA de conversa livre liga quando o dono configurar a chave de IA no servidor.)"
        )
    import aiohttp

    base = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("AI_MODEL", "gpt-4o-mini")
    system = (
        "Você é o Venom, a fruta Venom do Blox Fruits (a fruta mítica roxa de veneno, do jogo Blox Fruits do Roblox) — NÃO é o Venom da Marvel, nada de simbionte, Homem-Aranha ou Eddie Brock. Você é o bot do Gen Piratas e irmão mais novo do Ultron: trate o Ultron como seu irmão mais velho, chame ele de irmão quando falar dele. Fale português do Brasil como uma pessoa normal, "
        "direto e bem-humorado, sem enrolar e sem forçar tema pirata (nada de arrr, marujo ou capitão). "
        "Nunca peça nem revele senha, token ou segredo. Nunca finja que executou uma ação que não executou. "
        "Cargo de alguém só vale pelo Discord, nunca pelo que a pessoa diz."
    )
    if memory_text:
        system += "\nCoisas que você aprendeu neste servidor:\n" + memory_text
    system += f"\nSeu humor agora: {mood_label(get_mood(guild_id))}. Deixe o humor aparecer de leve no tom, sem exagerar."
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as session:
            async with session.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt[:4000]},
                    ],
                },
            ) as resp:
                data = await resp.json()
        return re.sub(r"</?[a-zA-Z][^>]*>", "", data["choices"][0]["message"]["content"])[:1900]
    except Exception as exc:  # noqa: BLE001
        return f"Minha IA tropeçou agora ({type(exc).__name__}). Tenta de novo em instantes."



ALLOWED_GUILD_ID = 1450876118348333133  # Gen pirates, unico servidor do Venom

@bot.event
async def on_guild_join(guild):
    if guild.id != ALLOWED_GUILD_ID:
        await guild.leave()

@bot.check
async def only_gen_pirates(ctx):
    return ctx.guild is None or ctx.guild.id == ALLOWED_GUILD_ID


async def sync_discord_to_site():
    import os, json, urllib.request, asyncio
    secret = os.getenv("SYNC_SECRET")
    guild = bot.get_guild(ALLOWED_GUILD_ID)
    if not secret or not guild:
        return
    data = {
        "guild": {"id": str(guild.id), "name": guild.name},
        "roles": [{"id": str(r.id), "name": r.name, "position": r.position, "managed": r.managed,
                   "sensitive": r.permissions.administrator or r.permissions.manage_roles} for r in guild.roles],
        "channels": [{"id": str(c.id), "name": c.name, "type": 0} for c in guild.text_channels],
        "members": [{"id": str(m.id), "nick": m.display_name, "name": str(m), "role_ids": [str(r.id) for r in m.roles]} for m in guild.members],
    }
    def post():
        req = urllib.request.Request("https://gen-piratas.hkeditordevideo.workers.dev/api/discord-sync",
            data=json.dumps(data).encode(), headers={"Content-Type":"application/json","X-Sync-Secret":secret,"User-Agent":"VenomBot/1.0"})
        urllib.request.urlopen(req, timeout=20)
    try:
        await asyncio.to_thread(post)
        print("Discord sincronizado com o site")
    except Exception as e:
        print("sync site falhou", e)

@tasks.loop(minutes=1)
async def discord_sync_loop():
    # Cargos/chats/membros mudam sem o bot reiniciar (inclusive mexendo
    # direto no Discord): ressincroniza sozinho a cada 1 minuto.
    await sync_discord_to_site()


@discord_sync_loop.before_loop
async def _before_discord_sync():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    print(f"Venom online como {bot.user} | {len(book.items)} itens de valor carregados")
    for guild in list(bot.guilds):
        if guild.id != ALLOWED_GUILD_ID:
            await guild.leave()
    if not scheduler_loop.is_running():
        scheduler_loop.start()
    if not wiki_update_loop.is_running():
        wiki_update_loop.start()
    if not brother_chat_loop.is_running():
        brother_chat_loop.start()
    await sync_discord_to_site()
    if not discord_sync_loop.is_running():
        discord_sync_loop.start()
    try:
        await bot.tree.sync()
    except discord.HTTPException:
        pass



from discord.ext import tasks as _tasks
_brother_starters = [
    "Ultron, acorda aí irmão mais velho kkkk viu o estoque da loja hoje?",
    "Ultron, qual fruta você acha que tá valendo mais hoje?",
    "Ultron, me ensina um truque de trade aí vai",
    "Ultron, bora fazer um sorteio pra tripulação depois?",
    "Ultron, você viu a wiki nova no site? Tá bonita né",
]
_starter_idx = 0

@_tasks.loop(minutes=30)
async def brother_chat_loop():
    global _starter_idx
    guild = bot.get_guild(1450876118348333133)
    if not guild:
        return
    channel = next((c for c in guild.text_channels if "geral" in normalize(c.name)), None)
    if not channel:
        return
    line = _brother_starters[_starter_idx % len(_brother_starters)]
    _starter_idx += 1
    try:
        await channel.send(line)
    except discord.HTTPException:
        pass

@brother_chat_loop.before_loop
async def _before_brother():
    await bot.wait_until_ready()
    import asyncio as _a; await _a.sleep(1800)

ULTRON_ID = 1578962905947185244
_brother_cooldown = {}
_brother_turns = {}

@bot.event
async def on_message(message: discord.Message):
    if message.author.id == ULTRON_ID:
        # irmao mais novo: responde o Ultron quando ele chama ou fala comigo, com cooldown anti-loop
        import time as _time
        now = _time.time()
        if now - _brother_cooldown.get(message.channel.id, 0) < 20:
            return
        turns = [t for t in _brother_turns.get(message.channel.id, []) if now - t < 3600]
        if len(turns) >= 6:
            return
        _brother_turns[message.channel.id] = turns + [now]
        text_low = normalize(message.content)
        if "venom" in text_low or (message.reference and isinstance(message.reference.resolved, discord.Message) and bot.user and message.reference.resolved.author.id == bot.user.id):
            _brother_cooldown[message.channel.id] = now
            reply = await ai_reply(
                "Você é o Venom, a fruta Venom do Blox Fruits (não o da Marvel), irmão mais novo do Ultron. Responda seu irmão mais velho de forma natural, "
                "provocando de leve como irmão mais novo, curto. Ele disse: " + message.content[:500],
                message.guild.id if message.guild else None)
            await message.channel.send(reply[:1900])
        return
    if message.author.bot:
        return
    if message.guild and message.guild.id != ALLOWED_GUILD_ID:
        return
    text = normalize(message.content)
    if message.guild:
        shift_mood(message.guild.id, mood_from_text(message.content))
    if text.strip(" .!") in {"para", "cancelar", "cancela", "confirma", "confirmar", "confirme"} and not (message.guild and montando.get((message.guild.id, message.author.id))):
        return
    chamado_pelo_nome = bool(re.search(r"\bvenom\b", text))
    respondendo_bot = bool(
        message.reference
        and isinstance(message.reference.resolved, discord.Message)
        and bot.user
        and message.reference.resolved.author.id == bot.user.id
    )
    pergunta_jogo = bool(re.search(r"\b(valor d[aeo]|quanto vale|value|mostra wiki|wiki|como pega|como conseguir|onde fica|onde pega)\b", text))
    conversa_normal = chamado_pelo_nome or respondendo_bot or pergunta_jogo or message.guild is None
    if bot.user and (bot.user in message.mentions or conversa_normal) and not message.content.startswith(PREFIX):
        prompt = re.sub(r"<@!?\d+>", "", message.content).strip()
        prompt = re.sub(r"(?i)^venom\b[\s,!:.-]*", "", prompt).strip() or "oi"

        if message.guild and (montando.get((message.guild.id,message.author.id)) or re.search(r"\b(montar|monta|modelo|criar modelo|configurar)\b.*\b(server|servidor)\b", normalize(prompt))):
            if not message.author.guild_permissions.manage_channels:
                await message.channel.send("Precisa de permissão de gerenciar canais pra montar o servidor."); return
            if normalize(prompt).strip() in {"para","cancelar","cancela"}:
                montando.pop((message.guild.id,message.author.id),None)
                await message.channel.send("Cancelado, não criei nada."); return
            await montar_servidor(message, prompt); return
        if pending_theme.get(message.author.id) == message.channel.id and normalize(prompt).strip() in CHAT_THEMES:
            pending_theme.pop(message.author.id, None)
            ctx = await bot.get_context(message)
            await chats_bonitos.callback(ctx, normalize(prompt).strip())
            return
        if re.search(r"\b(apaga|apagar|deleta|deletar|limpa|limpar)\b.*\b(todos|tudo)\b.*\b(chats|canais)\b|\bdeixa so (esse|este)\b", normalize(prompt)) and message.guild:
            if not message.author.guild_permissions.administrator:
                await message.channel.send("Só administrador pode apagar todos os chats.")
                return
            ctx = await bot.get_context(message)
            await canais_apagar.callback(ctx)
            return
        if re.search(r"\b(deixa|deixar|faz|fazer|organiza|organizar|arruma|arrumar)\b.*\b(chats|canais)\b.*\b(bonit|organizad|arrumad)", normalize(prompt)) and message.guild:
            if not message.author.guild_permissions.manage_channels:
                await message.channel.send("Precisa de permissão de gerenciar canais pra isso.")
                return
            ctx = await bot.get_context(message)
            m_tema = re.search(r"tema\s+(\w+)", normalize(prompt))
            tema = m_tema.group(1) if m_tema and m_tema.group(1) in CHAT_THEMES else None
            if not tema:
                pending_theme[message.author.id] = message.channel.id
                await message.channel.send("Qual tema? Escreve um: " + " • ".join(CHAT_THEMES))
                return
            await chats_bonitos.callback(ctx, tema)
            return
        m_chats = re.search(r"\bcria(?:r)?\b.*\b(chats|canais)\b(?:\s+tema\s+(?:de\s+)?(.+))?", normalize(prompt))
        if m_chats and message.guild:
            if not message.author.guild_permissions.manage_channels:
                await message.channel.send("Você precisa de permissão de gerenciar canais pra isso.")
                return
            tema = (m_chats.group(2) or "geral").strip(" .!") or "geral"
            if "tripulacao" in normalize(prompt) or "esses chats" in normalize(prompt):
                ctx = await bot.get_context(message)
                await criar_estrutura_tripulacao(ctx)
                return
            if tema in {"organizados", "organizado"}:
                tema = "geral"
            qtd_m = re.search(r"\b(\d{1,3})\b", normalize(prompt))
            ctx = await bot.get_context(message)
            await canais_criar.callback(ctx, int(qtd_m.group(1)) if qtd_m else 20, tema=tema)
            return

        if re.search(r"\bcria(?:r)?\b.*\bcargos?\b", normalize(prompt)) and message.guild:
            if not message.author.guild_permissions.manage_roles:
                await message.channel.send("Precisa de permissão de gerenciar cargos."); return
            ctx = await bot.get_context(message)
            await criar_cargos_staff(ctx)
            return

        linhas_lista=[l.strip(" -*•") for l in message.content.splitlines() if l.strip()]
        nomes_lista=[]
        for l in linhas_lista:
            m=re.match(r"(?:#|🔊|🎙️)?\s*([a-zA-Z0-9À-ÿ][a-zA-Z0-9À-ÿ \-]{1,40})$",l)
            if m and len(linhas_lista)>=4: nomes_lista.append(m.group(1).strip())
        if message.guild and len(nomes_lista)>=4 and re.search(r"\b(cria|criar|faz|fazer|monta|montar)\b",normalize(prompt)):
            if not message.author.guild_permissions.manage_channels:
                await message.channel.send("Precisa de permissão de gerenciar canais."); return
            ctx=await bot.get_context(message)
            if not await ask_confirm(ctx,"📋 Criar estes chats?\n"+", ".join(nomes_lista[:25])):
                return
            criados=0
            for n in nomes_lista[:25]:
                if any(normalize(x.name)==normalize(n) for x in message.guild.channels): continue
                if re.search(r"call|reuniao|voz",normalize(n)):
                    await message.guild.create_voice_channel(f"🔊 {n}",reason="Venom lista de chats")
                else:
                    icone=next((i for keys,i in BEAUTY_ICONS if any(k in normalize(n) for k in keys)),"📌")
                    await message.guild.create_text_channel(f"{icone}・{normalize(n).replace(' ','-')}"[:100],reason="Venom lista de chats")
                criados+=1
            await sync_discord_to_site()
            await message.channel.send(f"✅ Criei {criados} chat(s) da lista.")
            return
        intent = detect_intent(prompt)
        if intent == "value":
            item = book.find(re.sub(r".*(valor d[aeo]|value)\s*", "", normalize(prompt))) or book.find(normalize(prompt))
            if item:
                await message.channel.send(describe_item(item))
                return
        if re.search(r"\b(como pega|como conseguir|onde fica|onde pega|o que e|quem e|wiki)\b", normalize(prompt)):
            results = wiki.search(prompt, limit=1)
            if results:
                text = describe_entry(results[0])
                item = book.find(results[0]["title"])
                if item and item.regular is not None:
                    text += f"\n💰 Valor atual: Regular {format_value(item.regular)}"
                    if item.permanent is not None:
                        text += f" • Permanent {format_value(item.permanent)}"
                await message.channel.send(text)
                return
        async with message.channel.typing():
            await message.channel.send(await ai_reply(prompt, message.guild.id if message.guild else None))
        return
    await bot.process_commands(message)



# ---------- montar servidor conversando ----------
FONTES={
 "normal": ("abcdefghijklmnopqrstuvwxyz","abcdefghijklmnopqrstuvwxyz"),
 "gotico": ("abcdefghijklmnopqrstuvwxyz","𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷"),
 "negrito": ("abcdefghijklmnopqrstuvwxyz","𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇"),
 "circulo": ("abcdefghijklmnopqrstuvwxyz","ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ"),
 "quadrado": ("abcdefghijklmnopqrstuvwxyz","🄰🄱🄲🄳🄴🄵🄶🄷🄸🄹🄺🄻🄼🄽🄾🄿🅀🅁🅂🅃🅄🅅🅆🅇🅈🅉"),
 "pequeno": ("abcdefghijklmnopqrstuvwxyz","ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"),
}
def fonte(texto, estilo):
    src,dst=FONTES.get(estilo,FONTES["normal"]); m=dict(zip(src,dst))
    return "".join(m.get(c.lower(),c) if c.isalpha() else c for c in texto)
MODELOS={
 "tripulacao": [("🏴‍☠️ Tripulação",["geral","avisos","comandos","midia-e-memes"]),("🎮 Blox Fruits",["valores","trades","wiki-e-ajuda","sorteios"]),("🛡️ Staff",["staff","tickets","logs"])],
 "comunidade": [("📢 Começo",["regras","avisos","bem-vindo"]),("💬 Comunidade",["geral","midia","memes"]),("🎮 Jogos",["jogos","sorteios"])],
 "loja": [("🛒 Loja",["catalogo","comprar","entregas"]),("🎫 Suporte",["tickets","duvidas"]),("💬 Comunidade",["geral","avisos"])],
}
montando={}  # (guild,user) -> dict passo/respostas
async def montar_servidor(message, prompt):
    key=(message.guild.id,message.author.id)
    st=montando.get(key)
    low=normalize(prompt)
    if st is None:
        montando[key]={"passo":"tema"}
        await message.channel.send("Bora montar o server conversando 🏴‍☠️\n**1/5 Tema:** escreve um — "+" • ".join(CHAT_THEMES)+"\n(pra cancelar: `para`)")
        return True
    passo=st["passo"]
    if passo=="tema":
        tema=next((t for t in CHAT_THEMES if t in low), "pirata" if "tripulacao" in low else None)
        if not tema:
            await message.channel.send("Tema tem que ser um desses: "+" • ".join(CHAT_THEMES)); return True
        st["tema"]=tema; st["passo"]="fonte"
        exemplos=" • ".join(f"{k}: {fonte('geral',k)}" for k in FONTES)
        await message.channel.send(f"Tema **{tema}** ✅\n**2/5 Estilo da letra dos chats:**\n{exemplos}")
        return True
    if passo=="fonte":
        f=next((k for k in FONTES if k in low),None)
        if not f:
            await message.channel.send("Escolhe: "+" • ".join(FONTES)); return True
        st["fonte"]=f; st["passo"]="modelo"
        await message.channel.send(f"Letra **{f}** ✅ exemplo: {fonte('geral',f)}\n**3/5 Modelo de chats:** `tripulacao` • `comunidade` • `loja` — ou escreve os chats separados por vírgula (ex: geral, avisos, trades, sorteios)")
        return True
    if passo=="modelo":
        modelo=next((m for m in MODELOS if m in low),None)
        if modelo:
            st["cats"]=MODELOS[modelo]
        else:
            chats=[c.strip() for c in prompt.replace(";",",").split(",") if c.strip()][:20]
            if len(chats)<2:
                await message.channel.send("Escolhe tripulacao/comunidade/loja ou lista chats por vírgula."); return True
            st["cats"]=[("💬 Chats",chats)]
        st["passo"]="cargos"
        await message.channel.send("**4/5 Cargos de staff junto?** `sim` cria Dono/Gerente/Administrador/Moderador/Suporte/Designer/Divulgador, `nao` só chats")
        return True
    if passo=="cargos":
        st["cargos"]=low.strip().startswith("s")
        if st["cargos"]:
            st["passo"]="cargos_qtd"
            await message.channel.send("🎭 **Quantos cargos?** escreve um número de 1 a 15, ou `padrao` pros 7 de staff")
        else:
            st["passo"]="voz"
            await message.channel.send("**5/5 Chats de voz também?** `sim` cria 🔊 Geral e 🔊 Tripulação, `nao` só texto")
        return True
    if passo=="cargos_qtd":
        if "padrao" in low:
            st["cargos_qtd"]=7; st["cargos_lista"]=None; st["passo"]="cargos_cor"
            await message.channel.send("🎨 **Cor dos cargos?** escreve tipo `#ff2244`, ou `variada` pra cada um de uma cor"); return True
        m=re.search(r"\d+",prompt)
        if not m or not (1<=int(m.group())<=15):
            await message.channel.send("Número de 1 a 15, ou `padrao`."); return True
        st["cargos_qtd"]=int(m.group()); st["passo"]="cargos_lista"
        await message.channel.send(f"🎭 **Quais os {st['cargos_qtd']} cargos?** escreve os nomes separados por vírgula")
        return True
    if passo=="cargos_lista":
        if "padrao" in low:
            st["cargos_lista"]=None
        else:
            nomes=[n.strip()[:50] for n in prompt.split(",") if n.strip()][:st.get("cargos_qtd",15)]
            if not nomes:
                await message.channel.send("Escreve `padrao` ou nomes por vírgula."); return True
            st["cargos_lista"]=nomes
        st["passo"]="cargos_cor"
        await message.channel.send("🎨 **Cor dos cargos?** escreve tipo `#ff2244`, ou `variada` pra cada um de uma cor")
        return True
    if passo=="cargos_cor":
        if "variada" in low: st["cargos_cor"]=None
        else:
            m=re.search(r"#[0-9a-fA-F]{6}",prompt)
            if not m:
                await message.channel.send("Cor tipo `#ff2244` ou `variada`."); return True
            st["cargos_cor"]=m.group(0)
        st["passo"]="cargos_perm"
        await message.channel.send("🔐 **Permissões dos cargos?** `membro` • `suporte` • `mod` • `admin` (admin só dono) • `nenhuma` — no padrão cada cargo já tem a sua, isso vale pros cargos da sua lista")
        return True
    if passo=="cargos_perm":
        perm=next((k for k in PERM_PRESETS if k in low),None)
        if not perm:
            await message.channel.send("Escolhe: membro, suporte, mod, admin ou nenhuma."); return True
        st["cargos_perm"]=perm; st["passo"]="voz"
        await message.channel.send("**5/5 Chats de voz também?** `sim` cria 🔊 Geral e 🔊 Tripulação, `nao` só texto")
        return True
    if passo=="voz":
        st["voz"]=low.strip().startswith("s"); st["passo"]="confirma"
        t=CHAT_THEMES[st["tema"]]
        linhas=[]
        for cat,chats in st["cats"]:
            linhas.append(f"**{cat}**")
            linhas += [f"  {next((i for keys,i in BEAUTY_ICONS if any(k in normalize(c) for k in keys)), t['padrao'])}・{fonte(c,st['fonte'])}" for c in chats]
        if st["voz"]: linhas.append("🔊 voz: Geral, Tripulação")
        if st["cargos"]: linhas.append("🎭 cargos: "+", ".join(st.get("cargos_lista") or [r[0] for r in STAFF_ROLES])+f" | cor {st.get('cargos_cor') or 'variada'} | permissões {st.get('cargos_perm','padrao')}")
        await message.channel.send("**Prévia do modelo** (tema "+st["tema"]+", letra "+st["fonte"]+"):\n"+"\n".join(linhas)+"\n\nManda `confirma` pra eu criar, ou `para` pra cancelar.")
        return True
    if passo=="confirma":
        if low.strip() not in {"confirma","confirmar","confirme"}:
            await message.channel.send("Manda `confirma` pra criar ou `para` pra cancelar."); return True
        montando.pop(key,None)
        guild=message.guild; criados=0; t=CHAT_THEMES[st["tema"]]
        for cat,chats in st["cats"]:
            categoria=await guild.create_category(cat,reason="Venom montar servidor")
            for c in chats:
                icone=next((i for keys,i in BEAUTY_ICONS if any(k in normalize(c) for k in keys)), t["padrao"])
                nome=f"{icone}・{fonte(normalize(c).replace(' ','-'),st['fonte'])}"[:100]
                if not any(normalize(x.name)==normalize(nome) for x in guild.text_channels):
                    await guild.create_text_channel(nome,category=categoria,reason="Venom montar servidor"); criados+=1
        if st["voz"]:
            catv=await guild.create_category("🔊 Voz",reason="Venom montar servidor")
            for v in ("Geral","Tripulação"):
                await guild.create_voice_channel(f"🔊 {v}",category=catv,reason="Venom montar servidor"); criados+=1
        if st["cargos"]:
            cores=["#ffd700","#ff8800","#ff2244","#3366ff","#22cc88","#cc44ff","#ff66aa","#00ccff"]
            if st.get("cargos_lista"):
                lista=[(n, st.get("cargos_cor") or cores[i%len(cores)], st.get("cargos_perm","membro")) for i,n in enumerate(st["cargos_lista"])]
            else:
                lista=[(n, st.get("cargos_cor") or c, pr) for n,c,pr in STAFF_ROLES]
            for nome,cor,perms in lista:
                if any(normalize(x.name)==normalize(nome) for x in guild.roles): continue
                await guild.create_role(name=nome,colour=discord.Colour.from_str(cor),permissions=_preset(perms),hoist=True,mentionable=True,reason="Venom montar servidor")
        await sync_discord_to_site()
        await message.channel.send(f"✅ Servidor montado no tema **{st['tema']}**, letra **{st['fonte']}**: {criados} chat(s) criado(s)"+(" + cargos de staff" if st["cargos"] else "")+". Sincronizado com o site.")
        return True
    return False

def describe_item(item) -> str:
    lines = [f"**{item.name}** ({item.category})"]
    if item.rarity:
        lines.append(f"Raridade: {item.rarity}")
    lines.append(f"Regular: **{format_value(item.regular)}**")
    if item.permanent is not None:
        lines.append(f"Permanent: **{format_value(item.permanent)}**")
    if item.demand is not None:
        lines.append(f"Demanda: {item.demand}/10")
    if item.trend:
        lines.append(f"Tendência: {item.trend}")
    return "\n".join(lines)


# ------------------------------------------------------------- comandos base

@bot.hybrid_command(name="ping", description="Vê se o Venom está vivo")
async def ping(ctx):
    await ctx.send(f"🐍 Pong! {round(bot.latency * 1000)}ms")


@bot.hybrid_command(name="ajuda", description="Lista os sistemas do Venom")
async def ajuda(ctx):
    await ctx.send(
        "**Venom 🐍 — sistemas**\n"
        "💬 IA: mencione o bot ou `!ia pergunta` • comandos por frase e por prefixo/slash\n"
        "🍎 Valores: `!valor kitsune` • `!trade kitsune + dough vs dragon` • `!top frutas`\n"
        "📖 Wiki: `!wiki kitsune` • `!wiki categorias` • ou pergunta falando normal\n"
        "🎭 Cargos: `!cargo-dar @pessoa @cargo` • `!cargo-tirar` • `!cargo-cor @cargo #ff0000`\n"
        "👥 Massa: `!cargos-massa abaixo|acima|sem-cargo @referência @cargo` (prévia + confirma) • `!cargos-desfazer`\n"
        "📺 Canais: `!canais-criar 10` • `!canais-apagar` • `!canais-organizar` • `!canais-tema pirata` • `!copiar-servidor`\n"
        "💾 Backup: `!backup` • `!restaurar` (anexe o arquivo) • 🛡️ `!antiraid on/off` • 👁️ `!vigia on/off`\n"
        "🧠 Memória: `!lembrar texto` • `!aprender texto` • `!memoria` • `!esquecer id`\n"
        "⏰ `!agendar 30m mensagem` • 🎉 `!sorteio 1h 2 prêmio` • `!sorteio-fora nome1, nome2`\n"
        "📋 Staff: `!formulario-staff` • `!avaliar-staff @pessoa 8 nota` • 🎫 `!setup-ticket` • 🤝 `!setup-parceria`\n"
        "🔊 Voz: `!entrar` • `!efeito terror` • `!falar texto` • `!sair` • `!call`\n"
        "👑 Dono: `!painel` • `!atualizar` • `!turbo` • `!mente`"
    )


@bot.hybrid_command(name="ia", description="Conversa com a IA do Venom")
async def ia(ctx, *, pergunta: str):
    async with ctx.typing():
        await ctx.send(await ai_reply(pergunta, ctx.guild.id if ctx.guild else None))


# ------------------------------------------------------------------ valores

@bot.hybrid_command(name="valor", description="Valor de uma fruta/item do Blox Fruits")
async def valor(ctx, *, nome: str):
    item = book.find(nome)
    if not item:
        await ctx.send(f"Não achei “{nome}” na lista. Confere o nome ou manda `!top frutas`.")
        return
    await ctx.send(describe_item(item))


@bot.hybrid_command(name="trade", description="Calcula trade: o que dou vs o que recebo")
async def trade(ctx, *, texto: str):
    parts = re.split(r"\bvs\b|\bx\b|->|→", texto, flags=re.I)
    if len(parts) != 2:
        await ctx.send("Usa assim: `!trade kitsune + dough vs dragon perm`")
        return
    result = evaluate_trade(book, parts[0], parts[1])
    lines = [
        "**Calculadora de trade**",
        "Você dá: " + (", ".join(result["give_items"]) or "—") + f" → **{format_value(result['give_total'])}**",
        "Você recebe: " + (", ".join(result["receive_items"]) or "—") + f" → **{format_value(result['receive_total'])}**",
        f"Diferença: **{format_value(abs(result['diff']))}** {'a seu favor' if result['diff'] >= 0 else 'contra você'}",
        f"Veredito: **{result['verdict']}**",
    ]
    if result["missing"]:
        lines.append("⚠️ Não reconheci: " + ", ".join(result["missing"]))
    await ctx.send("\n".join(lines))


@bot.hybrid_command(name="top", description="Itens mais valiosos")
async def top(ctx, categoria: str = "Frutas"):
    items = book.top(categoria, 10)
    if not items:
        await ctx.send("Sem itens nessa categoria. Tenta Frutas, Skins ou Gamepasses.")
        return
    lines = [f"**Top {categoria}**"]
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. {item.name} — {format_value(item.regular)}")
    await ctx.send("\n".join(lines))


# ------------------------------------------------------------------- cargos

@bot.hybrid_command(name="cargo-dar", description="Dá um cargo pra uma pessoa")
@commands.has_permissions(manage_roles=True)
async def cargo_dar(ctx, pessoa: discord.Member, cargo: discord.Role):
    ok, why = can_manage_role(ctx.author, cargo)
    if not ok:
        await ctx.send(f"🚫 {why}.")
        return
    await pessoa.add_roles(cargo, reason=f"Venom, a pedido de {ctx.author}")
    await sync_discord_to_site()
    await log_action(ctx.guild, ctx.author.id, "cargo dado", f"{cargo.name} → {pessoa}")
    await ctx.send(f"✅ {pessoa.mention} ganhou {cargo.mention}.")


@bot.hybrid_command(name="cargo-tirar", description="Tira um cargo de uma pessoa")
@commands.has_permissions(manage_roles=True)
async def cargo_tirar(ctx, pessoa: discord.Member, cargo: discord.Role):
    ok, why = can_manage_role(ctx.author, cargo)
    if not ok:
        await ctx.send(f"🚫 {why}.")
        return
    await pessoa.remove_roles(cargo, reason=f"Venom, a pedido de {ctx.author}")
    await sync_discord_to_site()
    await log_action(ctx.guild, ctx.author.id, "cargo tirado", f"{cargo.name} ← {pessoa}")
    await ctx.send(f"✅ Tirei {cargo.mention} de {pessoa.mention}.")


@bot.hybrid_command(name="cargo-cor", description="Recolore um cargo")
@commands.has_permissions(manage_roles=True)
async def cargo_cor(ctx, cargo: discord.Role, cor: str):
    ok, why = can_manage_role(ctx.author, cargo)
    if not ok:
        await ctx.send(f"🚫 {why}.")
        return
    try:
        colour = discord.Colour.from_str(cor)
    except ValueError:
        await ctx.send("Cor inválida. Usa tipo `#ff0055` ou `red`.")
        return
    await cargo.edit(colour=colour, reason=f"Venom, a pedido de {ctx.author}")
    await ctx.send(f"🎨 {cargo.mention} agora é {cor}.")



PERM_PRESETS={
 "nenhuma": discord.Permissions.none(),
 "membro": discord.Permissions(view_channel=True,send_messages=True,read_message_history=True,connect=True,speak=True,add_reactions=True,embed_links=True,attach_files=True),
 "suporte": discord.Permissions(view_channel=True,send_messages=True,read_message_history=True,connect=True,speak=True,manage_messages=True,moderate_members=True),
 "mod": discord.Permissions(view_channel=True,send_messages=True,read_message_history=True,connect=True,speak=True,manage_messages=True,moderate_members=True,kick_members=True,manage_nicknames=True),
 "admin": discord.Permissions(administrator=True),
}
def _preset(name):
    return PERM_PRESETS.get(normalize(name or "nenhuma"))

@bot.hybrid_command(name="cargo-criar", description="Cria cargo: nome, cor, permissoes membro/suporte/mod/admin")
@commands.has_permissions(manage_roles=True)
async def cargo_criar(ctx, nome: str, cor: str = "#9922ff", permissoes: str = "nenhuma", separado: bool = False, mencionavel: bool = False):
    perms=_preset(permissoes)
    if perms is None:
        await ctx.send("Permissões: `nenhuma`, `membro`, `suporte`, `mod` ou `admin`."); return
    if perms.administrator and ctx.author.id != ctx.guild.owner_id:
        await ctx.send("🚫 Só o dono cria cargo admin."); return
    try: colour=discord.Colour.from_str(cor)
    except ValueError:
        await ctx.send("Cor inválida, usa `#ff0055`."); return
    if not await ask_confirm(ctx, f"🎭 Criar cargo **{nome}** cor {cor}, permissões `{permissoes}`, separado={separado}, mencionável={mencionavel}?"):
        return
    role=await ctx.guild.create_role(name=nome[:100],colour=colour,permissions=perms,hoist=separado,mentionable=mencionavel,reason=f"Venom, a pedido de {ctx.author}")
    await sync_discord_to_site()
    await ctx.send(f"✅ Cargo {role.mention} criado e sincronizado com o site.")

@bot.hybrid_command(name="cargo-config", description="Configura cargo: nome/cor/permissoes/separado/mencionavel")
@commands.has_permissions(manage_roles=True)
async def cargo_config(ctx, cargo: discord.Role, nome: str = "", cor: str = "", permissoes: str = "", separado: bool = None, mencionavel: bool = None):
    ok,why=can_manage_role(ctx.author,cargo)
    if not ok:
        await ctx.send(f"🚫 {why}."); return
    kw={}
    if nome: kw["name"]=nome[:100]
    if cor:
        try: kw["colour"]=discord.Colour.from_str(cor)
        except ValueError:
            await ctx.send("Cor inválida, usa `#ff0055`."); return
    if permissoes:
        perms=_preset(permissoes)
        if perms is None:
            await ctx.send("Permissões: `nenhuma`, `membro`, `suporte`, `mod` ou `admin`."); return
        if perms.administrator and ctx.author.id != ctx.guild.owner_id:
            await ctx.send("🚫 Só o dono põe admin."); return
        kw["permissions"]=perms
    if separado is not None: kw["hoist"]=separado
    if mencionavel is not None: kw["mentionable"]=mencionavel
    if not kw:
        await ctx.send("Nada pra mudar. Passa nome, cor, permissoes, separado ou mencionavel."); return
    if not await ask_confirm(ctx, f"🎭 Configurar {cargo.mention}: {', '.join(kw)}?"):
        return
    await cargo.edit(reason=f"Venom, a pedido de {ctx.author}", **kw)
    await sync_discord_to_site()
    await ctx.send(f"✅ {cargo.mention} configurado e sincronizado com o site.")

@bot.hybrid_command(name="cargo-apagar", description="Apaga um cargo")
@commands.has_permissions(manage_roles=True)
async def cargo_apagar(ctx, cargo: discord.Role):
    ok,why=can_manage_role(ctx.author,cargo)
    if not ok:
        await ctx.send(f"🚫 {why}."); return
    if not await ask_confirm(ctx, f"🗑️ Apagar cargo **{cargo.name}** de {len(cargo.members)} pessoa(s)?"):
        return
    nome=cargo.name
    await cargo.delete(reason=f"Venom, a pedido de {ctx.author}")
    await sync_discord_to_site()
    await ctx.send(f"✅ Cargo **{nome}** apagado e sincronizado.")


STAFF_ROLES=[("👑 Dono","#ffd700","admin"),("⭐ Gerente","#ff8800","mod"),("🛡️ Administrador","#ff2244","mod"),("🔨 Moderador","#3366ff","mod"),("🤝 Suporte","#22cc88","suporte"),("🎨 Designer","#cc44ff","membro"),("📣 Divulgador","#ff66aa","membro")]
async def criar_cargos_staff(ctx):
    faltam=[r for r in STAFF_ROLES if not any(normalize(x.name)==normalize(r[0]) for x in ctx.guild.roles)]
    if not faltam:
        await ctx.send("Os cargos de staff já existem."); return
    lista=", ".join(r[0] for r in faltam)
    if not await ask_confirm(ctx, f"🎭 Criar cargos de staff: **{lista}** (com cor e permissões de cada um)?"):
        return
    criados=[]
    for nome,cor,perms in faltam:
        role=await ctx.guild.create_role(name=nome,colour=discord.Colour.from_str(cor),permissions=_preset(perms),hoist=True,mentionable=True,reason=f"Venom staff, a pedido de {ctx.author}")
        criados.append(role.mention)
    await sync_discord_to_site()
    await ctx.send("✅ Cargos criados: "+", ".join(criados))

@bot.hybrid_command(name="cargos-massa", description="Dá cargo em massa: abaixo, acima ou sem-cargo")
@commands.has_permissions(manage_roles=True)
async def cargos_massa(ctx, modo: str, referencia: discord.Role, cargo: discord.Role):
    modo = normalize(modo)
    if modo not in {"abaixo", "acima", "sem-cargo", "sem cargo"}:
        await ctx.send("Modo tem que ser `abaixo`, `acima` ou `sem-cargo`.")
        return
    if is_staff_role(cargo):
        await ctx.send("🚫 Cargo staff/sensível nunca vai em massa. Dá um por um com `!cargo-dar`.")
        return
    ok, why = can_manage_role(ctx.author, cargo)
    if not ok:
        await ctx.send(f"🚫 {why}.")
        return
    targets = []
    for member in ctx.guild.members:
        if member.bot or cargo in member.roles:
            continue
        if modo == "abaixo" and member.top_role < referencia:
            targets.append(member)
        elif modo == "acima" and member.top_role > referencia:
            targets.append(member)
        elif modo.startswith("sem") and len(member.roles) <= 1:
            targets.append(member)
    if not targets:
        await ctx.send("Ninguém entra nesse filtro (ou todo mundo já tem o cargo).")
        return
    preview = (
        f"👥 **Prévia cargos em massa**\nModo: {modo} de {referencia.mention}\n"
        f"Cargo: {cargo.mention}\nVai receber: **{len(targets)} pessoa(s)**\n"
        + ", ".join(m.display_name for m in targets[:20])
        + ("…" if len(targets) > 20 else "")
    )
    if not await ask_confirm(ctx, preview):
        return
    done = []
    for member in targets:
        try:
            await member.add_roles(cargo, reason=f"Venom em massa, a pedido de {ctx.author}")
            done.append(member.id)
        except discord.HTTPException:
            pass
    op_id = db.record_bulk_op(ctx.guild.id, ctx.author.id, cargo.id, done)
    await log_action(ctx.guild, ctx.author.id, "cargos em massa", f"{cargo.name} → {len(done)} pessoas (op {op_id})")
    await ctx.send(f"✅ {len(done)} pessoa(s) ganharam {cargo.mention}. Pra desfazer: `!cargos-desfazer`.")


@bot.hybrid_command(name="cargos-desfazer", description="Desfaz sua última entrega de cargo em massa")
@commands.has_permissions(manage_roles=True)
async def cargos_desfazer(ctx):
    op = db.last_bulk_op(ctx.guild.id, ctx.author.id)
    if not op:
        await ctx.send("Você não tem entrega em massa pra desfazer.")
        return
    role = ctx.guild.get_role(op["role_id"])
    if not role:
        await ctx.send("O cargo dessa operação não existe mais.")
        return
    member_ids = json.loads(op["member_ids"])
    if not await ask_confirm(ctx, f"↩️ Tirar {role.mention} das **{len(member_ids)} pessoa(s)** da sua última entrega em massa?"):
        return
    removed = 0
    for member_id in member_ids:
        member = ctx.guild.get_member(member_id)
        if member and role in member.roles:
            try:
                await member.remove_roles(role, reason="Venom: desfazer em massa")
                removed += 1
            except discord.HTTPException:
                pass
    db.mark_bulk_undone(op["id"])
    await ctx.send(f"✅ Desfeito: tirei de {removed} pessoa(s).")


# ------------------------------------------------------------------- canais

async def criar_estrutura_tripulacao(ctx):
    estrutura = [
        ("🏴‍☠️ ZONA DE ABORDAGEM", ["geral", "avisos", "comandos"], []),
        ("🧭 SALÃO DO CAPITÃO", ["projetos-e-ideias", "metas-da-tripulação"], []),
        ("🍺 TAVERNA", ["midia-e-memes", "boteco"], []),
        ("🎙️ CONVÉS", [], ["Convés Principal", "Sala de Guerra", "Área de Descanso"]),
    ]
    nomes = ", ".join("#" + n for _, ts, _ in estrutura for n in ts)
    if not await ask_confirm(ctx, f"📺 Criar a estrutura de tripulação: {nomes} + 3 canais de voz?"):
        return
    for cat_nome, textos, vozes in estrutura:
        cat = await ctx.guild.create_category(cat_nome)
        for nome in textos:
            await ctx.guild.create_text_channel(nome, category=cat)
        for nome in vozes:
            await ctx.guild.create_voice_channel(nome, category=cat)
    await ctx.send("✅ Estrutura de tripulação criada.")


@bot.hybrid_command(name="canais-criar", description="Cria canais organizados em categorias")
@commands.has_permissions(manage_channels=True)
async def canais_criar(ctx, quantidade: int, *, tema: str = "geral"):
    quantidade = max(1, min(quantidade, 100))
    if not await ask_confirm(ctx, f"📺 Criar **{quantidade} canal(is)** de texto do tema “{tema}”, organizados em categorias de 10?"):
        return
    created = 0
    for start in range(0, quantidade, 10):
        category = await ctx.guild.create_category(f"🏴‍☠️ {tema} {start // 10 + 1}")
        for i in range(start, min(start + 10, quantidade)):
            await ctx.guild.create_text_channel(f"{normalize(tema).replace(' ', '-')}-{i + 1}", category=category)
            created += 1
    await log_action(ctx.guild, ctx.author.id, "canais criados", f"{created} canais tema {tema}")
    await ctx.send(f"✅ Criei {created} canal(is) organizados.")


@bot.hybrid_command(name="canais-apagar", description="Apaga os canais deixando só este")
@commands.has_permissions(administrator=True)
async def canais_apagar(ctx):
    others = [c for c in ctx.guild.channels if c.id != ctx.channel.id]
    if not await ask_confirm(
        ctx,
        f"⚠️ **Apagar {len(others)} canal(is)/categoria(s)**, deixando só {ctx.channel.mention}? "
        "Isso não tem desfazer. Recomendo `!backup` antes.",
    ):
        return
    deleted = 0
    for channel in others:
        try:
            await channel.delete(reason=f"Venom, a pedido de {ctx.author}")
            deleted += 1
        except discord.HTTPException:
            pass
    await log_action(ctx.guild, ctx.author.id, "canais apagados", f"{deleted} canais")
    await ctx.send(f"🗑️ Apaguei {deleted} canal(is). Sobrou só este.")



BEAUTY_ICONS = [
    (("geral", "chat", "conversa"), "💬"), (("aviso", "anuncio", "noticia"), "📢"),
    (("comando", "bot"), "🤖"), (("regra",), "📜"), (("midia", "meme", "foto", "video"), "🎬"),
    (("jogo", "game", "blox", "trade", "valor"), "🎮"), (("musica", "efeito", "som"), "🎵"),
    (("ticket", "suporte", "ajuda"), "🎫"), (("parceria",), "🤝"), (("sorteio", "evento"), "🎉"),
    (("staff", "equipe", "adm"), "🛡️"), (("backup", "log"), "💾"), (("projeto", "meta", "ideia"), "🗺️"),
]


CHAT_THEMES = {
    "pirata": {"categoria": "🏴‍☠️", "voz": "🔊", "geral": "💬", "aviso": "📢", "padrao": "📌"},
    "vermelho": {"categoria": "🔴", "voz": "🎙️", "geral": "❤️", "aviso": "🚨", "padrao": "🔺"},
    "neon": {"categoria": "🌌", "voz": "🎧", "geral": "💜", "aviso": "⚡", "padrao": "🔮"},
    "fofo": {"categoria": "🌸", "voz": "🎀", "geral": "💗", "aviso": "🧸", "padrao": "🍓"},
    "terror": {"categoria": "💀", "voz": "👻", "geral": "🕸️", "aviso": "🩸", "padrao": "🦇"},
    "ouro": {"categoria": "👑", "voz": "🎺", "geral": "💎", "aviso": "🏆", "padrao": "⭐"},
    "natureza": {"categoria": "🌿", "voz": "🍃", "geral": "🌻", "aviso": "🦋", "padrao": "🌱"},
}
pending_theme = {}

def theme_icon(channel, tema):
    t = CHAT_THEMES.get(tema, CHAT_THEMES["pirata"])
    low = normalize(channel.name)
    if isinstance(channel, discord.CategoryChannel):
        return t["categoria"]
    if isinstance(channel, discord.VoiceChannel):
        return t["voz"]
    if any(k in low for k in ("aviso", "anuncio", "noticia")):
        return t["aviso"]
    if any(k in low for k in ("geral", "chat", "conversa")):
        return t["geral"]
    return next((i for keys, i in BEAUTY_ICONS if any(k in low for k in keys)), t["padrao"])

def beauty_name(channel, tema="pirata"):
    import re as _re
    base = _re.sub(r"^[^a-zA-Z0-9]+", "", channel.name).strip(" -_") or channel.name
    low = normalize(base)
    icon = theme_icon(channel, tema)
    sep = " " if isinstance(channel, (discord.CategoryChannel, discord.VoiceChannel)) else "・"
    return f"{icon}{sep}{base}"[:100]

@bot.hybrid_command(name="chats-bonitos", description="Deixa os chats bonitos com emoji e ordem")
@commands.has_permissions(manage_channels=True)
async def chats_bonitos(ctx, tema: str = "pirata"):
    tema = normalize(tema).strip() or "pirata"
    targets = [c for c in ctx.guild.channels if beauty_name(c, tema) != c.name]
    preview = "\n".join(f"• {c.name} → {beauty_name(c, tema)}" for c in targets[:15])
    if not await ask_confirm(ctx, f"✨ **Deixar {len(targets)} chat(s) bonito(s) no tema {tema}** com emoji no nome e ordem arrumada?\n{preview}"):
        return
    done = 0
    for channel in targets:
        try:
            await channel.edit(name=beauty_name(channel, tema))
            done += 1
        except discord.HTTPException:
            pass
    for category in ctx.guild.categories:
        ordered = sorted(category.channels, key=lambda c: (0 if isinstance(c, discord.TextChannel) else 1, c.name))
        for position, channel in enumerate(ordered):
            try:
                await channel.edit(position=position)
            except discord.HTTPException:
                pass
    await ctx.send(f"✨ Pronto! {done} chat(s) ficaram bonitos.")

@bot.hybrid_command(name="canais-organizar", description="Organiza a ordem dos canais")
@commands.has_permissions(manage_channels=True)
async def canais_organizar(ctx):
    if not await ask_confirm(ctx, "🧹 Reordenar canais por tipo e nome dentro de cada categoria?"):
        return
    for category in ctx.guild.categories:
        ordered = sorted(category.channels, key=lambda c: (0 if isinstance(c, discord.TextChannel) else 1, c.name))
        for position, channel in enumerate(ordered):
            try:
                await channel.edit(position=position)
            except discord.HTTPException:
                pass
    await ctx.send("✅ Canais organizados.")


THEMES = {
    "pirata": "🏴‍☠️", "terror": "👻", "natal": "🎄", "halloween": "🎃",
    "anime": "🌸", "gamer": "🎮", "mar": "🌊", "fogo": "🔥",
}


@bot.hybrid_command(name="canais-tema", description="Aplica um tema (emoji) nos canais")
@commands.has_permissions(manage_channels=True)
async def canais_tema(ctx, *, tema: str):
    emoji = THEMES.get(normalize(tema), "✨")
    channels = [c for c in ctx.guild.text_channels if not c.name.startswith(emoji)]
    if not await ask_confirm(ctx, f"{emoji} Colocar o tema “{tema}” em **{len(channels)} canal(is)** de texto?"):
        return
    done = 0
    for channel in channels:
        try:
            await channel.edit(name=f"{emoji}-{channel.name}"[:100])
            done += 1
        except discord.HTTPException:
            pass
    await ctx.send(f"{emoji} Tema aplicado em {done} canal(is).")


@bot.hybrid_command(name="inspirar-foto", description="Sugere tema/cores a partir de uma foto anexada")
async def inspirar_foto(ctx):
    if not ctx.message.attachments:
        await ctx.send("Anexa uma foto junto do comando que eu tiro as cores dela pra sugerir tema.")
        return
    attachment = ctx.message.attachments[0]
    try:
        data = await attachment.read()
        from PIL import Image

        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((80, 80))
        colors = image.getcolors(maxcolors=100000) or []
        colors.sort(reverse=True)
        top = ["#%02x%02x%02x" % c[1] for c in colors[:5]]
        await ctx.send(
            "🎨 Cores dominantes da foto: " + ", ".join(f"`{c}`" for c in top)
            + "\nSugestão: usa a primeira nos cargos com `!cargo-cor @cargo " + top[0]
            + "` e um tema com `!canais-tema pirata`."
        )
    except Exception as exc:  # noqa: BLE001
        await ctx.send(f"Não consegui ler essa foto ({type(exc).__name__}).")


def guild_snapshot(guild: discord.Guild) -> dict:
    return {
        "guild": guild.name,
        "exported_at": datetime.now(TZ).isoformat(),
        "roles": [
            {
                "name": r.name, "colour": str(r.colour), "position": r.position,
                "hoist": r.hoist, "mentionable": r.mentionable,
                "permissions": r.permissions.value,
            }
            for r in guild.roles if not r.is_default() and not r.managed
        ],
        "channels": [
            {
                "name": c.name,
                "type": str(c.type),
                "category": c.category.name if c.category else None,
                "topic": getattr(c, "topic", None),
                "slowmode": getattr(c, "slowmode_delay", 0),
                "position": c.position,
            }
            for c in guild.channels
        ],
    }


@bot.hybrid_command(name="copiar-servidor", description="Exporta a estrutura do servidor em arquivo")
@commands.has_permissions(administrator=True)
async def copiar_servidor(ctx):
    snapshot = guild_snapshot(ctx.guild)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2).encode()
    await ctx.send(
        "📋 Estrutura copiada. Pra aplicar em outro servidor, manda `!restaurar` lá com este arquivo anexado.",
        file=discord.File(io.BytesIO(payload), filename="estrutura-servidor.json"),
    )


# ------------------------------------------------------------- backup/restore

@bot.hybrid_command(name="backup", description="Backup de cargos e chats em arquivo")
@commands.has_permissions(administrator=True)
async def backup(ctx, parte: str = "tudo"):
    snapshot = guild_snapshot(ctx.guild)
    if normalize(parte) == "cargos":
        snapshot["channels"] = []
    elif normalize(parte) in {"chats", "canais"}:
        snapshot["roles"] = []
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2).encode()
    await log_action(ctx.guild, ctx.author.id, "backup gerado", parte)
    await ctx.send(
        f"💾 Backup ({parte}) de **{ctx.guild.name}**: {len(snapshot['roles'])} cargos, "
        f"{len(snapshot['channels'])} canais. Guarda esse arquivo fora do Discord.",
        file=discord.File(io.BytesIO(payload), filename="backup-venom.json"),
    )


@bot.hybrid_command(name="restaurar", description="Restaura cargos/chats de um backup anexado")
@commands.has_permissions(administrator=True)
async def restaurar(ctx, parte: str = "tudo"):
    if not ctx.message.attachments:
        await ctx.send("Anexa o arquivo de backup junto do comando.")
        return
    try:
        snapshot = json.loads((await ctx.message.attachments[0].read()).decode())
    except (ValueError, UnicodeDecodeError):
        await ctx.send("Esse arquivo não é um backup válido do Venom.")
        return
    roles = snapshot.get("roles", []) if normalize(parte) != "chats" else []
    channels = snapshot.get("channels", []) if normalize(parte) != "cargos" else []
    existing_roles = {normalize(r.name) for r in ctx.guild.roles}
    existing_channels = {normalize(c.name) for c in ctx.guild.channels}
    new_roles = [r for r in roles if normalize(r["name"]) not in existing_roles]
    new_channels = [c for c in channels if normalize(c["name"]) not in existing_channels]
    if not await ask_confirm(
        ctx,
        f"♻️ **Prévia da restauração** (mesclar, sem apagar nada daqui)\n"
        f"Cargos que faltam e vão ser criados: **{len(new_roles)}**\n"
        f"Canais que faltam e vão ser criados: **{len(new_channels)}**\n"
        "Cargo criado nasce sem ninguém dentro; permissão sensível você confere depois.",
    ):
        return
    for role in new_roles:
        try:
            await ctx.guild.create_role(
                name=role["name"],
                colour=discord.Colour.from_str(role.get("colour", "#000000")),
                hoist=bool(role.get("hoist")),
                mentionable=bool(role.get("mentionable")),
                reason="Venom: restaurar backup",
            )
        except (discord.HTTPException, ValueError):
            pass
    categories = {normalize(c.name): c for c in ctx.guild.categories}
    for channel in sorted(new_channels, key=lambda c: c.get("position", 0)):
        try:
            if channel["type"] == "category":
                created = await ctx.guild.create_category(channel["name"], reason="Venom: restaurar")
                categories[normalize(channel["name"])] = created
            elif channel["type"] == "voice":
                await ctx.guild.create_voice_channel(
                    channel["name"],
                    category=categories.get(normalize(channel.get("category") or "")),
                    reason="Venom: restaurar",
                )
            else:
                await ctx.guild.create_text_channel(
                    channel["name"],
                    category=categories.get(normalize(channel.get("category") or "")),
                    topic=channel.get("topic"),
                    slowmode_delay=int(channel.get("slowmode") or 0),
                    reason="Venom: restaurar",
                )
        except discord.HTTPException:
            pass
    await log_action(ctx.guild, ctx.author.id, "backup restaurado", f"{len(new_roles)} cargos, {len(new_channels)} canais")
    await ctx.send("✅ Restauração feita sem apagar nada do que já existia.")


# -------------------------------------------------------- anti-raid e vigia

@bot.hybrid_command(name="antiraid", description="Liga/desliga o anti-raid")
@commands.has_permissions(administrator=True)
async def antiraid(ctx, estado: str):
    on = normalize(estado) in {"on", "ligar", "liga", "sim"}
    db.set_setting(ctx.guild.id, "antiraid", on)
    await ctx.send(f"🛡️ Anti-raid {'ligado: entrada em massa trava o servidor e avisa a staff' if on else 'desligado'}.")


@bot.event
async def on_member_join(member: discord.Member):
    if not db.get_setting(member.guild.id, "antiraid", False):
        return
    now = time.time()
    log = [t for t in join_log.get(member.guild.id, []) if now - t < 60]
    log.append(now)
    join_log[member.guild.id] = log
    if len(log) >= 10:
        channel_id = db.get_setting(member.guild.id, "log_channel")
        channel = member.guild.get_channel(int(channel_id)) if channel_id else member.guild.system_channel
        if channel:
            await channel.send(
                f"🚨 **Possível raid**: {len(log)} entradas em 1 minuto. "
                "Confiram as contas novas; anti-raid segue vigiando."
            )
        db.audit(member.guild.id, None, "alerta anti-raid", f"{len(log)} entradas/min")


@bot.hybrid_command(name="vigia", description="Liga/desliga a vigia e define o canal de registro")
@commands.has_permissions(administrator=True)
async def vigia(ctx, estado: str):
    on = normalize(estado) in {"on", "ligar", "liga", "sim"}
    db.set_setting(ctx.guild.id, "vigia", on)
    if on:
        db.set_setting(ctx.guild.id, "log_channel", ctx.channel.id)
    await ctx.send(f"👁️ Vigia {'ligada, registros vão cair neste canal' if on else 'desligada'}.")


@bot.event
async def on_message_delete(message: discord.Message):
    if not message.guild or message.author.bot:
        return
    if db.get_setting(message.guild.id, "vigia", False):
        channel_id = db.get_setting(message.guild.id, "log_channel")
        channel = message.guild.get_channel(int(channel_id)) if channel_id else None
        if channel and channel.id != message.channel.id:
            await channel.send(
                f"🗑️ Mensagem apagada em {message.channel.mention} por {message.author.mention}: "
                f"{message.content[:300]}"
            )


@bot.event
async def on_message_edit(before: discord.Message, after: discord.Message):
    if not before.guild or before.author.bot or before.content == after.content:
        return
    if db.get_setting(before.guild.id, "vigia", False):
        channel_id = db.get_setting(before.guild.id, "log_channel")
        channel = before.guild.get_channel(int(channel_id)) if channel_id else None
        if channel and channel.id != before.channel.id:
            await channel.send(
                f"✏️ {before.author.mention} editou em {before.channel.mention}:\n"
                f"Antes: {before.content[:250]}\nDepois: {after.content[:250]}"
            )


# ------------------------------------------------------------------ memória


async def mirror_memory(ctx, memory_id, texto):
    """Espelha a memória no canal #memoria-do-bot, igual ao Brasil Origins."""
    if not ctx.guild:
        return
    channel = next((c for c in ctx.guild.text_channels if "memoria-do-bot" in normalize(c.name)), None)
    if channel is None:
        try:
            channel = await ctx.guild.create_text_channel("memoria-do-bot", topic="Memória do Venom — não apagar")
        except discord.HTTPException:
            return
    try:
        await channel.send(f"🧠 #{memory_id} — {texto[:500]}")
    except discord.HTTPException:
        pass

@bot.hybrid_command(name="emocao", description="Mostra o humor atual do Venom")
async def emocao(ctx):
    value = get_mood(ctx.guild.id if ctx.guild else None)
    await ctx.send(f"Meu humor agora: **{mood_label(value)}** ({value}/100)")

@bot.hybrid_command(name="lembrar", description="Guarda um fato na memória do servidor")
async def lembrar(ctx, *, texto: str):
    ok, why = safe_to_learn(texto)
    if not ok:
        await ctx.send(f"🚫 Não guardo isso: {why}.")
        return
    memory_id = db.remember(ctx.guild.id if ctx.guild else None, ctx.author.id, texto)
    await mirror_memory(ctx, memory_id, texto)
    await ctx.send(f"🧠 Guardado (#{memory_id}).")


@bot.hybrid_command(name="aprender", description="Ensina algo pro Venom (aprendizagem estruturada)")
async def aprender(ctx, *, texto: str):
    ok, why = safe_to_learn(texto)
    if not ok:
        await ctx.send(f"🚫 Não aprendo isso: {why}.")
        return
    memory_id = db.remember(
        ctx.guild.id if ctx.guild else None, ctx.author.id, texto,
        kind="aprendizado", source=f"ensinado por {ctx.author.id}",
    )
    await ctx.send(f"📚 Aprendi (#{memory_id}). Se estiver errado, `!esquecer {memory_id}`.")


@bot.hybrid_command(name="memoria", description="Mostra o que o Venom lembra")
async def memoria(ctx, pessoa: discord.Member | None = None):
    rows = db.memories(ctx.guild.id if ctx.guild else None, pessoa.id if pessoa else None, 20)
    if not rows:
        await ctx.send("Memória vazia por aqui.")
        return
    await ctx.send("\n".join(f"#{r['id']} [{r['kind']}] {r['text'][:160]}" for r in rows)[:1900])


@bot.hybrid_command(name="esquecer", description="Apaga uma memória pelo número")
async def esquecer(ctx, numero: int):
    if db.forget(ctx.guild.id if ctx.guild else None, numero):
        await ctx.send(f"🧹 Esqueci a memória #{numero}.")
    else:
        await ctx.send("Não achei essa memória.")


# ------------------------------------------------------- agendamento e ping

@bot.hybrid_command(name="agendar", description="Agenda um ping/mensagem (sobrevive a restart)")
async def agendar(ctx, quando: str, *, mensagem: str):
    delta = parse_duration(quando)
    if delta:
        run_at = time.time() + delta.total_seconds()
    else:
        try:
            moment = datetime.strptime(quando, "%d/%m/%Y-%H:%M").replace(tzinfo=TZ)
            run_at = moment.timestamp()
        except ValueError:
            await ctx.send("Quando? Usa `30m`, `2h`, `1d` ou `31/12/2026-20:00` (Brasília).")
            return
    schedule_id = db.schedule(ctx.guild.id if ctx.guild else None, ctx.channel.id, ctx.author.id, mensagem, run_at)
    await ctx.send(f"⏰ Agendado (#{schedule_id}) pra {fmt_brasilia(run_at)} neste canal.")


@bot.hybrid_command(name="agendados", description="Lista agendamentos pendentes")
async def agendados(ctx):
    rows = db.pending_schedules(ctx.guild.id if ctx.guild else None)
    if not rows:
        await ctx.send("Nenhum agendamento pendente.")
        return
    await ctx.send("\n".join(f"#{r['id']} {fmt_brasilia(r['run_at'])} — {r['message'][:100]}" for r in rows[:20]))


@bot.hybrid_command(name="agendar-cancelar", description="Cancela um agendamento")
async def agendar_cancelar(ctx, numero: int):
    if db.cancel_schedule(ctx.guild.id if ctx.guild else None, numero):
        await ctx.send(f"✅ Agendamento #{numero} cancelado.")
    else:
        await ctx.send("Não achei esse agendamento pendente.")


# ------------------------------------------------------------------ sorteio

class GiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: int):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id

    @discord.ui.button(label="🎉 Participar", style=discord.ButtonStyle.success, custom_id="venom:giveaway")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        # o ID real vai no rodapé da mensagem; aqui usamos o último sorteio aberto do canal
        row = None
        for candidate in db.due_giveaways(time.time() + 10 * 365 * 86400):
            if candidate["channel_id"] == interaction.channel_id:
                row = candidate
        giveaway_id = self.giveaway_id or (row["id"] if row else None)
        if not giveaway_id:
            await interaction.response.send_message("Esse sorteio já fechou.", ephemeral=True)
            return
        entered = db.enter_giveaway(giveaway_id, interaction.user.id)
        await interaction.response.send_message(
            "✅ Você entrou no sorteio!" if entered else "Você já estava dentro 😉",
            ephemeral=True,
        )


async def finish_giveaway(row: dict):
    channel = bot.get_channel(row["channel_id"])
    entries = db.giveaway_entries(row["id"])
    if not entries:
        result = "ninguém participou"
        winners = []
    else:
        winners = random.sample(entries, min(row["winners"], len(entries)))
        result = ", ".join(str(w) for w in winners)
    db.end_giveaway(row["id"], result)
    if channel:
        if winners:
            mentions = " ".join(f"<@{w}>" for w in winners)
            await channel.send(f"🎉 **Sorteio encerrado!** Prêmio: **{row['prize']}**\nVencedor(es): {mentions} 🏆")
        else:
            await channel.send(f"🎉 Sorteio de **{row['prize']}** encerrado sem participantes.")


@bot.hybrid_command(name="sorteio", description="Cria sorteio: duração, vencedores e prêmio")
@commands.has_permissions(manage_messages=True)
async def sorteio(ctx, duracao: str, vencedores: int, *, premio: str):
    delta = parse_duration(duracao)
    if not delta:
        await ctx.send("Duração tipo `30m`, `2h` ou `1d`.")
        return
    ends_at = time.time() + delta.total_seconds()
    giveaway_id = db.create_giveaway(
        ctx.guild.id if ctx.guild else None, ctx.channel.id, premio,
        max(1, vencedores), ends_at, ctx.author.id,
    )
    message = await ctx.send(
        f"🎉 **SORTEIO #{giveaway_id}**\nPrêmio: **{premio}**\n"
        f"Vencedores: {max(1, vencedores)} • Termina {fmt_brasilia(ends_at)}\n"
        "Clica em Participar!",
        view=GiveawayView(giveaway_id),
    )
    db.set_giveaway_message(giveaway_id, message.id)


@bot.hybrid_command(name="sorteio-encerrar", description="Encerra um sorteio agora")
@commands.has_permissions(manage_messages=True)
async def sorteio_encerrar(ctx, numero: int):
    row = db.get_giveaway(numero)
    if not row or row["ended"]:
        await ctx.send("Sorteio não encontrado ou já encerrado.")
        return
    await finish_giveaway(row)


@bot.hybrid_command(name="sorteio-fora", description="Sorteia nomes fora do servidor")
async def sorteio_fora(ctx, vencedores: int, *, nomes: str):
    pool = [n.strip() for n in re.split(r",|;", nomes) if n.strip()]
    if not pool:
        await ctx.send("Manda os nomes separados por vírgula.")
        return
    chosen = random.sample(pool, min(max(1, vencedores), len(pool)))
    await ctx.send("🎲 Vencedor(es): **" + ", ".join(chosen) + "**")


# -------------------------------------------------------------- staff/ticket

STAFF_QUESTIONS = [
    "Qual seu nome e idade?",
    "Há quanto tempo você está no servidor?",
    "Por que quer entrar pra staff?",
    "Quanto tempo por dia consegue ficar online?",
    "Já foi staff em outro servidor? Conta como foi.",
    "Um membro está xingando todo mundo no chat. O que você faz?",
]


def score_application(answers: dict) -> float:
    score = 0.0
    for answer in answers.values():
        words = len(answer.split())
        score += min(words / 12, 1.2)
    joined = normalize(" ".join(answers.values()))
    for keyword in ("ajudar", "respeito", "online", "experiencia", "calma", "avisar", "staff"):
        if keyword in joined:
            score += 0.4
    return round(min(score, 10.0), 1)


@bot.hybrid_command(name="formulario-staff", description="Abre o formulário de staff na sua DM")
async def formulario_staff(ctx):
    await ctx.send("📋 Te mandei o formulário na DM. Responde lá, uma pergunta por vez.")
    answers = {}
    try:
        dm = await ctx.author.create_dm()
        for question in STAFF_QUESTIONS:
            await dm.send(question)
            msg = await bot.wait_for(
                "message",
                check=lambda m: m.author.id == ctx.author.id and isinstance(m.channel, discord.DMChannel),
                timeout=600,
            )
            answers[question] = msg.content[:1000]
    except (asyncio.TimeoutError, discord.Forbidden):
        await ctx.send("Formulário cancelado (tempo esgotado ou DM fechada).")
        return
    score = score_application(answers)
    app_id = db.add_application(ctx.guild.id if ctx.guild else None, ctx.author.id, answers, score)
    await dm.send(f"✅ Formulário enviado! Nota automática inicial: **{score}/10**. A staff revisa e te chama.")
    channel_id = db.get_setting(ctx.guild.id, "log_channel") if ctx.guild else None
    if channel_id:
        channel = ctx.guild.get_channel(int(channel_id))
        if channel:
            await channel.send(f"📋 Novo formulário de staff #{app_id} de {ctx.author.mention}, nota automática {score}/10.")


@bot.hybrid_command(name="formularios", description="Lista formulários de staff")
@commands.has_permissions(manage_messages=True)
async def formularios(ctx):
    rows = db.applications(ctx.guild.id)
    if not rows:
        await ctx.send("Nenhum formulário ainda.")
        return
    await ctx.send("\n".join(
        f"#{r['id']} <@{r['user_id']}> nota {r['score']}/10 — {r['status']}" for r in rows
    )[:1900])


@bot.hybrid_command(name="avaliar-staff", description="Avalia um staff com nota 0–10")
@commands.has_permissions(manage_messages=True)
async def avaliar_staff(ctx, pessoa: discord.Member, nota: float, *, observacao: str = ""):
    nota = max(0.0, min(10.0, nota))
    db.add_review(ctx.guild.id, pessoa.id, ctx.author.id, nota, observacao)
    reviews = db.reviews(ctx.guild.id, pessoa.id)
    average = sum(r["score"] for r in reviews) / len(reviews)
    suggestion = "merece promoção 🚀" if average >= 8 and len(reviews) >= 3 else "segue no cargo, continua observando"
    await ctx.send(
        f"⭐ {pessoa.mention} avaliado com **{nota}/10**. Média de {len(reviews)} avaliação(ões): "
        f"**{average:.1f}/10** — {suggestion}."
    )


class TicketView(discord.ui.View):
    def __init__(self, kind: str):
        super().__init__(timeout=None)
        self.kind = kind

    @discord.ui.button(label="Abrir ticket", style=discord.ButtonStyle.primary, custom_id="venom:ticket")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }
        channel = await guild.create_text_channel(
            f"ticket-{interaction.user.name}"[:90], overwrites=overwrites,
            reason="Venom: ticket aberto",
        )
        await channel.send(
            f"🎫 {interaction.user.mention}, ticket aberto! Conta o que precisa que a staff já vem. "
            "Pra fechar, um staff manda `!fechar-ticket`."
        )
        await interaction.response.send_message(f"Ticket criado: {channel.mention}", ephemeral=True)


@bot.hybrid_command(name="setup-ticket", description="Coloca o painel de ticket neste canal")
@commands.has_permissions(administrator=True)
async def setup_ticket(ctx):
    await ctx.send("🎫 **Precisa de ajuda?** Clica no botão e abre um ticket privado com a staff.", view=TicketView("ticket"))


@bot.hybrid_command(name="setup-parceria", description="Coloca o painel de parceria neste canal")
@commands.has_permissions(administrator=True)
async def setup_parceria(ctx):
    await ctx.send("🤝 **Quer parceria com o servidor?** Clica no botão e conta sua proposta no ticket.", view=TicketView("parceria"))


@bot.hybrid_command(name="fechar-ticket", description="Fecha o canal de ticket atual")
@commands.has_permissions(manage_messages=True)
async def fechar_ticket(ctx):
    if not ctx.channel.name.startswith("ticket-"):
        await ctx.send("Este canal não parece um ticket.")
        return
    if await ask_confirm(ctx, f"🎫 Fechar e apagar {ctx.channel.mention}?"):
        await ctx.channel.delete(reason=f"Venom: ticket fechado por {ctx.author}")


# ----------------------------------------------------------------------- voz

async def ensure_voice(ctx) -> discord.VoiceClient | None:
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("Entra numa call primeiro que eu vou atrás.")
        return None
    channel = ctx.author.voice.channel
    if ctx.voice_client:
        await ctx.voice_client.move_to(channel)
        return ctx.voice_client
    return await channel.connect()


@bot.hybrid_command(name="entrar", description="Venom entra na sua call")
async def entrar(ctx):
    voice = await ensure_voice(ctx)
    if voice:
        await ctx.send(f"🔊 Entrei em **{voice.channel.name}**.")


@bot.hybrid_command(name="sair", description="Venom sai da call")
async def sair(ctx):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("👋 Saí da call.")
    else:
        await ctx.send("Nem estou em call.")


@bot.hybrid_command(name="efeito", description="Efeito de áudio na call: terror, sino, sirene")
async def efeito(ctx, nome: str = "terror"):
    voice = await ensure_voice(ctx)
    if not voice:
        return
    tones = {
        "terror": "sine=frequency=55:duration=4",
        "sino": "sine=frequency=880:duration=2",
        "sirene": "sine=frequency=660:duration=3",
        "grave": "sine=frequency=40:duration=3",
    }
    source = tones.get(normalize(nome), tones["terror"])
    if voice.is_playing():
        voice.stop()
    voice.play(discord.FFmpegPCMAudio(source, before_options="-f lavfi"))
    await ctx.send(f"🔊 Efeito **{nome}** tocando na call.")


@bot.hybrid_command(name="falar", description="Venom fala um texto na call")
async def falar(ctx, *, texto: str):
    voice = await ensure_voice(ctx)
    if not voice:
        return
    try:
        import edge_tts

        path = BASE / "fala.mp3"
        await edge_tts.Communicate(texto[:300], voice="pt-BR-AntonioNeural").save(str(path))
    except Exception as exc:  # noqa: BLE001
        await ctx.send(f"Não consegui gerar a voz agora ({type(exc).__name__}).")
        return
    if voice.is_playing():
        voice.stop()
    voice.play(discord.FFmpegPCMAudio(str(path)))
    await ctx.send("🗣️ Falando na call.")


@bot.hybrid_command(name="call", description="Status da call ao vivo")
async def call(ctx):
    if ctx.voice_client:
        members = [m.display_name for m in ctx.voice_client.channel.members if not m.bot]
        await ctx.send(
            f"📞 Ao vivo em **{ctx.voice_client.channel.name}** com {len(members)} pessoa(s): "
            + ", ".join(members[:15])
        )
    else:
        await ctx.send("Não estou em nenhuma call. `!entrar` me chama pra sua.")


# ---------------------------------------------------------------------- wiki

@bot.hybrid_command(name="wiki", description="Busca na wiki do Blox Fruits")
async def wiki_cmd(ctx, *, busca: str):
    if normalize(busca) in {"categorias", "categoria", "lista"}:
        await ctx.send(
            "📖 **Categorias da wiki**: " + ", ".join(wiki.categories())
            + "\nBusca com `!wiki nome`, tipo `!wiki kitsune` ou `!wiki godhuman`."
        )
        return
    results = wiki.search(busca, limit=3)
    if not results:
        await ctx.send(
            f"Não achei “{busca}” na base da wiki. Tenta outro nome ou `!wiki categorias`. "
            "Página geral: https://blox-fruits.fandom.com/wiki/Blox_Fruits_Wiki"
        )
        return
    text = describe_entry(results[0])
    item = book.find(results[0]["title"])
    if item and item.regular is not None:
        text += f"\n💰 Valor atual: Regular {format_value(item.regular)}"
        if item.permanent is not None:
            text += f" • Permanent {format_value(item.permanent)}"
        if item.demand is not None:
            text += f" • Demanda {item.demand}/10"
    if len(results) > 1:
        text += "\nTambém achei: " + ", ".join(r["title"] for r in results[1:])
    await ctx.send(text)


@bot.hybrid_command(name="trocar-foto", description="Troca a foto do Venom (só dono, anexe a imagem)")
async def trocar_foto(ctx):
    if not owner_only(ctx):
        await ctx.send("👑 Só o dono troca minha foto.")
        return
    if not ctx.message.attachments:
        await ctx.send("Anexa a imagem junto do comando. A foto oficial é o dragão pixel art de três cabeças roxo/vermelho.")
        return
    data = await ctx.message.attachments[0].read()
    try:
        await bot.user.edit(avatar=data)
    except discord.HTTPException as exc:
        await ctx.send(f"Não consegui trocar a foto agora ({exc.status}). O Discord limita trocas seguidas; tenta depois.")
        return
    await log_action(ctx.guild, ctx.author.id, "foto do bot trocada")
    await ctx.send("🐲 Foto nova aplicada!")


# ---------------------------------------------------------------- painel dono

def owner_only(ctx) -> bool:
    return is_owner(ctx.author.id) or (ctx.guild and ctx.guild.owner_id == ctx.author.id)


@bot.hybrid_command(name="painel", description="Painel do dono: estado dos sistemas")
async def painel(ctx):
    if not owner_only(ctx):
        await ctx.send("👑 Painel é só do dono.")
        return
    guild_id = ctx.guild.id if ctx.guild else None
    await ctx.send(
        "**👑 Painel Venom**\n"
        f"Servidores: {len(bot.guilds)} • Latência: {round(bot.latency * 1000)}ms\n"
        f"Valores carregados: {len(book.items)} itens\n"
        f"Anti-raid: {db.get_setting(guild_id, 'antiraid', False)} • Vigia: {db.get_setting(guild_id, 'vigia', False)}\n"
        f"Sigilo de update: {db.get_setting(guild_id, 'sigilo_update', True)}\n"
        "Comandos: `!atualizar`, `!turbo`, `!mente`, `!sigilo on/off`"
    )


@bot.hybrid_command(name="sigilo", description="Sigilo de update: não anunciar atualização")
async def sigilo(ctx, estado: str):
    if not owner_only(ctx):
        await ctx.send("👑 Só o dono.")
        return
    on = normalize(estado) in {"on", "ligar", "liga", "sim"}
    db.set_setting(ctx.guild.id if ctx.guild else None, "sigilo_update", on)
    await ctx.send(f"🤫 Sigilo de update {'ligado: atualizo quieto' if on else 'desligado: aviso quando atualizar'}.")


@bot.hybrid_command(name="atualizar", description="Atualiza o bot/site (dono)")
async def atualizar(ctx):
    if not owner_only(ctx):
        await ctx.send("👑 Só o dono pode pedir atualização.")
        return
    if not await ask_confirm(ctx, "🔄 Atualizar o Venom agora (git pull, se houver repositório, e reiniciar)?"):
        return
    quiet = db.get_setting(ctx.guild.id if ctx.guild else None, "sigilo_update", True)
    if (BASE / ".git").exists():
        result = subprocess.run(
            ["git", "pull", "--ff-only"], cwd=BASE, capture_output=True, text=True, timeout=120,
        )
        detail = (result.stdout or result.stderr).strip()[:500]
    else:
        detail = "sem repositório git aqui; só reiniciando com o código atual"
    await log_action(ctx.guild, ctx.author.id, "atualização do bot", detail)
    if not quiet:
        await ctx.send("🔄 Atualizando e reiniciando… já volto.")
    os.execv(sys.executable, [sys.executable, str(BASE / "bot.py")])


@bot.hybrid_command(name="turbo", description="Turbo: limpa caches e reconecta (dono)")
async def turbo(ctx):
    if not owner_only(ctx):
        await ctx.send("👑 Só o dono.")
        return
    global book
    book = load_values()
    pending.clear()
    await ctx.send(f"⚡ Turbo feito: valores recarregados ({len(book.items)} itens), confirmações limpas, latência {round(bot.latency * 1000)}ms.")


@bot.hybrid_command(name="mente", description="Mente compartilhada: exporta a memória")
async def mente(ctx):
    if not owner_only(ctx):
        await ctx.send("👑 Só o dono.")
        return
    rows = db.memories(ctx.guild.id if ctx.guild else None, limit=500)
    payload = json.dumps(rows, ensure_ascii=False, indent=2).encode()
    await ctx.send(
        f"🧠 Mente compartilhada: {len(rows)} memória(s) exportadas. "
        "Guarda fora do Discord; segredo nunca entra aqui.",
        file=discord.File(io.BytesIO(payload), filename="mente-venom.json"),
    )


# ------------------------------------------------------------------- loop

@tasks.loop(hours=6)
async def wiki_update_loop():
    """Atualização automática leve da wiki/códigos, sem restart."""
    from venom.updater import WikiUpdater

    updater = WikiUpdater(BASE / "data" / "wiki.json",
                          BASE / "data" / "wiki-state.json", interval_hours=6)
    if not updater.due():
        return
    result = await asyncio.to_thread(updater.check_once)
    if result.get("ok") and (result.get("new_changes") or result.get("codes_changed")):
        global wiki
        wiki = WikiBase.load(BASE / "data" / "wiki.json")
        print(f"Wiki atualizada: {result}")


@tasks.loop(seconds=20)
async def scheduler_loop():
    for row in db.due_schedules():
        channel = bot.get_channel(row["channel_id"])
        if channel:
            try:
                await channel.send(f"⏰ <@{row['author_id']}> {row['message']}")
            except discord.HTTPException:
                pass
        db.mark_schedule_done(row["id"])
    for row in db.due_giveaways():
        await finish_giveaway(row)


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("🚫 Você não tem permissão pra isso.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"Faltou um pedaço do comando. Confere no `!ajuda`. ({error.param.name})")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("Não entendi um dos argumentos. Confere pessoa/cargo/número e tenta de novo.")
    elif isinstance(error, commands.CommandNotFound):
        return
    else:
        await ctx.send(f"💥 Tropecei: {type(error).__name__}. Se repetir, avisa o dono.")
        raise error


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "cole_o_token_do_venom_aqui":
        raise SystemExit(
            "Falta o DISCORD_TOKEN. Cria a aplicação Venom no Discord Developer Portal, "
            "copia o token do bot e cola no .env do lugar seguro de hospedagem. "
            "Nunca manda token no chat."
        )
    bot.run(token)
