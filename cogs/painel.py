import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, VIP_CORES
from utils.helpers import responder_interacao


def _criar_embed_inicio(interaction: discord.Interaction) -> discord.Embed:
    """Constrói o embed principal da central de ajuda (100% Slash)."""
    guild_name = interaction.guild.name if interaction.guild else "Servidor"
    guild_icon = interaction.guild.icon.url if (interaction.guild and interaction.guild.icon) else None

    embed = discord.Embed(
        title="⚡  CENTRAL DE COMANDOS & AJUDA",
        description=(
            f"> Olá {interaction.user.mention}, seja muito bem-vindo à central oficial de comandos!\n"
            "> Todos os comandos funcionam exclusivamente via **Slash Commands (`/`)**.\n\n"
            "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
        ),
        color=Cores.INFO,
    )
    embed.set_author(name=f"Central de Ajuda • {guild_name}", icon_url=guild_icon)
    if guild_icon:
        embed.set_thumbnail(url=guild_icon)

    embed.add_field(
        name="📁  Moderação & Servidor",
        value=(
            "• 🔨 **Banimento:** `/ban` e `/unban`\n"
            "• 🔇 **Silenciamento:** Timeout oficial (`/mute`, `/unmute`)\n"
            "• 🧹 **Limpeza:** Remoção em lote (`/clear`)\n"
            "• ⚠️ **Advertências:** `/warn`, `/warns` e `/unwarn`\n"
            "• 🔒 **Canais:** `/lock`, `/unlock` e `/slowmode`\n"
            "• 🎟️ **Suporte & Tickets:** `/suporte_configurar`, `/suporte_painel`, `/painelticket`\n"
            "• 👋 **Boas-Vindas:** `/setwelcome` e `/setautorole`\n"
            "• 📋 **Auditoria:** Logs completos e plantão (`/criar_logs`, `/setlogs`, `/plantao`)\n"
            "• 🛡️ **Permissões & AutoMod:** `/staff`, `/automod`"
        ),
        inline=False,
    )
    embed.add_field(
        name="✨  Administração Avançada, VIP & IA",
        value=(
            "• ⚡ **Admin:** `/nuke`, `/ban_id`, `/softban`, `/lockserver`, `/unlockserver`\n"
            "• 👥 **Gestão em Massa:** `/cargo_todos`, `/mover_call`, `/desconectar_call`, `/say`\n"
            "• 🛡️ **Segurança:** `/antiraid` (Anti-Bot, Anti-Nuke, Raid) e `/logs_config`\n"
            "• 🏷️ **Cargos & Bot:** `/cargos`, `/setcargo`, `/bot_owner` *(perfil: Owners)*\n"
            "• 💎 **VIP:** `/vip`, `/vip_clear`, `/painelvip`, `/setvip`, `/removervip`\n"
            "• 🤖 **IA Gemini:** `/ia`, `/personagem`, `/limparconversa`\n"
            "• 🎉 **Sorteios & J2C:** `/sorteio`, `/j2c_configurar`, `/call`\n"
            "• 📊 **Utilidades:** `/enquete`, `/anuncio` e `/lembrete`"
        ),
        inline=False,
    )
    embed.add_field(
        name="🎨  Painéis V2 & Comunidade",
        value=(
            "• 📸 **Instagram:** `/insta` e `/insta_configurar`\n"
            "• ☑️ **Verificação:** `/verificacao_configurar` e `/verificacao_painel`\n"
            "• ✈️ **Migração:** `/migracao_configurar` e `/migracao_painel`\n"
            "• 🛡️ **Seja Staff:** `/sejastaff_configurar` e `/sejastaff_painel`\n"
            "• 🔔 **Notificações:** `/notificacoes_configurar` e `/notificacoes_painel`\n"
            "• 👑 **Seja Influencer:** `/influencer_configurar` e `/influencer_painel`\n"
            "• 💎 **Seja Booster:** `/booster_configurar` e `/booster_painel`\n"
            "• 🛒 **Loja VIP:** `/viploja_configurar`, `/viploja_painel` e `/viploja_banner`"
        ),
        inline=False,
    )
    embed.set_footer(
        text=f"{guild_name} • 100% Slash Commands (/)",
        icon_url=interaction.user.display_avatar.url,
    )
    embed.timestamp = discord.utils.utcnow()
    return embed


def _construir_embed_categoria(opcao: str, interaction: discord.Interaction) -> discord.Embed | None:
    """Retorna o embed detalhado correspondente à categoria escolhida."""
    embed_resposta = None

    if opcao == "inicio":
        return _criar_embed_inicio(interaction)

    if opcao == "ban":
        embed_resposta = discord.Embed(
            title="🔨  MODERAÇÃO: BANIMENTO",
            description="Mantenha o servidor protegido aplicando punições severas a infratores.\n──────────────────────────────────────────────",
            color=Cores.ERRO,
        )
        embed_resposta.add_field(name="🔨  Banir Membro", value="```fix\n/ban membro:@Usuario motivo:...\n```", inline=False)
        embed_resposta.add_field(name="🕊️  Desbanir Membro", value="```fix\n/unban id_usuario:123456789012345678 motivo:...\n```", inline=False)
        embed_resposta.add_field(
            name="🖼️  Imagens & GIFs de Punição",
            value=(
                "• `/setimg tipo:ban` — Seu GIF/imagem próprio de ban\n"
                "• `/setimg tipo:unban` — Seu GIF/imagem próprio de unban\n"
                "• `/minhasimagens` — Lista todas as suas imagens salvas"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Banir Membros ou Cargo Autorizado")

    elif opcao == "kick":
        embed_resposta = discord.Embed(
            title="👢  MODERAÇÃO: EXPULSÃO (KICK)",
            description="Remova membros que descumprem as regras, respeitando a hierarquia de cargos.\n──────────────────────────────────────────────",
            color=Cores.AVISO,
        )
        embed_resposta.add_field(name="👢  Expulsar Membro", value="```fix\n/kick membro:@Usuario motivo:...\n```", inline=False)
        embed_resposta.add_field(name="🖼️  Imagens & GIFs de Expulsão", value="• `/setimg tipo:kick` — Seu GIF/imagem próprio de kick", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Expulsar Membros ou Cargo Autorizado")

    elif opcao == "mute":
        embed_resposta = discord.Embed(
            title="🔇  MODERAÇÃO: SILENCIAMENTO (TIMEOUT)",
            description="Utiliza o sistema oficial de Castigo (Timeout) da API do Discord.\n──────────────────────────────────────────────",
            color=Cores.MODERACAO,
        )
        embed_resposta.add_field(name="🔇  Silenciar Membro", value="```fix\n/mute membro:@Membro duracao:30m motivo:Flood\n```", inline=False)
        embed_resposta.add_field(name="🔊  Desmutar Manualmente", value="```fix\n/unmute membro:@Membro\n```", inline=False)
        embed_resposta.add_field(name="⏱️  Formatos Suportados (máx. 28d)", value="`s` (segundos)  |  `m` (minutos)  |  `h` (horas)  |  `d` (dias)", inline=True)
        embed_resposta.add_field(name="🖼️  GIFs de Mute", value="`/setimg tipo:mute` / `/setimg tipo:unmute`", inline=True)
        embed_resposta.set_footer(text="Permissão necessária: Moderar Membros ou Cargo Autorizado")

    elif opcao == "purge":
        embed_resposta = discord.Embed(
            title="🧹  UTILITÁRIOS: LIMPEZA DE CHAT",
            description="Apague mensagens em massa para manter os canais organizados.\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(
            name="🧹  Limpar Mensagens",
            value="```fix\n/clear quantidade:50\n```• Apaga até 500 mensagens recentes (últimos 14 dias).",
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Mensagens")

    elif opcao == "cargos":
        embed_resposta = discord.Embed(
            title="🏷️  GERENCIAMENTO: SISTEMA DE CARGOS",
            description="Crie cargos com interface moderna ou atribua cargos a membros facilmente.\n──────────────────────────────────────────────",
            color=Cores.SUCESSO,
        )
        embed_resposta.add_field(
            name="🎨  Criar Novo Cargo (Modal Interativo)",
            value="```fix\n/cargos\n```• Abre formulário popup para configurar Nome, Cor e Permissões.",
            inline=False,
        )
        embed_resposta.add_field(
            name="👤  Atribuir ou Remover Cargo",
            value="```fix\n/setcargo membro:@Membro\n```• Abre seletor interativo para dar ou tirar cargos com 1 clique.",
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Cargos")

    elif opcao == "customizacao":
        embed_resposta = discord.Embed(
            title="👑  CUSTOMIZAÇÃO: PERFIL GLOBAL DO BOT",
            description="Comandos exclusivos para os Owners do bot alterarem avatar, banner, nome e lista de Owners.\n──────────────────────────────────────────────",
            color=Cores.AVISO,
        )
        embed_resposta.add_field(name="🖼️  Avatar", value="`/avatar_bot` *(envie link ou anexe arquivo direto)*", inline=False)
        embed_resposta.add_field(name="🎨  Banner", value="`/banner_bot` *(envie link ou anexe arquivo direto)*", inline=False)
        embed_resposta.add_field(name="📛  Nome do Bot", value="`/nome_bot novo_nome:...`", inline=False)
        embed_resposta.add_field(name="👑  Lista de Owners", value="`/bot_owner` *(gerenciar quem pode editar o perfil do bot)*", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Dono / Owner do Bot")

    elif opcao == "vip":
        embed_resposta = discord.Embed(
            title="💎  VANTAGENS: SISTEMA VIP",
            description="Painel interativo e benefícios exclusivos para membros VIP.\n──────────────────────────────────────────────",
            color=discord.Color.from_str("#00E5FF"),
        )
        embed_resposta.add_field(
            name="👑  Painel do Membro VIP",
            value=(
                "```fix\n/vip\n```"
                "• **Configurar Cargo & Ícone:** Nome, cor hex e emoji badge do servidor\n"
                "• **Criar & Gerenciar Call:** Crie sua call na categoria do plano, tranque, oculte, convide ou expulse\n"
                "• **Amigos & Cargo Especial:** Compartilhe seu cargo pessoal ou dê cargos especiais (ex: `@First Lady`)\n"
                "• `/vip_clear` — Limpa mensagens recentes (para planos VIP autorizados)"
            ),
            inline=False,
        )
        embed_resposta.add_field(
            name="🛡️  Comandos da Staff (VIP)",
            value="• `/setvip membro:@Membro`\n• `/removervip membro:@Membro`\n• `/painelvip`",
            inline=False,
        )
        embed_resposta.set_footer(text="Aproveite seus benefícios VIP!")

    elif opcao == "permissoes":
        embed_resposta = discord.Embed(
            title="🛡️  SEGURANÇA: PERMISSÕES POR CARGOS",
            description="Configure quais cargos da sua equipe podem executar cada módulo.\n──────────────────────────────────────────────",
            color=Cores.PADRAO,
        )
        embed_resposta.add_field(name="📋  Painel Interativo", value="```fix\n/staff\n```", inline=False)
        embed_resposta.add_field(
            name="⚡  Atalhos Rápidos",
            value="• `/setperm modulo:... cargo:@Cargo`\n• `/remperm modulo:...`",
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Administrador")

    elif opcao == "ia":
        embed_resposta = discord.Embed(
            title="🤖  INTELIGÊNCIA ARTIFICIAL (GEMINI)",
            description="Converse com o bot naturalmente com respostas curtas e diretas!\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(
            name="💬  Conversar com a IA",
            value="```fix\n/ia pergunta:Sua dúvida aqui\n```• Ou mencione `@Cypher` no chat!",
            inline=False,
        )
        embed_resposta.add_field(
            name="🎭  Personalidade & Memória",
            value="• `/personagem` — Escolha ou crie uma personalidade\n• `/setcanalia` — Configura canal exclusivo\n• `/limparconversa` — Limpa a memória do canal",
            inline=False,
        )
        embed_resposta.set_footer(text="Powered by Google Gemini")

    elif opcao == "warns":
        embed_resposta = discord.Embed(
            title="⚠️  SISTEMA DE ADVERTÊNCIAS (WARNS)",
            description="Gerencie advertências e histórico disciplinar de membros.\n──────────────────────────────────────────────",
            color=Cores.AVISO,
        )
        embed_resposta.add_field(name="📌  Advertir", value="`/warn membro:@Membro motivo:...`", inline=False)
        embed_resposta.add_field(name="📋  Consultar", value="`/warns membro:@Membro`", inline=False)
        embed_resposta.add_field(name="🗑️  Remover / Limpar", value="• `/unwarn membro:@Membro indice:...`\n• `/limpar_warns membro:@Membro`", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Cargo de Advertências ou Staff")

    elif opcao == "canais":
        embed_resposta = discord.Embed(
            title="🔒  GESTÃO & CONTROLE DE CANAIS",
            description="Comandos rápidos para controle de fluxo e segurança.\n──────────────────────────────────────────────",
            color=Cores.PADRAO,
        )
        embed_resposta.add_field(name="🔒  Trancar", value="`/lock canal:#chat motivo:...`", inline=False)
        embed_resposta.add_field(name="🔓  Destrancar", value="`/unlock canal:#chat`", inline=False)
        embed_resposta.add_field(name="⏱️  Modo Lento", value="`/slowmode segundos:5 canal:#chat`", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Gestão de Canais ou Staff")

    elif opcao == "tickets":
        embed_resposta = discord.Embed(
            title="🎟️  CENTRAL DE SUPORTE V2 & FEEDBACK",
            description="Painel visual configurável (Components V2), categorias com formulário Modal e avaliação pós-atendimento.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Personalizar",
            value=(
                "```fix\n/suporte_configurar\n```"
                "• Edite **título, textos, cor, banner**, **categorias** do menu, **canal de logs**, **canal de feedbacks** e **cargo de suporte**."
            ),
            inline=False,
        )
        embed_resposta.add_field(
            name="📩  Publicar Painel & Recursos",
            value=(
                "• `/suporte_painel` ou `/painelticket` — Envia o painel V2 configurado\n"
                "• **No atendimento:** Assumir (`🙋`), Add Membro (`👥`), Transcript (`📝`) e Encerrar (`🔒`)\n"
                "• **Ao encerrar:** Envia avaliação por estrelas (`1–5 ⭐`) + comentário direto pro canal de feedbacks!"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor, Tickets ou Staff")

    elif opcao == "welcome":
        embed_resposta = discord.Embed(
            title="👋  BOAS-VINDAS & AUTO-ROLE",
            description="Recepcione novos membros e defina cargo automático.\n──────────────────────────────────────────────",
            color=Cores.SUCESSO,
        )
        embed_resposta.add_field(name="👋  Boas-Vindas", value="`/setwelcome canal:#boas-vindas`", inline=False)
        embed_resposta.add_field(name="🏷️  Auto-Role", value="`/setautorole cargo:@Membro` *(vazio para desativar)*", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Boas-Vindas ou Staff")

    elif opcao == "logs":
        embed_resposta = discord.Embed(
            title="📋  AUDITORIA, LOGS & PLANTÃO DA STAFF",
            description="Monitore eventos e ações administrativas em 12 canais organizados.\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(name="🏗️  Criar Estrutura de Logs", value="`/criar_logs` — Cria a categoria de moderação e os 12 canais de log já configurados", inline=False)
        embed_resposta.add_field(name="📋  Canal Manual", value="`/setlogs canal:#logs tipo:...`", inline=False)
        embed_resposta.add_field(name="⚙️  Filtrar Eventos Automáticos", value="`/logs_config` — Liga/desliga logs de membros, canais, cargos, bans/mutes, voz e msgs", inline=False)
        embed_resposta.add_field(name="🩺  Plantão da Staff", value="`/plantao` — Inicia/encerra turno com registro e ranking em `#logs-plantão`", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Logs, Gerenciar Servidor ou Staff")

    elif opcao == "info":
        embed_resposta = discord.Embed(
            title="👤  INFORMAÇÕES DE USUÁRIO & SERVIDOR",
            description="Consulte perfis completos, badges, booster e estatísticas.\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(name="👤  Perfil & Badges", value="`/userinfo` *(por menção ou `id_usuario`)*", inline=False)
        embed_resposta.add_field(name="🏰  Servidor", value="`/serverinfo`", inline=False)
        embed_resposta.add_field(name="🖼️  Avatar & Banner", value="`/avatar`  |  `/userbanner`", inline=False)
        embed_resposta.set_footer(text="Comandos públicos disponíveis para todos os membros")

    elif opcao == "sorteios":
        embed_resposta = discord.Embed(
            title="🎉  SORTEIOS INTERATIVOS",
            description="Crie sorteios com botão de participação e término automático.\n──────────────────────────────────────────────",
            color=Cores.VIP,
        )
        embed_resposta.add_field(name="🎁  Criar Sorteio", value="`/sorteio premio:... duracao:1h vencedores:1`", inline=False)
        embed_resposta.add_field(name="🔁  Refazer / Encerrar", value="• `/sorteio_reroll id_mensagem:...`\n• `/sorteio_encerrar id_mensagem:...`", inline=False)
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Staff")

    elif opcao == "j2c":
        embed_resposta = discord.Embed(
            title="🎧  SALAS TEMPORÁRIAS (JOIN TO CREATE)",
            description="Cria calls privadas automaticamente quando um membro entra no canal criador.\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(name="⚙️  Configurar (Staff)", value="`/j2c_configurar` *(cria ou vincula o canal criador)*", inline=False)
        embed_resposta.add_field(name="🎛️  Gerenciar Sua Call", value="`/call` — Trancar, renomear, limitar vagas e expulsar", inline=False)
        embed_resposta.set_footer(text="As salas vazias são apagadas automaticamente")

    elif opcao == "utilidades":
        embed_resposta = discord.Embed(
            title="📊  ENQUETES, ANÚNCIOS & LEMBRETES",
            description="Ferramentas interativas para engajar e organizar sua comunidade.\n──────────────────────────────────────────────",
            color=Cores.SUCESSO,
        )
        embed_resposta.add_field(name="📊  Enquete ao Vivo", value="`/enquete pergunta:... opcoes:\"Opção 1 | Opção 2\"`", inline=False)
        embed_resposta.add_field(name="📢  Anúncio Estilizado (Staff)", value="`/anuncio canal:#anuncios` *(abre formulário Modal)*", inline=False)
        embed_resposta.add_field(name="⏰  Lembrete Pessoal", value="`/lembrete tempo:30m mensagem:...`", inline=False)
        embed_resposta.set_footer(text="Fácil, rápido e persistente")

    elif opcao == "admin":
        embed_resposta = discord.Embed(
            title="⚡  ADMINISTRAÇÃO AVANÇADA DO SERVIDOR",
            description="Ferramentas de alto controle para Administradores e Staff.\n──────────────────────────────────────────────",
            color=Cores.ERRO,
        )
        embed_resposta.add_field(
            name="🔨  Punições & Limpeza Total",
            value=(
                "• `/nuke` — Clona e recria um canal zerando o histórico\n"
                "• `/ban_id` — Bane um usuário pelo ID mesmo fora do servidor\n"
                "• `/softban` — Remove e apaga mensagens recentes (1–7 dias)"
            ),
            inline=False,
        )
        embed_resposta.add_field(
            name="🚨  Lockdown & Gestão em Massa",
            value=(
                "• `/lockserver` / `/unlockserver` — Tranca ou restaura todos os canais\n"
                "• `/cargo_todos` — Adiciona ou remove cargo para todos (humanos/bots)\n"
                "• `/mover_call` / `/desconectar_call` — Move ou desconecta membros de calls\n"
                "• `/say` — Envia mensagem oficial como o bot"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Administrador ou Staff Autorizado")

    elif opcao == "antiraid":
        embed_resposta = discord.Embed(
            title="🛡️  SISTEMA ANTI-RAID & ANTI-NUKE",
            description="Defesa automática contra ataques, bots não autorizados e exclusões em massa.\n──────────────────────────────────────────────",
            color=Cores.INFO,
        )
        embed_resposta.add_field(
            name="⚙️  Painel de Segurança",
            value=(
                "```fix\n/antiraid\n```"
                "• 🤖 **Anti-Bot:** Expulsa bots adicionados sem autorização do Dono\n"
                "• ☢️ **Anti-Nuke:** Remove cargos de quem deletar vários canais/cargos\n"
                "• 🚨 **Anti-Mass Join:** Alerta sobre flood de entradas\n"
                "• 📅 **Idade Mínima:** Bloqueia contas recém-criadas"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Administrador")

    elif opcao == "insta":
        embed_resposta = discord.Embed(
            title="📸  INSTAGRAM DO SERVIDOR",
            description="Feed visual estilo Instagram dentro do Discord com curtidas, comentários e remoção.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="📷  Publicar & Configurar",
            value=(
                "```fix\n/insta [foto] [link] [legenda] [arroba]\n```\n"
                "• **Publicar foto:** Envie em anexo ou cole um link de imagem/vídeo\n"
                "• **Interações ao vivo:** Botões de curtir (`🩷`), ver curtidas, comentar (`💬`) e apagar (`🗑️`)\n"
                "• `/insta_configurar` — Define o canal fixo e o título do feed (ex: `Instagram CDL`)"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="/insta aberto a todos • /insta_configurar requer Gerenciar Servidor")

    elif opcao == "verificacao":
        embed_resposta = discord.Embed(
            title="☑️  SISTEMA DE VERIFICAÇÃO V2",
            description="Painel configurável para verificação com escolha de verificador e sigilo total.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/verificacao_configurar\n```\n"
                "• Defina **verificadores**, **cargo verificado**, **banner**, **textos**, **cor** e **logs** sigilosos\n"
                "• `/verificacao_painel` — Publica o painel V2 com o menu de verificadores\n"
                "• No canal privado: botões de **Aprovar (`✅`)**, **Recusar (`❌`)**, **Trocar Verificador (`🔄`)** e **Cancelar (`🔒`)**"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "migracao":
        embed_resposta = discord.Embed(
            title="✈️  SISTEMA DE MIGRAÇÃO DE EQUIPE V2",
            description="Painel configurável para receber e analisar pedidos de migração de staff.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/migracao_configurar\n```\n"
                "• Edite **título, texto, banner, botão, rodapé, cargos** e **canal de logs**\n"
                "• `/migracao_painel` — Publica o painel V2 com botão `Abrir Ticket` + formulário Modal\n"
                "• **No canal privado:** botões de **Assumir (`🙋`)**, **Aprovar (`✅`)**, **Recusar (`❌`)**, **Transcript (`📝`)** e **Fechar (`🔒`)**"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "seja_staff":
        embed_resposta = discord.Embed(
            title="🛡️  SISTEMA SEJA STAFF V2",
            description="Recrutamento configurável com áreas disponíveis em badges, formulário e avaliação privada.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/sejastaff_configurar\n```\n"
                "• Personalize **título, textos, áreas (`Registro | Mov. Call | Eventos | Design`), banner, botão, rodapé** e **cargos**\n"
                "• `/sejastaff_painel` — Envia o painel V2 com botão `Abrir Ticket` + formulário Modal\n"
                "• **No canal privado:** **Assumir (`🙋`)**, **Aprovar (`✅`)**, **Recusar (`❌`)**, **Transcript (`📝`)** e **Fechar (`🔒`)**"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "notificacoes":
        embed_resposta = discord.Embed(
            title="🔔  SISTEMA DE NOTIFICAÇÕES V2",
            description="Painel configurável para membros ativarem ou desativarem o cargo de notificações com 1 clique.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/notificacoes_configurar\n```\n"
                "• Configure **título, texto, banner, botão, rodapé**, **cargo @Notificações** (ou crie com 1 clique) e **logs**\n"
                "• `/notificacoes_painel` — Publica o painel V2 onde os membros clicam em `Ativar notificações` para pegar/remover o cargo"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "influencer":
        embed_resposta = discord.Embed(
            title="👑  SISTEMA SEJA INFLUENCER V2",
            description="Painel configurável com requisitos, benefícios, banner, contato e candidatura opcional.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/influencer_configurar\n```\n"
                "• Personalize **requisitos, benefícios, banner, cor, contato (@responsável)** e o **botão de candidatura (ON/OFF)**\n"
                "• `/influencer_painel` — Publica o painel visual V2 no canal escolhido"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "booster":
        embed_resposta = discord.Embed(
            title="💎  SISTEMA SEJA BOOSTER V2",
            description="Painel configurável de vantagens para Boosters, avisos automáticos e cargo extra/personalizado.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar & Publicar",
            value=(
                "```fix\n/booster_configurar\n```\n"
                "• Personalize **título, banner, vantagens, cor, avisos de boost**, **cargo extra automático** e **cargo personalizado**\n"
                "• `/booster_painel` — Publica o painel visual V2 de vantagens Booster"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de Staff")

    elif opcao == "vip_loja":
        embed_resposta = discord.Embed(
            title="🛒  LOJA VIP CONFIGURÁVEL V2",
            description="Vitrine multi-planos totalmente configurável com entrega automática de cargos e PIX.\n──────────────────────────────────────────────",
            color=0xFF00D4,
        )
        embed_resposta.add_field(
            name="⚙️  Configurar Planos, Cupons & Vitrine",
            value=(
                "```fix\n/viploja_configurar\n```\n"
                "• Personalize **planos VIP** (cargo, cargos extras, cargo p/ amigos, categoria da call, `/vip_clear`, preço, dias e cor)\n"
                "• **🎟️ Aba de Cupons:** crie cupons `%` ou `R$`, com limite de usos, validade, mínimo e plano específico\n"
                "• `/viploja_banner` e `/viploja_painel` — Banners por plano e vitrine com **PIX Copia e Cola + QR Code**"
            ),
            inline=False,
        )
        embed_resposta.set_footer(text="Permissão necessária: Gerenciar Servidor ou Cargo de VIP")

    if embed_resposta and interaction.guild and interaction.guild.icon:
        embed_resposta.set_thumbnail(url=interaction.guild.icon.url)
    return embed_resposta


class _MenuCategoriaBase(discord.ui.Select):
    async def callback(self, interaction: discord.Interaction):
        embed = _construir_embed_categoria(self.values[0], interaction)
        if embed:
            await interaction.response.edit_message(embed=embed)


class MenuPainelAdmin(_MenuCategoriaBase):
    def __init__(self):
        opcoes = [
            discord.SelectOption(label="Página Inicial", description="Retorna à visão geral do painel", emoji="🏡", value="inicio"),
            discord.SelectOption(label="Banimento (/ban, /unban)", description="Comandos para banir e desbanir membros", emoji="🔨", value="ban"),
            discord.SelectOption(label="Expulsão (/kick)", description="Comando para expulsar membros do servidor", emoji="👢", value="kick"),
            discord.SelectOption(label="Silenciamento (/mute, /unmute)", description="Timeout oficial do Discord para silenciar", emoji="🔇", value="mute"),
            discord.SelectOption(label="Limpeza de Chat (/clear)", description="Comandos de remoção de mensagens em massa", emoji="🧹", value="purge"),
            discord.SelectOption(label="Advertências (/warn, /warns)", description="Aplicar, listar e remover advertências", emoji="⚠️", value="warns"),
            discord.SelectOption(label="Gestão de Canais (/lock, /unlock)", description="Trancar canais e definir modo lento", emoji="🔒", value="canais"),
            discord.SelectOption(label="Gestão de Cargos (/cargos, /setcargo)", description="Criar e atribuir cargos interativamente", emoji="🏷️", value="cargos"),
            discord.SelectOption(label="Permissões por Cargos (/staff)", description="Configurar cargos para cada comando/módulo", emoji="🛡️", value="permissoes"),
            discord.SelectOption(label="Anti-Raid & Anti-Nuke (/antiraid)", description="Proteção contra raids, bots e exclusões em massa", emoji="☢️", value="antiraid"),
            discord.SelectOption(label="Administração Avançada (/nuke, /lockserver)", description="Nuke, hackban, softban, cargo em massa e calls", emoji="⚡", value="admin"),
            discord.SelectOption(label="Auditoria, Logs & Plantão (/criar_logs)", description="Cria os 12 canais de log, filtros e /plantao", emoji="📋", value="logs"),
            discord.SelectOption(label="Aparência do Bot (Owner)", description="Avatar, banner, nome e /bot_owner (Apenas Owners)", emoji="👑", value="customizacao"),
        ]
        super().__init__(
            placeholder="🛡️ Moderação, Administração & Segurança...",
            min_values=1,
            max_values=1,
            options=opcoes,
            custom_id="select_painel_ajuda",
            row=0,
        )


class MenuPainelComunidade(_MenuCategoriaBase):
    def __init__(self):
        opcoes = [
            discord.SelectOption(label="Página Inicial", description="Retorna à visão geral do painel", emoji="🏡", value="inicio"),
            discord.SelectOption(label="Suporte & Tickets V2 (/suporte_configurar)", description="Painel configurável, formulário por categoria e feedback final", emoji="🎟️", value="tickets"),
            discord.SelectOption(label="Verificação V2 (/verificacao_configurar)", description="Escolha de verificador, canal sigiloso e cargo verificado", emoji="☑️", value="verificacao"),
            discord.SelectOption(label="Migração de Equipe (/migracao_configurar)", description="Painel e formulário para recrutamento/migração de staff", emoji="✈️", value="migracao"),
            discord.SelectOption(label="Seja Staff (/sejastaff_configurar)", description="Painel de recrutamento com áreas, formulário e aprovação", emoji="🛡️", value="seja_staff"),
            discord.SelectOption(label="Notificações (/notificacoes_configurar)", description="Botão toggle para ganhar ou remover cargo de notificações", emoji="🔔", value="notificacoes"),
            discord.SelectOption(label="Seja Influencer (/influencer_configurar)", description="Requisitos, benefícios, banner, contato e candidatura opcional", emoji="👑", value="influencer"),
            discord.SelectOption(label="Seja Booster (/booster_configurar)", description="Banner, vantagens, avisos de boost e cargo extra/custom", emoji="💎", value="booster"),
            discord.SelectOption(label="Loja VIP V2 (/viploja_configurar)", description="Planos configuráveis, banners, PIX e entrega automática de VIP", emoji="🛒", value="vip_loja"),
            discord.SelectOption(label="Instagram do Servidor (/insta)", description="Feed estilo Instagram com fotos, curtidas e comentários", emoji="📸", value="insta"),
            discord.SelectOption(label="Sistema VIP (/vip)", description="Painel exclusivo e vantagens VIP", emoji="💎", value="vip"),
            discord.SelectOption(label="Inteligência Artificial (/ia)", description="Conversar com a IA com respostas curtas", emoji="🤖", value="ia"),
            discord.SelectOption(label="Sorteios (/sorteio)", description="Criar sorteios com botão e término automático", emoji="🎉", value="sorteios"),
            discord.SelectOption(label="Salas Temporárias J2C (/call)", description="Calls automáticas ao entrar no canal criador", emoji="🎧", value="j2c"),
            discord.SelectOption(label="Boas-Vindas & Auto-Role", description="Canal de entrada e cargo automático", emoji="👋", value="welcome"),
            discord.SelectOption(label="Informações & Perfil (/userinfo)", description="Consultar userinfo, serverinfo, avatar e banner", emoji="👤", value="info"),
            discord.SelectOption(label="Enquetes, Anúncios & Lembretes", description="Criar enquetes ao vivo, anúncios e lembretes", emoji="📊", value="utilidades"),
        ]
        super().__init__(
            placeholder="✨ Painéis V2, Comunidade, VIP & Utilidades...",
            min_values=1,
            max_values=1,
            options=opcoes,
            custom_id="select_painel_comunidade",
            row=1,
        )


class PainelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(MenuPainelAdmin())
        self.add_item(MenuPainelComunidade())


class Painel(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(PainelView())

    @app_commands.command(
        name="ajuda",
        description="Abre a central interativa de ajuda e comandos do servidor.",
    )
    @app_commands.guild_only()
    async def ajuda(self, interaction: discord.Interaction):
        embed = _criar_embed_inicio(interaction)
        await responder_interacao(interaction, embed=embed, view=PainelView(), ephemeral=True)

    @app_commands.command(
        name="cores",
        description="Exibe a paleta atual de cores configurada para os embeds.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def cores(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="🎨  PALETA DE CORES DOS EMBEDS",
            description=(
                "Aqui estão as cores atualmente configuradas no arquivo `.env` para cada tipo de mensagem:\n"
                "──────────────────────────────────────────────"
            ),
            color=Cores.PADRAO,
        )
        embed.add_field(name="✅ Sucesso", value=f"`{str(Cores.SUCESSO)}`", inline=True)
        embed.add_field(name="❌ Erro", value=f"`{str(Cores.ERRO)}`", inline=True)
        embed.add_field(name="⚠️ Aviso", value=f"`{str(Cores.AVISO)}`", inline=True)
        embed.add_field(name="ℹ️ Informações", value=f"`{str(Cores.INFO)}`", inline=True)
        embed.add_field(name="🔨 Moderação", value=f"`{str(Cores.MODERACAO)}`", inline=True)
        embed.add_field(name="💠 Padrão", value=f"`{str(Cores.PADRAO)}`", inline=True)
        embed.add_field(
            name="💎 Cores dos Planos VIP",
            value=(
                f"• 🥈 Prata: `{str(VIP_CORES['prata'])}`\n"
                f"• 🥇 Gold: `{str(VIP_CORES['gold'])}`\n"
                f"• 💎 Diamante: `{str(VIP_CORES['diamante'])}`"
            ),
            inline=False,
        )
        embed.set_footer(text="Para alterar qualquer cor, edite as variáveis COR_EMBED_* no arquivo .env!")
        await responder_interacao(interaction, embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Painel(bot))
