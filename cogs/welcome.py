import json
from pathlib import Path
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_WELCOME = Path(__file__).resolve().parent.parent / "data" / "welcome_config.json"


def carregar_config_welcome() -> dict:
    if not ARQUIVO_WELCOME.exists():
        return {}
    try:
        with open(ARQUIVO_WELCOME, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_config_welcome(dados: dict):
    ARQUIVO_WELCOME.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_WELCOME, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


class Welcome(commands.Cog):
    """Sistema de Boas-Vindas e Auto-Role."""

    def __init__(self, bot):
        self.bot = bot
        self.config_welcome = carregar_config_welcome()

    @app_commands.command(
        name="setwelcome",
        description="Define o canal para mensagens de boas-vindas aos novos membros."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal de texto de boas-vindas (padrão: atual)")
    async def setwelcome(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        if not tem_permissao_acao(interaction, "welcome"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de cargo de Staff ou Boas-Vindas configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        guild_id_str = str(interaction.guild.id)

        if guild_id_str not in self.config_welcome:
            self.config_welcome[guild_id_str] = {}

        self.config_welcome[guild_id_str]["canal_id"] = canal_alvo.id
        salvar_config_welcome(self.config_welcome)

        embed = discord.Embed(
            title="👋 Canal de Boas-Vindas Definido",
            description=f"O canal {canal_alvo.mention} agora receberá as boas-vindas de novos membros!",
            color=Cores.SUCESSO
        )
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    @app_commands.command(
        name="setautorole",
        description="Define ou desativa o cargo automático para novos membros."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(cargo="Cargo automático (deixe vazio para desativar)")
    async def setautorole(self, interaction: discord.Interaction, cargo: Optional[discord.Role] = None):
        if not tem_permissao_acao(interaction, "welcome"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de cargo de Staff ou Boas-Vindas configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        guild_id_str = str(interaction.guild.id)
        if guild_id_str not in self.config_welcome:
            self.config_welcome[guild_id_str] = {}

        if cargo is None:
            self.config_welcome[guild_id_str].pop("autorole_id", None)
            salvar_config_welcome(self.config_welcome)
            await responder_interacao(interaction, "🗑️ Auto-Role desativado com sucesso.", ephemeral=True)
            return

        if cargo >= interaction.guild.me.top_role:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Hierarquia Insuficiente", description="O cargo escolhido é igual ou superior ao meu cargo mais alto.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        self.config_welcome[guild_id_str]["autorole_id"] = cargo.id
        salvar_config_welcome(self.config_welcome)

        embed = discord.Embed(
            title="🏷️ Auto-Role Configurado",
            description=f"Novos membros receberão automaticamente o cargo {cargo.mention} ao entrar no servidor!",
            color=Cores.SUCESSO
        )
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        cfg = self.config_welcome.get(str(guild.id), {})

        autorole_id = cfg.get("autorole_id")
        if autorole_id and guild.me.guild_permissions.manage_roles:
            role = guild.get_role(autorole_id)
            if role and role < guild.me.top_role:
                try:
                    await member.add_roles(role, reason="Auto-Role de boas-vindas")
                except Exception:
                    pass

        canal_id = cfg.get("canal_id")
        if canal_id:
            canal = guild.get_channel(canal_id)
            if canal:
                criado_ts = int(member.created_at.timestamp())
                embed = discord.Embed(
                    title=f"🎉  BEM-VINDO(A) AO {guild.name.upper()}!",
                    description=(
                        f"> Olá {member.mention}, estamos muito felizes com a sua chegada!\n\n"
                        f"• 👥 **Posição de Entrada:** Você é o membro **#{guild.member_count}**\n"
                        f"• 📅 **Conta Criada:** <t:{criado_ts}:R>\n\n"
                        "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n"
                        "✨ *Leia as regras e divirta-se nos canais de texto e voz!*"
                    ),
                    color=Cores.PADRAO
                )
                embed.set_author(name=f"Novo Membro • {member.name}", icon_url=member.display_avatar.url)
                if member.display_avatar:
                    embed.set_thumbnail(url=member.display_avatar.url)
                if guild.icon:
                    embed.set_footer(text=f"{guild.name} • Comunidade Oficial", icon_url=guild.icon.url)
                embed.timestamp = discord.utils.utcnow()
                try:
                    await canal.send(content=f"👋 Olá {member.mention}!", embed=embed)
                except Exception:
                    pass


async def setup(bot):
    await bot.add_cog(Welcome(bot))
