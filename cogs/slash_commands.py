import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, TEMPO_DELETE_ERRO, TEMPO_DELETE_SUCESSO
from utils.helpers import enviar_resposta, tentar_deletar_mensagem


class SlashCommands(commands.Cog):
    """Módulo com utilidades de Slash Commands e sincronização da árvore de comandos."""

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        name="ping",
        description="Verifica a latência e o tempo de resposta do bot."
    )
    async def ping(self, ctx):
        """Responde com a latência do bot no Discord."""
        await tentar_deletar_mensagem(ctx)
        import time
        t0 = time.time()
        if getattr(ctx, "interaction", None):
            await ctx.defer()
        t1 = time.time()

        latencia_ms = round(self.bot.latency * 1000)
        api_ms = round((t1 - t0) * 1000)

        embed = discord.Embed(
            title="🏓 Pong! Tudo Tranquilo por Aqui!",
            description=(
                f"Fala {ctx.author.mention}, tô suave e 100% online!\n\n"
                f"📡 **Latência do WebSocket:** `{latencia_ms}ms`\n"
                f"⚡ **Tempo de Resposta:** `{api_ms}ms`\n\n"
                "🎯 *Comandos Slash `/` ativos e sincronizados conforme as regras oficiais do Discord.*"
            ),
            color=Cores.SUCESSO
        )
        if self.bot.user and self.bot.user.display_avatar:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.set_footer(text="Cypher Neural Bot • Discord API")
        await enviar_resposta(ctx, embed=embed)

    @commands.hybrid_command(
        name="sync",
        description="Sincroniza os comandos Slash (/) com o Discord (Admin)."
    )
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @commands.has_permissions(administrator=True)
    @app_commands.describe(limpar_duplicados="Remove comandos antigos duplicados deste servidor")
    async def sync_comandos(self, ctx, limpar_duplicados: bool = False):
        """Sincroniza manualmente todos os comandos Slash (/) com o Discord."""
        await tentar_deletar_mensagem(ctx)

        if getattr(ctx, "interaction", None):
            await ctx.defer(ephemeral=True)

        try:
            msg_extra = ""
            if limpar_duplicados and ctx.guild:
                self.bot.tree.clear_commands(guild=ctx.guild)
                await self.bot.tree.sync(guild=ctx.guild)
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
            await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)

        except Exception as e:
            embed_erro = discord.Embed(
                title="❌ Erro na Sincronização",
                description=f"Ocorreu um erro ao sincronizar os comandos:\n`{e}`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)


async def setup(bot):
    await bot.add_cog(SlashCommands(bot))
