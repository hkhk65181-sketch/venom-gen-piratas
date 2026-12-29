# Venom 🐍 — bot do Gen Piratas

Bot novo, do zero, com os sistemas do Ultron adaptados. Nenhum ID, canal ou
conta do Brasil Origins está hardcoded aqui: tudo é configurado por servidor.

## O passo único do Guilherme (token)

1. Entra em https://discord.com/developers/applications e cria uma aplicação
   chamada **Venom**.
2. Em **Bot**, cria o bot, ativa os intents **Server Members** e
   **Message Content** e copia o token.
3. Cola o token **só** no lugar seguro de hospedagem (variável
   `DISCORD_TOKEN` ou arquivo `.env` no servidor). **Nunca manda token no
   chat, nem pra outro Muse.**
4. Em **OAuth2 → URL Generator**, marca `bot` + `applications.commands` e as
   permissões de gerenciar cargos/canais/mensagens, conectar/falar em voz.
   Abre o link gerado e adiciona o Venom no servidor.

## Rodar

```bash
cp .env.example .env   # preencher DISCORD_TOKEN e OWNER_IDS
pip install -r requirements.txt
python bot.py
```

Com Docker:

```bash
docker build -t venom .
docker run -d --env-file .env -v venom-data:/app/data venom
```

Voz precisa de `ffmpeg` instalado (a imagem Docker já traz).

## Configuração (.env)

| Variável | Pra quê |
|---|---|
| `DISCORD_TOKEN` | token do bot Venom (segredo, só na hospedagem) |
| `OWNER_IDS` | IDs de quem é dono do bot, separados por vírgula |
| `PREFIX` | prefixo dos comandos (padrão `!`; slash também funciona) |
| `AI_API_KEY` | opcional: liga a IA de conversa (API compatível com OpenAI) |
| `AI_BASE_URL` / `AI_MODEL` | endpoint e modelo da IA |
| `DATABASE_PATH` | arquivo SQLite (padrão `venom.db`) |
| `TIMEZONE` | padrão `America/Sao_Paulo` |

Sem `AI_API_KEY`, o Venom responde com regras simples e todos os comandos
funcionam igual. A chave de IA também é segredo: só na hospedagem.

## Sistemas

- **IA e frase natural**: mencionar o bot conversa; `!ia pergunta`; intenção
  simples por frase (valor, cargo, sorteio, backup, lembrar). Prefixo e slash.
- **Cargos**: `!cargo-dar`, `!cargo-tirar`, `!cargo-cor`; em massa com
  `!cargos-massa abaixo|acima|sem-cargo @referência @cargo` (prévia,
  `confirma`, `para` cancela) e `!cargos-desfazer`. Cargo staff/sensível
  nunca vai em massa; ninguém mexe em cargo igual/maior que o seu.
- **Canais em massa**: `!canais-criar N tema` (organizado em categorias),
  `!canais-apagar` (deixa só o canal atual, só ADM, com confirmação),
  `!canais-organizar`, `!canais-tema pirata`, `!inspirar-foto` (cores da
  foto anexada), `!copiar-servidor` (exporta a estrutura).
- **Backup**: `!backup tudo|cargos|chats` gera arquivo; `!restaurar` com o
  arquivo anexado cria o que falta, sem apagar nada do servidor.
- **Anti-raid e vigia**: `!antiraid on` alerta entrada em massa;
  `!vigia on` registra mensagem apagada/editada e ações no canal escolhido.
- **Memória e aprendizagem**: `!lembrar`, `!aprender`, `!memoria`,
  `!esquecer id`. Nunca aprende segredo (token/senha/chave) nem alegação de
  cargo; cargo só vale pelo Discord.
- **Agendamento/ping**: `!agendar 30m mensagem` ou `!agendar 31/12/2026-20:00
  mensagem` (Brasília), sobrevive a restart (fica no SQLite).
- **Sorteio**: `!sorteio 1h 2 prêmio` com botão de participar e fim
  automático no horário de Brasília, sobrevivendo a restart;
  `!sorteio-encerrar id`; `!sorteio-fora 1 nome1, nome2` pra fora do servidor.
- **Staff**: `!formulario-staff` (perguntas na DM, nota automática 0–10),
  `!formularios`, `!avaliar-staff @pessoa nota` com média e sugestão de
  promoção.
- **Ticket/parceria**: `!setup-ticket` e `!setup-parceria` colocam painel com
  botão que abre canal privado; `!fechar-ticket` fecha com confirmação.
- **Voz**: `!entrar`, `!sair`, `!efeito terror|sino|sirene|grave`,
  `!falar texto` (voz pt-BR), `!call` mostra quem está na call ao vivo.
- **Painel do dono**: `!painel`, `!atualizar` (git pull se houver repositório
  + reiniciar), `!turbo` (recarrega valores e limpa confirmações),
  `!mente` (exporta a memória), `!sigilo on/off` (atualizar sem anunciar).
  Só dono (`OWNER_IDS` ou dono do servidor).
- **Valores/trade Blox Fruits**: `!valor kitsune`, `!trade kitsune + dough
  vs dragon perm`, `!top frutas`. Dados em `data/values.json`, com fonte e
  data; o site Gen Piratas usa a mesma base.

## Travas

- Nunca muda senha/e-mail; nunca mexe em token/segredo.
- Ação destrutiva ou em massa só com prévia + `confirma`; `para` cancela.
- Restauração mescla e nunca apaga o que existe; cargo restaurado nasce vazio.
- Auditoria das ações importantes no SQLite e no canal de vigia, se ligado.

## Testes

```bash
python tests/test_logic.py
```

Cobre valores/trade, segurança da memória, intenção por frase e banco.
Comandos do Discord em si só dá pra testar com o bot online num servidor de
teste, depois do passo do token.

## Limites honestos

- `!call` mostra a call ao vivo; gravar/transcrever voz não está incluído.
- IA de conversa depende da chave configurada pelo dono.
- Atualizar valores é trocar `data/values.json` por uma coleta nova.

## Foto do bot

Foto escolhida pelo Guilherme: dragão pixel art de três cabeças, roxo/vermelho,
fundo branco (arquivo `524919_2_g73v.webp`, enviado na conversa). Na criação da
aplicação Venom no Developer Portal, subir essa imagem como ícone do bot e,
se quiser, recortar quadrado centralizado nas três cabeças antes de subir.

## Wiki do Blox Fruits

Base em `data/wiki.json` (90 entradas iniciais: frutas, espadas, armas de fogo,
estilos de luta, raças, acessórios, ilhas/mares, chefões, missões/NPCs, itens,
códigos e updates), com resumos próprios e link da página da wiki como fonte.
Uso: `!wiki kitsune`, `!wiki categorias` ou falando normal ("Venom, como pega
a Kitsune?", "onde fica a Haunted Castle?"). Fruta responde wiki + valor juntos.
Atualizar a base: `python scripts/update_wiki.py` (API pública da wiki, resumo
curto com fonte, sem copiar texto/imagem em massa).
