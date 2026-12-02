import datetime
import json
from pathlib import Path
from typing import Literal, Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import CARGO_MUTE_NOME, Cores, TEMPO_DELETE_ERRO, TEMPO_DELETE_SUCESSO
from utils.helpers import (
    converter_tempo,
    formatar_segundos,
    obter_avatar_url,
    responder_interacao,
    tem_permissao_acao,
    tem_permissao_mute,
)

# Caminho para o arquivo JSON de imagens personalizadas de cada moderador
ARQUIVO_MOD_IMAGENS = Path(__file__).resolve().parent.parent / "data" / "mod_imagens.json"

# Limite máximo oficial de Timeout (Castigo) na API do Discord: 28 dias
LIMITE_TIMEOUT_SEGUNDOS = 28 * 86400


def carregar_mod_imagens() -> dict:
    """Carrega as imagens personalizadas dos moderadores."""
    if not ARQUIVO_MOD_IMAGENS.exists():
        return {}
    try:
        with open(ARQUIVO_MOD_IMAGENS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_mod_imagens(dados: dict):
    """Salva as imagens personalizadas no arquivo JSON."""
    ARQUIVO_MOD_IMAGENS.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_MOD_IMAGENS, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


class Moderacao(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.imagens_mods = carregar_mod_imagens()

    def obter_imagem_mod(self, guild_id: int, user_id: int, tipo: str) -> str | None:
        """Obtém a imagem personalizada de um moderador para uma determinada ação."""
        return (
            self.imagens_mods.get(str(guild_id), {})
            .get(str(user_id), {})
            .get(tipo.lower())
        )

    def definir_imagem_mod(self, guild_id: int, user_id: int, tipo: str, url: str | None):
        """Salva ou remove a imagem personalizada de um moderador."""
        g_id = str(guild_id)
        u_id = str(user_id)
        t_tipo = tipo.lower()

        if g_id not in self.imagens_mods:
            self.imagens_mods[g_id] = {}
        if u_id not in self.imagens_mods[g_id]:
            self.imagens_mods[g_id][u_id] = {}

        if url:
            self.imagens_mods[g_id][u_id][t_tipo] = url
        else:
            self.imagens_mods[g_id][u_id].pop(t_tipo, None)

        salvar_mod_imagens(self.imagens_mods)

    async def _registrar_log(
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
            embed_log = discord.Embed(title=titulo, description=descricao, color=cor)
            embed_log.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(guild, embed_log, categoria=categoria)

    def _validar_alvo_hierarquia(self, interaction: discord.Interaction, membro: discord.Member, acao_nome: str) -> str | None:
        """Valida regras padrão de hierarquia e retorna mensagem de erro ou None."""
        if membro == interaction.user:
            return f"Você não pode {acao_nome} a si mesmo."
        if membro == self.bot.user:
            return f"Eu não posso me {acao_nome}."
        if membro.guild_permissions.administrator:
            return f"Você não pode {acao_nome} um administrador do servidor."
        if interaction.user != interaction.guild.owner and membro.top_role >= interaction.user.top_role:
            return f"Você não pode {acao_nome} um membro com cargo superior ou igual ao seu."
        if membro.top_role >= interaction.guild.me.top_role:
            return "Este membro tem cargo igual ou superior ao meu cargo mais alto."
        return None

    # ========================================================
    # /mute (TIMEOUT OFICIAL DO DISCORD)
    # ========================================================
    @app_commands.command(
        name="mute",
        description="Silencia um membro usando o Timeout oficial do Discord."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        membro="Membro que será silenciado",
        duracao="Duração (ex: 30s, 15m, 2h, 7d - máximo 28d)",
        motivo="Motivo do silenciamento"
    )
    async def mute(self, interaction: discord.Interaction, membro: discord.Member, duracao: str, motivo: str = "Não especificado"):
        if not tem_permissao_mute(interaction):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa possuir o cargo autorizado de Staff ou Mute para silenciar membros.",
                color=Cores.ERRO
            )
            await responder_interacao(interaction, embed=embed, ephemeral=True)
            return

        erro_hierarquia = self._validar_alvo_hierarquia(interaction, membro, "silenciar")
        if erro_hierarquia:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO),
                ephemeral=True,
            )
            return

        segundos = converter_tempo(duracao)
        if segundos is None or segundos <= 0:
            embed = discord.Embed(
                title="❌ Formato de Tempo Inválido",
                description="Utilize formatos válidos como: `30s`, `15m`, `2h`, `7d`.",
                color=Cores.ERRO
            )
            await responder_interacao(interaction, embed=embed, ephemeral=True)
            return

        if segundos > LIMITE_TIMEOUT_SEGUNDOS:
            embed = discord.Embed(
                title="⚠️ Limite Oficial do Discord",
                description="O Timeout oficial do Discord permite no máximo **28 dias (`28d`)**.",
                color=Cores.AVISO
            )
            await responder_interacao(interaction, embed=embed, ephemeral=True)
            return

        await interaction.response.defer()

        try:
            delta = datetime.timedelta(seconds=segundos)
            await membro.timeout(delta, reason=f"Silenciado por {interaction.user.name}. Motivo: {motivo}")
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente",
                    description="O bot precisa da permissão `Moderar Membros` e cargo superior ao alvo.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro ao Silenciar", description=f"Falha ao aplicar Timeout:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        tempo_formatado = formatar_segundos(segundos)
        expira_ts = int((discord.utils.utcnow() + datetime.timedelta(seconds=segundos)).timestamp())

        embed_mute = discord.Embed(
            title="🔇  MEMBRO SILENCIADO (TIMEOUT)",
            description=(
                f"> O membro {membro.mention} recebeu um castigo oficial e ficará silenciado até <t:{expira_ts}:R>.\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.MODERACAO
        )
        embed_mute.set_author(name=f"Moderação • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
        embed_mute.add_field(name="👤  Membro Punido", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
        embed_mute.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)
        embed_mute.add_field(name="⏱️  Duração", value=f"```fix\n{tempo_formatado}\n```", inline=True)
        embed_mute.add_field(name="📋  Motivo Registrado", value=f"```yaml\n{motivo}\n```", inline=False)

        avatar_membro = obter_avatar_url(membro)
        if avatar_membro:
            embed_mute.set_thumbnail(url=avatar_membro)

        imagem_mod = self.obter_imagem_mod(interaction.guild.id, interaction.user.id, "mute")
        if imagem_mod:
            embed_mute.set_image(url=imagem_mod)

        embed_mute.set_footer(text=f"ID: {membro.id} • Discord Timeout API", icon_url=interaction.user.display_avatar.url)
        embed_mute.timestamp = discord.utils.utcnow()
        await responder_interacao(interaction, embed=embed_mute, auto_delete=TEMPO_DELETE_SUCESSO)

        await self._registrar_log(
            interaction.guild,
            "🔇 Membro Silenciado (Timeout)",
            f"{membro.mention} foi silenciado por {interaction.user.mention} durante **{tempo_formatado}**.\n**Motivo:** {motivo}",
            Cores.MODERACAO,
            categoria="mutes",
            alvo_recente=("mute", membro.id),
        )

    # ========================================================
    # /unmute
    # ========================================================
    @app_commands.command(
        name="unmute",
        description="Remove o silenciamento (Timeout) de um membro."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(membro="Membro que terá o silenciamento removido")
    async def unmute(self, interaction: discord.Interaction, membro: discord.Member):
        if not tem_permissao_mute(interaction):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você não possui permissão configurada para desmutar membros.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        cargo_mutado = discord.utils.get(interaction.guild.roles, name=CARGO_MUTE_NOME)
        esta_em_timeout = membro.is_timed_out()
        tem_cargo_legado = cargo_mutado is not None and cargo_mutado in membro.roles

        if not esta_em_timeout and not tem_cargo_legado:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="⚠️ Membro Não Silenciado",
                    description=f"{membro.mention} não está em Timeout nem possui cargo de silenciamento.",
                    color=Cores.AVISO,
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        try:
            if esta_em_timeout:
                await membro.timeout(None, reason=f"Desmutado manualmente por {interaction.user.name}")
            if tem_cargo_legado:
                await membro.remove_roles(cargo_mutado, reason=f"Desmutado manualmente por {interaction.user.name}")

            embed_unmute = discord.Embed(
                title="🔊  MEMBRO DESMUTADO",
                description=(
                    f"> O silenciamento do membro {membro.mention} foi revogado com sucesso!\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed_unmute.set_author(name=f"Moderação • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed_unmute.add_field(name="👤  Membro", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_unmute.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_unmute.set_thumbnail(url=avatar_membro)

            imagem_mod = self.obter_imagem_mod(interaction.guild.id, interaction.user.id, "unmute")
            if imagem_mod:
                embed_unmute.set_image(url=imagem_mod)

            embed_unmute.set_footer(text=f"ID: {membro.id}", icon_url=interaction.user.display_avatar.url)
            embed_unmute.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed_unmute, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                interaction.guild,
                "🔊 Membro Desmutado",
                f"O silenciamento de {membro.mention} foi removido por {interaction.user.mention}.",
                Cores.SUCESSO,
                categoria="mutes",
                alvo_recente=("mute", membro.id),
            )
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Sem permissão para remover o silenciamento deste usuário.", color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro ao Desmutar", description=f"Falha ao desmutar:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /ban
    # ========================================================
    @app_commands.command(
        name="ban",
        description="Bane permanentemente um membro do servidor."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        membro="Membro que será banido",
        motivo="Motivo do banimento"
    )
    async def ban(self, interaction: discord.Interaction, membro: discord.Member, motivo: str = "Não especificado"):
        if not tem_permissao_acao(interaction, "ban"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir o cargo autorizado de Staff ou Ban para banir membros.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        erro_hierarquia = self._validar_alvo_hierarquia(interaction, membro, "banir")
        if erro_hierarquia:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO),
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        try:
            imagem_mod = self.obter_imagem_mod(interaction.guild.id, interaction.user.id, "ban")

            try:
                embed_dm = discord.Embed(
                    title=f"🔨 Você foi banido de {interaction.guild.name}",
                    description=f"**Motivo:** {motivo}",
                    color=Cores.ERRO
                )
                if imagem_mod:
                    embed_dm.set_image(url=imagem_mod)
                await membro.send(embed=embed_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

            await membro.ban(
                reason=f"Banido por {interaction.user.name}. Motivo: {motivo}",
                delete_message_seconds=86400
            )

            embed_ban = discord.Embed(
                title="🔨  MEMBRO BANIDO DO SERVIDOR",
                description=(
                    f"> O infrator {membro.mention} foi banido permanentemente.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.ERRO
            )
            embed_ban.set_author(name=f"Punição Aplicada • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed_ban.add_field(name="👤  Membro Banido", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_ban.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)
            embed_ban.add_field(name="🆔  ID do Membro", value=f"`{membro.id}`", inline=True)
            embed_ban.add_field(name="📋  Motivo do Banimento", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_ban.set_thumbnail(url=avatar_membro)
            if imagem_mod:
                embed_ban.set_image(url=imagem_mod)

            embed_ban.set_footer(text=f"ID: {membro.id} • Punição Permanente", icon_url=interaction.user.display_avatar.url)
            embed_ban.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed_ban, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                interaction.guild,
                "🔨 Membro Banido",
                f"{membro.mention} (`{membro.id}`) foi banido por {interaction.user.mention}.\n**Motivo:** {motivo}",
                Cores.ERRO,
                categoria="banimentos",
                alvo_recente=("ban", membro.id),
            )
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Não possuo privilégios suficientes para banir este usuário.", color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro no Banimento", description=f"Falha ao tentar banir:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /unban
    # ========================================================
    @app_commands.command(
        name="unban",
        description="Remove o banimento de um usuário usando o ID dele."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        id_usuario="ID numérico do usuário banido",
        motivo="Motivo do desbanimento"
    )
    async def unban(self, interaction: discord.Interaction, id_usuario: str, motivo: str = "Não especificado"):
        if not tem_permissao_acao(interaction, "ban"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir o cargo autorizado de Staff ou Ban para desbanir.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        id_limpo = id_usuario.strip().replace("<@", "").replace(">", "").replace("!", "")
        if not id_limpo.isdigit():
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ ID Inválido", description="Informe um ID numérico válido do Discord.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        uid = int(id_limpo)
        await interaction.response.defer()

        try:
            usuario = None
            try:
                ban_entry = await interaction.guild.fetch_ban(discord.Object(id=uid))
                usuario = ban_entry.user
            except discord.NotFound:
                usuario = None

            if not usuario:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Banimento Não Encontrado", description="O ID informado não consta na lista de banidos deste servidor.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

            await interaction.guild.unban(usuario, reason=f"Desbanido por {interaction.user.name}. Motivo: {motivo}")

            embed_unban = discord.Embed(
                title="🕊️  MEMBRO DESBANIDO",
                description=(
                    f"> O banimento do usuário {usuario.mention} foi revogado com sucesso.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed_unban.set_author(name=f"Moderação • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed_unban.add_field(name="👤  Usuário", value=f"{usuario.mention}\n`@{usuario.name}`", inline=True)
            embed_unban.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)
            embed_unban.add_field(name="🆔  ID do Usuário", value=f"`{usuario.id}`", inline=True)
            embed_unban.add_field(name="📋  Motivo Registrado", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_usuario = obter_avatar_url(usuario)
            if avatar_usuario:
                embed_unban.set_thumbnail(url=avatar_usuario)

            imagem_mod = self.obter_imagem_mod(interaction.guild.id, interaction.user.id, "unban")
            if imagem_mod:
                embed_unban.set_image(url=imagem_mod)

            embed_unban.set_footer(text=f"ID: {usuario.id}", icon_url=interaction.user.display_avatar.url)
            embed_unban.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed_unban, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                interaction.guild,
                "🕊️ Membro Desbanido",
                f"{usuario.mention} (`{usuario.id}`) foi desbanido por {interaction.user.mention}.\n**Motivo:** {motivo}",
                Cores.SUCESSO,
                categoria="banimentos",
                alvo_recente=("unban", usuario.id),
            )
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Não tenho permissão para gerenciar banimentos no servidor.", color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro ao Desbanir", description=f"Falha ao tentar desbanir:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /kick
    # ========================================================
    @app_commands.command(
        name="kick",
        description="Expulsa um membro do servidor respeitando a hierarquia."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    @app_commands.describe(
        membro="Membro que será expulso",
        motivo="Motivo da expulsão"
    )
    async def kick(self, interaction: discord.Interaction, membro: discord.Member, motivo: str = "Não especificado"):
        if not tem_permissao_acao(interaction, "kick"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir o cargo autorizado de Staff ou Kick para expulsar.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        erro_hierarquia = self._validar_alvo_hierarquia(interaction, membro, "expulsar")
        if erro_hierarquia:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO),
                ephemeral=True,
            )
            return

        await interaction.response.defer()

        try:
            imagem_mod = self.obter_imagem_mod(interaction.guild.id, interaction.user.id, "kick")

            try:
                embed_dm = discord.Embed(
                    title=f"👢 Você foi expulso de {interaction.guild.name}",
                    description=f"**Motivo:** {motivo}",
                    color=Cores.AVISO
                )
                if imagem_mod:
                    embed_dm.set_image(url=imagem_mod)
                await membro.send(embed=embed_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

            await membro.kick(reason=f"Expulso por {interaction.user.name}. Motivo: {motivo}")

            embed_kick = discord.Embed(
                title="👢  MEMBRO EXPULSO DO SERVIDOR",
                description=(
                    f"> O membro {membro.mention} foi expulso do servidor.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.AVISO
            )
            embed_kick.set_author(name=f"Punição Aplicada • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed_kick.add_field(name="👤  Membro Expulso", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_kick.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)
            embed_kick.add_field(name="🆔  ID do Membro", value=f"`{membro.id}`", inline=True)
            embed_kick.add_field(name="📋  Motivo da Expulsão", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_kick.set_thumbnail(url=avatar_membro)
            if imagem_mod:
                embed_kick.set_image(url=imagem_mod)

            embed_kick.set_footer(text=f"ID: {membro.id}", icon_url=interaction.user.display_avatar.url)
            embed_kick.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed_kick, auto_delete=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                interaction.guild,
                "👢 Membro Expulso",
                f"{membro.mention} (`{membro.id}`) foi expulso por {interaction.user.mention}.\n**Motivo:** {motivo}",
                Cores.AVISO,
                categoria="mod",
            )
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Permissão Insuficiente", description="Sem permissão na hierarquia para expulsar este usuário.", color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro na Expulsão", description=f"Falha ao expulsar:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /setimg
    # ========================================================
    @app_commands.command(
        name="setimg",
        description="Configura imagem/GIF pessoal para suas punições (ban, kick, mute, etc.)."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        tipo="Ação que receberá a imagem",
        link="URL direta da imagem/GIF ou 'remover'",
        anexo="Arquivo de imagem/GIF anexado diretamente"
    )
    async def setimg(
        self,
        interaction: discord.Interaction,
        tipo: Literal["ban", "kick", "unban", "mute", "unmute"],
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        tipo_acao = tipo.lower()

        if tipo_acao in ["ban", "unban"]:
            if not interaction.user.guild_permissions.ban_members and not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "ban"):
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Sem Permissão", description=f"Você precisa ter permissão de `Banir Membros` para configurar `{tipo_acao}`.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        if tipo_acao == "kick":
            if not interaction.user.guild_permissions.kick_members and not interaction.user.guild_permissions.administrator and not tem_permissao_acao(interaction, "kick"):
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa ter permissão de `Expulsar Membros` para configurar `kick`.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        if tipo_acao in ["mute", "unmute"]:
            if not tem_permissao_mute(interaction) and not interaction.user.guild_permissions.moderate_members:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Sem Permissão", description=f"Você precisa ter permissão para silenciar membros para configurar `{tipo_acao}`.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        if link and link.lower() in ["remover", "reset", "deletar", "limpar", "padrao"]:
            self.definir_imagem_mod(interaction.guild.id, interaction.user.id, tipo_acao, None)
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="🗑️ Imagem Removida", description=f"Sua imagem personalizada para **{tipo_acao.upper()}** foi removida.", color=Cores.SUCESSO),
                ephemeral=True,
            )
            return

        url_imagem = None
        if anexo is not None:
            url_imagem = anexo.url
        elif link:
            url_limpa = link.strip("<> ")
            if url_limpa.startswith("http://") or url_limpa.startswith("https://"):
                url_imagem = url_limpa
            else:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Link Inválido", description="O link precisa começar com `http://` ou `https://`.", color=Cores.ERRO),
                    ephemeral=True,
                )
                return
        else:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Imagem Não Informada", description="Anexe uma imagem/GIF ou informe um link direto (ou `remover`).", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        self.definir_imagem_mod(interaction.guild.id, interaction.user.id, tipo_acao, url_imagem)

        embed_sucesso = discord.Embed(
            title="🖼️ Imagem Pessoal Configurada!",
            description=(
                f"Sua imagem personalizada para **{tipo_acao.upper()}** foi salva com sucesso!\n"
                f"Sempre que **você** executar `/{tipo_acao}`, esta imagem aparecerá no embed."
            ),
            color=Cores.SUCESSO
        )
        embed_sucesso.set_image(url=url_imagem)
        embed_sucesso.set_footer(text=f"Moderador: {interaction.user.name} | Para remover: /setimg tipo:{tipo_acao} link:remover")
        await responder_interacao(interaction, embed=embed_sucesso, ephemeral=True)

    # ========================================================
    # /minhasimagens
    # ========================================================
    @app_commands.command(
        name="minhasimagens",
        description="Exibe suas imagens/GIFs configuradas para punições."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    async def minhasimagens(self, interaction: discord.Interaction):
        imagens = (
            self.imagens_mods.get(str(interaction.guild.id), {})
            .get(str(interaction.user.id), {})
        )

        embed = discord.Embed(
            title=f"🖼️ Imagens de Moderação de {interaction.user.name}",
            description="Aqui estão as imagens/GIFs que aparecerão nas punições executadas por você:",
            color=Cores.MODERACAO
        )

        for acao, emoji in [("ban", "🔨"), ("kick", "👢"), ("unban", "🕊️"), ("mute", "🔇"), ("unmute", "🔊")]:
            url = imagens.get(acao)
            valor = f"[Ver Imagem/GIF]({url})" if url else "*Nenhuma (Padrão)*"
            embed.add_field(name=f"{emoji} {acao.upper()}", value=valor, inline=True)

        embed.set_footer(text="Use /setimg para personalizar qualquer uma delas.")
        await responder_interacao(interaction, embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Moderacao(bot))
