import json
from pathlib import Path
import time
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, TEMPO_DELETE_SUCESSO
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_WARNS = Path(__file__).resolve().parent.parent / "data" / "warns.json"


def carregar_warns() -> dict:
    if not ARQUIVO_WARNS.exists():
        return {}
    try:
        with open(ARQUIVO_WARNS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_warns(dados: dict):
    ARQUIVO_WARNS.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_WARNS, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


class Warns(commands.Cog):
    """Sistema de avisos e advertências para membros."""

    def __init__(self, bot):
        self.bot = bot
        self.warns = carregar_warns()

    @app_commands.command(
        name="warn",
        description="Aplica uma advertência oficial a um membro."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        membro="Membro que receberá a advertência",
        motivo="Motivo da advertência"
    )
    async def warn(self, interaction: discord.Interaction, membro: discord.Member, motivo: str = "Não especificado"):
        if not tem_permissao_acao(interaction, "warn") and not tem_permissao_acao(interaction, "mute"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff ou Advertências configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        if membro == interaction.user:
            await responder_interacao(interaction, "❌ Você não pode advertir a si mesmo.", ephemeral=True)
            return

        if membro.guild_permissions.administrator:
            await responder_interacao(interaction, "❌ Você não pode advertir um Administrador.", ephemeral=True)
            return

        await interaction.response.defer()

        guild_id_str = str(interaction.guild.id)
        user_id_str = str(membro.id)

        if guild_id_str not in self.warns:
            self.warns[guild_id_str] = {}
        if user_id_str not in self.warns[guild_id_str]:
            self.warns[guild_id_str][user_id_str] = []

        nova_warn = {
            "id": len(self.warns[guild_id_str][user_id_str]) + 1,
            "motivo": motivo,
            "mod_id": interaction.user.id,
            "mod_nome": interaction.user.name,
            "timestamp": int(time.time())
        }
        self.warns[guild_id_str][user_id_str].append(nova_warn)
        salvar_warns(self.warns)

        total_warns = len(self.warns[guild_id_str][user_id_str])

        try:
            embed_dm = discord.Embed(
                title=f"⚠️ Você recebeu uma advertência em {interaction.guild.name}",
                description=f"**Motivo:** {motivo}\n**Total de Advertências:** `{total_warns}`",
                color=Cores.AVISO
            )
            await membro.send(embed=embed_dm)
        except Exception:
            pass

        embed = discord.Embed(
            title="⚠️  ADVERTÊNCIA REGISTRADA",
            description=(
                f"> O membro {membro.mention} recebeu uma advertência oficial da moderação.\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.AVISO
        )
        embed.set_author(name=f"Moderação • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
        embed.set_thumbnail(url=membro.display_avatar.url)
        embed.add_field(name="👤  Membro Punido", value=f"{membro.mention}\n`@{membro.name}`", inline=True)
        embed.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)
        embed.add_field(name="📊  Total Acumulado", value=f"```fix\n{total_warns} advertência(s)\n```", inline=True)
        embed.add_field(name="📋  Motivo Registrado", value=f"```yaml\n{motivo}\n```", inline=False)
        embed.set_footer(text=f"ID: {membro.id}", icon_url=interaction.user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs:
            embed_log = discord.Embed(
                title="⚠️ Membro Advertido (Warn)",
                description=f"{membro.mention} recebeu a advertência #{nova_warn['id']} de {interaction.user.mention}.\n**Motivo:** {motivo}",
                color=Cores.AVISO
            )
            embed_log.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")

    @app_commands.command(
        name="warns",
        description="Consulta as advertências de um membro ou as suas próprias."
    )
    @app_commands.guild_only()
    @app_commands.describe(membro="Membro para consultar (opcional)")
    async def warns(self, interaction: discord.Interaction, membro: Optional[discord.Member] = None):
        alvo = membro or interaction.user
        guild_id_str = str(interaction.guild.id)
        user_id_str = str(alvo.id)

        lista = self.warns.get(guild_id_str, {}).get(user_id_str, [])

        embed = discord.Embed(
            title="📋  HISTÓRICO DE ADVERTÊNCIAS",
            description=(
                f"> Registro de advertências ativas de {alvo.mention} (`@{alvo.name}`).\n"
                f"> **Total acumulado:** `{len(lista)}` advertência(s)\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.INFO
        )
        embed.set_author(name=f"Histórico Disciplinar • {alvo.display_name}", icon_url=alvo.display_avatar.url)
        embed.set_thumbnail(url=alvo.display_avatar.url)

        if not lista:
            embed.description += "\n*Nenhuma advertência registrada para este usuário.*"
        else:
            for w in lista[-10:]:
                data_str = f"<t:{w['timestamp']}:R>"
                embed.add_field(
                    name=f"Advertência #{w['id']} • {data_str}",
                    value=f"• **Motivo:** {w['motivo']}\n• **Moderador:** {w['mod_nome']}",
                    inline=False
                )

        embed.set_footer(text=f"ID: {alvo.id} • Solicitado por {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    @app_commands.command(
        name="unwarn",
        description="Remove a última advertência ou uma específica pelo número."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(
        membro="Membro que terá a advertência removida",
        indice="Número da advertência (#) para remover (opcional)"
    )
    async def unwarn(self, interaction: discord.Interaction, membro: discord.Member, indice: Optional[int] = None):
        if not tem_permissao_acao(interaction, "warn") and not tem_permissao_acao(interaction, "mute"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de cargo de Staff ou Advertências configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        guild_id_str = str(interaction.guild.id)
        user_id_str = str(membro.id)

        lista = self.warns.get(guild_id_str, {}).get(user_id_str, [])
        if not lista:
            await responder_interacao(interaction, f"⚠️ {membro.mention} não possui advertências registradas.", ephemeral=True)
            return

        if indice is None:
            removida = lista.pop()
        else:
            removida = None
            for i, w in enumerate(lista):
                if w["id"] == indice:
                    removida = lista.pop(i)
                    break
            if not removida:
                await responder_interacao(interaction, f"❌ Advertência com ID #{indice} não encontrada.", ephemeral=True)
                return

        salvar_warns(self.warns)
        embed = discord.Embed(
            title="🗑️ Advertência Removida",
            description=f"A advertência #{removida['id']} de {membro.mention} foi removida por {interaction.user.mention}.\nRestam: `{len(lista)}`",
            color=Cores.SUCESSO
        )
        await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs and hasattr(cog_logs, "enviar_log"):
            embed_log = discord.Embed(
                title="🗑️ Advertência Removida (Unwarn)",
                description=f"A advertência #{removida['id']} de {membro.mention} foi removida por {interaction.user.mention}.",
                color=Cores.SUCESSO,
            )
            embed_log.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")

    @app_commands.command(
        name="limpar_warns",
        description="Limpa todo o histórico de advertências de um membro."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(membro="Membro que terá todas as advertências removidas")
    async def limpar_warns(self, interaction: discord.Interaction, membro: discord.Member):
        if not tem_permissao_acao(interaction, "warn") and not interaction.user.guild_permissions.administrator:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de cargo de Staff ou permissão de Administrador.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        guild_id_str = str(interaction.guild.id)
        user_id_str = str(membro.id)
        qtd = len(self.warns.get(guild_id_str, {}).get(user_id_str, []))
        if qtd == 0:
            await responder_interacao(interaction, f"⚠️ {membro.mention} já está com a ficha limpa (0 advertências).", ephemeral=True)
            return

        self.warns[guild_id_str].pop(user_id_str, None)
        salvar_warns(self.warns)

        embed = discord.Embed(
            title="🧹 Ficha Limpa!",
            description=f"Todas as **{qtd} advertência(s)** de {membro.mention} foram apagadas por {interaction.user.mention}.",
            color=Cores.SUCESSO,
        )
        await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs and hasattr(cog_logs, "enviar_log"):
            embed_log = discord.Embed(
                title="🧹 Ficha Limpa (Warns)",
                description=f"Todas as **{qtd} advertência(s)** de {membro.mention} foram apagadas por {interaction.user.mention}.",
                color=Cores.SUCESSO,
            )
            embed_log.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")


async def setup(bot):
    await bot.add_cog(Warns(bot))
