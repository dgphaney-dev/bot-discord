import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao


class SlashCommands(commands.Cog):
    """Módulo com utilidades de Slash Commands e sincronização da árvore de comandos."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="ping",
        description="Verifica a latência e o tempo de resposta do bot."
    )
    async def ping(self, interaction: discord.Interaction):
        import time
        t0 = time.time()
        await interaction.response.defer()
        t1 = time.time()

        latencia_ms = round(self.bot.latency * 1000)
        api_ms = round((t1 - t0) * 1000)

        embed = discord.Embed(
            title="🏓 Pong! Tudo Tranquilo por Aqui!",
            description=(
                f"Fala {interaction.user.mention}, tô suave e 100% online!\n\n"
                f"📡 **Latência do WebSocket:** `{latencia_ms}ms`\n"
                f"⚡ **Tempo de Resposta:** `{api_ms}ms`\n\n"
                "🎯 *Comandos Slash (`/`) ativos — sem prefixo, 100% conforme as regras do Discord.*"
            ),
            color=Cores.SUCESSO
        )
        if self.bot.user and self.bot.user.display_avatar:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.set_footer(text="Cypher Neural Bot • Discord API")
        await responder_interacao(interaction, embed=embed)

    @app_commands.command(
        name="sync",
        description="Sincroniza os comandos Slash (/) com o Discord (Admin)."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(limpar_duplicados="Remove comandos antigos duplicados deste servidor")
    async def sync_comandos(self, interaction: discord.Interaction, limpar_duplicados: bool = False):
        await interaction.response.defer(ephemeral=True)

        try:
            msg_extra = ""
            if limpar_duplicados and interaction.guild:
                self.bot.tree.clear_commands(guild=interaction.guild)
                await self.bot.tree.sync(guild=interaction.guild)
                msg_extra = "\n🧹 Comandos duplicados locais do servidor foram limpos!"

            sincronizados_global = await self.bot.tree.sync()

            embed_sucesso = discord.Embed(
                title="✨ Comandos Slash Sincronizados!",
                description=(
                    f"Foram sincronizados **{len(sincronizados_global)} comandos** globalmente com sucesso!{msg_extra}\n\n"
                    "🎉 Todos os comandos já estão disponíveis digitando `/` no chat."
                ),
                color=Cores.SUCESSO
            )
            await responder_interacao(interaction, embed=embed_sucesso, ephemeral=True)

        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Erro na Sincronização",
                    description=f"Ocorreu um erro ao sincronizar os comandos:\n`{e}`",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )


async def setup(bot):
    await bot.add_cog(SlashCommands(bot))
