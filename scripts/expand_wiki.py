"""Expande data/wiki.json: base completa com resumos próprios e fonte na wiki oficial.

Roda depois de build_wiki_seed.py. Entradas novas entram; existentes ganham
resumo/keywords se a versão daqui for mais completa.
"""
import json
from pathlib import Path

# (título, categoria, resumo próprio, palavras-chave)
EXTRA = [
    # ---- Frutas restantes (todas as 43 da lista de valores) ----
    ("Dragon (West)", "Frutas", "Forma oeste da fruta mítica de dragão: transformação enorme, dano em área e voo. Moves de garra, sopro e queda devastadora. Uma das mais caras em trade.", "dragon west dragao oeste mitica moves"),
    ("Dragon (East)", "Frutas", "Forma leste da fruta mítica de dragão, variação da Dragon com visual e moves próprios. Transformação, dano em área e voo.", "dragon east dragao leste mitica moves"),
    ("Magnet", "Frutas", "Fruta mítica magnética: atrai e repele inimigos e metal, com transformação e dano em área.", "magnet magnetica ima mitica"),
    ("Tiger", "Frutas", "Fruta mítica de tigre, transformação rápida e agressiva, boa em PvP corpo a corpo.", "tiger tigre mitica"),
    ("Yeti", "Frutas", "Fruta mítica de yeti/gelo, transformação tanque com dano de frio em área.", "yeti gelo mitica"),
    ("Gas", "Frutas", "Fruta mítica de gás: nuvens tóxicas, mobilidade e dano contínuo; demanda altíssima em trade.", "gas gas mitica"),
    ("Lightning", "Frutas", "Fruta lendária elétrica evoluída: velocidade, teleporte e dano de raio. Boa em PvP e farm.", "lightning raio eletrica lendaria"),
    ("Pain", "Frutas", "Fruta lendária de dor/gravidade localizada: puxa e esmaga inimigos em área.", "pain dor lendaria"),
    ("Blizzard", "Frutas", "Fruta lendária de nevasca: gelo em área, voo e controle. Boa em farm e PvP.", "blizzard nevasca gelo lendaria"),
    ("Magma", "Frutas", "Fruta rara de magma: dano altíssimo em área, ótima pra farm e sea events; desperta em raid e anda sobre água despertada.", "magma lava rara farm raid despertar"),
    ("Diamond", "Frutas", "Fruta incomum de diamante: defesa alta e dano físico; boa pra iniciante tanque.", "diamond diamante defesa"),
    ("Quake", "Frutas", "Fruta lendária de terremoto: ondas de choque em área; desperta em raid.", "quake terremoto lendaria raid"),
    ("Eagle", "Frutas", "Fruta incomum de águia: voo e ataques aéreos rápidos.", "eagle aguia voo"),
    ("Ghost", "Frutas", "Fruta rara fantasma: invisibilidade parcial, dano e mobilidade; antiga Revive.", "ghost fantasma revive"),
    ("Light", "Frutas", "Fruta rara de luz: velocidade extrema, voo rápido e dano; desperta em raid, ótima pra farm e viagem.", "light luz rara farm voo raid"),
    ("Rubber", "Frutas", "Fruta rara de borracha: imune a tiros e eletricidade, ataques elásticos; desperta em raid.", "rubber borracha luffy raid"),
    ("Ice", "Frutas", "Fruta incomum de gelo: congela inimigos e anda sobre a água; desperta em raid, boa pra farm.", "ice gelo agua farm raid"),
    ("Sand", "Frutas", "Fruta incomum de areia: dano em área e voo de areia; desperta em raid.", "sand areia raid"),
    ("Dark", "Frutas", "Fruta incomum das trevas: puxa inimigos e cega; desperta em raid, boa em PvP.", "dark trevas raid pvp"),
    ("Flame", "Frutas", "Fruta incomum de fogo: dano em área e voo; desperta em raid, clássica pra farm.", "flame fogo farm raid"),
    ("Spike", "Frutas", "Fruta comum de espinhos: dano físico simples, barata no dealer.", "spike espinhos comum"),
    ("Smoke", "Frutas", "Fruta comum de fumaça: voo curto e dano; barata e comum.", "smoke fumaca comum"),
    ("Bomb", "Frutas", "Fruta comum de bomba: explosões em área; barata, boa no começo.", "bomb bomba comum"),
    ("Spring", "Frutas", "Fruta comum de mola: pulos altos e mobilidade; barata.", "spring mola comum"),
    ("Blade", "Frutas", "Fruta comum de lâmina: corpo de espada, imune a corte; das mais baratas.", "blade lamina comum"),
    ("Blox Fruits", "Frutas", "Frutas dão poderes ao comer; a física fica no inventário e entra em trade, a permanent fica na conta. Dealer vende e gira; valores mudam com demanda e update.", "frutas dealer girar permanent perm como funciona"),
    ("Awakening", "Frutas", "Despertar melhora os moves de frutas selecionadas. Pega-se completando raid da fruta e comprando com o Mysterious Scientist por fragmentos.", "despertar awakening raid fragmentos mysterious scientist"),
    # ---- Espadas ----
    ("Saddi", "Espadas", "Katana lendária vendida pelo Legendary Sword Dealer; peça da True Triple Katana.", "saddi ttk"),
    ("Shisui", "Espadas", "Katana lendária do Legendary Sword Dealer; peça da True Triple Katana.", "shisui ttk"),
    ("Wando", "Espadas", "Katana lendária do Legendary Sword Dealer; peça da True Triple Katana.", "wando ttk"),
    ("Rengoku", "Espadas", "Katana lendária de fogo, obtida no puzzle do Segundo Mar com a Hidden Key.", "rengoku fogo hidden key"),
    ("Midnight Blade", "Espadas", "Espada lendária comprada com o El Perro no Cursed Ship por Ectoplasm.", "midnight blade el perro ectoplasm"),
    ("Soul Cane", "Espadas", "Bengala lendária comprada com o Living Skeleton na Haunted Castle por Ectoplasm.", "soul cane bengala ectoplasm"),
    ("Canvander", "Espadas", "Espada lendária dropada do Beautiful Pirate na Hydra Island.", "canvander beautiful pirate hydra"),
    ("Buddy Sword", "Espadas", "Espada lendária dropada do Cake Queen/Cake Prince na Cake Island.", "buddy sword cake"),
    ("Spikey Trident", "Espadas", "Tridente lendário dropado do Cake Prince.", "spikey trident tridente cake prince"),
    ("Dragon Trident", "Espadas", "Tridente lendário comprado com o Tide Keeper na Forgotten Island.", "dragon trident tide keeper"),
    ("Gravity Blade", "Espadas", "Espada mítica dropada do rip_indra.", "gravity blade indra"),
    ("Koko", "Espadas", "Espada lendária dropada do Order, chefão de raid no Segundo Mar.", "koko order raid"),
    ("Longsword", "Espadas", "Espada lendária dropada do Diamond, chefão do Primeiro Mar.", "longsword diamond"),
    ("Trident", "Espadas", "Tridente raro dropado do Fishman Lord no Underwater City.", "trident fishman lord"),
    ("Pole (1st Form)", "Espadas", "Bastão lendário dropado do Thunder God em Skylands.", "pole thunder god skylands"),
    ("Pole (2nd Form)", "Espadas", "Evolução do Pole, obtida derrotando o rip_indra com a primeira forma equipada.", "pole 2nd form indra"),
    ("Dual-Headed Blade", "Espadas", "Espada rara dropada do Vice Admiral na Marine Fortress.", "dual headed blade vice admiral"),
    ("Bisento", "Espadas", "Lança rara dropada do Greybeard no Primeiro Mar.", "bisento greybeard"),
    ("Cutlass", "Espadas", "Espada comum comprada com o Sword Dealer no começo do jogo.", "cutlass sword dealer"),
    ("Katana", "Espadas", "Katana comum comprada com o Sword Dealer; base pra várias espadas.", "katana sword dealer"),
    ("Dual Katana", "Espadas", "Espada incomum comprada com o Sword Dealer.", "dual katana"),
    ("Iron Mace", "Espadas", "Maça incomum comprada com o Sword Dealer.", "iron mace maca"),
    ("Shark Saw", "Espadas", "Serra lendária dropada do Sharkman no Terceiro Mar.", "shark saw serra"),
    ("Twin Hooks", "Espadas", "Ganchos lendários dropados do Captain Elephant na Floating Turtle.", "twin hooks ganchos elephant"),
    ("Dragonheart", "Espadas", "Espada mítica ligada ao Dojo e à raça Draco na Hydra Island.", "dragonheart dojo draco"),
    ("Yama", "Espadas", "Katana lendária obtida derrotando elites no Terceiro Mar com o Elite Hunter; peça da Cursed Dual Katana.", "yama elite hunter cdk"),
    # ---- Armas de fogo ----
    ("Bizarre Rifle", "Armas de fogo", "Rifle lendário comprado com o Master of Auras no Segundo Mar.", "bizarre rifle"),
    ("Venom Bow", "Armas de fogo", "Arco lendário comprado na Hydra Island.", "venom bow arco hydra"),
    ("Magma Blaster", "Armas de fogo", "Arma lendária de magma comprada no Terceiro Mar.", "magma blaster"),
    ("Cannon", "Armas de fogo", "Canhão comum comprado com o Weapon Dealer.", "cannon canhao"),
    ("Musket", "Armas de fogo", "Mosquete comum comprado com o Weapon Dealer.", "musket mosquete"),
    ("Flintlock", "Armas de fogo", "Pistola comum comprada com o Weapon Dealer.", "flintlock pistola"),
    ("Refined Flintlock", "Armas de fogo", "Pistola incomum comprada com o Weapon Dealer.", "refined flintlock"),
    ("Refined Musket", "Armas de fogo", "Mosquete incomum comprado com o Weapon Dealer.", "refined musket"),
    ("Dual Flintlock", "Armas de fogo", "Pistolas duplas raras compradas com o Weapon Dealer.", "dual flintlock"),
    ("Bazooka", "Armas de fogo", "Bazuca rara comprada com o Weapon Dealer no Segundo Mar.", "bazooka bazuca"),
    ("Slingshot", "Armas de fogo", "Estilingue comum comprado com o Weapon Dealer.", "slingshot estilingue"),
    # ---- Estilos de luta ----
    ("Combat", "Estilos de luta", "Estilo inicial de todo jogador; base do Superhuman.", "combat inicial"),
    ("Dark Step", "Estilos de luta", "Estilo de chutes comprado com o Dark Step Teacher; evolui pra Death Step.", "dark step chutes"),
    ("Electric", "Estilos de luta", "Estilo elétrico comprado em Skylands; evolui pra Electric Claw.", "electric eletrico skylands"),
    ("Water Kung Fu", "Estilos de luta", "Estilo de água comprado no Underwater City; evolui pra Sharkman Karate.", "water kung fu agua"),
    ("Dragon Breath", "Estilos de luta", "Estilo de fogo comprado com o Sabi; evolui pra Dragon Talon.", "dragon breath fogo sabi"),
    ("Black Leg", "Estilos de luta", "Estilo de pernas de fogo, variação do Dark Step em alguns servidores/versões.", "black leg sanji"),
    ("Fishman Karate", "Estilos de luta", "Nome antigo do Water Kung Fu/Sharkman Karate.", "fishman karate"),
    # ---- Raças e evoluções ----
    ("Human", "Raças", "Raça padrão: dano extra com vida baixa; V4 ganha esquiva e dano.", "human humano raca v4"),
    ("Race V2", "Raças", "Evolução V2 da raça: completar a missão do Alchemist na Green Zone e pagar Beli.", "race v2 raca evolucao alchemist"),
    ("Race V3", "Raças", "Evolução V3 da raça: missão do Arowe no Graveyard derrotando chefões, depois pagar Beli.", "race v3 raca evolucao arowe"),
    ("Race V4", "Raças", "Evolução V4: puzzle do Templo do Tempo no Terceiro Mar, com engrenagens e trials por raça; libera transformação com habilidade própria.", "race v4 raca evolucao templo tempo trial engrenagem mirage"),
    ("Mirage Island", "Ilhas e mares", "Ilha rara que aparece no mar do Terceiro Mar em noites de lua cheia; necessária pro puzzle da raça V4 e pro Blue Gear.", "mirage island lua cheia v4 blue gear onde fica"),
    ("Temple of Time", "Ilhas e mares", "Templo no Terceiro Mar onde se faz o puzzle e os trials da raça V4.", "temple time templo tempo v4"),
    # ---- Acessórios ----
    ("Black Cape", "Acessórios", "Capa incomum comprada com o Accessory Dealer; energia e vida.", "black cape capa"),
    ("Swordsman Hat", "Acessórios", "Chapéu incomum de dano de espada, comprado com o Accessory Dealer.", "swordsman hat chapeu"),
    ("Tomoe Ring", "Acessórios", "Anel raro de dano e vida, comprado com o Accessory Dealer.", "tomoe ring anel"),
    ("Blue Spiky Coat", "Acessórios", "Casaco raro de energia, comprado com o Accessory Dealer.", "blue spiky coat casaco"),
    ("Black Spiky Coat", "Acessórios", "Casaco raro de energia e dano, comprado com o Accessory Dealer.", "black spiky coat"),
    ("Red Spiky Coat", "Acessórios", "Casaco raro de dano, comprado com o Accessory Dealer.", "red spiky coat"),
    ("Magenta Spiky Coat", "Acessórios", "Casaco raro comprado com o Accessory Dealer.", "magenta spiky coat"),
    ("Warrior Helmet", "Acessórios", "Elmo raro dropado do Kilo Admiral na Marine Fortress.", "warrior helmet kilo admiral"),
    ("Usoap's Hat", "Acessórios", "Chapéu raro dropado do Bobby na Pirate Village.", "usoap hat bobby"),
    ("Marine Cap", "Acessórios", "Boné raro dropado de marines/chefões da Marine Fortress.", "marine cap bone"),
    ("Coat", "Acessórios", "Casaco raro de energia, comprado com o Accessory Dealer.", "coat casaco"),
    ("Pink Coat", "Acessórios", "Casaco raro comprado com o Accessory Dealer.", "pink coat"),
    ("Holy Crown", "Acessórios", "Coroa lendária dropada do Thunder God em Skylands.", "holy crown coroa thunder god"),
    ("Zebra Cap", "Acessórios", "Boné lendário de velocidade dropado do Warden na Prison.", "zebra cap warden"),
    ("Lei", "Acessórios", "Colar lendário dropado do Tide Keeper na Forgotten Island.", "lei tide keeper"),
    ("Choppa", "Acessórios", "Chapéu lendário dropado do Island Empress na Amazon.", "choppa island empress amazon"),
    ("Kitsune Mask", "Acessórios", "Máscara mítica ligada à ilha da Kitsune e Azure Ember.", "kitsune mask mascara azure ember"),
    ("Kitsune Ribbon", "Acessórios", "Laço mítico ligado à ilha da Kitsune.", "kitsune ribbon laco"),
    ("Leviathan Crown", "Acessórios", "Coroa mítica de recompensa do Leviathan.", "leviathan crown coroa"),
    ("Leviathan Shield", "Acessórios", "Escudo mítico de defesa, recompensa do Leviathan.", "leviathan shield escudo"),
    # ---- Ilhas ----
    ("Starter Island", "Ilhas e mares", "Ilha inicial de piratas ou marines no Primeiro Mar.", "starter island inicial pirata marine"),
    ("Pirate Village", "Ilhas e mares", "Vila pirata do Primeiro Mar, chefão Bobby.", "pirate village vila pirata bobby"),
    ("Desert", "Ilhas e mares", "Deserto do Primeiro Mar, com o Desert Bandit e o chefe.", "desert deserto"),
    ("Frozen Village", "Ilhas e mares", "Vila congelada do Primeiro Mar, chefão Yeti.", "frozen village gelo yeti"),
    ("Marine Fortress", "Ilhas e mares", "Fortaleza marine do Primeiro Mar, chefão Vice Admiral.", "marine fortress fortaleza vice admiral"),
    ("Prison", "Ilhas e mares", "Prisão do Primeiro Mar, chefões Warden, Chief Warden e Swan.", "prison prisao warden swan"),
    ("Colosseum", "Ilhas e mares", "Coliseu do Primeiro Mar, chefão Gladiator.", "colosseum coliseu"),
    ("Magma Village", "Ilhas e mares", "Vila de magma do Primeiro Mar, chefão Magma Admiral.", "magma village admiral"),
    ("Underwater City", "Ilhas e mares", "Cidade submersa do Primeiro Mar, chefão Fishman Lord e Water Kung Fu.", "underwater city submersa fishman"),
    ("Fountain City", "Ilhas e mares", "Cidade final do Primeiro Mar, chefão Cyborg.", "fountain city cyborg"),
    ("Green Zone", "Ilhas e mares", "Ilha do Segundo Mar com Alchemist, Usopp e a Factory.", "green zone alchemist usopp factory"),
    ("Graveyard", "Ilhas e mares", "Cemitério do Segundo Mar, com o Arowe da raça V3.", "graveyard cemiterio arowe"),
    ("Snow Mountain", "Ilhas e mares", "Montanha de neve do Segundo Mar, chefão Smoke Admiral.", "snow mountain neve smoke admiral"),
    ("Hot and Cold", "Ilhas e mares", "Ilha de fogo e gelo do Segundo Mar, entrada das raids.", "hot cold raid fogo gelo"),
    ("Cursed Ship", "Ilhas e mares", "Navio amaldiçoado do Segundo Mar, Ectoplasm e raça Ghoul.", "cursed ship navio ectoplasm ghoul"),
    ("Ice Castle", "Ilhas e mares", "Castelo de gelo do Segundo Mar, chefão Awakened Ice Admiral e Death Step.", "ice castle gelo admiral death step"),
    ("Forgotten Island", "Ilhas e mares", "Ilha esquecida do Segundo Mar, chefão Tide Keeper.", "forgotten island tide keeper"),
    ("Amazon", "Ilhas e mares", "Ilha amazona do Segundo Mar, chefã Island Empress.", "amazon amazona island empress"),
    ("Port Town", "Ilhas e mares", "Cidade portuária inicial do Terceiro Mar, chefão Stone.", "port town stone"),
    ("Hydra Island", "Ilhas e mares", "Ilha da hidra no Terceiro Mar, Dojo, raça Draco e Beautiful Pirate.", "hydra island dojo draco"),
    ("Great Tree", "Ilhas e mares", "Árvore gigante do Terceiro Mar, chefão Kilo Admiral e Captain Elephant por perto.", "great tree arvore"),
    ("Castle on the Sea", "Ilhas e mares", "Castelo no mar do Terceiro Mar, Elite Hunter, mansão e rip_indra.", "castle sea castelo elite hunter indra"),
    ("Sea of Treats", "Ilhas e mares", "Mar de doces do Terceiro Mar: Cake Island, Dough King e Cake Queen.", "sea treats cake dough king"),
    ("Kitsune Island", "Ilhas e mares", "Ilha rara que surge no mar do Terceiro Mar; Azure Ember, Fox Lamp e acessórios Kitsune.", "kitsune island azure ember fox lamp"),
    ("Prehistoric Island", "Ilhas e mares", "Ilha pré-histórica de evento no mar, ligada a materiais raros e ao Vulcão.", "prehistoric island pre historica vulcao"),
    # ---- Chefões ----
    ("Bobby", "Chefões", "Chefão da Pirate Village, nível 55.", "bobby pirate village"),
    ("Yeti", "Chefões", "Chefão da Frozen Village, nível 105.", "yeti frozen"),
    ("Vice Admiral", "Chefões", "Chefão da Marine Fortress, nível 130.", "vice admiral marine fortress"),
    ("Warden", "Chefões", "Chefão da Prison, nível 220.", "warden prison"),
    ("Chief Warden", "Chefões", "Chefão da Prison, nível 230.", "chief warden prison"),
    ("Swan", "Chefões", "Chefão secreto da Prison, nível 240.", "swan prison"),
    ("Magma Admiral", "Chefões", "Chefão da Magma Village, nível 350.", "magma admiral"),
    ("Fishman Lord", "Chefões", "Chefão do Underwater City, nível 425.", "fishman lord underwater"),
    ("Wysper", "Chefões", "Chefão de Skylands, nível 500.", "wysper skylands"),
    ("Thunder God", "Chefões", "Chefão de Skylands, nível 575; dropa Pole e Holy Crown.", "thunder god skylands pole"),
    ("Cyborg", "Chefões", "Chefão da Fountain City, nível 675.", "cyborg fountain"),
    ("Diamond", "Chefões", "Chefão do Segundo Mar que dropa Longsword.", "diamond chefe longsword"),
    ("Jeremy", "Chefões", "Chefão do Segundo Mar na Green Zone.", "jeremy green zone"),
    ("Fajita", "Chefões", "Chefão do Segundo Mar no Kingdom of Rose.", "fajita kingdom rose"),
    ("Don Swan", "Chefões", "Chefão da Mansion; dropa Swan Glasses e libera o rip_indra.", "don swan mansion glasses"),
    ("Smoke Admiral", "Chefões", "Chefão da Snow Mountain.", "smoke admiral snow"),
    ("Awakened Ice Admiral", "Chefões", "Chefão da Ice Castle.", "awakened ice admiral castle"),
    ("Tide Keeper", "Chefões", "Chefão da Forgotten Island; vende Dragon Trident e dropa Lei.", "tide keeper forgotten"),
    ("Order", "Chefões", "Chefão de raid do Segundo Mar; dropa Koko.", "order raid koko"),
    ("Stone", "Chefões", "Chefão do Port Town; dropa Pilot Helmet.", "stone port town pilot helmet"),
    ("Island Empress", "Chefões", "Chefã da Amazon; dropa Choppa.", "island empress amazon choppa"),
    ("Kilo Admiral", "Chefões", "Chefão da Great Tree.", "kilo admiral great tree"),
    ("Captain Elephant", "Chefões", "Chefão da Floating Turtle; dropa Twin Hooks.", "captain elephant floating turtle"),
    ("Beautiful Pirate", "Chefões", "Chefão da Hydra Island; dropa Canvander.", "beautiful pirate hydra canvander"),
    ("Cake Prince", "Chefões", "Chefão da Cake Island; dropa Pale Scarf e Spikey Trident.", "cake prince pale scarf"),
    ("Longma", "Chefões", "Chefão do Terceiro Mar na Floating Turtle.", "longma floating turtle"),
    ("Sharkman", "Chefões", "Chefão do Terceiro Mar; dropa Shark Saw.", "sharkman shark saw"),
    # ---- NPCs ----
    ("Sword Dealer", "Missões e NPCs", "Vende espadas básicas nas ilhas iniciais.", "sword dealer espadas"),
    ("Weapon Dealer", "Missões e NPCs", "Vende armas de fogo básicas.", "weapon dealer armas"),
    ("Accessory Dealer", "Missões e NPCs", "Vende acessórios básicos por Beli.", "accessory dealer acessorios"),
    ("Legendary Sword Dealer", "Missões e NPCs", "Aparece em lugares aleatórios vendendo Saddi, Shisui ou Wando por Beli.", "legendary sword dealer saddi shisui wando onde"),
    ("Master of Auras", "Missões e NPCs", "Ensina Haki de observação/armamento e vende itens no Segundo Mar.", "master auras haki"),
    ("Haki", "Missões e NPCs", "Haki de armamento aumenta dano e acerta Logia; observação desvia ataques. Aprende-se com NPCs e evolui usando.", "haki armamento observacao logia como pega"),
    ("Quest Giver", "Missões e NPCs", "NPCs de missão de cada ilha: derrotar inimigos ou chefão por XP e Beli, o caminho principal de nível.", "missao quest nivel xp farm"),
    ("Daily Quests", "Missões e NPCs", "Missões diárias de NPCs específicos com recompensa extra.", "daily quests missoes diarias"),
    ("Factory", "Missões e NPCs", "Evento da Green Zone: derrotar o chefe da fábrica por fragmentos e Fire Essence.", "factory fabrica fire essence fragmentos"),
    ("Pirate Raid", "Missões e NPCs", "Evento de invasão pirata em ilhas do Segundo/Terceiro Mar, com recompensa em fragmentos.", "pirate raid invasao fragmentos"),
    # ---- Itens ----
    ("Beli", "Itens", "Moeda principal do jogo, ganha em missões e inimigos; compra frutas, estilos e itens.", "beli moeda dinheiro"),
    ("Robux", "Itens", "Moeda premium do Roblox: gamepasses, frutas permanent e resets.", "robux premium"),
    ("Valor", "Itens", "Moeda de eventos de mar e recompensas especiais do Terceiro Mar.", "valor moeda mar"),
    ("Azure Ember", "Itens", "Material da Kitsune Island, usado em Fox Lamp e acessórios Kitsune.", "azure ember kitsune"),
    ("Blue Gear", "Itens", "Engrenagem do puzzle da raça V4, obtida na Mirage Island em lua cheia.", "blue gear mirage v4"),
    ("Hidden Key", "Itens", "Chave do puzzle da Rengoku no Segundo Mar.", "hidden key rengoku"),
    ("Holy Torch", "Itens", "Tocha do puzzle da Tushita na cachoeira do Terceiro Mar.", "holy torch tushita"),
    ("Shark Tooth", "Itens", "Material do Terror Shark, usado na Shark Anchor.", "shark tooth terror shark anchor"),
    ("Leviathan Heart", "Itens", "Coração do Leviathan, recompensa rara do evento de mar.", "leviathan heart coracao"),
    ("Dragon Scale", "Itens", "Material de dragão usado em itens do Dojo/Hydra Island.", "dragon scale escama"),
    ("Vampire Fang", "Itens", "Presa dropada na Haunted Castle, material de itens.", "vampire fang presa haunted"),
    ("Demonic Wisp", "Itens", "Material da Haunted Castle/Cursed Ship.", "demonic wisp haunted"),
    ("Radioactive Material", "Itens", "Material da Factory no Segundo Mar.", "radioactive material factory"),
    ("Mystic Droplet", "Itens", "Material de ilhas do Segundo Mar, usado em itens.", "mystic droplet"),
    ("Magma Ore", "Itens", "Minério de magma de ilhas vulcânicas, material de itens.", "magma ore minerio"),
    ("Angel Wings", "Itens", "Material de Skylands, usado em itens.", "angel wings asas skylands"),
    ("Leather", "Itens", "Material comum dropado de inimigos, usado em itens.", "leather couro"),
    ("Scrap Metal", "Itens", "Sucata dropada de robôs/inimigos, material de itens.", "scrap metal sucata"),
    ("Fish Tail", "Itens", "Material dropado de peixes/inimigos do mar.", "fish tail cauda peixe"),
    ("Conjured Cocoa", "Itens", "Material da Cake Island/Sea of Treats.", "conjured cocoa cacau cake"),
    ("Sweet Chalice", "Itens", "Item pra invocar o Dough King, feito com God's Chalice e materiais doces.", "sweet chalice dough king"),
    # ---- Enchants / bênçãos ----
    ("Enchants", "Enchants", "Encantamentos melhoram espadas/armas com bônus; aplicam-se com materiais e NPCs específicos conforme a versão do jogo. Confira a página da wiki pro método atual.", "enchants encantamentos bless bencao arma"),
    ("Blessings", "Enchants", "Bênçãos são bônus especiais de itens/eventos; o método muda com update, confira a página atual da wiki.", "blessings bencaos enchant"),
    # ---- Sea events e raids ----
    ("Sea Events", "Sea Events", "Eventos no mar do Terceiro Mar: Sea Beast, Terror Shark, navios, Kitsune Island, Mirage Island, Prehistoric Island e Leviathan. Navegar com barco e nível alto.", "sea events eventos mar sea beast terror shark"),
    ("Sea Beast", "Sea Events", "Monstro marinho gigante de evento no mar; recompensa em Valor e materiais.", "sea beast monstro mar"),
    ("Rough Sea", "Sea Events", "Mar agitado do Terceiro Mar onde surgem eventos e ilhas raras.", "rough sea mar agitado"),
    ("Raids", "Raids", "Raids são missões em ilha separada que dão fragmentos e liberam despertar. Entram com chip do Mysterious Scientist; cada raid é de uma fruta.", "raids raid despertar chip fragmentos"),
    ("Advanced Raids", "Raids", "Raids avançadas do Terceiro Mar com recompensas maiores, como a do Dough.", "advanced raids raid avancada dough"),
    ("Indra Raid", "Raids", "Raid especial ligada ao rip_indra e recompensas raras.", "indra raid"),
    # ---- Updates / sistemas ----
    ("Update 24", "Updates", "Update com conteúdo novo de frutas/ilhas/sistemas; detalhes e data na página de updates da wiki. Valores de trade costumam mexer depois de update.", "update 24 atualizacao"),
    ("Trading", "Updates", "Trade troca frutas e itens entre jogadores; valor muda com demanda e update. Usa `!trade` ou a calculadora do Gen Piratas pra conferir W/F/L.", "trade troca valor calculadora wfl"),
    ("Codes", "Códigos", "Códigos dão 2x XP e reset de status e expiram com o tempo. A lista ativa fica na página de códigos da wiki; confira lá antes de usar, porque código antigo pode não funcionar mais.", "codigos codes ativos 2x xp reset"),
]


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    path = base / "data" / "wiki.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    by_title = {e["title"].lower(): e for e in payload["entries"]}
    added = 0
    for title, category, summary, keywords in EXTRA:
        entry = {
            "title": title,
            "category": category,
            "summary": summary,
            "keywords": keywords.split(),
            "url": "https://blox-fruits.fandom.com/wiki/" + title.replace(" ", "_"),
        }
        key = title.lower()
        if key in by_title:
            old = by_title[key]
            old["category"] = category
            if len(summary) > len(old.get("summary", "")):
                old["summary"] = summary
            old["keywords"] = sorted(set(old.get("keywords", [])) | set(entry["keywords"]))
            old["url"] = entry["url"]
        else:
            payload["entries"].append(entry)
            by_title[key] = entry
            added += 1
    payload["source"] = "Blox Fruits Wiki oficial (resumos próprios com link da fonte)"
    payload["entries"].sort(key=lambda e: (e["category"], e["title"]))
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{added} entradas novas, total {len(payload['entries'])}")


if __name__ == "__main__":
    main()
