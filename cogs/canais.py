from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, TEMPO_DELETE_SUCESSO
from utils.helpers import responder_interacao, tem_permissao_acao


class Canais(commands.Cog):
    """Controle de canais: lock, unlock e slowmode."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="lock",
        description="Tranca o canal de texto para membros comuns."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(
        canal="Canal de texto que será trancado (padrão: atual)",
        motivo="Motivo do trancamento"
    )
    async def lock(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None, motivo: str = "Não especificado"):
        if not tem_permissao_acao(interaction, "canais") and not tem_permissao_acao(interaction, "clear"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff ou Gestão de Canais.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        await interaction.response.defer(ephemeral=(canal_alvo.id != interaction.channel.id))

        try:
            overwrites = canal_alvo.overwrites_for(interaction.guild.default_role)
            overwrites.send_messages = False
            await canal_alvo.set_permissions(interaction.guild.default_role, overwrite=overwrites, reason=f"Trancado por {interaction.user.name}: {motivo}")

            embed = discord.Embed(
                title="🔒  CANAL TRANCADO",
                description=(
                    f"> O canal {canal_alvo.mention} foi temporariamente trancado pela moderação.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.AVISO
            )
            embed.set_author(name=f"Controle de Canais • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed.add_field(name="🛡️  Moderador", value=interaction.user.mention, inline=True)
            embed.add_field(name="📋  Motivo", value=f"```fix\n{motivo}\n```", inline=False)
            embed.set_footer(text="Apenas a equipe de Staff pode digitar aqui no momento.", icon_url=interaction.user.display_avatar.url)
            embed.timestamp = discord.utils.utcnow()

            if canal_alvo.id == interaction.channel.id:
                await responder_interacao(interaction, embed=embed)
            else:
                await canal_alvo.send(embed=embed)
                await responder_interacao(interaction, f"🔒 Canal {canal_alvo.mention} trancado com sucesso.", ephemeral=True)

            cog_logs = self.bot.get_cog("Logs")
            if cog_logs:
                embed_log = discord.Embed(
                    title="🔒 Canal Trancado (Lock)",
                    description=f"O canal {canal_alvo.mention} foi trancado por {interaction.user.mention}.\n**Motivo:** {motivo}",
                    color=Cores.AVISO
                )
                embed_log.timestamp = discord.utils.utcnow()
                await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")

        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Falha ao Trancar", description="O bot não tem permissão para gerenciar permissões deste canal.", color=Cores.ERRO),
                ephemeral=True,
            )

    @app_commands.command(
        name="unlock",
        description="Destranca o canal de texto liberando o envio de mensagens."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(canal="Canal de texto que será destrancado (padrão: atual)")
    async def unlock(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        if not tem_permissao_acao(interaction, "canais") and not tem_permissao_acao(interaction, "clear"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff ou Gestão de Canais.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        await interaction.response.defer(ephemeral=(canal_alvo.id != interaction.channel.id))

        try:
            overwrites = canal_alvo.overwrites_for(interaction.guild.default_role)
            overwrites.send_messages = None
            await canal_alvo.set_permissions(interaction.guild.default_role, overwrite=overwrites, reason=f"Destrancado por {interaction.user.name}")

            embed = discord.Embed(
                title="🔓  CANAL DESTRANCADO",
                description=(
                    f"> O canal {canal_alvo.mention} foi destrancado com sucesso!\n\n"
                    "• O envio de mensagens foi liberado para todos os membros.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed.set_author(name=f"Controle de Canais • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed.set_footer(text=f"Liberado por {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            embed.timestamp = discord.utils.utcnow()

            if canal_alvo.id == interaction.channel.id:
                await responder_interacao(interaction, embed=embed)
            else:
                await canal_alvo.send(embed=embed)
                await responder_interacao(interaction, f"🔓 Canal {canal_alvo.mention} destrancado com sucesso.", ephemeral=True)

            cog_logs = self.bot.get_cog("Logs")
            if cog_logs:
                embed_log = discord.Embed(
                    title="🔓 Canal Destrancado (Unlock)",
                    description=f"O canal {canal_alvo.mention} foi liberado por {interaction.user.mention}.",
                    color=Cores.SUCESSO
                )
                embed_log.timestamp = discord.utils.utcnow()
                await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")

        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Falha ao Destrancar", description="O bot não tem permissão para gerenciar permissões deste canal.", color=Cores.ERRO),
                ephemeral=True,
            )

    @app_commands.command(
        name="slowmode",
        description="Define o modo lento do canal em segundos (0 para desligar)."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(
        segundos="Tempo de espera entre mensagens (0 a 21600 segundos)",
        canal="Canal de texto alvo (padrão: atual)"
    )
    async def slowmode(self, interaction: discord.Interaction, segundos: app_commands.Range[int, 0, 21600], canal: Optional[discord.TextChannel] = None):
        if not tem_permissao_acao(interaction, "canais") and not tem_permissao_acao(interaction, "clear"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff ou Gestão de Canais.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        segundos_clamped = max(0, min(21600, segundos))

        try:
            await canal_alvo.edit(slowmode_delay=segundos_clamped)
            status_txt = "desativado" if segundos_clamped == 0 else f"definido para **{segundos_clamped} segundos**"
            embed = discord.Embed(
                title="⏱️  MODO LENTO ATUALIZADO",
                description=(
                    f"> O modo lento em {canal_alvo.mention} foi {status_txt}.\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.INFO
            )
            embed.set_author(name=f"Controle de Canais • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed.set_footer(text=f"Definido por {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            embed.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed, auto_delete=TEMPO_DELETE_SUCESSO)

            cog_logs = self.bot.get_cog("Logs")
            if cog_logs and hasattr(cog_logs, "enviar_log"):
                embed_log = discord.Embed(
                    title="⏱️ Modo Lento Alterado",
                    description=f"O modo lento de {canal_alvo.mention} foi {status_txt} por {interaction.user.mention}.",
                    color=Cores.INFO,
                )
                embed_log.timestamp = discord.utils.utcnow()
                await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro", description=f"Não foi possível alterar o modo lento:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )


async def setup(bot):
    await bot.add_cog(Canais(bot))
