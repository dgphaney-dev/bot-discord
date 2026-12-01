import json
from pathlib import Path
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_CANAL_LOGS = Path(__file__).resolve().parent.parent / "data" / "logs_config.json"


def carregar_config_logs() -> dict:
    if not ARQUIVO_CANAL_LOGS.exists():
        return {}
    try:
        with open(ARQUIVO_CANAL_LOGS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_config_logs(dados: dict):
    ARQUIVO_CANAL_LOGS.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_CANAL_LOGS, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


class Logs(commands.Cog):
    """Módulo de logs e auditoria da Staff."""

    def __init__(self, bot):
        self.bot = bot
        self.config_logs = carregar_config_logs()

    @app_commands.command(
        name="setlogs",
        description="Define o canal oficial para auditoria e logs da moderação."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal de texto onde os logs serão enviados (padrão: atual)")
    async def setlogs(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        if not tem_permissao_acao(interaction, "logs"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff ou Logs configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        guild_id_str = str(interaction.guild.id)

        self.config_logs[guild_id_str] = canal_alvo.id
        salvar_config_logs(self.config_logs)

        embed = discord.Embed(
            title="📋 Canal de Logs Configurado",
            description=(
                f"O canal {canal_alvo.mention} agora é o canal oficial de **Auditoria & Logs** da Staff!\n\n"
                "Todas as ações de moderação (ban, kick, mute, warn, lock) serão registradas lá automaticamente."
            ),
            color=Cores.SUCESSO
        )
        embed.set_footer(text=f"Configurado por {interaction.user.name}")
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    async def enviar_log(self, guild: discord.Guild, embed: discord.Embed):
        """Envia um log para o canal configurado da guilda se houver."""
        if not guild:
            return
        canal_id = self.config_logs.get(str(guild.id))
        if not canal_id:
            return
        canal = guild.get_channel(canal_id)
        if canal:
            try:
                await canal.send(embed=embed)
            except Exception:
                pass


async def setup(bot):
    await bot.add_cog(Logs(bot))
