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
    enviar_resposta,
    formatar_segundos,
    obter_avatar_url,
    tem_permissao_acao,
    tem_permissao_mute,
    tentar_deletar_mensagem,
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

    # ========================================================
    # MÉTODOS AUXILIARES PARA IMAGENS E LOGS
    # ========================================================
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

    async def _registrar_log(self, guild: discord.Guild, titulo: str, descricao: str, cor: discord.Color):
        cog_logs = self.bot.get_cog("Logs")
        if cog_logs:
            embed_log = discord.Embed(title=titulo, description=descricao, color=cor)
            embed_log.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(guild, embed_log)

    def _validar_alvo_hierarquia(self, ctx, membro: discord.Member, acao_nome: str) -> str | None:
        """Valida regras padrão de hierarquia e retorna mensagem de erro ou None."""
        if membro == ctx.author:
            return f"Você não pode {acao_nome} a si mesmo."
        if membro == self.bot.user:
            return f"Eu não posso me {acao_nome}."
        if membro.guild_permissions.administrator:
            return f"Você não pode {acao_nome} um administrador do servidor."
        if ctx.author != ctx.guild.owner and membro.top_role >= ctx.author.top_role:
            return f"Você não pode {acao_nome} um membro com cargo superior ou igual ao seu."
        if membro.top_role >= ctx.guild.me.top_role:
            return "Este membro tem cargo igual ou superior ao meu cargo mais alto."
        return None

    # ========================================================
    # COMANDO: MUTE (TIMEOUT OFICIAL DO DISCORD)
    # ========================================================
    @commands.hybrid_command(
        name="mute",
        aliases=["timeout", "castigo", "silenciar"],
        description="Silencia um membro usando o Timeout oficial do Discord."
    )
    @commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        membro="Membro que será silenciado",
        duracao="Duração (ex: 30s, 15m, 2h, 7d - máximo 28d)",
        motivo="Motivo do silenciamento"
    )
    async def mute(self, ctx, membro: discord.Member, duracao: str, *, motivo: str = "Não especificado"):
        """Silencia temporariamente um membro via Timeout oficial da API do Discord."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_mute(ctx):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa possuir o cargo autorizado de Staff ou Mute para silenciar membros.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        erro_hierarquia = self._validar_alvo_hierarquia(ctx, membro, "silenciar")
        if erro_hierarquia:
            embed = discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO)
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        segundos = converter_tempo(duracao)
        if segundos is None or segundos <= 0:
            embed = discord.Embed(
                title="❌ Formato de Tempo Inválido",
                description=(
                    "Utilize formatos válidos como:\n"
                    "• `30s` (segundos)\n• `15m` (minutos)\n• `2h` (horas)\n• `7d` (dias)"
                ),
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if segundos > LIMITE_TIMEOUT_SEGUNDOS:
            embed = discord.Embed(
                title="⚠️ Limite Oficial do Discord",
                description="O Timeout oficial do Discord permite no máximo **28 dias (`28d`)**.",
                color=Cores.AVISO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        try:
            delta = datetime.timedelta(seconds=segundos)
            await membro.timeout(delta, reason=f"Silenciado por {ctx.author.name}. Motivo: {motivo}")
        except discord.Forbidden:
            embed_perm = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="O bot precisa da permissão `Moderar Membros (Moderate Members)` e cargo superior ao alvo.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_perm, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return
        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro ao Silenciar",
                description=f"Falha ao aplicar Timeout:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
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
        embed_mute.set_author(name=f"Moderação • {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
        embed_mute.add_field(name="👤  Membro Punido", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
        embed_mute.add_field(name="🛡️  Moderador", value=f"{ctx.author.mention}\n`@{ctx.author.name}`", inline=True)
        embed_mute.add_field(name="⏱️  Duração", value=f"```fix\n{tempo_formatado}\n```", inline=True)
        embed_mute.add_field(name="📋  Motivo Registrado", value=f"```yaml\n{motivo}\n```", inline=False)

        avatar_membro = obter_avatar_url(membro)
        if avatar_membro:
            embed_mute.set_thumbnail(url=avatar_membro)

        imagem_mod = self.obter_imagem_mod(ctx.guild.id, ctx.author.id, "mute")
        if imagem_mod:
            embed_mute.set_image(url=imagem_mod)

        embed_mute.set_footer(text=f"ID: {membro.id} • Discord Timeout API", icon_url=ctx.author.display_avatar.url)
        embed_mute.timestamp = discord.utils.utcnow()
        await enviar_resposta(ctx, embed=embed_mute, delete_after=TEMPO_DELETE_SUCESSO)

        await self._registrar_log(
            ctx.guild,
            "🔇 Membro Silenciado (Timeout)",
            f"{membro.mention} foi silenciado por {ctx.author.mention} durante **{tempo_formatado}**.\n**Motivo:** {motivo}",
            Cores.MODERACAO,
        )

    @mute.error
    async def mute_error(self, ctx, error):
        await tentar_deletar_mensagem(ctx)
        if isinstance(error, commands.MissingRequiredArgument):
            embed = discord.Embed(
                title="❌ Uso Incorreto",
                description="Informe o membro e a duração!\n\n**Exemplo:** `/mute @Usuario 15m Spam`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
        elif isinstance(error, commands.MemberNotFound):
            embed = discord.Embed(
                title="❌ Membro Não Encontrado",
                description="O membro informado não foi encontrado neste servidor.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)

    # ========================================================
    # COMANDO: UNMUTE
    # ========================================================
    @commands.hybrid_command(
        name="unmute",
        aliases=["desmutar", "removercastigo"],
        description="Remove o silenciamento (Timeout) de um membro."
    )
    @commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(membro="Membro que terá o silenciamento removido")
    async def unmute(self, ctx, membro: discord.Member):
        """Remove o Timeout oficial (e cargo legado se existir) de um membro."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_mute(ctx):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você não possui permissão configurada para desmutar membros.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        cargo_mutado = discord.utils.get(ctx.guild.roles, name=CARGO_MUTE_NOME)
        esta_em_timeout = membro.is_timed_out()
        tem_cargo_legado = cargo_mutado is not None and cargo_mutado in membro.roles

        if not esta_em_timeout and not tem_cargo_legado:
            embed = discord.Embed(
                title="⚠️ Membro Não Silenciado",
                description=f"{membro.mention} não está em Timeout nem possui cargo de silenciamento.",
                color=Cores.AVISO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        try:
            if esta_em_timeout:
                await membro.timeout(None, reason=f"Desmutado manualmente por {ctx.author.name}")
            if tem_cargo_legado:
                await membro.remove_roles(cargo_mutado, reason=f"Desmutado manualmente por {ctx.author.name}")

            embed_unmute = discord.Embed(
                title="🔊  MEMBRO DESMUTADO",
                description=(
                    f"> O silenciamento do membro {membro.mention} foi revogado com sucesso!\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed_unmute.set_author(name=f"Moderação • {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
            embed_unmute.add_field(name="👤  Membro", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_unmute.add_field(name="🛡️  Moderador", value=f"{ctx.author.mention}\n`@{ctx.author.name}`", inline=True)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_unmute.set_thumbnail(url=avatar_membro)

            imagem_mod = self.obter_imagem_mod(ctx.guild.id, ctx.author.id, "unmute")
            if imagem_mod:
                embed_unmute.set_image(url=imagem_mod)

            embed_unmute.set_footer(text=f"ID: {membro.id}", icon_url=ctx.author.display_avatar.url)
            embed_unmute.timestamp = discord.utils.utcnow()
            await enviar_resposta(ctx, embed=embed_unmute, delete_after=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                ctx.guild,
                "🔊 Membro Desmutado",
                f"O silenciamento de {membro.mention} foi removido por {ctx.author.mention}.",
                Cores.SUCESSO,
            )
        except discord.Forbidden:
            embed_perm = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="Não possuo permissões suficientes para remover o silenciamento deste usuário.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_perm, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro ao Desmutar",
                description=f"Ocorreu uma falha ao tentar desmutar:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)

    # ========================================================
    # COMANDO: BAN
    # ========================================================
    @commands.hybrid_command(
        name="ban",
        aliases=["banir"],
        description="Bane permanentemente um membro do servidor."
    )
    @commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        membro="Membro que será banido",
        motivo="Motivo do banimento"
    )
    async def ban(self, ctx, membro: discord.Member, *, motivo: str = "Não especificado"):
        """Bane um membro do servidor."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "ban"):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa possuir o cargo autorizado de Staff ou Ban para banir membros.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        erro_hierarquia = self._validar_alvo_hierarquia(ctx, membro, "banir")
        if erro_hierarquia:
            embed = discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO)
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if getattr(ctx, "interaction", None):
            await ctx.defer()

        try:
            imagem_mod = self.obter_imagem_mod(ctx.guild.id, ctx.author.id, "ban")

            try:
                embed_dm = discord.Embed(
                    title=f"🔨 Você foi banido de {ctx.guild.name}",
                    description=f"**Motivo:** {motivo}",
                    color=Cores.ERRO
                )
                if imagem_mod:
                    embed_dm.set_image(url=imagem_mod)
                await membro.send(embed=embed_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

            await membro.ban(
                reason=f"Banido por {ctx.author.name}. Motivo: {motivo}",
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
            embed_ban.set_author(name=f"Punição Aplicada • {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
            embed_ban.add_field(name="👤  Membro Banido", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_ban.add_field(name="🛡️  Moderador", value=f"{ctx.author.mention}\n`@{ctx.author.name}`", inline=True)
            embed_ban.add_field(name="🆔  ID do Membro", value=f"`{membro.id}`", inline=True)
            embed_ban.add_field(name="📋  Motivo do Banimento", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_ban.set_thumbnail(url=avatar_membro)
            if imagem_mod:
                embed_ban.set_image(url=imagem_mod)

            embed_ban.set_footer(text=f"ID: {membro.id} • Punição Permanente", icon_url=ctx.author.display_avatar.url)
            embed_ban.timestamp = discord.utils.utcnow()
            await enviar_resposta(ctx, embed=embed_ban, delete_after=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                ctx.guild,
                "🔨 Membro Banido",
                f"{membro.mention} (`{membro.id}`) foi banido por {ctx.author.mention}.\n**Motivo:** {motivo}",
                Cores.ERRO,
            )

        except discord.Forbidden:
            embed_forbidden = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="Não possuo privilégios suficientes para aplicar o banimento neste usuário.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_forbidden, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro no Banimento",
                description=f"Houve uma falha inesperada ao tentar banir:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)

    # ========================================================
    # COMANDO: UNBAN
    # ========================================================
    @commands.hybrid_command(
        name="unban",
        aliases=["desbanir"],
        description="Remove o banimento de um usuário usando o ID dele."
    )
    @commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        id_usuario="ID numérico do usuário banido",
        motivo="Motivo do desbanimento"
    )
    async def unban(self, ctx, id_usuario: str, *, motivo: str = "Não especificado"):
        """Remove o banimento de um usuário pelo ID."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "ban"):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa possuir o cargo autorizado de Staff ou Ban para desbanir.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        id_limpo = id_usuario.strip().replace("<@", "").replace(">", "").replace("!", "")
        if not id_limpo.isdigit():
            embed = discord.Embed(
                title="❌ ID Inválido",
                description="Informe um ID numérico válido do Discord (ex: `123456789012345678`).",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        uid = int(id_limpo)
        if getattr(ctx, "interaction", None):
            await ctx.defer()

        try:
            usuario = None
            try:
                ban_entry = await ctx.guild.fetch_ban(discord.Object(id=uid))
                usuario = ban_entry.user
            except discord.NotFound:
                usuario = None

            if not usuario:
                embed = discord.Embed(
                    title="❌ Banimento Não Encontrado",
                    description="O ID informado não consta na lista de banidos deste servidor.",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

            await ctx.guild.unban(usuario, reason=f"Desbanido por {ctx.author.name}. Motivo: {motivo}")

            embed_unban = discord.Embed(
                title="🕊️  MEMBRO DESBANIDO",
                description=(
                    f"> O banimento do usuário {usuario.mention} foi revogado com sucesso.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed_unban.set_author(name=f"Moderação • {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
            embed_unban.add_field(name="👤  Usuário", value=f"{usuario.mention}\n`@{usuario.name}`", inline=True)
            embed_unban.add_field(name="🛡️  Moderador", value=f"{ctx.author.mention}\n`@{ctx.author.name}`", inline=True)
            embed_unban.add_field(name="🆔  ID do Usuário", value=f"`{usuario.id}`", inline=True)
            embed_unban.add_field(name="📋  Motivo Registrado", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_usuario = obter_avatar_url(usuario)
            if avatar_usuario:
                embed_unban.set_thumbnail(url=avatar_usuario)

            imagem_mod = self.obter_imagem_mod(ctx.guild.id, ctx.author.id, "unban")
            if imagem_mod:
                embed_unban.set_image(url=imagem_mod)

            embed_unban.set_footer(text=f"ID: {usuario.id}", icon_url=ctx.author.display_avatar.url)
            embed_unban.timestamp = discord.utils.utcnow()
            await enviar_resposta(ctx, embed=embed_unban, delete_after=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                ctx.guild,
                "🕊️ Membro Desbanido",
                f"{usuario.mention} (`{usuario.id}`) foi desbanido por {ctx.author.mention}.\n**Motivo:** {motivo}",
                Cores.SUCESSO,
            )

        except discord.Forbidden:
            embed_forbidden = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="Não tenho permissão para gerenciar banimentos no servidor.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_forbidden, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro ao Desbanir",
                description=f"Houve uma falha inesperada ao tentar desbanir:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)

    # ========================================================
    # COMANDO: EXPULSAR / KICK
    # ========================================================
    @commands.hybrid_command(
        name="kick",
        aliases=["expulsar"],
        description="Expulsa um membro do servidor respeitando a hierarquia."
    )
    @commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    @app_commands.describe(
        membro="Membro que será expulso",
        motivo="Motivo da expulsão"
    )
    async def kick(self, ctx, membro: discord.Member, *, motivo: str = "Não especificado"):
        """Expulsa um membro do servidor respeitando a hierarquia."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "kick"):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa possuir o cargo autorizado de Staff ou Kick para expulsar.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        erro_hierarquia = self._validar_alvo_hierarquia(ctx, membro, "expulsar")
        if erro_hierarquia:
            embed = discord.Embed(title="❌ Ação Inválida", description=erro_hierarquia, color=Cores.ERRO)
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if getattr(ctx, "interaction", None):
            await ctx.defer()

        try:
            imagem_mod = self.obter_imagem_mod(ctx.guild.id, ctx.author.id, "kick")

            try:
                embed_dm = discord.Embed(
                    title=f"👢 Você foi expulso de {ctx.guild.name}",
                    description=f"**Motivo:** {motivo}",
                    color=Cores.AVISO
                )
                if imagem_mod:
                    embed_dm.set_image(url=imagem_mod)
                await membro.send(embed=embed_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

            await membro.kick(reason=f"Expulso por {ctx.author.name}. Motivo: {motivo}")

            embed_kick = discord.Embed(
                title="👢  MEMBRO EXPULSO DO SERVIDOR",
                description=(
                    f"> O membro {membro.mention} foi expulso do servidor.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.AVISO
            )
            embed_kick.set_author(name=f"Punição Aplicada • {ctx.guild.name}", icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
            embed_kick.add_field(name="👤  Membro Expulso", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
            embed_kick.add_field(name="🛡️  Moderador", value=f"{ctx.author.mention}\n`@{ctx.author.name}`", inline=True)
            embed_kick.add_field(name="🆔  ID do Membro", value=f"`{membro.id}`", inline=True)
            embed_kick.add_field(name="📋  Motivo da Expulsão", value=f"```yaml\n{motivo}\n```", inline=False)

            avatar_membro = obter_avatar_url(membro)
            if avatar_membro:
                embed_kick.set_thumbnail(url=avatar_membro)
            if imagem_mod:
                embed_kick.set_image(url=imagem_mod)

            embed_kick.set_footer(text=f"ID: {membro.id}", icon_url=ctx.author.display_avatar.url)
            embed_kick.timestamp = discord.utils.utcnow()
            await enviar_resposta(ctx, embed=embed_kick, delete_after=TEMPO_DELETE_SUCESSO)

            await self._registrar_log(
                ctx.guild,
                "👢 Membro Expulso",
                f"{membro.mention} (`{membro.id}`) foi expulso por {ctx.author.mention}.\n**Motivo:** {motivo}",
                Cores.AVISO,
            )

        except discord.Forbidden:
            embed_forbidden = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="Não possuo privilégios suficientes na hierarquia de cargos para expulsar este usuário.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_forbidden, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro na Expulsão",
                description=f"Houve uma falha inesperada ao tentar expulsar:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)

    # ========================================================
    # COMANDO: CONFIGURAR IMAGEM PERSONALIZADA (/setimg)
    # ========================================================
    @commands.hybrid_command(
        name="setimg",
        aliases=["setimagem", "modimg", "setgif"],
        description="Configura imagem/GIF pessoal para punições (ban, kick, mute, etc.)."
    )
    @commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        tipo="Ação que receberá a imagem",
        link="URL direta da imagem/GIF ou 'remover'",
        anexo="Arquivo de imagem/GIF anexado diretamente"
    )
    async def setimg(
        self,
        ctx,
        tipo: Optional[Literal["ban", "kick", "unban", "mute", "unmute"]] = None,
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        """Configura imagem/GIF pessoal para ban, kick, unban, mute ou unmute."""
        await tentar_deletar_mensagem(ctx)

        if not tipo:
            embed_ajuda = discord.Embed(
                title="🖼️ Configurar Imagem Pessoal de Punição",
                description=(
                    "Cada moderador pode definir suas próprias imagens ou GIFs para suas ações!\n\n"
                    "**Tipos:** `ban`, `kick`, `unban`, `mute`, `unmute`\n\n"
                    "**Como usar:**\n"
                    "• `/setimg tipo:ban anexo:<arquivo>`\n"
                    "• `/setimg tipo:ban link:https://link.com/gif.gif`\n"
                    "• `/setimg tipo:ban link:remover`"
                ),
                color=Cores.INFO
            )
            await enviar_resposta(ctx, embed=embed_ajuda, ephemeral=True, delete_after=25)
            return

        tipo_acao = tipo.lower()

        if tipo_acao in ["ban", "unban"]:
            if not ctx.author.guild_permissions.ban_members and not ctx.author.guild_permissions.administrator and not tem_permissao_acao(ctx, "ban"):
                embed_perm = discord.Embed(
                    title="❌ Sem Permissão",
                    description=f"Você precisa ter permissão de `Banir Membros` para configurar a imagem de `{tipo_acao}`.",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_perm, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

        if tipo_acao == "kick":
            if not ctx.author.guild_permissions.kick_members and not ctx.author.guild_permissions.administrator and not tem_permissao_acao(ctx, "kick"):
                embed_perm = discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa ter permissão de `Expulsar Membros` para configurar a imagem de `kick`.",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_perm, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

        if tipo_acao in ["mute", "unmute"]:
            if not tem_permissao_mute(ctx) and not ctx.author.guild_permissions.moderate_members:
                embed_perm = discord.Embed(
                    title="❌ Sem Permissão",
                    description=f"Você precisa ter permissão para silenciar membros para configurar a imagem de `{tipo_acao}`.",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_perm, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

        if link and link.lower() in ["remover", "reset", "deletar", "limpar", "padrao"]:
            self.definir_imagem_mod(ctx.guild.id, ctx.author.id, tipo_acao, None)
            embed_removido = discord.Embed(
                title="🗑️ Imagem Removida",
                description=f"Sua imagem personalizada para **{tipo_acao.upper()}** foi removida. Voltando ao padrão.",
                color=Cores.SUCESSO
            )
            await enviar_resposta(ctx, embed=embed_removido, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)
            return

        url_imagem = None
        if anexo is not None:
            url_imagem = anexo.url
        elif getattr(ctx, "message", None) and ctx.message.attachments:
            url_imagem = ctx.message.attachments[0].url
        elif link:
            url_limpa = link.strip("<> ")
            if url_limpa.startswith("http://") or url_limpa.startswith("https://"):
                url_imagem = url_limpa
            else:
                embed_erro = discord.Embed(
                    title="❌ Link Inválido",
                    description="O link fornecido precisa começar com `http://` ou `https://`.",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return
        else:
            embed_erro = discord.Embed(
                title="❌ Imagem Não Informada",
                description="Você precisa anexar uma imagem/GIF ou colar o link direto!",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        self.definir_imagem_mod(ctx.guild.id, ctx.author.id, tipo_acao, url_imagem)

        embed_sucesso = discord.Embed(
            title="🖼️ Imagem Pessoal Configurada!",
            description=(
                f"Sua imagem personalizada para a ação **{tipo_acao.upper()}** foi salva com sucesso!\n"
                f"Sempre que **você** executar `/{tipo_acao}`, esta imagem aparecerá no embed."
            ),
            color=Cores.SUCESSO
        )
        embed_sucesso.set_image(url=url_imagem)
        embed_sucesso.set_footer(text=f"Moderador: {ctx.author.name} | Para remover: /setimg {tipo_acao} remover")
        await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)

    # ========================================================
    # COMANDO: VER MINHAS IMAGENS CONFIGURADAS (/minhasimagens)
    # ========================================================
    @commands.hybrid_command(
        name="minhasimagens",
        aliases=["minhasimgs", "modimgs"],
        description="Exibe suas imagens/GIFs configuradas para punições."
    )
    @commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    async def minhasimagens(self, ctx):
        """Exibe as imagens personalizadas configuradas pelo moderador."""
        await tentar_deletar_mensagem(ctx)

        imagens = (
            self.imagens_mods.get(str(ctx.guild.id), {})
            .get(str(ctx.author.id), {})
        )

        embed = discord.Embed(
            title=f"🖼️ Imagens de Moderação de {ctx.author.name}",
            description="Aqui estão as imagens/GIFs que aparecerão nas punições executadas por você:",
            color=Cores.MODERACAO
        )

        for acao, emoji in [("ban", "🔨"), ("kick", "👢"), ("unban", "🕊️"), ("mute", "🔇"), ("unmute", "🔊")]:
            url = imagens.get(acao)
            valor = f"[Ver Imagem/GIF]({url})" if url else "*Nenhuma (Padrão)*"
            embed.add_field(name=f"{emoji} {acao.upper()}", value=valor, inline=True)

        embed.set_footer(text="Use /setimg para personalizar qualquer uma delas.")
        await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=30)


async def setup(bot):
    await bot.add_cog(Moderacao(bot))
