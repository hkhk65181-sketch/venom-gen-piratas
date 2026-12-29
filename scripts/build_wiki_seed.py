"""Gera data/wiki.json com resumos próprios (semente inicial da base)."""
import json
from pathlib import Path

# (título, categoria, resumo próprio, palavras-chave)
ENTRIES = [
    # Frutas
    ("Kitsune", "Frutas", "Fruta mítica de transformação em raposa de nove caudas, muito procurada em trade e forte em PvP e farm. Consegue-se no dealer de frutas, girando ou em trade.", "kitsune raposa mitica como pega"),
    ("Dragon", "Frutas", "Fruta mítica de dragão, com transformação grande e dano alto em área. Uma das mais caras em trade.", "dragon dragao mitica"),
    ("Dough", "Frutas", "Fruta lendária de massa/mochi, famosa pelo combo em PvP depois do despertar. Desperta em raids da fruta.", "dough mochi massa despertar raid"),
    ("Leopard", "Frutas", "Fruta mítica de leopardo, rápida e agressiva, boa em PvP corpo a corpo.", "leopard leopardo"),
    ("Spirit", "Frutas", "Fruta mítica de espíritos, com cura e dano; versátil em PvP e suporte.", "spirit espirito cura"),
    ("Control", "Frutas", "Fruta lendária que controla o espaço ao redor, forte em PvP quando dominada.", "control controle"),
    ("Venom", "Frutas", "Fruta lendária de veneno, com transformação e dano contínuo em área.", "venom veneno"),
    ("Shadow", "Frutas", "Fruta lendária de sombras, boa em PvP e farm, com mobilidade alta.", "shadow sombra"),
    ("Buddha", "Frutas", "Fruta lendária de transformação gigante; a favorita pra farm e raid pelo alcance enorme dos ataques. Desperta em raid.", "buddha buda farm raid gigante despertar"),
    ("Portal", "Frutas", "Fruta lendária de portais, mobilidade extrema e fuga fácil em PvP.", "portal portais"),
    ("Phoenix", "Frutas", "Fruta lendária de fênix, com voo e cura; despertada vira suporte forte.", "phoenix fenix cura voo"),
    ("Rumble", "Frutas", "Fruta lendária de trovão, dano em área e teleporte; desperta em raid.", "rumble trovao raio"),
    ("Mammoth", "Frutas", "Fruta mítica de mamute, tanque com dano pesado em área.", "mammoth mamute"),
    ("T-Rex", "Frutas", "Fruta mítica de dinossauro, transformação agressiva e rápida.", "trex t-rex dinossauro"),
    ("Gravity", "Frutas", "Fruta mítica de gravidade, com ataques de meteoro e controle de área.", "gravity gravidade meteoro"),
    ("Paw", "Frutas", "Fruta lendária de patas, com teleporte e dano em área.", "paw pata"),
    ("Sound", "Frutas", "Fruta lendária de som/música, boa em combo e suporte.", "sound som musica"),
    ("Spider", "Frutas", "Fruta lendária de aranha, com teias e mobilidade; desperta em raid.", "spider aranha teia"),
    ("Love", "Frutas", "Fruta lendária de coração, com dano e controle, boa em PvP.", "love amor coracao"),
    ("Creation", "Frutas", "Fruta de criação, invoca objetos e estruturas em batalha.", "creation criacao"),
    ("Rocket", "Frutas", "Fruta comum de foguete, uma das mais baratas e fáceis de achar no giro.", "rocket foguete comum barata"),
    ("Spin", "Frutas", "Fruta comum de giro, barata e comum no dealer.", "spin giro comum"),
    # Espadas
    ("Cursed Dual Katana", "Espadas", "Espada mítica de duas katanas amaldiçoadas, das mais fortes do jogo. Pega-se juntando Yama e Tushita e completando o puzzle das espadas.", "cdk cursed dual katana yama tushita como pega"),
    ("True Triple Katana", "Espadas", "Espada mítica de três katanas, estilo Zoro. Precisa de Saddi, Shisui e Wando com maestria alta e comprar com o Legendary Sword Dealer.", "ttk true triple katana zoro saddi shisui wando"),
    ("Shark Anchor", "Espadas", "Espada mítica âncora de tubarão, pega-se em evento no mar com Terror Shark e material Shark Tooth.", "shark anchor ancora tubarao"),
    ("Fox Lamp", "Espadas", "Espada mítica ligada à Kitsune, obtida na ilha da Kitsune com Azure Ember.", "fox lamp raposa kitsune espada"),
    ("Dark Dagger", "Espadas", "Adaga mítica rápida, drop do Darkbeard.", "dark dagger adaga darkbeard"),
    ("Hallow Scythe", "Espadas", "Foice mítica, drop do Soul Reaper na Haunted Castle usando God's Chalice à noite.", "hallow scythe foice soul reaper"),
    ("Saber", "Espadas", "Espada lendária do puzzle do Primeiro Mar, com o Saber Expert na Jungle.", "saber puzzle jungle"),
    ("Yama", "Espadas", "Katana lendária obtida derrotando elites no Terceiro Mar com o Elite Hunter.", "yama elite hunter"),
    ("Tushita", "Espadas", "Katana lendária do puzzle da cachoeira no Terceiro Mar, com o Holy Torch.", "tushita cachoeira holy torch"),
    # Armas de fogo
    ("Soul Guitar", "Armas de fogo", "Guitarra mítica de suporte/dano, feita com materiais do Terceiro Mar e o puzzle do Soul Reaper.", "soul guitar guitarra"),
    ("Kabucha", "Armas de fogo", "Estilingue lendário comprado com o Usopp na Green Zone por fragmentos.", "kabucha usopp estilingue"),
    ("Acidum Rifle", "Armas de fogo", "Rifle lendário feito com materiais de Factory no Segundo Mar.", "acidum rifle factory"),
    ("Serpent Bow", "Armas de fogo", "Arco lendário dropado na Hydra Island, ligado à raça Draco.", "serpent bow arco hydra"),
    # Estilos de luta
    ("Godhuman", "Estilos de luta", "Estilo de luta final, evolução do Superhuman, comprado com o Ancient Monk depois de maestria alta nos estilos V2.", "godhuman estilo luta final superhuman"),
    ("Sanguine Art", "Estilos de luta", "Estilo de luta vampírico do Terceiro Mar, ligado ao Leviathan e materiais raros.", "sanguine art vampiro leviathan"),
    ("Dragon Talon", "Estilos de luta", "Evolução do Dragon Breath, comprada com o Uzoth depois de maestria e Fire Essence.", "dragon talon dragon breath uzoth"),
    ("Electric Claw", "Estilos de luta", "Evolução do Electric, comprada com o Previous Hero na Floating Turtle.", "electric claw electric"),
    ("Sharkman Karate", "Estilos de luta", "Evolução do Water Kung Fu, comprada com o Daigrock.", "sharkman karate water kung fu"),
    ("Death Step", "Estilos de luta", "Evolução do Dark Step, comprada com o Phoeyu na Ice Castle.", "death step dark step"),
    ("Superhuman", "Estilos de luta", "Estilo que junta os estilos V1 com maestria 300, comprado com o Martial Arts Master.", "superhuman"),
    # Raças
    ("Races", "Raças", "Raças dão bônus e, na V4, uma transformação forte. Evoluem com Alchemist (V2), Arowe (V3) e o puzzle do Templo do Tempo (V4).", "raca racas v2 v3 v4 alchemist arowe templo tempo"),
    ("Shark", "Raças", "Raça tubarão: defesa e vida na água; V4 vira tanque difícil de matar.", "shark tubarao raca"),
    ("Mink", "Raças", "Raça coelho: velocidade e dash; V4 é das mais rápidas do jogo.", "mink coelho velocidade raca"),
    ("Angel", "Raças", "Raça anjo: voo, cura e defesa aérea; V4 forte em PvP aéreo.", "angel anjo voo raca"),
    ("Ghoul", "Raças", "Raça ghoul: roubo de vida e dano à noite; comprada com Experienced Captain por Ectoplasm.", "ghoul raca ectoplasm"),
    ("Cyborg", "Raças", "Raça ciborgue: energia e dano elétrico; pega-se no puzzle do Segundo Mar com Fist of Darkness.", "cyborg ciborgue raca fist darkness"),
    ("Draco", "Raças", "Raça dragão do Terceiro Mar, ligada à Hydra Island e ao Dojo.", "draco dragao raca hydra dojo"),
    # Acessórios
    ("Pilot Helmet", "Acessórios", "Acessório mítico de velocidade, drop do Stone no Port Town.", "pilot helmet capacete stone"),
    ("Swan Glasses", "Acessórios", "Óculos lendários de dano, drop do Don Swan na Mansion.", "swan glasses oculos don swan"),
    ("Pale Scarf", "Acessórios", "Cachecol lendário de defesa/dano, drop do Cake Prince.", "pale scarf cachecol cake prince"),
    ("Dark Coat", "Acessórios", "Casaco lendário de energia e defesa, drop do Darkbeard.", "dark coat casaco darkbeard"),
    ("Valkyrie Helm", "Acessórios", "Elmo lendário de dano de espada, comprado com o rip_indra depois de derrotá-lo.", "valkyrie helm elmo indra"),
    # Ilhas e mares
    ("First Sea", "Ilhas e mares", "Primeiro Mar: do nível 1 ao 700, ilhas como Jungle, Frozen Village, Marine Fortress, Skylands e Fountain City.", "primeiro mar first sea onde fica"),
    ("Second Sea", "Ilhas e mares", "Segundo Mar: nível 700+, Kingdom of Rose, Green Zone, Graveyard, Snow Mountain, Hot and Cold, Cursed Ship, Ice Castle e Forgotten Island. Raids e despertar ficam aqui.", "segundo mar second sea raid despertar"),
    ("Third Sea", "Ilhas e mares", "Terceiro Mar: nível 1500+, Port Town, Hydra Island, Great Tree, Floating Turtle, Castle on the Sea, Haunted Castle, Sea of Treats e Tiki Outpost.", "terceiro mar third sea"),
    ("Jungle", "Ilhas e mares", "Ilha inicial do Primeiro Mar, com o puzzle da Saber e o gorila chefe.", "jungle selva onde fica"),
    ("Skylands", "Ilhas e mares", "Ilhas no céu do Primeiro Mar, com o Thunder God e o caminho pra raça Angel.", "skylands ceu"),
    ("Kingdom of Rose", "Ilhas e mares", "Cidade principal do Segundo Mar, com café, raids e o Don Swan na Mansion.", "kingdom rose mansion cafe"),
    ("Floating Turtle", "Ilhas e mares", "Tartaruga gigante do Terceiro Mar, com Dojo, NPCs de estilo de luta e o caminho do Godhuman.", "floating turtle tartaruga dojo"),
    ("Haunted Castle", "Ilhas e mares", "Castelo assombrado do Terceiro Mar, casa do Soul Reaper e dos Ectoplasm.", "haunted castle castelo assombrado"),
    ("Tiki Outpost", "Ilhas e mares", "Ilha avançada do Terceiro Mar, ligada a eventos de mar e ao Leviathan.", "tiki outpost leviathan"),
    # Chefões
    ("Gorilla King", "Chefões", "Primeiro chefão do jogo, na Jungle, nível 20.", "gorilla king gorila chefe"),
    ("Don Swan", "Chefões", "Chefão da Mansion no Segundo Mar; dropa Swan Glasses e libera a entrada do rip_indra.", "don swan chefe mansion"),
    ("Darkbeard", "Chefões", "Chefão de raid no Segundo Mar, invocado com Fist of Darkness no Dark Arena; dropa Dark Dagger e Dark Coat.", "darkbeard chefe fist darkness dark arena"),
    ("Dough King", "Chefões", "Chefão avançado do Terceiro Mar, invocado com God's Chalice e materiais na Cake Island.", "dough king chefe chalice"),
    ("Cake Queen", "Chefões", "Chefã da Cake Island no Terceiro Mar, ligada ao Dough King.", "cake queen chefe"),
    ("Soul Reaper", "Chefões", "Chefão da Haunted Castle, invocado à noite com God's Chalice; dropa Hallow Scythe.", "soul reaper chefe chalice haunted"),
    ("rip_indra", "Chefões", "Chefão final do Segundo Mar, invocado com God's Chalice no Castle on the Sea depois de derrotar Don Swan.", "rip indra chefe final chalice"),
    ("Leviathan", "Chefões", "Chefão gigante do mar no Terceiro Mar, evento de barco com recompensas raras.", "leviathan chefe mar barco"),
    ("Terror Shark", "Chefões", "Tubarão gigante de evento no mar; dropa material pra Shark Anchor.", "terror shark tubarao mar evento"),
    # Missões e NPCs
    ("Blox Fruit Dealer", "Missões e NPCs", "NPC que vende e gira frutas por Beli nos cafés e cidades principais.", "dealer vendedor fruta girar onde"),
    ("Cousin", "Missões e NPCs", "NPC que gira uma fruta aleatória por Beli, com preço subindo conforme o nível.", "cousin primo girar fruta"),
    ("Alchemist", "Missões e NPCs", "NPC da Green Zone que evolui a raça pra V2 por Beli.", "alchemist alquimista raca v2"),
    ("Arowe", "Missões e NPCs", "NPC do Graveyard que evolui a raça pra V3 depois da missão de derrotar chefões.", "arowe raca v3"),
    ("Experienced Captain", "Missões e NPCs", "NPC do Cursed Ship que vende a raça Ghoul por Ectoplasm.", "experienced captain ghoul ectoplasm"),
    ("Elite Hunter", "Missões e NPCs", "NPC do Castle on the Sea que marca elites pra caçar; recompensa inclui a Yama.", "elite hunter yama"),
    ("Mysterious Scientist", "Missões e NPCs", "NPC das raids que vende despertar de fruta por fragmentos depois da raid.", "mysterious scientist despertar raid fragmentos"),
    # Itens
    ("Fist of Darkness", "Itens", "Item raro de baú no Segundo Mar; invoca Darkbeard e entra no puzzle da raça Cyborg.", "fist darkness punho trevas bau"),
    ("God's Chalice", "Itens", "Cálice raro de baú no Terceiro Mar; invoca rip_indra, Dough King e Soul Reaper.", "gods chalice calice bau"),
    ("Mirror Fractal", "Itens", "Item mítico dropado do Dough King, usado em puzzles avançados.", "mirror fractal dough king"),
    ("Dark Fragment", "Itens", "Fragmento dropado do Darkbeard, usado em compras avançadas.", "dark fragment darkbeard"),
    ("Fire Essence", "Itens", "Essência dropada do chefão da Factory; libera a compra do Dragon Talon.", "fire essence factory dragon talon"),
    ("Ectoplasm", "Itens", "Material da Haunted Castle e Cursed Ship, usado pra raça Ghoul e itens.", "ectoplasm haunted cursed"),
    ("Fragments", "Itens", "Moeda de raid e eventos, usada pra despertar fruta e comprar itens raros.", "fragmentos fragments raid moeda"),
    # Códigos e updates
    ("Codes", "Códigos", "Códigos dão 2x XP e resets de status, e mudam com o tempo. Confira a lista atual na página de códigos da wiki antes de usar; código antigo pode ter expirado.", "codigos codes 2x xp reset status"),
    ("Updates", "Updates", "Updates trazem frutas, ilhas e sistemas novos e mexem nos valores de trade. O histórico completo fica na página de updates da wiki.", "updates atualizacoes novidades historico"),
    ("Trading", "Updates", "Trade troca frutas e itens entre jogadores; valor de mercado muda com demanda e update. Usa a calculadora do Gen Piratas ou `!trade` no Venom pra conferir W/F/L.", "trade troca valor w f l calculadora"),
    ("Raids", "Updates", "Raids são missões em ilha separada que dão fragmentos e liberam despertar de fruta. Entram com chip comprado com o Mysterious Scientist.", "raid raids despertar chip fragmentos"),
]


def main() -> None:
    entries = [
        {
            "title": title,
            "category": category,
            "summary": summary,
            "keywords": keywords.split(),
            "url": "https://blox-fruits.fandom.com/wiki/" + title.replace(" ", "_"),
        }
        for title, category, summary, keywords in ENTRIES
    ]
    payload = {
        "source": "Blox Fruits Wiki (resumos próprios com link da fonte)",
        "entries": entries,
    }
    out = Path(__file__).resolve().parents[1] / "data" / "wiki.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(entries)} entradas escritas em {out}")


if __name__ == "__main__":
    main()
