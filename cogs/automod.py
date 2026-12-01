import discord
from discord import app_commands
from discord.ext import commands
from config import Cores, TEMPO_DELETE_ERRO
from utils.helpers import enviar_resposta, tentar_deletar_mensagem


class AutoModCog(commands.Cog, name="AutoMod"):
    """Módulo responsável pelo gerenciamento de regras oficiais do AutoMod do Discord."""

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        name="automod",
        aliases=["configautomod", "regrasautomod"],
        description="Gerencia as regras oficiais do AutoMod nativo do Discord."
    )
    @commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    async def automod(self, ctx):
        """Abre o painel interativo de configuração de regras oficiais do AutoMod."""
        await tentar_deletar_mensagem(ctx)

        guild = ctx.guild
        try:
            regras = await guild.fetch_automod_rules()
        except discord.Forbidden:
            embed = discord.Embed(
                title="❌ Permissão Insuficiente",
                description="O bot precisa da permissão de **Gerenciar Servidor (Manage Server)** para gerenciar o AutoMod.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        embed = discord.Embed(
            title="🛡️  GERENCIADOR OFICIAL DE AUTOMOD",
            description=(
                f"Olá {ctx.author.mention}, configure as regras de moderação automática nativas do Discord!\n\n"
                "Ao utilizar a API oficial do Discord AutoMod, a proteção atua em tempo real sem depender da leitura de mensagens comuns.\n"
                "──────────────────────────────────────────────"
            ),
            color=Cores.PADRAO
        )

        if regras:
            regras_txt = "\n".join([f"• 🔒 **{r.name}** (`{'Ativo' if r.enabled else 'Desativado'}`)" for r in regras[:10]])
            embed.add_field(name=f"📋  Regras Ativas no Servidor ({len(regras)})", value=regras_txt, inline=False)
        else:
            embed.add_field(
                name="📋  Regras Ativas no Servidor",
                value="*Nenhuma regra oficial criada ainda. Use os botões abaixo para instalar as proteções recomendadas!*",
                inline=False
            )

        embed.add_field(
            name="⚡  Ações Rápidas Disponíveis",
            value=(
                "• 🚫 **Anti-Convites:** Bloqueia links de outros servidores (`discord.gg`)\n"
                "• 📢 **Anti-Mass Mention:** Bloqueia mensagens com mais de 5 menções\n"
                "• 🤬 **Anti-Spam / Palavrões:** Ativa o filtro nativo de linguagem ofensiva\n"
                "• 🗑️ **Remover Regras:** Exclui regras criadas pelo bot"
            ),
            inline=False
        )
        embed.set_footer(text="Requer permissão de Gerenciar Servidor • Discord AutoMod API")

        view = ViewPainelAutoMod(self, ctx.author)
        await enviar_resposta(ctx, embed=embed, view=view, ephemeral=True, delete_after=120)

    @automod.error
    async def automod_error(self, ctx, error):
        await tentar_deletar_mensagem(ctx)
        if isinstance(error, commands.MissingPermissions):
            embed = discord.Embed(
                title="❌ Permissão Negada",
                description="Você precisa ter permissão de `Gerenciar Servidor` para configurar o AutoMod.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)


class ViewPainelAutoMod(discord.ui.View):
    def __init__(self, cog: AutoModCog, autor: discord.Member):
        super().__init__(timeout=120)
        self.cog = cog
        self.autor = autor

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor.id and not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("❌ Apenas quem abriu o painel pode interagir.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Ativar Anti-Convites", emoji="🚫", style=discord.ButtonStyle.primary)
    async def btn_anti_convites(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        try:
            regras = await guild.fetch_automod_rules()
            nome_regra = "🛡️・Anti-Convites (Cypher)"
            if any(r.name == nome_regra or "Anti-Convites" in r.name for r in regras):
                await interaction.followup.send("⚠️ Esta regra já está ativa no servidor!", ephemeral=True)
                return

            await guild.create_automod_rule(
                name=nome_regra,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=discord.AutoModTrigger(
                    type=discord.AutoModRuleTriggerType.keyword,
                    keyword_filter=["*discord.gg/*", "*discord.com/invite/*", "*discordapp.com/invite/*"]
                ),
                actions=[
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.block_message,
                        custom_message="Divulgação de outros servidores não é permitida aqui."
                    )
                ],
                enabled=True,
                reason="AutoMod configurado pelo painel"
            )

            await interaction.followup.send("✅ Regra oficial de **Anti-Convites** instalada com sucesso!", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Não foi possível criar a regra: `{e}`", ephemeral=True)

    @discord.ui.button(label="Ativar Anti-Menção", emoji="📢", style=discord.ButtonStyle.primary)
    async def btn_anti_mencao(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        try:
            regras = await guild.fetch_automod_rules()
            nome_regra = "🛡️・Anti-Mass Mention (Cypher)"
            if any(r.name == nome_regra or "Anti-Mass Mention" in r.name for r in regras):
                await interaction.followup.send("⚠️ Esta regra já está ativa no servidor!", ephemeral=True)
                return

            await guild.create_automod_rule(
                name=nome_regra,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=discord.AutoModTrigger(
                    type=discord.AutoModRuleTriggerType.mention_spam,
                    mention_limit=5
                ),
                actions=[
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.block_message,
                        custom_message="Você mencionou muitos membros de uma vez."
                    )
                ],
                enabled=True,
                reason="AutoMod configurado pelo painel"
            )

            await interaction.followup.send("✅ Regra oficial de **Anti-Menção em Massa** (limite: 5) instalada!", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Não foi possível criar a regra: `{e}`", ephemeral=True)

    @discord.ui.button(label="Ativar Filtro Ofensas", emoji="🤬", style=discord.ButtonStyle.secondary)
    async def btn_anti_ofensas(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        try:
            regras = await guild.fetch_automod_rules()
            nome_regra = "🛡️・Filtro de Ofensas (Cypher)"
            if any(r.name == nome_regra or "Filtro de Ofensas" in r.name for r in regras):
                await interaction.followup.send("⚠️ Esta regra já está ativa no servidor!", ephemeral=True)
                return

            await guild.create_automod_rule(
                name=nome_regra,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=discord.AutoModTrigger(
                    type=discord.AutoModRuleTriggerType.keyword_preset,
                    presets=discord.AutoModPresets(profanity=True, insults=True, slurs=True)
                ),
                actions=[
                    discord.AutoModRuleAction(
                        type=discord.AutoModRuleActionType.block_message,
                        custom_message="Linguagem ofensiva bloqueada pelo AutoMod."
                    )
                ],
                enabled=True,
                reason="AutoMod configurado pelo painel"
            )

            await interaction.followup.send("✅ Regra oficial de **Filtro de Ofensas** instalada com sucesso!", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Não foi possível criar a regra: `{e}`", ephemeral=True)

    @discord.ui.button(label="Remover Regras do Bot", emoji="🗑️", style=discord.ButtonStyle.danger)
    async def btn_limpar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        try:
            regras = await guild.fetch_automod_rules()
            removidas = 0
            for r in regras:
                if "Cypher" in r.name or "Aspas Bot" in r.name:
                    await r.delete(reason="Regra removida pelo moderador")
                    removidas += 1

            if removidas > 0:
                await interaction.followup.send(f"🗑️ Foram removidas **{removidas}** regras criadas pelo bot.", ephemeral=True)
            else:
                await interaction.followup.send("ℹ️ Nenhuma regra criada pelo bot foi encontrada para remover.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Falha ao limpar regras: `{e}`", ephemeral=True)


async def setup(bot):
    await bot.add_cog(AutoModCog(bot))
