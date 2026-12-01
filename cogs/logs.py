import json
from pathlib import Path
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao

ARQUIVO_CANAL_LOGS = Path(__file__).resolve().parent.parent / "data" / "logs_config.json"

FILTROS_PADRAO = {
    "membros": True,
    "canais": True,
    "cargos": True,
    "bans": True,
    "voz": False,
}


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


class ViewConfigLogs(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, autor_id: int):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id
        self._atualizar_cores()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Apenas quem abriu o painel pode alterar.", ephemeral=True)
            return False
        return True

    def _atualizar_cores(self):
        filtros = self.cog.obter_filtros(self.guild.id)
        self.btn_membros.style = discord.ButtonStyle.success if filtros["membros"] else discord.ButtonStyle.secondary
        self.btn_canais.style = discord.ButtonStyle.success if filtros["canais"] else discord.ButtonStyle.secondary
        self.btn_cargos.style = discord.ButtonStyle.success if filtros["cargos"] else discord.ButtonStyle.secondary
        self.btn_bans.style = discord.ButtonStyle.success if filtros["bans"] else discord.ButtonStyle.secondary
        self.btn_voz.style = discord.ButtonStyle.success if filtros["voz"] else discord.ButtonStyle.secondary

    def gerar_embed(self) -> discord.Embed:
        canal_id = self.cog.obter_canal_id(self.guild.id)
        canal = self.guild.get_channel(canal_id) if canal_id else None
        filtros = self.cog.obter_filtros(self.guild.id)

        embed = discord.Embed(
            title="📋  AUDITORIA AUTOMÁTICA DE EVENTOS",
            description=(
                f"> **Canal de Logs Atual:** {canal.mention if canal else '*Nenhum — use `/setlogs` primeiro*'}\n\n"
                f"• 👥 **Entradas e Saídas:** `{'ATIVO' if filtros['membros'] else 'DESATIVADO'}`\n"
                f"• 📁 **Canais (Criar/Deletar):** `{'ATIVO' if filtros['canais'] else 'DESATIVADO'}`\n"
                f"• 🏷️ **Cargos / Apelidos em Membros:** `{'ATIVO' if filtros['cargos'] else 'DESATIVADO'}`\n"
                f"• 🔨 **Bans / Unbans Externos:** `{'ATIVO' if filtros['bans'] else 'DESATIVADO'}`\n"
                f"• 🔊 **Movimentação em Calls (Voz):** `{'ATIVO' if filtros['voz'] else 'DESATIVADO'}`\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text="Clique nos botões abaixo para ativar ou desativar cada categoria")
        return embed

    async def _toggle(self, interaction: discord.Interaction, chave: str):
        filtros = self.cog.obter_filtros(self.guild.id)
        filtros[chave] = not filtros[chave]
        salvar_config_logs(self.cog.config_logs)
        self._atualizar_cores()
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @discord.ui.button(label="Membros", emoji="👥", style=discord.ButtonStyle.success)
    async def btn_membros(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "membros")

    @discord.ui.button(label="Canais", emoji="📁", style=discord.ButtonStyle.success)
    async def btn_canais(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "canais")

    @discord.ui.button(label="Cargos/Nicks", emoji="🏷️", style=discord.ButtonStyle.success)
    async def btn_cargos(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "cargos")

    @discord.ui.button(label="Bans", emoji="🔨", style=discord.ButtonStyle.success)
    async def btn_bans(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "bans")

    @discord.ui.button(label="Voz (Calls)", emoji="🔊", style=discord.ButtonStyle.secondary)
    async def btn_voz(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "voz")


class Logs(commands.Cog):
    """Módulo de logs e auditoria automática da Staff."""

    def __init__(self, bot):
        self.bot = bot
        self.config_logs = carregar_config_logs()

    def obter_canal_id(self, guild_id: int) -> int | None:
        val = self.config_logs.get(str(guild_id))
        if isinstance(val, int):
            return val
        if isinstance(val, dict):
            return val.get("canal_id")
        return None

    def obter_filtros(self, guild_id: int) -> dict:
        gid = str(guild_id)
        val = self.config_logs.get(gid)
        if isinstance(val, int):
            self.config_logs[gid] = {"canal_id": val, "filtros": dict(FILTROS_PADRAO)}
        elif not isinstance(val, dict):
            self.config_logs[gid] = {"canal_id": None, "filtros": dict(FILTROS_PADRAO)}
        filtros = self.config_logs[gid].setdefault("filtros", dict(FILTROS_PADRAO))
        for k, v in FILTROS_PADRAO.items():
            filtros.setdefault(k, v)
        return filtros

    @app_commands.command(
        name="setlogs",
        description="Define o canal oficial para auditoria e logs da moderação."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal de texto onde os logs serão enviados (padrão: atual)")
    async def setlogs(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        if not tem_permissao_acao(interaction, "logs") and not interaction.user.guild_permissions.manage_guild:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa possuir cargo de Staff, Logs ou `Gerenciar Servidor`.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        gid = str(interaction.guild.id)
        filtros_atuais = self.obter_filtros(interaction.guild.id)
        self.config_logs[gid] = {"canal_id": canal_alvo.id, "filtros": filtros_atuais}
        salvar_config_logs(self.config_logs)

        embed = discord.Embed(
            title="📋 Canal de Logs Configurado",
            description=(
                f"O canal {canal_alvo.mention} agora é o canal oficial de **Auditoria & Logs**!\n\n"
                "• Todas as ações de moderação e eventos configurados serão registrados lá.\n"
                "• Use `/logs_config` para escolher quais eventos automáticos deseja monitorar."
            ),
            color=Cores.SUCESSO,
        )
        embed.set_footer(text=f"Configurado por {interaction.user.name}")
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    @app_commands.command(
        name="logs_config",
        description="Ativa ou desativa categorias de logs automáticos de eventos do servidor."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def logs_config(self, interaction: discord.Interaction):
        if not tem_permissao_acao(interaction, "logs") and not interaction.user.guild_permissions.manage_guild:
            await responder_interacao(interaction, "❌ Sem permissão para configurar logs.", ephemeral=True)
            return

        view = ViewConfigLogs(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    async def enviar_log(self, guild: discord.Guild, embed: discord.Embed):
        if not guild:
            return
        canal_id = self.obter_canal_id(guild.id)
        if not canal_id:
            return
        canal = guild.get_channel(canal_id)
        if canal:
            try:
                await canal.send(embed=embed)
            except Exception:
                pass

    # ========================================================
    # LISTENERS DE AUDITORIA AUTOMÁTICA
    # ========================================================
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if not self.obter_filtros(member.guild.id).get("membros"):
            return
        criado_ts = int(member.created_at.timestamp())
        embed = discord.Embed(
            title="📥 Membro Entrou",
            description=(
                f"• **Usuário:** {member.mention} (`@{member.name}`)\n"
                f"• **ID:** `{member.id}`\n"
                f"• **Conta Criada:** <t:{criado_ts}:R>"
            ),
            color=Cores.SUCESSO,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if not self.obter_filtros(member.guild.id).get("membros"):
            return
        cargos = [r.mention for r in member.roles if not r.is_default()]
        embed = discord.Embed(
            title="📤 Membro Saiu",
            description=(
                f"• **Usuário:** {member.mention} (`@{member.name}`)\n"
                f"• **ID:** `{member.id}`\n"
                f"• **Cargos que possuía:** {', '.join(cargos[:10]) if cargos else '*Nenhum*'}"
            ),
            color=Cores.AVISO,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        if not self.obter_filtros(channel.guild.id).get("canais"):
            return
        embed = discord.Embed(
            title="📁 Canal Criado",
            description=f"• **Canal:** {channel.mention} (`#{channel.name}`)\n• **ID:** `{channel.id}`",
            color=Cores.SUCESSO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(channel.guild, embed)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        if not self.obter_filtros(channel.guild.id).get("canais"):
            return
        embed = discord.Embed(
            title="🗑️ Canal Deletado",
            description=f"• **Nome:** `#{channel.name}`\n• **ID:** `{channel.id}`",
            color=Cores.ERRO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(channel.guild, embed)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if not self.obter_filtros(after.guild.id).get("cargos"):
            return

        adicionados = [r for r in after.roles if r not in before.roles and not r.is_default()]
        removidos = [r for r in before.roles if r not in after.roles and not r.is_default()]
        if adicionados or removidos:
            partes = [f"• **Membro:** {after.mention} (`{after.id}`)"]
            if adicionados:
                partes.append(f"• **➕ Cargos Adicionados:** {', '.join(r.mention for r in adicionados)}")
            if removidos:
                partes.append(f"• **➖ Cargos Removidos:** {', '.join(r.mention for r in removidos)}")
            embed = discord.Embed(title="🏷️ Cargos Atualizados", description="\n".join(partes), color=Cores.INFO)
            embed.timestamp = discord.utils.utcnow()
            await self.enviar_log(after.guild, embed)

        if before.nick != after.nick:
            embed = discord.Embed(
                title="✏️ Apelido Alterado",
                description=(
                    f"• **Membro:** {after.mention}\n"
                    f"• **Antes:** `{before.nick or before.name}`\n"
                    f"• **Depois:** `{after.nick or after.name}`"
                ),
                color=Cores.INFO,
            )
            embed.timestamp = discord.utils.utcnow()
            await self.enviar_log(after.guild, embed)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        if not self.obter_filtros(guild.id).get("bans"):
            return
        embed = discord.Embed(
            title="🔨 Usuário Banido (Evento)",
            description=f"• **Usuário:** {user.mention} (`@{user.name}`)\n• **ID:** `{user.id}`",
            color=Cores.ERRO,
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(guild, embed)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        if not self.obter_filtros(guild.id).get("bans"):
            return
        embed = discord.Embed(
            title="🕊️ Usuário Desbanido (Evento)",
            description=f"• **Usuário:** {user.mention} (`@{user.name}`)\n• **ID:** `{user.id}`",
            color=Cores.SUCESSO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(guild, embed)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot or not self.obter_filtros(member.guild.id).get("voz"):
            return
        if before.channel == after.channel:
            return
        if not before.channel and after.channel:
            desc = f"{member.mention} entrou na call {after.channel.mention}."
            titulo = "🔊 Entrou em Call"
        elif before.channel and not after.channel:
            desc = f"{member.mention} saiu da call {before.channel.mention}."
            titulo = "🔇 Saiu da Call"
        else:
            desc = f"{member.mention} mudou de {before.channel.mention} para {after.channel.mention}."
            titulo = "🔁 Trocou de Call"
        embed = discord.Embed(title=titulo, description=desc, color=Cores.INFO)
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed)


async def setup(bot):
    await bot.add_cog(Logs(bot))
