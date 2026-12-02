from collections import defaultdict, deque
import datetime
import json
from pathlib import Path
import time
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao

ARQUIVO_ANTIRAID = Path(__file__).resolve().parent.parent / "data" / "antiraid.json"

PADRAO_ANTIRAID = {
    "antibot": False,
    "antinuke": True,
    "antiraid_join": True,
    "idade_minima_dias": 0,  # 0 = desativado
}


def carregar_antiraid() -> dict:
    if not ARQUIVO_ANTIRAID.exists():
        return {}
    try:
        with open(ARQUIVO_ANTIRAID, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_antiraid(dados: dict):
    ARQUIVO_ANTIRAID.parent.mkdir(parents=True, exist_ok=True)
    temp = ARQUIVO_ANTIRAID.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)
    temp.replace(ARQUIVO_ANTIRAID)


class ModalIdadeConta(discord.ui.Modal, title="📅 Idade Mínima da Conta"):
    dias = discord.ui.TextInput(
        label="Dias mínimos desde criação da conta (0 = off)",
        placeholder="Ex: 7 (expulsa contas com menos de 7 dias)",
        max_length=4,
        required=True,
    )

    def __init__(self, view_pai):
        super().__init__()
        self.view_pai = view_pai

    async def on_submit(self, interaction: discord.Interaction):
        try:
            valor = max(0, min(3650, int(self.dias.value.strip())))
        except ValueError:
            await interaction.response.send_message("❌ Digite um número inteiro válido (ex: 0, 3, 7, 30).", ephemeral=True)
            return

        cfg = self.view_pai.cog.obter_cfg(interaction.guild.id)
        cfg["idade_minima_dias"] = valor
        salvar_antiraid(self.view_pai.cog.configs)

        await interaction.response.edit_message(embed=self.view_pai.gerar_embed(), view=self.view_pai)


class ViewPainelAntiRaid(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, autor_id: int):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id
        self._atualizar_botoes()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Apenas Administradores podem alterar o Anti-Raid.", ephemeral=True)
            return False
        return True

    def _atualizar_botoes(self):
        cfg = self.cog.obter_cfg(self.guild.id)
        self.btn_antibot.style = discord.ButtonStyle.success if cfg["antibot"] else discord.ButtonStyle.secondary
        self.btn_antinuke.style = discord.ButtonStyle.success if cfg["antinuke"] else discord.ButtonStyle.secondary
        self.btn_antiraid.style = discord.ButtonStyle.success if cfg["antiraid_join"] else discord.ButtonStyle.secondary

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog.obter_cfg(self.guild.id)
        idade = cfg.get("idade_minima_dias", 0)
        idade_txt = f"`{idade} dia(s)`" if idade > 0 else "`Desativado (0d)`"

        embed = discord.Embed(
            title="🛡️  CENTRAL ANTI-RAID & ANTI-NUKE",
            description=(
                f"> Configure as defesas automáticas de segurança de **{self.guild.name}**.\n\n"
                f"• 🤖 **Anti-Bot (Apenas Dono adiciona bots):** `{'ATIVADO' if cfg['antibot'] else 'DESATIVADO'}`\n"
                f"• ☢️ **Anti-Nuke (Exclusão em massa canais/cargos):** `{'ATIVADO' if cfg['antinuke'] else 'DESATIVADO'}`\n"
                f"• 🚨 **Anti-Mass Join (Detectar flood de entradas):** `{'ATIVADO' if cfg['antiraid_join'] else 'DESATIVADO'}`\n"
                f"• 📅 **Idade Mínima da Conta:** {idade_txt}\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text="Todos os alertas de segurança são enviados para o canal de /setlogs")
        return embed

    @discord.ui.button(label="Anti-Bot", emoji="🤖", style=discord.ButtonStyle.secondary)
    async def btn_antibot(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = self.cog.obter_cfg(self.guild.id)
        cfg["antibot"] = not cfg["antibot"]
        salvar_antiraid(self.cog.configs)
        self._atualizar_botoes()
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @discord.ui.button(label="Anti-Nuke", emoji="☢️", style=discord.ButtonStyle.success)
    async def btn_antinuke(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = self.cog.obter_cfg(self.guild.id)
        cfg["antinuke"] = not cfg["antinuke"]
        salvar_antiraid(self.cog.configs)
        self._atualizar_botoes()
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @discord.ui.button(label="Anti-Mass Join", emoji="🚨", style=discord.ButtonStyle.success)
    async def btn_antiraid(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = self.cog.obter_cfg(self.guild.id)
        cfg["antiraid_join"] = not cfg["antiraid_join"]
        salvar_antiraid(self.cog.configs)
        self._atualizar_botoes()
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @discord.ui.button(label="Idade Mínima Conta", emoji="📅", style=discord.ButtonStyle.primary)
    async def btn_idade(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ModalIdadeConta(self))


class AntiRaid(commands.Cog):
    """Sistema de proteção Anti-Raid, Anti-Bot e Anti-Nuke."""

    def __init__(self, bot):
        self.bot = bot
        self.configs = carregar_antiraid()
        self.joins_recentes: dict[int, deque] = defaultdict(lambda: deque(maxlen=20))
        self.acoes_nuke: dict[tuple[int, int], deque] = defaultdict(lambda: deque(maxlen=10))
        self.alerta_raid_cooldown: dict[int, float] = {}

    def obter_cfg(self, guild_id: int) -> dict:
        gid = str(guild_id)
        if gid not in self.configs:
            self.configs[gid] = dict(PADRAO_ANTIRAID)
        for k, v in PADRAO_ANTIRAID.items():
            self.configs[gid].setdefault(k, v)
        return self.configs[gid]

    async def _enviar_alerta(self, guild: discord.Guild, titulo: str, descricao: str, cor: discord.Color):
        cog_logs = self.bot.get_cog("Logs")
        if cog_logs:
            embed = discord.Embed(title=titulo, description=descricao, color=cor)
            embed.timestamp = discord.utils.utcnow()
            await cog_logs.enviar_log(guild, embed, categoria="operacoes")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        cfg = self.obter_cfg(guild.id)

        # 1. Proteção Anti-Bot (apenas o Dono do servidor pode adicionar bots)
        if member.bot and cfg.get("antibot"):
            adicionado_por_dono = False
            try:
                async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.bot_add):
                    if entry.target and entry.target.id == member.id:
                        if entry.user and entry.user.id == guild.owner_id:
                            adicionado_por_dono = True
                        break
            except Exception:
                pass

            if not adicionado_por_dono:
                try:
                    await member.kick(reason="Anti-Bot ativo: bot adicionado sem autorização do Dono")
                    await self._enviar_alerta(
                        guild,
                        "🤖 Bot Bloqueado pelo Anti-Bot",
                        f"O bot **{member.name}** (`{member.id}`) foi expulso automaticamente pois não foi adicionado pelo Dono do Servidor.",
                        Cores.ERRO,
                    )
                    return
                except Exception:
                    pass

        if member.bot:
            return

        # 2. Idade Mínima da Conta
        idade_min = cfg.get("idade_minima_dias", 0)
        if idade_min > 0:
            idade_conta = (discord.utils.utcnow() - member.created_at).days
            if idade_conta < idade_min:
                try:
                    await member.send(
                        f"⚠️ Sua conta tem apenas **{idade_conta} dia(s)** e o servidor **{guild.name}** exige no mínimo **{idade_min} dia(s)**."
                    )
                except Exception:
                    pass
                try:
                    await member.kick(reason=f"Anti-Raid: Conta nova ({idade_conta}d < {idade_min}d)")
                    await self._enviar_alerta(
                        guild,
                        "📅 Conta Nova Bloqueada",
                        f"{member.mention} (`{member.id}`) foi expulso por ter conta com **{idade_conta} dia(s)** (mínimo: `{idade_min}d`).",
                        Cores.AVISO,
                    )
                    return
                except Exception:
                    pass

        # 3. Anti-Mass Join (Detecção de Raid por fluxo de entradas)
        if cfg.get("antiraid_join"):
            agora = time.time()
            fila = self.joins_recentes[guild.id]
            fila.append(agora)
            recentes = [t for t in fila if agora - t <= 10.0]
            if len(recentes) >= 6 and (agora - self.alerta_raid_cooldown.get(guild.id, 0) > 60):
                self.alerta_raid_cooldown[guild.id] = agora
                await self._enviar_alerta(
                    guild,
                    "🚨 ALERTA DE POSSÍVEL RAID DETECTADA",
                    (
                        f"Entraram **{len(recentes)} membros nos últimos 10 segundos**!\n"
                        "💡 Use `/lockserver` caso queira trancar imediatamente todos os canais."
                    ),
                    Cores.ERRO,
                )

    async def _verificar_nuke_acao(self, guild: discord.Guild, action_type: discord.AuditLogAction, alvo_nome: str):
        cfg = self.obter_cfg(guild.id)
        if not cfg.get("antinuke"):
            return

        executor = None
        try:
            async for entry in guild.audit_logs(limit=2, action=action_type):
                if (discord.utils.utcnow() - entry.created_at).total_seconds() <= 10:
                    executor = entry.user
                    break
        except Exception:
            return

        if not executor or executor.id in (guild.owner_id, self.bot.user.id):
            return

        agora = time.time()
        chave = (guild.id, executor.id)
        fila = self.acoes_nuke[chave]
        fila.append(agora)
        recentes = [t for t in fila if agora - t <= 30.0]

        if len(recentes) >= 3:
            membro_exec = guild.get_member(executor.id)
            acao_tomada = "Alerta enviado à equipe."
            if membro_exec and membro_exec.top_role < guild.me.top_role:
                try:
                    cargos_remover = [r for r in membro_exec.roles if not r.is_default() and not r.managed and r < guild.me.top_role]
                    if cargos_remover:
                        await membro_exec.remove_roles(*cargos_remover, reason="Anti-Nuke: exclusão em massa detectada")
                        acao_tomada = "Todos os cargos perigosos do executor foram removidos!"
                except Exception:
                    pass

            await self._enviar_alerta(
                guild,
                "☢️ ATIVIDADE SUSPEITA DE NUKE DETECTADA!",
                (
                    f"• **Executor:** {executor.mention} (`{executor.id}`)\n"
                    f"• **Ação:** Deletou **{len(recentes)}** itens em <30s (último: `{alvo_nome}`)\n"
                    f"• **Medida Automática:** {acao_tomada}"
                ),
                Cores.ERRO,
            )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._verificar_nuke_acao(channel.guild, discord.AuditLogAction.channel_delete, f"#{channel.name}")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._verificar_nuke_acao(role.guild, discord.AuditLogAction.role_delete, f"@{role.name}")

    @app_commands.command(
        name="antiraid",
        description="Abre o painel de proteção Anti-Raid, Anti-Bot e Anti-Nuke."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def antiraid(self, interaction: discord.Interaction):
        view = ViewPainelAntiRaid(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)


async def setup(bot):
    await bot.add_cog(AntiRaid(bot))
