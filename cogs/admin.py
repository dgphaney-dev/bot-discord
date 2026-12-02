import asyncio
import json
from pathlib import Path
from typing import Literal, Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, TEMPO_DELETE_SUCESSO
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_LOCKDOWN = Path(__file__).resolve().parent.parent / "data" / "lockdown.json"


def _carregar_lockdown() -> dict:
    if not ARQUIVO_LOCKDOWN.exists():
        return {}
    try:
        with open(ARQUIVO_LOCKDOWN, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _salvar_lockdown(dados: dict):
    ARQUIVO_LOCKDOWN.parent.mkdir(parents=True, exist_ok=True)
    temp = ARQUIVO_LOCKDOWN.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)
    temp.replace(ARQUIVO_LOCKDOWN)


class ViewConfirmarNuke(discord.ui.View):
    def __init__(self, cog, autor_id: int, canal: discord.TextChannel, motivo: str):
        super().__init__(timeout=30)
        self.cog = cog
        self.autor_id = autor_id
        self.canal = canal
        self.motivo = motivo

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message("❌ Apenas quem executou `/nuke` pode confirmar.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmar Nuke", emoji="☢️", style=discord.ButtonStyle.danger)
    async def confirmar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        canal_antigo = self.canal
        guild = interaction.guild
        posicao = canal_antigo.position

        try:
            novo_canal = await canal_antigo.clone(reason=f"Nuke executado por {interaction.user.name}: {self.motivo}")
            await novo_canal.edit(position=posicao)
            await canal_antigo.delete(reason=f"Nuke executado por {interaction.user.name}: {self.motivo}")
        except discord.Forbidden:
            await interaction.followup.send("❌ O bot não tem permissão `Gerenciar Canais` para recriar/excluir este canal.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                f"❌ Não foi possível excluir o canal original (pode ser canal obrigatório de Comunidade/Regras): `{e}`",
                ephemeral=True,
            )
            return

        embed_novo = discord.Embed(
            title="☢️  CANAL RECRIADO (NUKE)",
            description=(
                f"> Este canal foi completamente limpo e recriado por {interaction.user.mention}.\n\n"
                f"• **Motivo:** `{self.motivo}`\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.AVISO,
        )
        embed_novo.set_footer(text=f"Executado por {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
        embed_novo.timestamp = discord.utils.utcnow()
        await novo_canal.send(embed=embed_novo)

        await self.cog._log(
            guild,
            "☢️ Canal Recriado (Nuke)",
            f"O canal **#{canal_antigo.name}** foi recriado como {novo_canal.mention} por {interaction.user.mention}.\n**Motivo:** {self.motivo}",
            Cores.AVISO,
        )

    @discord.ui.button(label="Cancelar", emoji="✖️", style=discord.ButtonStyle.secondary)
    async def cancelar(self, interaction: discord.Interaction, button: discord.ui.Button):
        for c in self.children:
            c.disabled = True
        await interaction.response.edit_message(content="❎ Nuke cancelado.", embed=None, view=self)


class Admin(commands.Cog):
    """Comandos avançados de administração e gestão do servidor."""

    def __init__(self, bot):
        self.bot = bot

    async def _log(
        self,
        guild: discord.Guild,
        titulo: str,
        descricao: str,
        cor: discord.Color,
        categoria: Optional[str] = None,
        alvo_recente: Optional[tuple[str, int]] = None,
    ):
        cog_logs = self.bot.get_cog("Logs")
        if cog_logs:
            if alvo_recente and hasattr(cog_logs, "marcar_acao_recente"):
                cog_logs.marcar_acao_recente(alvo_recente[0], guild.id, alvo_recente[1])
            embed = discord.Embed(title=titulo, description=descricao, color=cor)
            embed.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(guild, embed, categoria=categoria)

    # ========================================================
    # /nuke (Recriar canal zerando histórico)
    # ========================================================
    @app_commands.command(
        name="nuke",
        description="Clona e recria um canal de texto para limpar 100% do histórico."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        canal="Canal de texto que será recriado (padrão: atual)",
        motivo="Motivo do nuke"
    )
    async def nuke(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
        motivo: str = "Limpeza total de canal",
    ):
        if not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Apenas Administradores ou Staff Geral podem usar `/nuke`.", ephemeral=True)
            return

        canal_alvo = canal or interaction.channel
        if not isinstance(canal_alvo, discord.TextChannel):
            await responder_interacao(interaction, "❌ Este comando funciona apenas em canais de texto.", ephemeral=True)
            return

        embed = discord.Embed(
            title="⚠️  CONFIRMAR NUKE DE CANAL",
            description=(
                f"Você está prestes a **clonar e apagar permanentemente** o canal {canal_alvo.mention}.\n\n"
                "• Todas as mensagens antigas e webhooks deste canal serão perdidos.\n"
                "• Permissões, tópico e posição serão preservados.\n\n"
                "Deseja realmente continuar?"
            ),
            color=Cores.ERRO,
        )
        view = ViewConfirmarNuke(self, interaction.user.id, canal_alvo, motivo)
        await responder_interacao(interaction, embed=embed, view=view, ephemeral=True)

    # ========================================================
    # /ban_id (Hackban por ID mesmo fora do servidor)
    # ========================================================
    @app_commands.command(
        name="ban_id",
        description="Bane qualquer usuário pelo ID, mesmo que não esteja no servidor."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        id_usuario="ID numérico do usuário (Snowflake)",
        motivo="Motivo do banimento"
    )
    async def ban_id(self, interaction: discord.Interaction, id_usuario: str, motivo: str = "Banimento preventivo por ID"):
        if not interaction.user.guild_permissions.ban_members and not tem_permissao_acao(interaction, "ban"):
            await responder_interacao(interaction, "❌ Você precisa de permissão `Banir Membros` ou cargo autorizado.", ephemeral=True)
            return

        limpo = id_usuario.strip().replace("<@", "").replace(">", "").replace("!", "")
        if not limpo.isdigit():
            await responder_interacao(interaction, "❌ Informe um ID numérico válido do Discord.", ephemeral=True)
            return

        uid = int(limpo)
        if uid == interaction.user.id or uid == self.bot.user.id:
            await responder_interacao(interaction, "❌ Você não pode banir a si mesmo ou ao bot.", ephemeral=True)
            return

        membro = interaction.guild.get_member(uid)
        if membro:
            if membro.guild_permissions.administrator or (interaction.user != interaction.guild.owner and membro.top_role >= interaction.user.top_role):
                await responder_interacao(interaction, "❌ Você não tem hierarquia para banir este membro.", ephemeral=True)
                return
            if membro.top_role >= interaction.guild.me.top_role:
                await responder_interacao(interaction, "❌ O cargo deste membro é superior ou igual ao do bot.", ephemeral=True)
                return

        await interaction.response.defer()

        try:
            usuario = await self.bot.fetch_user(uid)
        except discord.NotFound:
            await responder_interacao(interaction, "❌ Nenhum usuário encontrado no Discord com esse ID.", ephemeral=True)
            return
        except Exception as e:
            await responder_interacao(interaction, f"❌ Erro ao buscar usuário: `{e}`", ephemeral=True)
            return

        try:
            await interaction.guild.ban(
                discord.Object(id=uid),
                reason=f"Hackban por {interaction.user.name}: {motivo}",
                delete_message_seconds=86400,
            )
            embed = discord.Embed(
                title="🔨  USUÁRIO BANIDO POR ID",
                description=(
                    f"> O usuário **{usuario.name}** (`{uid}`) foi banido permanentemente do servidor.\n\n"
                    f"• 🛡️ **Moderador:** {interaction.user.mention}\n"
                    f"• 📋 **Motivo:** `{motivo}`\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.ERRO,
            )
            embed.set_thumbnail(url=usuario.display_avatar.url)
            embed.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._log(
                interaction.guild,
                "🔨 Banimento por ID (Hackban)",
                f"**{usuario.name}** (`{uid}`) foi banido por {interaction.user.mention}.\n**Motivo:** {motivo}",
                Cores.ERRO,
                categoria="banimentos",
                alvo_recente=("ban", uid),
            )
        except discord.Forbidden:
            await responder_interacao(interaction, "❌ O bot não possui permissão para banir este usuário.", ephemeral=True)
        except Exception as e:
            await responder_interacao(interaction, f"❌ Falha ao banir por ID: `{e}`", ephemeral=True)

    # ========================================================
    # /softban (Apagar spam de um membro removendo mensagens)
    # ========================================================
    @app_commands.command(
        name="softban",
        description="Bane e desbane em seguida para apagar todas as mensagens recentes do membro."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        membro="Membro que será expulso com limpeza de mensagens",
        dias="Quantidade de dias de mensagens a apagar (1 a 7)",
        motivo="Motivo do softban"
    )
    async def softban(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        dias: app_commands.Range[int, 1, 7] = 3,
        motivo: str = "Limpeza de spam (Softban)",
    ):
        if not interaction.user.guild_permissions.ban_members and not tem_permissao_acao(interaction, "ban"):
            await responder_interacao(interaction, "❌ Sem permissão para executar softban.", ephemeral=True)
            return

        if membro == interaction.user or membro == self.bot.user or membro.guild_permissions.administrator:
            await responder_interacao(interaction, "❌ Não é possível aplicar softban neste usuário.", ephemeral=True)
            return

        if interaction.user != interaction.guild.owner and membro.top_role >= interaction.user.top_role:
            await responder_interacao(interaction, "❌ Hierarquia insuficiente em relação ao membro.", ephemeral=True)
            return

        if membro.top_role >= interaction.guild.me.top_role:
            await responder_interacao(interaction, "❌ O cargo do membro é maior ou igual ao do bot.", ephemeral=True)
            return

        await interaction.response.defer()

        try:
            await membro.ban(
                reason=f"Softban por {interaction.user.name}: {motivo}",
                delete_message_seconds=dias * 86400,
            )
            await interaction.guild.unban(
                discord.Object(id=membro.id),
                reason=f"Softban finalizado por {interaction.user.name}",
            )

            embed = discord.Embed(
                title="🧹  SOFTBAN APLICADO",
                description=(
                    f"> {membro.mention} foi removido e teve suas mensagens dos últimos **{dias} dia(s)** apagadas.\n\n"
                    f"• 🛡️ **Moderador:** {interaction.user.mention}\n"
                    f"• 📋 **Motivo:** `{motivo}`\n"
                    "*(O usuário não permaneceu banido e pode retornar via novo convite.)*"
                ),
                color=Cores.AVISO,
            )
            embed.set_thumbnail(url=membro.display_avatar.url)
            await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._log(
                interaction.guild,
                "🧹 Softban Executado",
                f"{membro.mention} (`{membro.id}`) sofreu softban ({dias}d de msgs apagadas) por {interaction.user.mention}.\n**Motivo:** {motivo}",
                Cores.AVISO,
                categoria="banimentos",
                alvo_recente=("ban", membro.id),
            )
        except discord.Forbidden:
            await responder_interacao(interaction, "❌ O bot não tem permissão para banir/desbanir este membro.", ephemeral=True)
        except Exception as e:
            await responder_interacao(interaction, f"❌ Erro no softban: `{e}`", ephemeral=True)

    # ========================================================
    # /lockserver e /unlockserver (Lockdown de Emergência)
    # ========================================================
    @app_commands.command(
        name="lockserver",
        description="EMERGÊNCIA: Tranca todos os canais de texto públicos do servidor."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(motivo="Motivo do lockdown geral")
    async def lockserver(self, interaction: discord.Interaction, motivo: str = "Modo Lockdown de Emergência"):
        if not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Apenas Administradores ou Staff Geral podem ativar o lockdown.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        dados = _carregar_lockdown()
        gid = str(guild.id)

        if gid in dados and dados[gid]:
            await responder_interacao(interaction, "⚠️ O servidor já está em modo Lockdown! Use `/unlockserver` para restaurar.", ephemeral=True)
            return

        canais_trancados = []
        default_role = guild.default_role

        for canal in guild.text_channels:
            overwrite = canal.overwrites_for(default_role)
            if overwrite.send_messages is not False:
                estado_anterior = overwrite.send_messages  # True ou None
                overwrite.send_messages = False
                try:
                    await canal.set_permissions(default_role, overwrite=overwrite, reason=f"Lockdown por {interaction.user.name}: {motivo}")
                    canais_trancados.append({"id": canal.id, "anterior": estado_anterior})
                    await asyncio.sleep(0.15)
                except discord.Forbidden:
                    pass

        dados[gid] = canais_trancados
        _salvar_lockdown(dados)

        embed = discord.Embed(
            title="🚨  LOCKDOWN ATIVADO NO SERVIDOR",
            description=(
                f"Foram trancados **{len(canais_trancados)} canais de texto** por {interaction.user.mention}.\n\n"
                f"• **Motivo:** `{motivo}`\n"
                "• Use `/unlockserver` quando a situação estiver controlada para restaurar exatamente como era antes."
            ),
            color=Cores.ERRO,
        )
        await responder_interacao(interaction, embed=embed, ephemeral=True)

        await self._log(
            guild,
            "🚨 Lockdown Ativado",
            f"{interaction.user.mention} trancou **{len(canais_trancados)} canais** do servidor.\n**Motivo:** {motivo}",
            Cores.ERRO,
            categoria="operacoes",
        )

    @app_commands.command(
        name="unlockserver",
        description="Desativa o lockdown e restaura as permissões originais dos canais."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    async def unlockserver(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Apenas Administradores ou Staff Geral podem desativar o lockdown.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        dados = _carregar_lockdown()
        gid = str(guild.id)
        lista = dados.pop(gid, [])

        if not lista:
            await responder_interacao(interaction, "ℹ️ Não há lockdown ativo registrado neste servidor.", ephemeral=True)
            return

        restaurados = 0
        default_role = guild.default_role

        for item in lista:
            canal = guild.get_channel(item["id"])
            if isinstance(canal, discord.TextChannel):
                overwrite = canal.overwrites_for(default_role)
                overwrite.send_messages = item.get("anterior")
                try:
                    await canal.set_permissions(default_role, overwrite=overwrite, reason=f"Lockdown encerrado por {interaction.user.name}")
                    restaurados += 1
                    await asyncio.sleep(0.15)
                except discord.Forbidden:
                    pass

        _salvar_lockdown(dados)

        embed = discord.Embed(
            title="🔓  LOCKDOWN ENCERRADO",
            description=f"As permissões originais de **{restaurados} canal(is)** foram restauradas com sucesso!",
            color=Cores.SUCESSO,
        )
        await responder_interacao(interaction, embed=embed, ephemeral=True)

        await self._log(
            guild,
            "🔓 Lockdown Encerrado",
            f"{interaction.user.mention} liberou **{restaurados} canais** restaurando as permissões anteriores.",
            Cores.SUCESSO,
            categoria="operacoes",
        )

    # ========================================================
    # /cargo_todos (Adicionar ou remover cargo em massa)
    # ========================================================
    @app_commands.command(
        name="cargo_todos",
        description="Adiciona ou remove um cargo para todos os membros do servidor."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        acao="Adicionar ou remover o cargo",
        cargo="Cargo a ser aplicado em massa",
        filtro="Aplicar em todos, apenas humanos ou apenas bots"
    )
    async def cargo_todos(
        self,
        interaction: discord.Interaction,
        acao: Literal["adicionar", "remover"],
        cargo: discord.Role,
        filtro: Literal["todos", "humanos", "bots"] = "humanos",
    ):
        if not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "cargos"):
            await responder_interacao(interaction, "❌ Apenas Administradores ou cargo autorizado podem gerenciar cargos em massa.", ephemeral=True)
            return

        if cargo.is_default() or cargo.managed:
            await responder_interacao(interaction, "❌ Não é possível gerenciar `@everyone` ou cargos de integrações/bots.", ephemeral=True)
            return

        if cargo >= interaction.guild.me.top_role:
            await responder_interacao(interaction, "❌ Este cargo é superior ou igual ao meu cargo mais alto.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        alvos = []
        for m in interaction.guild.members:
            if filtro == "humanos" and m.bot:
                continue
            if filtro == "bots" and not m.bot:
                continue
            if acao == "adicionar" and cargo not in m.roles:
                alvos.append(m)
            elif acao == "remover" and cargo in m.roles:
                alvos.append(m)

        if not alvos:
            await responder_interacao(interaction, "ℹ️ Nenhum membro precisou ser alterado com esse filtro.", ephemeral=True)
            return

        await interaction.followup.send(
            f"⏳ Iniciando atualização de cargo para **{len(alvos)} membro(s)** (`{acao}` {cargo.mention})... Isso pode levar alguns instantes.",
            ephemeral=True,
        )

        sucesso = 0
        falhas = 0
        for m in alvos:
            try:
                if acao == "adicionar":
                    await m.add_roles(cargo, reason=f"Cargo em massa por {interaction.user.name}")
                else:
                    await m.remove_roles(cargo, reason=f"Remoção em massa por {interaction.user.name}")
                sucesso += 1
                await asyncio.sleep(0.25)
            except Exception:
                falhas += 1

        embed_fim = discord.Embed(
            title="🏷️  CARGO EM MASSA CONCLUÍDO",
            description=(
                f"• **Ação:** `{acao.upper()}` {cargo.mention}\n"
                f"• **Filtro:** `{filtro}`\n"
                f"• **Alterados com sucesso:** `{sucesso}`\n"
                f"• **Falhas:** `{falhas}`"
            ),
            color=Cores.SUCESSO,
        )
        await interaction.followup.send(embed=embed_fim, ephemeral=True)

        await self._log(
            interaction.guild,
            "🏷️ Cargo em Massa Executado",
            f"{interaction.user.mention} aplicou `{acao}` em {cargo.mention} ({filtro}): **{sucesso}** sucesso(s), **{falhas}** falha(s).",
            Cores.INFO,
            categoria="operacoes",
        )

    # ========================================================
    # /mover_call e /desconectar_call (Gestão de Voz para ADMs)
    # ========================================================
    @app_commands.command(
        name="mover_call",
        description="Move todos os membros de um canal de voz para outro."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(move_members=True)
    @app_commands.describe(
        origem="Canal de voz de origem",
        destino="Canal de voz de destino"
    )
    async def mover_call(
        self,
        interaction: discord.Interaction,
        origem: discord.VoiceChannel,
        destino: discord.VoiceChannel,
    ):
        if not interaction.user.guild_permissions.move_members and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Você precisa de permissão `Mover Membros` ou cargo de Staff.", ephemeral=True)
            return

        if origem.id == destino.id:
            await responder_interacao(interaction, "⚠️ Os canais de origem e destino são os mesmos.", ephemeral=True)
            return

        membros = list(origem.members)
        if not membros:
            await responder_interacao(interaction, f"ℹ️ Não há ninguém conectado em {origem.mention}.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        movidos = 0
        for m in membros:
            try:
                await m.move_to(destino, reason=f"Movido em lote por {interaction.user.name}")
                movidos += 1
            except Exception:
                pass

        await responder_interacao(
            interaction,
            embed=discord.Embed(
                title="🔊  Membros Movidos",
                description=f"**{movidos}/{len(membros)}** membro(s) foram movidos de {origem.mention} para {destino.mention}.",
                color=Cores.SUCESSO,
            ),
            ephemeral=True,
        )
        await self._log(
            interaction.guild,
            "🔊 Movimentação em Call (/mover_call)",
            f"{interaction.user.mention} moveu **{movidos}/{len(membros)}** membro(s) de {origem.mention} para {destino.mention}.",
            Cores.INFO,
            categoria="call",
        )

    @app_commands.command(
        name="desconectar_call",
        description="Desconecta todos os membros de um canal de voz."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(move_members=True)
    @app_commands.describe(canal="Canal de voz que será esvaziado")
    async def desconectar_call(self, interaction: discord.Interaction, canal: discord.VoiceChannel):
        if not interaction.user.guild_permissions.move_members and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Você precisa de permissão `Mover Membros` ou cargo de Staff.", ephemeral=True)
            return

        membros = list(canal.members)
        if not membros:
            await responder_interacao(interaction, f"ℹ️ Não há ninguém conectado em {canal.mention}.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        desconectados = 0
        for m in membros:
            try:
                await m.move_to(None, reason=f"Call esvaziada por {interaction.user.name}")
                desconectados += 1
            except Exception:
                pass

        await responder_interacao(
            interaction,
            embed=discord.Embed(
                title="🔇  Call Esvaziada",
                description=f"**{desconectados}/{len(membros)}** membro(s) foram desconectados de {canal.mention}.",
                color=Cores.AVISO,
            ),
            ephemeral=True,
        )
        await self._log(
            interaction.guild,
            "🔇 Call Esvaziada (/desconectar_call)",
            f"{interaction.user.mention} desconectou **{desconectados}/{len(membros)}** membro(s) de {canal.mention}.",
            Cores.AVISO,
            categoria="call",
        )

    # ========================================================
    # /say (Enviar mensagem oficial pelo bot)
    # ========================================================
    @app_commands.command(
        name="say",
        description="Faz o bot enviar uma mensagem oficial em um canal."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        mensagem="Texto que o bot irá enviar",
        canal="Canal de destino (padrão: atual)"
    )
    async def say(self, interaction: discord.Interaction, mensagem: str, canal: Optional[discord.TextChannel] = None):
        if not interaction.user.guild_permissions.manage_messages and not tem_permissao_acao(interaction, "staff"):
            await responder_interacao(interaction, "❌ Sem permissão para enviar mensagens pelo bot.", ephemeral=True)
            return

        canal_alvo = canal or interaction.channel
        try:
            await canal_alvo.send(content=mensagem[:2000])
            await responder_interacao(interaction, f"✅ Mensagem enviada em {canal_alvo.mention}.", ephemeral=True)
            await self._log(
                interaction.guild,
                "📢 Mensagem Oficial (/say)",
                f"{interaction.user.mention} enviou uma mensagem pelo bot em {canal_alvo.mention}.",
                Cores.INFO,
                categoria="operacoes",
            )
        except discord.Forbidden:
            await responder_interacao(interaction, f"❌ Sem permissão para enviar mensagens em {canal_alvo.mention}.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Admin(bot))
