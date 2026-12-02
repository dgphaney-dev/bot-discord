import asyncio
import time
from pathlib import Path
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import Cores
from utils.helpers import (
    formatar_segundos,
    obter_cargo_permissao,
    responder_interacao,
    tem_permissao_acao,
)
from utils.v2_helpers import carregar_json_seguro, salvar_json_seguro

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ARQUIVO_CANAL_LOGS = DATA_DIR / "logs_config.json"
ARQUIVO_PLANTAO = DATA_DIR / "plantao_staff.json"

CATEGORIA_LOGS_PADRAO = "🔨 ・ moderação"

CANAIS_LOGS_PADRAO = [
    {
        "chave": "mutes",
        "nome": "🔇・mutes",
        "publico_leitura": True,
        "topico": "Registro de silenciamentos (mutes, timeouts e unmutes).",
    },
    {
        "chave": "banimentos",
        "nome": "⛔・banimentos",
        "publico_leitura": True,
        "topico": "Registro de banimentos, hackbans, softbans e desbanimentos.",
    },
    {
        "chave": "geral",
        "nome": "📋・logs-geral",
        "publico_leitura": False,
        "topico": "Auditoria geral do servidor: canais, cargos, apelidos e mensagens.",
    },
    {
        "chave": "call",
        "nome": "📋・logs-call",
        "publico_leitura": False,
        "topico": "Movimentação em canais de voz (entrar, sair, trocar de call, mute/deaf).",
    },
    {
        "chave": "mod",
        "nome": "📋・logs-mod",
        "publico_leitura": False,
        "topico": "Ações de moderação: kicks, warns, limpeza de chat, lock e unlock.",
    },
    {
        "chave": "tickets",
        "nome": "📋・logs-tickets",
        "publico_leitura": False,
        "topico": "Logs e transcripts de tickets e atendimentos encerrados.",
    },
    {
        "chave": "entrou_serv",
        "nome": "📋・logs-entrou-serv",
        "publico_leitura": False,
        "topico": "Registro de novos membros que entraram no servidor.",
    },
    {
        "chave": "saiu_serv",
        "nome": "📋・logs-saiu-serv",
        "publico_leitura": False,
        "topico": "Registro de membros que saíram do servidor e seus cargos.",
    },
    {
        "chave": "recrutamento",
        "nome": "📋・logs-recrutamento",
        "publico_leitura": False,
        "topico": "Logs e transcripts de candidaturas do painel Seja Staff.",
    },
    {
        "chave": "seja_influencer",
        "nome": "📋・logs-seja-influencer",
        "publico_leitura": False,
        "topico": "Logs e transcripts de solicitações do painel Seja Influencer.",
    },
    {
        "chave": "operacoes",
        "nome": "📋・logs-geral-de-operações",
        "publico_leitura": False,
        "topico": "Operações admin, anti-raid, VIP, verificação, migração e notificações.",
    },
    {
        "chave": "plantao",
        "nome": "📋・logs-plantão",
        "publico_leitura": False,
        "topico": "Registro de turnos (/plantao) e atendimentos assumidos pela Staff.",
    },
]

MAPA_CANAIS_POR_CHAVE = {item["chave"]: item for item in CANAIS_LOGS_PADRAO}

TipoLogLiteral = Literal[
    "geral",
    "mutes",
    "banimentos",
    "call",
    "mod",
    "tickets",
    "entrou_serv",
    "saiu_serv",
    "recrutamento",
    "seja_influencer",
    "operacoes",
    "plantao",
    "todos",
]

FILTROS_PADRAO = {
    "membros": True,
    "canais": True,
    "cargos": True,
    "bans": True,
    "voz": True,
    "mensagens": True,
}

# Mapeamento (CogName, passa_guild_id, chave_canal_logs) para vincular painéis V2
VINCULOS_MODULOS_V2 = (
    ("Tickets", True, "tickets"),
    ("SejaStaff", False, "recrutamento"),
    ("Influencer", False, "seja_influencer"),
    ("Migracao", False, "operacoes"),
    ("Verificacao", True, "operacoes"),
    ("VipLoja", False, "operacoes"),
    ("Notificacoes", False, "operacoes"),
)


def _normalizar_nome_canal(nome: str) -> str:
    """Normaliza nome de canal removendo espaços extras para matching tolerante."""
    limpo = (nome or "").strip().lower()
    for ch in ("・", "|", " "):
        limpo = limpo.replace(ch, "-")
    while "--" in limpo:
        limpo = limpo.replace("--", "-")
    return limpo.strip("-")


def _casar_canal_spec(canal_nome: str, spec: dict) -> bool:
    """Verifica se um canal existente corresponde a uma das especificações de log."""
    alvo_norm = _normalizar_nome_canal(spec["nome"])
    atual_norm = _normalizar_nome_canal(canal_nome)
    if atual_norm == alvo_norm:
        return True
    # Tolera variações sem emoji inicial (ex: "logs-geral" vs "📋・logs-geral")
    sufixo = alvo_norm.split("-", 1)[1] if "-" in alvo_norm else alvo_norm
    return atual_norm == sufixo or atual_norm.endswith(f"-{sufixo}")


def carregar_config_logs() -> dict:
    return carregar_json_seguro(ARQUIVO_CANAL_LOGS, {})


def salvar_config_logs(dados: dict) -> None:
    salvar_json_seguro(ARQUIVO_CANAL_LOGS, dados)


def carregar_plantao() -> dict:
    return carregar_json_seguro(ARQUIVO_PLANTAO, {})


def salvar_plantao(dados: dict) -> None:
    salvar_json_seguro(ARQUIVO_PLANTAO, dados)


class ViewConfigLogs(discord.ui.View):
    def __init__(self, cog: "Logs", guild: discord.Guild, autor_id: int):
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
        self.btn_mensagens.style = discord.ButtonStyle.success if filtros["mensagens"] else discord.ButtonStyle.secondary

    def gerar_embed(self) -> discord.Embed:
        canais_map = self.cog.obter_canais_map(self.guild.id)
        canal_geral_id = self.cog.obter_canal_id(self.guild.id, "geral")
        canal_geral = self.guild.get_channel(canal_geral_id) if canal_geral_id else None
        ativos_cfg = sum(
            1
            for spec in CANAIS_LOGS_PADRAO
            if canais_map.get(spec["chave"]) and self.guild.get_channel(canais_map[spec["chave"]])
        )
        filtros = self.cog.obter_filtros(self.guild.id)

        embed = discord.Embed(
            title="📋  AUDITORIA AUTOMÁTICA DE EVENTOS",
            description=(
                f"> **Canal Principal (`geral`):** {canal_geral.mention if canal_geral else '*Nenhum — use `/criar_logs` ou `/setlogs`*'}\n"
                f"> **Canais Especializados Ativos:** `{ativos_cfg}/{len(CANAIS_LOGS_PADRAO)}`\n\n"
                f"• 👥 **Entradas e Saídas:** `{'ATIVO' if filtros['membros'] else 'DESATIVADO'}`\n"
                f"• 📁 **Canais (Criar/Editar/Deletar):** `{'ATIVO' if filtros['canais'] else 'DESATIVADO'}`\n"
                f"• 🏷️ **Cargos / Apelidos:** `{'ATIVO' if filtros['cargos'] else 'DESATIVADO'}`\n"
                f"• 🔨 **Bans / Unbans / Timeouts:** `{'ATIVO' if filtros['bans'] else 'DESATIVADO'}`\n"
                f"• 🔊 **Movimentação em Calls (Voz):** `{'ATIVO' if filtros['voz'] else 'DESATIVADO'}`\n"
                f"• 💬 **Mensagens (Apagadas/Editadas):** `{'ATIVO' if filtros['mensagens'] else 'DESATIVADO'}`\n\n"
                "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text="Use /criar_logs para montar toda a estrutura de canais ou /setlogs para definir manualmente")
        return embed

    async def _toggle(self, interaction: discord.Interaction, chave: str):
        filtros = self.cog.obter_filtros(self.guild.id)
        filtros[chave] = not filtros[chave]
        salvar_config_logs(self.cog.config_logs)
        self._atualizar_cores()
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @discord.ui.button(label="Membros", emoji="👥", style=discord.ButtonStyle.success, row=0)
    async def btn_membros(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "membros")

    @discord.ui.button(label="Canais", emoji="📁", style=discord.ButtonStyle.success, row=0)
    async def btn_canais(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "canais")

    @discord.ui.button(label="Cargos/Nicks", emoji="🏷️", style=discord.ButtonStyle.success, row=0)
    async def btn_cargos(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "cargos")

    @discord.ui.button(label="Bans/Mutes", emoji="🔨", style=discord.ButtonStyle.success, row=1)
    async def btn_bans(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "bans")

    @discord.ui.button(label="Voz (Calls)", emoji="🔊", style=discord.ButtonStyle.success, row=1)
    async def btn_voz(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "voz")

    @discord.ui.button(label="Mensagens", emoji="💬", style=discord.ButtonStyle.success, row=1)
    async def btn_mensagens(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._toggle(interaction, "mensagens")


class ViewPainelPlantao(discord.ui.View):
    """Painel interativo de ponto/plantão da Staff integrado a #logs-plantão."""

    def __init__(self, cog: "Logs", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id
        self._atualizar_botoes()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="⚠️ Painel Individual",
                    description="Abra o seu próprio painel digitando `/plantao`.",
                    color=Cores.AVISO,
                ),
                ephemeral=True,
            )
            return False
        return True

    def _atualizar_botoes(self):
        dados_g = self.cog._obter_dados_plantao_guild(self.guild.id)
        em_plantao = str(self.autor_id) in dados_g["ativos"]
        self.btn_iniciar.disabled = em_plantao
        self.btn_encerrar.disabled = not em_plantao

    def gerar_embed(self, aviso: Optional[str] = None, cor: discord.Color = Cores.INFO) -> discord.Embed:
        dados_g = self.cog._obter_dados_plantao_guild(self.guild.id)
        ativos = dados_g["ativos"]
        historico = dados_g["historico"]
        uid_str = str(self.autor_id)
        agora = int(time.time())

        if uid_str in ativos:
            inicio = int(ativos[uid_str])
            decorrido = formatar_segundos(max(1, agora - inicio))
            meu_status = f"🟢 **Em Plantão** desde <t:{inicio}:T> (`{decorrido}`)"
        else:
            meu_status = "⚪ **Fora de Plantão**"

        reg_pessoal = historico.get(uid_str, {})
        total_pessoal = formatar_segundos(int(reg_pessoal.get("segundos_totais", 0))) if reg_pessoal.get("segundos_totais") else "0 segundos"
        turnos_pessoais = int(reg_pessoal.get("turnos", 0))

        linhas_ativos = []
        for sid, ts in list(ativos.items())[:15]:
            linhas_ativos.append(f"• <@{sid}> — desde <t:{int(ts)}:R>")
        ativos_txt = "\n".join(linhas_ativos) if linhas_ativos else "*Nenhum Staff em plantão no momento.*"

        ranking = sorted(
            historico.items(),
            key=lambda kv: int(kv[1].get("segundos_totais", 0)),
            reverse=True,
        )[:10]
        linhas_rank = []
        for idx, (sid, info) in enumerate(ranking, start=1):
            secs = int(info.get("segundos_totais", 0))
            turns = int(info.get("turnos", 0))
            linhas_rank.append(f"`{idx:02d}` <@{sid}> — **{formatar_segundos(secs)}** ({turns} turno(s))")
        rank_txt = "\n".join(linhas_rank) if linhas_rank else "*Nenhum turno encerrado ainda.*"

        canal_plantao_id = self.cog.obter_canal_id(self.guild.id, "plantao")
        canal_txt = f"<#{canal_plantao_id}>" if canal_plantao_id else "*Use `/criar_logs` para criar #logs-plantão*"

        desc = (
            f"📌 **Seu Status:** {meu_status}\n"
            f"⏱️ **Seu Acumulado:** `{total_pessoal}` em `{turnos_pessoais}` turno(s)\n"
            f"📋 **Canal de Registro:** {canal_txt}\n"
            "──────────────────────────────────────────────"
        )
        if aviso:
            desc = f"{aviso}\n\n{desc}"

        embed = discord.Embed(title="🩺  CONTROLE DE PLANTÃO DA STAFF", description=desc, color=cor)
        embed.add_field(name=f"🟢 Staff em Plantão Agora ({len(ativos)})", value=ativos_txt, inline=False)
        embed.add_field(name="🏆 Ranking de Horas em Plantão", value=rank_txt, inline=False)
        embed.set_footer(text="Os registros de entrada e saída são enviados automaticamente em #logs-plantão.")
        embed.timestamp = discord.utils.utcnow()
        return embed

    @discord.ui.button(label="Iniciar Plantão", emoji="🟢", style=discord.ButtonStyle.success, row=0)
    async def btn_iniciar(self, interaction: discord.Interaction, button: discord.ui.Button):
        dados_g = self.cog._obter_dados_plantao_guild(self.guild.id)
        uid_str = str(interaction.user.id)
        if uid_str in dados_g["ativos"]:
            self._atualizar_botoes()
            await interaction.response.edit_message(
                embed=self.gerar_embed("⚠️ Você já está em plantão ativo.", Cores.AVISO),
                view=self,
            )
            return

        agora = int(time.time())
        dados_g["ativos"][uid_str] = agora
        salvar_plantao(self.cog.dados_plantao)
        self._atualizar_botoes()

        cargo_top = interaction.user.top_role.mention if not interaction.user.top_role.is_default() else "`Sem cargo destacado`"
        embed_log = discord.Embed(
            title="🟢 Plantão Iniciado",
            description=(
                f"• **Staff:** {interaction.user.mention} (`@{interaction.user.name}`)\n"
                f"• **Cargo Principal:** {cargo_top}\n"
                f"• **Início:** <t:{agora}:F> (<t:{agora}:R>)"
            ),
            color=Cores.SUCESSO,
        )
        embed_log.set_thumbnail(url=interaction.user.display_avatar.url)
        embed_log.set_footer(text=f"ID: {interaction.user.id}")
        embed_log.timestamp = discord.utils.utcnow()
        await self.cog.enviar_log(self.guild, embed_log, categoria="plantao")

        await interaction.response.edit_message(
            embed=self.gerar_embed("✅ Plantão iniciado e registrado em `#logs-plantão`!", Cores.SUCESSO),
            view=self,
        )

    @discord.ui.button(label="Encerrar Plantão", emoji="🔴", style=discord.ButtonStyle.danger, row=0)
    async def btn_encerrar(self, interaction: discord.Interaction, button: discord.ui.Button):
        dados_g = self.cog._obter_dados_plantao_guild(self.guild.id)
        uid_str = str(interaction.user.id)
        if uid_str not in dados_g["ativos"]:
            self._atualizar_botoes()
            await interaction.response.edit_message(
                embed=self.gerar_embed("⚠️ Você não possui um plantão aberto.", Cores.AVISO),
                view=self,
            )
            return

        agora = int(time.time())
        inicio = int(dados_g["ativos"].pop(uid_str))
        duracao = max(1, agora - inicio)

        hist = dados_g["historico"].setdefault(uid_str, {"segundos_totais": 0, "turnos": 0})
        hist["segundos_totais"] = int(hist.get("segundos_totais", 0)) + duracao
        hist["turnos"] = int(hist.get("turnos", 0)) + 1
        salvar_plantao(self.cog.dados_plantao)
        self._atualizar_botoes()

        duracao_fmt = formatar_segundos(duracao)
        total_fmt = formatar_segundos(hist["segundos_totais"])

        embed_log = discord.Embed(
            title="🔴 Plantão Encerrado",
            description=(
                f"• **Staff:** {interaction.user.mention} (`@{interaction.user.name}`)\n"
                f"• **Duração do Turno:** `{duracao_fmt}`\n"
                f"• **Total Acumulado:** `{total_fmt}` ({hist['turnos']} turno(s))\n"
                f"• **Encerrado em:** <t:{agora}:F>"
            ),
            color=Cores.ERRO,
        )
        embed_log.set_thumbnail(url=interaction.user.display_avatar.url)
        embed_log.set_footer(text=f"ID: {interaction.user.id}")
        embed_log.timestamp = discord.utils.utcnow()
        await self.cog.enviar_log(self.guild, embed_log, categoria="plantao")

        await interaction.response.edit_message(
            embed=self.gerar_embed(
                f"🔴 Plantão encerrado! Turno de **{duracao_fmt}** salvo e registrado.",
                Cores.INFO,
            ),
            view=self,
        )

    @discord.ui.button(label="Atualizar Ranking", emoji="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def btn_atualizar(self, interaction: discord.Interaction, button: discord.ui.Button):
        self._atualizar_botoes()
        await interaction.response.edit_message(
            embed=self.gerar_embed("🔄 Informações atualizadas.", Cores.INFO),
            view=self,
        )


class Logs(commands.Cog):
    """Módulo de logs multi-canal, auditoria automática e plantão da Staff."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.config_logs = carregar_config_logs()
        self.dados_plantao = carregar_plantao()
        self._acoes_recentes: dict[tuple[str, int, int], float] = {}
        self._guilds_autodetectadas: set[int] = set()

    def _garantir_estrutura_guild(self, guild_id: int) -> dict:
        gid = str(guild_id)
        val = self.config_logs.get(gid)
        if isinstance(val, int):
            self.config_logs[gid] = {
                "canal_id": val,
                "categoria_id": None,
                "canais": {"geral": val},
                "filtros": dict(FILTROS_PADRAO),
            }
        elif not isinstance(val, dict):
            self.config_logs[gid] = {
                "canal_id": None,
                "categoria_id": None,
                "canais": {},
                "filtros": dict(FILTROS_PADRAO),
            }

        cfg = self.config_logs[gid]
        if not isinstance(cfg.get("canais"), dict):
            cfg["canais"] = {}
        if cfg.get("canal_id") and "geral" not in cfg["canais"]:
            cfg["canais"]["geral"] = cfg["canal_id"]
        filtros = cfg.setdefault("filtros", dict(FILTROS_PADRAO))
        for k, v in FILTROS_PADRAO.items():
            filtros.setdefault(k, v)
        return cfg

    def _obter_dados_plantao_guild(self, guild_id: int) -> dict:
        gid = str(guild_id)
        g = self.dados_plantao.setdefault(gid, {"ativos": {}, "historico": {}})
        g.setdefault("ativos", {})
        g.setdefault("historico", {})
        return g

    def marcar_acao_recente(self, tipo: str, guild_id: int, user_id: int) -> None:
        """Evita log duplicado quando comando e evento do Discord disparam juntos."""
        self._acoes_recentes[(tipo, guild_id, user_id)] = time.monotonic()

    def _consumir_acao_recente(self, tipo: str, guild_id: int, user_id: int, janela_seg: float = 8.0) -> bool:
        agora = time.monotonic()
        chave = (tipo, guild_id, user_id)
        ts = self._acoes_recentes.get(chave)
        if ts is not None and (agora - ts) <= janela_seg:
            self._acoes_recentes.pop(chave, None)
            return True
        if len(self._acoes_recentes) > 200:
            expiradas = [k for k, v in self._acoes_recentes.items() if (agora - v) > 30.0]
            for k in expiradas:
                self._acoes_recentes.pop(k, None)
        return False

    def obter_canais_map(self, guild_id: int) -> dict[str, int]:
        cfg = self._garantir_estrutura_guild(guild_id)
        return cfg["canais"]

    def obter_canal_id(self, guild_id: int, categoria: str = "geral") -> int | None:
        cfg = self._garantir_estrutura_guild(guild_id)
        canais = cfg["canais"]
        if categoria in canais and canais[categoria]:
            return canais[categoria]
        if "geral" in canais and canais["geral"]:
            return canais["geral"]
        return cfg.get("canal_id")

    def obter_filtros(self, guild_id: int) -> dict:
        return self._garantir_estrutura_guild(guild_id)["filtros"]

    def _autodetectar_canais_guild(self, guild: discord.Guild) -> bool:
        """Reconecta canais criados anteriormente se o JSON ainda não estiver populado."""
        if not guild or guild.id in self._guilds_autodetectadas:
            return False
        self._guilds_autodetectadas.add(guild.id)

        cfg = self._garantir_estrutura_guild(guild.id)
        canais_map = cfg["canais"]
        alterado = False

        cat_alvo = None
        for cat in guild.categories:
            if _normalizar_nome_canal(cat.name) == _normalizar_nome_canal(CATEGORIA_LOGS_PADRAO):
                cat_alvo = cat
                break
        if cat_alvo and not cfg.get("categoria_id"):
            cfg["categoria_id"] = cat_alvo.id
            alterado = True

        pool_canais = list(cat_alvo.text_channels) if cat_alvo else list(guild.text_channels)
        for spec in CANAIS_LOGS_PADRAO:
            chave = spec["chave"]
            existente_id = canais_map.get(chave)
            if existente_id and guild.get_channel(existente_id):
                continue
            for ch in pool_canais:
                if _casar_canal_spec(ch.name, spec):
                    canais_map[chave] = ch.id
                    if chave == "geral" and not cfg.get("canal_id"):
                        cfg["canal_id"] = ch.id
                    alterado = True
                    break

        if alterado:
            salvar_config_logs(self.config_logs)
            if len(canais_map) >= 3:
                self._vincular_canais_modulos_v2(guild, canais_map, sobrescrever=False)
        return alterado

    def _vincular_canais_modulos_v2(
        self,
        guild: discord.Guild,
        canais_map: dict[str, int],
        sobrescrever: bool = True,
    ) -> list[str]:
        """Vincula automaticamente canal_logs_id dos painéis V2 aos canais de log criados."""
        vinculados: list[str] = []
        for cog_nome, usa_guild_id, chave_log in VINCULOS_MODULOS_V2:
            canal_id = canais_map.get(chave_log)
            if not canal_id:
                continue
            cog = self.bot.get_cog(cog_nome)
            if not cog or not hasattr(cog, "_obter_config_guild"):
                continue
            try:
                cfg_mod = cog._obter_config_guild(guild.id if usa_guild_id else guild)
                if not isinstance(cfg_mod, dict):
                    continue
                if sobrescrever or not cfg_mod.get("canal_logs_id"):
                    cfg_mod["canal_logs_id"] = canal_id
                    if hasattr(cog, "_salvar_config"):
                        cog._salvar_config()
                    vinculados.append(f"{cog_nome} -> <#{canal_id}>")
            except Exception:
                continue
        return vinculados

    def _inferir_categoria_por_titulo(self, embed: discord.Embed) -> str:
        """Mantém compatibilidade automática com chamadas legadas sem categoria explícita."""
        titulo = (embed.title or "").lower()
        if any(p in titulo for p in ("mute", "silenci", "timeout")):
            return "mutes"
        if any(p in titulo for p in ("ban", "hackban", "softban")):
            return "banimentos"
        if "entrou" in titulo and "call" not in titulo:
            return "entrou_serv"
        if "saiu" in titulo and "call" not in titulo:
            return "saiu_serv"
        if any(p in titulo for p in ("call", "voz", "sala temporária")):
            return "call"
        if any(p in titulo for p in ("plantão", "plantao")):
            return "plantao"
        if "ticket" in titulo:
            return "tickets"
        if any(
            p in titulo
            for p in ("vip", "anti-", "antiraid", "lockdown", "nuke", "cargo em massa", "operação")
        ):
            return "operacoes"
        if any(
            p in titulo
            for p in ("warn", "advert", "expuls", "kick", "limpeza", "clear", "trancado", "destrancado", "modo lento")
        ):
            return "mod"
        return "geral"

    async def _buscar_auditoria(
        self,
        guild: discord.Guild,
        action: discord.AuditLogAction,
        target_id: int,
    ) -> tuple[Optional[discord.abc.User], Optional[str]]:
        if not guild.me.guild_permissions.view_audit_log:
            return None, None
        try:
            async for entry in guild.audit_logs(limit=4, action=action):
                if entry.target and entry.target.id == target_id:
                    return entry.user, entry.reason
        except Exception:
            pass
        return None, None

    async def enviar_log(
        self,
        guild: discord.Guild,
        embed: discord.Embed,
        categoria: Optional[str] = None,
    ):
        if not guild:
            return
        self._autodetectar_canais_guild(guild)
        cat_efetiva = categoria or self._inferir_categoria_por_titulo(embed)
        canal_id = self.obter_canal_id(guild.id, cat_efetiva)
        if not canal_id:
            return
        canal = guild.get_channel(canal_id)
        if isinstance(canal, discord.TextChannel):
            try:
                await canal.send(embed=embed)
            except Exception:
                pass

    async def registrar_atendimento_plantao(
        self,
        guild: discord.Guild,
        staff: discord.abc.User,
        modulo: str,
        acao: str,
        detalhe: str,
    ):
        """Envia registro de atividade da Staff em atendimentos para #logs-plantão."""
        if not guild:
            return
        self._autodetectar_canais_guild(guild)
        canais_map = self.obter_canais_map(guild.id)
        if not canais_map.get("plantao"):
            return
        embed = discord.Embed(
            title=f"🩺 Atividade de Plantão • {modulo}",
            description=(
                f"• **Staff:** {staff.mention} (`@{staff.name}`)\n"
                f"• **Ação:** {acao}\n"
                f"• **Detalhes:** {detalhe}"
            ),
            color=Cores.INFO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(guild, embed, categoria="plantao")

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            try:
                self._autodetectar_canais_guild(guild)
            except Exception:
                pass

    # ========================================================
    # /criar_logs
    # ========================================================
    @app_commands.command(
        name="criar_logs",
        description="Cria a categoria de moderação e os 12 canais organizados de logs.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        cargo_staff="Cargo da Staff que terá acesso de leitura aos canais privados de logs",
        sobrescrever_vinculos="Atualiza os painéis V2 (Tickets/Staff/Influencer/VIP) com os canais criados",
    )
    async def criar_logs(
        self,
        interaction: discord.Interaction,
        cargo_staff: Optional[discord.Role] = None,
        sobrescrever_vinculos: bool = True,
    ):
        if (
            not tem_permissao_acao(interaction, "logs")
            and not interaction.user.guild_permissions.manage_guild
            and not interaction.user.guild_permissions.administrator
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de cargo de Staff/Logs ou permissão `Gerenciar Servidor`.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        guild = interaction.guild
        if not guild.me.guild_permissions.manage_channels or not guild.me.guild_permissions.manage_roles:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Permissão Insuficiente do Bot",
                    description="Preciso das permissões `Gerenciar Canais` e `Gerenciar Cargos/Permissões` para criar as logs.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._garantir_estrutura_guild(guild.id)

        # Coleta cargos autorizados (cargo passado + staff + logs do /staff)
        cargos_autorizados: list[discord.Role] = []
        if cargo_staff and not cargo_staff.is_default():
            cargos_autorizados.append(cargo_staff)
        for chave_perm in ("staff", "logs"):
            rid = obter_cargo_permissao(guild.id, chave_perm)
            if rid:
                role_obj = guild.get_role(rid)
                if role_obj and not role_obj.is_default() and role_obj not in cargos_autorizados:
                    cargos_autorizados.append(role_obj)

        # Localiza ou cria a categoria "🔨 ・ moderação"
        categoria = guild.get_channel(cfg.get("categoria_id")) if cfg.get("categoria_id") else None
        if not isinstance(categoria, discord.CategoryChannel):
            categoria = None
            for cat in guild.categories:
                if _normalizar_nome_canal(cat.name) == _normalizar_nome_canal(CATEGORIA_LOGS_PADRAO):
                    categoria = cat
                    break

        try:
            if categoria is None:
                categoria = await guild.create_category(
                    name=CATEGORIA_LOGS_PADRAO,
                    reason=f"Estrutura de logs criada por {interaction.user.name}",
                )
        except discord.HTTPException as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Erro ao Criar Categoria",
                    description=f"Não consegui criar a categoria `{CATEGORIA_LOGS_PADRAO}`:\n`{e}`",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        cfg["categoria_id"] = categoria.id

        criados = 0
        reutilizados = 0
        falhas: list[str] = []
        canais_resumo: list[str] = []

        for spec in CANAIS_LOGS_PADRAO:
            chave = spec["chave"]
            nome = spec["nome"]
            publico_leitura = spec["publico_leitura"]

            if publico_leitura:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=False,
                        add_reactions=False,
                        create_public_threads=False,
                        create_private_threads=False,
                        send_messages_in_threads=False,
                        read_message_history=True,
                    ),
                    guild.me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        attach_files=True,
                        read_message_history=True,
                        manage_channels=True,
                    ),
                }
            else:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    guild.me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        attach_files=True,
                        read_message_history=True,
                        manage_channels=True,
                    ),
                }

            for role_obj in cargos_autorizados:
                overwrites[role_obj] = discord.PermissionOverwrite(
                    view_channel=True,
                    read_message_history=True,
                    send_messages=False,
                )

            # Reaproveita canal já existente por ID salvo ou pelo nome na categoria/servidor
            canal_obj = guild.get_channel(cfg["canais"].get(chave)) if cfg["canais"].get(chave) else None
            if not isinstance(canal_obj, discord.TextChannel):
                canal_obj = None
                for ch in [*categoria.text_channels, *guild.text_channels]:
                    if _casar_canal_spec(ch.name, spec):
                        canal_obj = ch
                        break

            if isinstance(canal_obj, discord.TextChannel):
                reutilizados += 1
                try:
                    for alvo, ow in overwrites.items():
                        if alvo == guild.default_role or alvo in cargos_autorizados or alvo == guild.me:
                            await canal_obj.set_permissions(alvo, overwrite=ow, reason="Sincronização /criar_logs")
                except discord.HTTPException:
                    pass
            else:
                try:
                    canal_obj = await guild.create_text_channel(
                        name=nome,
                        category=categoria,
                        overwrites=overwrites,
                        topic=spec["topico"],
                        reason=f"Estrutura de logs criada por {interaction.user.name}",
                    )
                    criados += 1
                    await asyncio.sleep(0.25)
                except discord.HTTPException as e:
                    falhas.append(f"`{nome}` (`{e}`)")
                    continue

            cfg["canais"][chave] = canal_obj.id
            if chave == "geral":
                cfg["canal_id"] = canal_obj.id
            visib_tag = "👁️ Leitura" if publico_leitura else "🔒 Staff"
            canais_resumo.append(f"• {canal_obj.mention} — *{visib_tag}*")

        # Ativa todos os filtros de logs automaticamente
        for filtro_chave in FILTROS_PADRAO:
            cfg["filtros"][filtro_chave] = True
        salvar_config_logs(self.config_logs)
        self._guilds_autodetectadas.add(guild.id)

        vinculos = self._vincular_canais_modulos_v2(guild, cfg["canais"], sobrescrever=sobrescrever_vinculos)

        embed = discord.Embed(
            title="📋  ESTRUTURA DE LOGS CONFIGURADA!",
            description=(
                f"Categoria **{categoria.name}** configurada com sucesso!\n\n"
                f"• ✨ **Canais criados:** `{criados}`\n"
                f"• ♻️ **Canais reutilizados:** `{reutilizados}`\n"
                + (f"• 👥 **Cargo com acesso:** {cargo_staff.mention}\n" if cargo_staff else "")
                + "\n**Canais Vinculados:**\n"
                + "\n".join(canais_resumo)
            ),
            color=Cores.SUCESSO,
        )
        if vinculos:
            embed.add_field(
                name="🔗 Painéis V2 Vinculados Automaticamente",
                value="\n".join(f"• {v}" for v in vinculos),
                inline=False,
            )
        if falhas:
            embed.add_field(
                name="⚠️ Falhas Parciais",
                value="\n".join(falhas)[:1024],
                inline=False,
            )
        embed.set_footer(text=f"Configurado por {interaction.user.name} • Use /logs_config para filtrar eventos")
        embed.timestamp = discord.utils.utcnow()
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    # ========================================================
    # /setlogs
    # ========================================================
    @app_commands.command(
        name="setlogs",
        description="Define um canal para auditoria e logs (geral ou categoria específica).",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        canal="Canal de texto onde os logs serão enviados (padrão: atual)",
        tipo="Qual categoria de log enviar para este canal (padrão: geral)",
    )
    async def setlogs(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
        tipo: Optional[TipoLogLiteral] = "geral",
    ):
        if not tem_permissao_acao(interaction, "logs") and not interaction.user.guild_permissions.manage_guild:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa possuir cargo de Staff, Logs ou `Gerenciar Servidor`.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        canal_alvo = canal or interaction.channel
        tipo_chave = (tipo or "geral").strip().lower()
        cfg = self._garantir_estrutura_guild(interaction.guild.id)

        if tipo_chave == "todos":
            for spec in CANAIS_LOGS_PADRAO:
                cfg["canais"][spec["chave"]] = canal_alvo.id
            cfg["canal_id"] = canal_alvo.id
            escopo_txt = "todas as 12 categorias de log"
        else:
            cfg["canais"][tipo_chave] = canal_alvo.id
            if tipo_chave == "geral":
                cfg["canal_id"] = canal_alvo.id
            spec = MAPA_CANAIS_POR_CHAVE.get(tipo_chave)
            escopo_txt = f"a categoria `{tipo_chave}` ({spec['nome']})" if spec else f"a categoria `{tipo_chave}`"

        salvar_config_logs(self.config_logs)
        self._guilds_autodetectadas.add(interaction.guild.id)

        embed = discord.Embed(
            title="📋 Canal de Logs Configurado",
            description=(
                f"O canal {canal_alvo.mention} foi definido para **{escopo_txt}**!\n\n"
                "• Use `/criar_logs` para gerar todos os 12 canais organizados automaticamente.\n"
                "• Use `/logs_config` para ativar/desativar eventos automáticos."
            ),
            color=Cores.SUCESSO,
        )
        embed.set_footer(text=f"Configurado por {interaction.user.name}")
        await responder_interacao(interaction, embed=embed, ephemeral=True)

    # ========================================================
    # /logs_config
    # ========================================================
    @app_commands.command(
        name="logs_config",
        description="Abre o painel para ativar ou desativar categorias de logs automáticos.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def logs_config(self, interaction: discord.Interaction):
        if not tem_permissao_acao(interaction, "logs") and not interaction.user.guild_permissions.manage_guild:
            await responder_interacao(interaction, "❌ Sem permissão para configurar logs.", ephemeral=True)
            return

        self._autodetectar_canais_guild(interaction.guild)
        view = ViewConfigLogs(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    # ========================================================
    # /plantao
    # ========================================================
    @app_commands.command(
        name="plantao",
        description="Abre o painel de ponto/plantão da Staff com registro em #logs-plantão.",
    )
    @app_commands.guild_only()
    async def plantao(self, interaction: discord.Interaction):
        if (
            not tem_permissao_acao(interaction, "staff")
            and not tem_permissao_acao(interaction, "logs")
            and not interaction.user.guild_permissions.manage_messages
            and not interaction.user.guild_permissions.administrator
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Apenas membros da equipe Staff ou Administradores podem usar `/plantao`.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        self._autodetectar_canais_guild(interaction.guild)
        view = ViewPainelPlantao(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    # ========================================================
    # LISTENERS DE AUDITORIA AUTOMÁTICA
    # ========================================================
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if not self.obter_filtros(member.guild.id).get("membros"):
            return
        criado_ts = int(member.created_at.timestamp())
        embed = discord.Embed(
            title="📥 Membro Entrou no Servidor",
            description=(
                f"• **Usuário:** {member.mention} (`@{member.name}`)\n"
                f"• **ID:** `{member.id}`\n"
                f"• **Conta Criada:** <t:{criado_ts}:F> (<t:{criado_ts}:R>)\n"
                f"• **Total de Membros:** `{member.guild.member_count or '?'}`"
            ),
            color=Cores.SUCESSO,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed, categoria="entrou_serv")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if not self.obter_filtros(member.guild.id).get("membros"):
            return
        cargos = [r.mention for r in member.roles if not r.is_default()]
        entrou_txt = f"<t:{int(member.joined_at.timestamp())}:R>" if member.joined_at else "*Desconhecido*"
        embed = discord.Embed(
            title="📤 Membro Saiu do Servidor",
            description=(
                f"• **Usuário:** {member.mention} (`@{member.name}`)\n"
                f"• **ID:** `{member.id}`\n"
                f"• **Entrou no servidor:** {entrou_txt}\n"
                f"• **Cargos que possuía:** {', '.join(cargos[:12]) if cargos else '*Nenhum*'}"
            ),
            color=Cores.AVISO,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed, categoria="saiu_serv")

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        if not self.obter_filtros(channel.guild.id).get("canais"):
            return
        executor, _ = await self._buscar_auditoria(channel.guild, discord.AuditLogAction.channel_create, channel.id)
        exec_txt = f"\n• **Criado por:** {executor.mention}" if executor else ""
        embed = discord.Embed(
            title="📁 Canal Criado",
            description=f"• **Canal:** {channel.mention} (`#{channel.name}`)\n• **ID:** `{channel.id}`{exec_txt}",
            color=Cores.SUCESSO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(channel.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        if not self.obter_filtros(channel.guild.id).get("canais"):
            return
        executor, _ = await self._buscar_auditoria(channel.guild, discord.AuditLogAction.channel_delete, channel.id)
        exec_txt = f"\n• **Deletado por:** {executor.mention}" if executor else ""
        embed = discord.Embed(
            title="🗑️ Canal Deletado",
            description=f"• **Nome:** `#{channel.name}`\n• **ID:** `{channel.id}`{exec_txt}",
            color=Cores.ERRO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(channel.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
        if not self.obter_filtros(after.guild.id).get("canais"):
            return
        mudancas: list[str] = []
        if before.name != after.name:
            mudancas.append(f"• **Nome:** `#{before.name}` → `#{after.name}`")
        if getattr(before, "slowmode_delay", None) != getattr(after, "slowmode_delay", None):
            mudancas.append(f"• **Slowmode:** `{getattr(before, 'slowmode_delay', 0)}s` → `{getattr(after, 'slowmode_delay', 0)}s`")
        if not mudancas:
            return
        embed = discord.Embed(
            title="✏️ Canal Atualizado",
            description=f"• **Canal:** {after.mention}\n" + "\n".join(mudancas),
            color=Cores.INFO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(after.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        if not self.obter_filtros(role.guild.id).get("cargos"):
            return
        embed = discord.Embed(
            title="🏷️ Cargo Criado",
            description=f"• **Cargo:** {role.mention} (`{role.name}`)\n• **ID:** `{role.id}`",
            color=Cores.SUCESSO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(role.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        if not self.obter_filtros(role.guild.id).get("cargos"):
            return
        embed = discord.Embed(
            title="🗑️ Cargo Deletado",
            description=f"• **Cargo:** `{role.name}`\n• **ID:** `{role.id}`",
            color=Cores.ERRO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(role.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        filtros = self.obter_filtros(after.guild.id)

        # 1. Timeout / Mute manual direto pelo Discord
        if before.timed_out_until != after.timed_out_until and filtros.get("bans", True):
            if not self._consumir_acao_recente("mute", after.guild.id, after.id):
                executor, motivo = await self._buscar_auditoria(
                    after.guild,
                    discord.AuditLogAction.member_update,
                    after.id,
                )
                exec_txt = f"\n• **Moderador:** {executor.mention}" if executor else ""
                motivo_txt = f"\n• **Motivo:** {motivo}" if motivo else ""

                if after.timed_out_until is not None and after.timed_out_until > discord.utils.utcnow():
                    ate_ts = int(after.timed_out_until.timestamp())
                    embed_mute = discord.Embed(
                        title="🔇 Membro Silenciado (Timeout)",
                        description=(
                            f"• **Membro:** {after.mention} (`@{after.name}`)\n"
                            f"• **Expira em:** <t:{ate_ts}:F> (<t:{ate_ts}:R>)"
                            f"{exec_txt}{motivo_txt}"
                        ),
                        color=Cores.MODERACAO,
                    )
                    embed_mute.set_thumbnail(url=after.display_avatar.url)
                    embed_mute.timestamp = discord.utils.utcnow()
                    await self.enviar_log(after.guild, embed_mute, categoria="mutes")
                elif before.timed_out_until is not None and after.timed_out_until is None:
                    embed_unmute = discord.Embed(
                        title="🔊 Timeout Removido",
                        description=(
                            f"• **Membro:** {after.mention} (`@{after.name}`)"
                            f"{exec_txt}"
                        ),
                        color=Cores.SUCESSO,
                    )
                    embed_unmute.set_thumbnail(url=after.display_avatar.url)
                    embed_unmute.timestamp = discord.utils.utcnow()
                    await self.enviar_log(after.guild, embed_unmute, categoria="mutes")

        if not filtros.get("cargos"):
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
            await self.enviar_log(after.guild, embed, categoria="geral")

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
            await self.enviar_log(after.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        if not self.obter_filtros(guild.id).get("bans"):
            return
        if self._consumir_acao_recente("ban", guild.id, user.id):
            return
        executor, motivo = await self._buscar_auditoria(guild, discord.AuditLogAction.ban, user.id)
        exec_txt = f"\n• **Moderador:** {executor.mention}" if executor else ""
        motivo_txt = f"\n• **Motivo:** {motivo}" if motivo else ""
        embed = discord.Embed(
            title="⛔ Usuário Banido",
            description=(
                f"• **Usuário:** {user.mention} (`@{user.name}`)\n"
                f"• **ID:** `{user.id}`"
                f"{exec_txt}{motivo_txt}"
            ),
            color=Cores.ERRO,
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(guild, embed, categoria="banimentos")

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        if not self.obter_filtros(guild.id).get("bans"):
            return
        if self._consumir_acao_recente("unban", guild.id, user.id):
            return
        executor, motivo = await self._buscar_auditoria(guild, discord.AuditLogAction.unban, user.id)
        exec_txt = f"\n• **Moderador:** {executor.mention}" if executor else ""
        motivo_txt = f"\n• **Motivo:** {motivo}" if motivo else ""
        embed = discord.Embed(
            title="🕊️ Usuário Desbanido",
            description=(
                f"• **Usuário:** {user.mention} (`@{user.name}`)\n"
                f"• **ID:** `{user.id}`"
                f"{exec_txt}{motivo_txt}"
            ),
            color=Cores.SUCESSO,
        )
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(guild, embed, categoria="banimentos")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.bot or not self.obter_filtros(member.guild.id).get("voz"):
            return

        eventos: list[str] = []
        titulo = "🔊 Movimentação em Call"
        cor = Cores.INFO

        if before.channel != after.channel:
            if not before.channel and after.channel:
                eventos.append(f"• {member.mention} **entrou** na call {after.channel.mention}.")
                titulo = "🔊 Entrou em Call"
                cor = Cores.SUCESSO
            elif before.channel and not after.channel:
                eventos.append(f"• {member.mention} **saiu** da call {before.channel.mention}.")
                titulo = "🔇 Saiu da Call"
                cor = Cores.AVISO
            else:
                eventos.append(
                    f"• {member.mention} **trocou** de {before.channel.mention} para {after.channel.mention}."
                )
                titulo = "🔁 Trocou de Call"

        if before.mute != after.mute:
            estado = "mutado pelo servidor 🔇" if after.mute else "desmutado pelo servidor 🔊"
            eventos.append(f"• **Microfone:** {estado}")
        if before.deaf != after.deaf:
            estado = "ensurdecido pelo servidor 🔕" if after.deaf else "dessensurdecido 🎧"
            eventos.append(f"• **Áudio:** {estado}")

        if not eventos:
            return

        embed = discord.Embed(
            title=titulo,
            description="\n".join(eventos),
            color=cor,
        )
        embed.set_footer(text=f"ID: {member.id}")
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(member.guild, embed, categoria="call")

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if not message.guild or not message.author or message.author.bot:
            return
        if not self.obter_filtros(message.guild.id).get("mensagens"):
            return

        conteudo = (message.content or "").strip()
        if not conteudo:
            conteudo = "*Sem texto visível (anexo/embed ou Message Content desativado)*"
        if len(conteudo) > 900:
            conteudo = conteudo[:900] + "..."

        embed = discord.Embed(
            title="🗑️ Mensagem Apagada",
            description=(
                f"• **Autor:** {message.author.mention} (`@{message.author.name}`)\n"
                f"• **Canal:** {message.channel.mention}\n"
                f"• **Conteúdo:**\n```{conteudo}```"
            ),
            color=Cores.ERRO,
        )
        embed.set_footer(text=f"Autor ID: {message.author.id}")
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(message.guild, embed, categoria="geral")

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if not after.guild or not after.author or after.author.bot:
            return
        if not self.obter_filtros(after.guild.id).get("mensagens"):
            return
        if before.content == after.content:
            return

        antes = (before.content or "*Indisponível*").strip()[:450]
        depois = (after.content or "*Indisponível*").strip()[:450]
        embed = discord.Embed(
            title="✏️ Mensagem Editada",
            description=(
                f"• **Autor:** {after.author.mention} (`@{after.author.name}`)\n"
                f"• **Canal:** {after.channel.mention} • [Ir para mensagem]({after.jump_url})\n"
                f"• **Antes:** ```{antes}```\n"
                f"• **Depois:** ```{depois}```"
            ),
            color=Cores.INFO,
        )
        embed.set_footer(text=f"Autor ID: {after.author.id}")
        embed.timestamp = discord.utils.utcnow()
        await self.enviar_log(after.guild, embed, categoria="geral")


async def setup(bot):
    await bot.add_cog(Logs(bot))
