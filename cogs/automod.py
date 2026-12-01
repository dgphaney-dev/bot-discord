import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao


class AutoModCog(commands.Cog, name="AutoMod"):
    """Módulo responsável pelo gerenciamento de regras oficiais do AutoMod do Discord."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="automod",
        description="Gerencia as regras oficiais do AutoMod nativo do Discord."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def automod(self, interaction: discord.Interaction):
        guild = interaction.guild
        try:
            regras = await guild.fetch_automod_rules()
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente",
                    description="O bot precisa da permissão de **Gerenciar Servidor (Manage Server)** para gerenciar o AutoMod.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="🛡️  GERENCIADOR OFICIAL DE AUTOMOD",
            description=(
                f"Olá {interaction.user.mention}, configure as regras de moderação automática nativas do Discord!\n\n"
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
                "• 🤬 **Filtro de Ofensas:** Ativa o filtro nativo de linguagem ofensiva\n"
                "• 🗑️ **Remover Regras:** Exclui regras criadas pelo bot"
            ),
            inline=False
        )
        embed.set_footer(text="Requer permissão de Gerenciar Servidor • Discord AutoMod API")

        view = ViewPainelAutoMod(self, interaction.user)
        await responder_interacao(interaction, embed=embed, view=view, ephemeral=True)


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
