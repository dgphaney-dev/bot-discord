import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, LIMITE_PURGE_MAX
from utils.helpers import responder_interacao, tem_permissao_acao


class Limpar(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="clear",
        description="Limpa uma quantidade específica de mensagens do canal atual."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(quantidade="Quantidade de mensagens para apagar (1 a 500)")
    async def clear(self, interaction: discord.Interaction, quantidade: app_commands.Range[int, 1, 500]):
        if not tem_permissao_acao(interaction, "clear"):
            embed = discord.Embed(
                title="❌ Permissão Negada",
                description="Você precisa possuir o cargo autorizado de Staff ou Clear para limpar o chat.",
                color=Cores.ERRO
            )
            await responder_interacao(interaction, embed=embed, ephemeral=True)
            return

        if quantidade <= 0 or quantidade > LIMITE_PURGE_MAX:
            embed = discord.Embed(
                title="⚠️ Quantidade Inválida",
                description=f"Informe um número entre **1** e **{LIMITE_PURGE_MAX}**.",
                color=Cores.AVISO
            )
            await responder_interacao(interaction, embed=embed, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        try:
            apagadas = await interaction.channel.purge(limit=quantidade)
            total_apagadas = len(apagadas)

            embed = discord.Embed(
                title="🧹  LIMPEZA DE CHAT CONCLUÍDA",
                description=(
                    f"> Foram removidas **{total_apagadas} mensagens** no canal {interaction.channel.mention}!\n\n"
                    "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
                ),
                color=Cores.SUCESSO
            )
            embed.set_author(name=f"Faxina de Mensagens • {interaction.guild.name}", icon_url=interaction.guild.icon.url if interaction.guild.icon else None)
            embed.add_field(name="🗑️  Mensagens Apagadas", value=f"```fix\n{total_apagadas} msgs\n```", inline=True)
            embed.add_field(name="🛡️  Moderador", value=f"{interaction.user.mention}\n`@{interaction.user.name}`", inline=True)

            if interaction.guild.icon:
                embed.set_thumbnail(url=interaction.guild.icon.url)

            embed.set_footer(text=f"{interaction.guild.name} • Limpeza segura", icon_url=interaction.user.display_avatar.url)
            embed.timestamp = discord.utils.utcnow()
            await responder_interacao(interaction, embed=embed, ephemeral=True)

            cog_logs = self.bot.get_cog("Logs")
            if cog_logs and hasattr(cog_logs, "enviar_log"):
                embed_log = discord.Embed(
                    title="🧹 Limpeza de Chat (/clear)",
                    description=(
                        f"• **Canal:** {interaction.channel.mention}\n"
                        f"• **Mensagens Apagadas:** `{total_apagadas}`\n"
                        f"• **Moderador:** {interaction.user.mention}"
                    ),
                    color=Cores.AVISO,
                )
                embed_log.timestamp = discord.utils.utcnow()
                await cog_logs.enviar_log(interaction.guild, embed_log, categoria="mod")

        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente do Bot",
                    description="Eu não tenho a permissão de `Gerenciar Mensagens` neste canal.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
        except discord.HTTPException as e:
            if "14 days old" in str(e):
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(
                        title="⚠️ Limitação do Discord",
                        description="O Discord impede a remoção em massa de mensagens enviadas há mais de **14 dias**.",
                        color=Cores.AVISO,
                    ),
                    ephemeral=True,
                )
            else:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao limpar o chat:\n`{e}`", color=Cores.ERRO),
                    ephemeral=True,
                )


async def setup(bot):
    await bot.add_cog(Limpar(bot))
