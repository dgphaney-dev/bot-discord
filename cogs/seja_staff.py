"""
Sistema de Recrutamento de Equipe (Seja Staff) com Painel Components V2.
Permite configurar textos, áreas disponíveis em badges, banner, botão, rodapé,
cargos e logs, abrindo formulário Modal e canal privado de análise.
"""

import asyncio
import copy
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import discord
from discord import app_commands, ui
from discord.ext import commands

from config import Cores
from utils.helpers import (
    obter_cargo_permissao,
    responder_interacao,
    tem_permissao_acao,
)
from utils.v2_helpers import (
    COR_PADRAO_V2,
    carregar_json_seguro,
    cor_from_hex,
    gerar_transcript_txt,
    resolver_banner_midia,
    salvar_json_seguro,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BANNERS_DIR = DATA_DIR / "seja_staff_banners"
ARQUIVO_CONFIG = DATA_DIR / "seja_staff_config.json"
ARQUIVO_ESTADO = DATA_DIR / "seja_staff_estado.json"

DEFAULT_AREAS = ["Registro", "Mov. Call", "Eventos", "Design"]


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo": "Seja Staff",
        "introducao": (
            "**Gosta daqui e quer fazer parte do projeto?**\n"
            "Você pode fazer parte da nossa Staff e ajudar a comunidade a crescer cada vez mais!"
        ),
        "areas": copy.deepcopy(DEFAULT_AREAS),
        "como_funciona": (
            "**Como funciona?**\n"
            "É bem simples! Basta clicar no botão abaixo e preencher o formulário.\n"
            "Não precisa ser perfeito ou ter experiência em tudo."
        ),
        "texto_botao": "Abrir Ticket",
        "rodape": f"Todos os direitos reservados. © {guild_name}",
        "cor": COR_PADRAO_V2,
        "banner_url": "",
        "banner_arquivo": "",
        "categoria_id": None,
        "canal_logs_id": None,
        "cargo_recrutador_id": None,
        "cargo_aprovado_id": None,
    }


def _extrair_autor_topico(topic: Optional[str]) -> int:
    match = re.search(r"STAFF_APP_ID:(\d+)", topic or "")
    return int(match.group(1)) if match else 0


# ---------------------------------------------------------------------------
# Layouts Components V2 (Painel Público e Card Interno de Candidatura)
# ---------------------------------------------------------------------------


class SejaStaffPainelLayout(ui.LayoutView):
    """Painel principal de Recrutamento (Seja Staff) com layout Components V2."""

    def __init__(self, guild_name: str, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        cor = cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or "Seja Staff").strip()
        intro = (cfg.get("introducao") or _default_config(guild_name)["introducao"]).strip()
        areas = [str(a).strip() for a in (cfg.get("areas") or DEFAULT_AREAS) if str(a).strip()]
        como_func = (cfg.get("como_funciona") or _default_config(guild_name)["como_funciona"]).strip()
        texto_btn = (cfg.get("texto_botao") or "Abrir Ticket").strip()[:80]
        rodape = (cfg.get("rodape") or "").strip()

        areas_badges = " | ".join(f"`{a}`" for a in areas) if areas else "`Geral`"
        bloco_areas_e_regras = f"**Áreas disponíveis:**\n{areas_badges}\n\n{como_func}"

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(intro[:2000]),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(bloco_areas_e_regras[:2000]),
        ]

        if media_src:
            itens_container.append(
                ui.MediaGallery(discord.MediaGalleryItem(media=media_src))
            )

        itens_container.append(
            ui.ActionRow(
                ui.Button(
                    label=texto_btn,
                    style=discord.ButtonStyle.secondary,
                    custom_id="seja_staff_abrir_btn",
                )
            )
        )

        if rodape:
            itens_container.append(ui.TextDisplay(f"-# {rodape}"[:500]))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class SejaStaffInternaLayout(ui.LayoutView):
    """Card com os dados da candidatura dentro do canal privado."""

    def __init__(
        self,
        numero: int,
        candidato: discord.Member | discord.User,
        area: str,
        idade_disp: str,
        sobre: str,
        situacao: Optional[str],
        cor_hex: str = COR_PADRAO_V2,
        cargo_mencao: Optional[str] = None,
    ):
        super().__init__(timeout=None)
        cor = cor_from_hex(cor_hex)

        equipe_line = f"\n🔔 **Recrutadores notificados:** {cargo_mencao}" if cargo_mencao else ""
        entrou_em = (
            discord.utils.format_dt(candidato.joined_at, style="R")
            if isinstance(candidato, discord.Member) and candidato.joined_at
            else "N/D"
        )
        criado_em = discord.utils.format_dt(candidato.created_at, style="R")
        situacao_txt = f"\n\n⚖️ **Postura em conflitos/regras:**\n> {situacao}" if situacao else ""

        corpo = (
            f"👤 **Candidato:** {candidato.mention} (`{candidato.id}`)\n"
            f"📅 **Conta:** {criado_em} • **No servidor:** {entrou_em}\n"
            f"🛡️ **Recrutador:** *Aguardando atendimento...*"
            f"{equipe_line}\n\n"
            f"🎯 **Área Desejada:** `{area}`\n"
            f"⏰ **Idade & Disponibilidade:** `{idade_disp}`\n\n"
            f"📝 **Motivação & Experiência:**\n> {sobre}"
            f"{situacao_txt}\n\n"
            "-# A equipe avaliará sua ficha e poderá fazer algumas perguntas por aqui."
        )

        acoes = ui.ActionRow(
            ui.Button(
                label="Assumir",
                emoji="🙋",
                style=discord.ButtonStyle.primary,
                custom_id="seja_staff_claim",
            ),
            ui.Button(
                label="Aprovar",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id="seja_staff_aprovar",
            ),
            ui.Button(
                label="Recusar",
                emoji="❌",
                style=discord.ButtonStyle.danger,
                custom_id="seja_staff_recusar",
            ),
            ui.Button(
                label="Transcript",
                emoji="📝",
                style=discord.ButtonStyle.secondary,
                custom_id="seja_staff_transcript",
            ),
            ui.Button(
                label="Fechar",
                emoji="🔒",
                style=discord.ButtonStyle.secondary,
                custom_id="seja_staff_close",
            ),
        )

        container = ui.Container(
            ui.TextDisplay(f"### 🛡️ Candidatura Staff #{numero:04d}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais de Candidatura, Decisão e Configuração
# ---------------------------------------------------------------------------


class AbrirSejaStaffModal(ui.Modal, title="🛡️ Formulário — Seja Staff"):
    """Formulário de candidatura preenchido ao clicar em Abrir Ticket."""

    def __init__(self, cog: "SejaStaff", areas_disp: list[str]):
        super().__init__()
        self.cog = cog
        dica_areas = ", ".join(areas_disp[:5]) if areas_disp else "Registro, Mov. Call, Eventos, Design"

        self.area = ui.TextInput(
            label="Qual área você deseja atuar?",
            placeholder=f"Ex: {dica_areas}"[:100],
            max_length=80,
            required=True,
        )
        self.idade_disp = ui.TextInput(
            label="Sua idade e horários disponíveis",
            placeholder="Ex: 18 anos • Noite e fins de semana (3h/dia)",
            max_length=120,
            required=True,
        )
        self.sobre = ui.TextInput(
            label="Por que quer ser Staff? Já atuou antes?",
            placeholder="Conte sobre você, sua motivação e experiências (se tiver)...",
            style=discord.TextStyle.paragraph,
            max_length=500,
            required=True,
        )
        self.situacao = ui.TextInput(
            label="Como agiria em uma briga no chat/call?",
            placeholder="Descreva rapidamente como resolveria um conflito entre membros...",
            style=discord.TextStyle.paragraph,
            max_length=400,
            required=False,
        )

        self.add_item(self.area)
        self.add_item(self.idade_disp)
        self.add_item(self.sobre)
        self.add_item(self.situacao)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._criar_canal_candidatura(
            interaction=interaction,
            area=self.area.value.strip(),
            idade_disp=self.idade_disp.value.strip(),
            sobre=self.sobre.value.strip(),
            situacao=(self.situacao.value or "").strip(),
        )


class DecisaoSejaStaffModal(ui.Modal):
    """Modal para aprovar, recusar ou fechar uma candidatura."""

    def __init__(self, cog: "SejaStaff", canal: discord.TextChannel, acao: str):
        titulos = {
            "aprovar": "✅ Aprovar Candidatura",
            "recusar": "❌ Recusar Candidatura",
            "fechar": "🔒 Fechar Candidatura",
        }
        super().__init__(title=titulos.get(acao, "🔒 Encerrar")[:45])
        self.cog = cog
        self.canal = canal
        self.acao = acao

        self.observacao = ui.TextInput(
            label="Mensagem / Feedback ao candidato",
            placeholder=(
                "Ex: Bem-vindo à equipe! Parabéns pela aprovação."
                if acao == "aprovar"
                else "Informe o motivo ou feedback construtivo..."
            )[:100],
            style=discord.TextStyle.paragraph,
            max_length=350,
            required=(acao == "recusar"),
        )
        self.add_item(self.observacao)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        obs = (self.observacao.value or "").strip() or "Sem observações adicionais."
        await self.cog._finalizar_candidatura(interaction, self.canal, self.acao, obs)


class ConfigTextosSejaStaffModal(ui.Modal, title="✏️ Textos e Cor — Seja Staff"):
    """Modal para editar título, introdução, como funciona, botão, rodapé e cor."""

    def __init__(self, cog: "SejaStaff", guild: discord.Guild, parent_view: "PainelConfigSejaStaffView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.titulo = ui.TextInput(
            label="Título do Painel",
            default=(cfg.get("titulo") or "Seja Staff")[:80],
            max_length=80,
            required=True,
        )
        self.introducao = ui.TextInput(
            label="Bloco de introdução (acima do divisor)",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("introducao") or _default_config(guild.name)["introducao"])[:1000],
            max_length=1000,
            required=True,
        )
        self.como_funciona = ui.TextInput(
            label="Bloco 'Como funciona?' (abaixo das áreas)",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("como_funciona") or _default_config(guild.name)["como_funciona"])[:1000],
            max_length=1000,
            required=True,
        )
        self.texto_botao = ui.TextInput(
            label="Botão e Cor Hex (ex: Abrir | FF00D4)",
            default=f"{cfg.get('texto_botao', 'Abrir Ticket')} | {cfg.get('cor', COR_PADRAO_V2)}"[:70],
            max_length=70,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Rodapé abaixo do botão (opcional)",
            default=(cfg.get("rodape") or "")[:200],
            max_length=200,
            required=False,
        )

        self.add_item(self.titulo)
        self.add_item(self.introducao)
        self.add_item(self.como_funciona)
        self.add_item(self.texto_botao)
        self.add_item(self.rodape)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["titulo"] = self.titulo.value.strip()
        cfg["introducao"] = self.introducao.value.strip()
        cfg["como_funciona"] = self.como_funciona.value.strip()
        cfg["rodape"] = (self.rodape.value or "").strip()

        raw_btn_cor = self.texto_botao.value.strip()
        if "|" in raw_btn_cor:
            btn_txt, cor_txt = raw_btn_cor.rsplit("|", 1)
            cfg["texto_botao"] = btn_txt.strip()[:50] or "Abrir Ticket"
            cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", cor_txt) or cfg.get("cor", COR_PADRAO_V2)
        else:
            cfg["texto_botao"] = raw_btn_cor[:50] or "Abrir Ticket"

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigAreasSejaStaffModal(ui.Modal, title="🎯 Áreas Disponíveis"):
    """Modal para editar as áreas exibidas em badges no painel."""

    def __init__(self, cog: "SejaStaff", guild: discord.Guild, parent_view: "PainelConfigSejaStaffView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)
        atuais = ", ".join(cfg.get("areas") or DEFAULT_AREAS)

        self.areas_input = ui.TextInput(
            label="Áreas (separadas por vírgula ou |)",
            placeholder="Ex: Registro, Mov. Call, Eventos, Design",
            default=atuais[:400],
            style=discord.TextStyle.paragraph,
            max_length=400,
            required=True,
        )
        self.add_item(self.areas_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        partes = re.split(r"[,|\n]+", self.areas_input.value)
        areas = [p.strip()[:35] for p in partes if p.strip()][:15]
        if not areas:
            areas = copy.deepcopy(DEFAULT_AREAS)

        cfg = self.cog._obter_config_guild(self.guild)
        cfg["areas"] = areas
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerSejaStaffModal(ui.Modal, title="🖼️ Banner — Seja Staff"):
    """Modal para informar link HTTPS do banner ou remover."""

    def __init__(self, cog: "SejaStaff", guild: discord.Guild, parent_view: "PainelConfigSejaStaffView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.banner_url = ui.TextInput(
            label="URL da Imagem (vazio para remover)",
            placeholder="https://i.imgur.com/... (ou deixe vazio para remover)",
            default=(cfg.get("banner_url") or "")[:400],
            max_length=400,
            required=False,
        )
        self.add_item(self.banner_url)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        url = (self.banner_url.value or "").strip()
        if url and not re.match(r"^https?://\S+$", url):
            await responder_interacao(
                interaction,
                "❌ URL inválida. Use um link direto começando com `https://`.",
                ephemeral=True,
            )
            return

        cfg = self.cog._obter_config_guild(self.guild)
        cfg["banner_url"] = url
        if not url:
            cfg["banner_arquivo"] = ""
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class CargosCanaisSejaStaffView(ui.View):
    """Seletores nativos de Cargos e Canais para o Seja Staff."""

    def __init__(self, cog: "SejaStaff", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_rec = ui.RoleSelect(
            placeholder="🛡️ Cargo responsável por analisar candidaturas",
            min_values=0,
            max_values=1,
        )
        sel_rec.callback = self._set_recrutador
        self.add_item(sel_rec)

        sel_apr = ui.RoleSelect(
            placeholder="✅ Cargo entregue automaticamente ao Aprovar (opcional)",
            min_values=0,
            max_values=1,
        )
        sel_apr.callback = self._set_aprovado
        self.add_item(sel_apr)

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria onde as candidaturas serão abertas",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de Logs e Transcripts de Recrutamento",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

    async def _set_recrutador(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_recrutador_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🛡️ Cargo recrutador definido para: {f'<@&{vals[0]}>' if vals else 'Admins/Staff (/staff)'}",
            ephemeral=True,
        )

    async def _set_aprovado(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_aprovado_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"✅ Cargo ao aprovar definido para: {f'<@&{vals[0]}>' if vals else 'Manual (sem cargo automático)'}",
            ephemeral=True,
        )

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria definida para: {f'<#{vals[0]}>' if vals else 'Automática (📋・RECRUTAMENTO)'}",
            ephemeral=True,
        )

    async def _set_logs(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["canal_logs_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📋 Canal de logs definido para: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )


class PainelConfigSejaStaffView(ui.View):
    """Dashboard administrativo interativo para configurar o Seja Staff."""

    def __init__(self, cog: "SejaStaff", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/sejastaff_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        areas_txt = " | ".join(f"`{a}`" for a in (cfg.get("areas") or DEFAULT_AREAS))
        cat_txt = f"<#{cfg['categoria_id']}>" if cfg.get("categoria_id") else "`Automática (📋・RECRUTAMENTO)`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"
        rec_txt = f"<@&{cfg['cargo_recrutador_id']}>" if cfg.get("cargo_recrutador_id") else "`Admins/Staff (/staff)`"
        apr_txt = f"<@&{cfg['cargo_aprovado_id']}>" if cfg.get("cargo_aprovado_id") else "`Manual (sem cargo fixo)`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )
        aprovados = int(self.cog.estado.get("aprovados", {}).get(str(self.guild.id), 0))

        embed = discord.Embed(
            title="🛡️  CONFIGURADOR — SEJA STAFF",
            description=(
                f"**Título:** **{cfg.get('titulo', 'Seja Staff')}**\n"
                f"**Botão:** `{cfg.get('texto_botao', 'Abrir Ticket')}` • **Cor:** `#{cfg.get('cor', COR_PADRAO_V2)}`\n"
                f"**Banner:** {banner_txt} • **Aprovados:** `{aprovados}`\n"
                f"**Áreas:** {areas_txt}"
            ),
            color=cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🔗 Canais & Cargos",
            value=(
                f"📁 **Categoria:** {cat_txt}\n"
                f"📋 **Canal de Logs:** {logs_txt}\n"
                f"🛡️ **Cargo Recrutador:** {rec_txt}\n"
                f"✅ **Cargo ao Aprovar:** {apr_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Configure pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosSejaStaffModal(self.cog, self.guild, self))

    @ui.button(label="Áreas", emoji="🎯", style=discord.ButtonStyle.secondary, row=0)
    async def btn_areas(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigAreasSejaStaffModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerSejaStaffModal(self.cog, self.guild, self))

    @ui.button(label="Canais & Cargos", emoji="🏷️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_canais(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Configure os cargos e canais do recrutamento:",
            view=CargosCanaisSejaStaffView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Pré-visualizar", emoji="👁️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_preview(self, interaction: discord.Interaction, button: ui.Button):
        layout, arquivo = self.cog._construir_painel_e_arquivo(self.guild)
        kwargs: dict = {"view": layout, "ephemeral": True}
        if arquivo:
            kwargs["file"] = arquivo
        await interaction.response.send_message(**kwargs)

    @ui.button(label="Atualizar", emoji="🔄", style=discord.ButtonStyle.secondary, row=1)
    async def btn_refresh(self, interaction: discord.Interaction, button: ui.Button):
        await self.atualizar_resposta(interaction)

    @ui.button(label="Publicar Painel Aqui", emoji="📨", style=discord.ButtonStyle.success, row=2)
    async def btn_publicar(self, interaction: discord.Interaction, button: ui.Button):
        await self.cog._enviar_painel(interaction, interaction.channel)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        atual = self.cog._obter_config_guild(self.guild)
        novo = _default_config(self.guild.name)
        for chave in ("categoria_id", "canal_logs_id", "cargo_recrutador_id", "cargo_aprovado_id"):
            novo[chave] = atual.get(chave)
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal Seja Staff
# ---------------------------------------------------------------------------


class SejaStaff(commands.Cog):
    """Sistema configurável de recrutamento Seja Staff (Components V2)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = carregar_json_seguro(ARQUIVO_CONFIG)
        self.estado: dict = carregar_json_seguro(
            ARQUIVO_ESTADO,
            {"contadores": {}, "tickets": {}, "aprovados": {}},
        )
        self.estado.setdefault("contadores", {})
        self.estado.setdefault("tickets", {})
        self.estado.setdefault("aprovados", {})

    def _salvar_config(self) -> None:
        salvar_json_seguro(ARQUIVO_CONFIG, self.config)

    def _salvar_estado(self) -> None:
        salvar_json_seguro(ARQUIVO_ESTADO, self.estado)

    def _obter_config_guild(self, guild: discord.Guild) -> dict:
        key = str(guild.id)
        padrao = _default_config(guild.name)
        if key not in self.config:
            self.config[key] = padrao
            self._salvar_config()
            return self.config[key]

        cfg = self.config[key]
        for k, v in padrao.items():
            if k not in cfg:
                cfg[k] = copy.deepcopy(v)
        return cfg

    def _construir_painel_e_arquivo(
        self, guild: discord.Guild
    ) -> tuple[SejaStaffPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild)
        media_src, arquivo = resolver_banner_midia(cfg, BANNERS_DIR)
        return SejaStaffPainelLayout(guild.name, cfg, media_src=media_src), arquivo

    async def _enviar_painel(
        self,
        interaction: discord.Interaction,
        canal_destino: Optional[discord.abc.GuildChannel],
    ) -> None:
        if not interaction.guild or not isinstance(
            canal_destino, (discord.TextChannel, discord.Thread)
        ):
            await responder_interacao(
                interaction,
                "❌ Selecione um canal de texto válido para publicar o painel.",
                ephemeral=True,
            )
            return

        perms = canal_destino.permissions_for(interaction.guild.me)
        if not perms.send_messages:
            await responder_interacao(
                interaction,
                f"❌ Sem permissão para enviar mensagens em {canal_destino.mention}.",
                ephemeral=True,
            )
            return

        layout, arquivo = self._construir_painel_e_arquivo(interaction.guild)
        kwargs: dict = {
            "view": layout,
            "allowed_mentions": discord.AllowedMentions.none(),
        }
        if arquivo:
            kwargs["file"] = arquivo

        try:
            await canal_destino.send(**kwargs)
        except discord.HTTPException as e:
            await responder_interacao(
                interaction,
                f"❌ Erro ao enviar painel (`{e.status}`). Verifique a URL do banner.",
                ephemeral=True,
            )
            return

        await responder_interacao(
            interaction,
            f"✅ Painel **Seja Staff** publicado em {canal_destino.mention}!",
            ephemeral=True,
        )

    def _eh_recrutador(self, membro: discord.abc.User, guild: discord.Guild) -> bool:
        if not isinstance(membro, discord.Member):
            return False
        if membro.guild_permissions.administrator or membro.guild_permissions.manage_guild:
            return True
        cfg = self._obter_config_guild(guild)
        cargo_rec = cfg.get("cargo_recrutador_id")
        if cargo_rec and any(r.id == cargo_rec for r in membro.roles):
            return True
        cid_staff = obter_cargo_permissao(guild.id, "staff")
        if cid_staff and any(r.id == cid_staff for r in membro.roles):
            return True
        return False

    async def _criar_canal_candidatura(
        self,
        interaction: discord.Interaction,
        area: str,
        idade_disp: str,
        sobre: str,
        situacao: str,
    ) -> None:
        guild = interaction.guild
        user = interaction.user
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild)

        existente = next(
            (
                ch for ch in guild.text_channels
                if ch.topic and f"STAFF_APP_ID:{user.id}|" in ch.topic
            ),
            None,
        )
        if existente:
            await interaction.followup.send(
                f"⚠️ Você já possui uma candidatura aberta em {existente.mention}!",
                ephemeral=True,
            )
            return

        async with self._lock:
            g_key = str(guild.id)
            numero = int(self.estado["contadores"].get(g_key, 0)) + 1
            self.estado["contadores"][g_key] = numero
            self._salvar_estado()

        categoria = None
        if cfg.get("categoria_id"):
            cat_cfg = guild.get_channel(cfg["categoria_id"])
            if isinstance(cat_cfg, discord.CategoryChannel):
                categoria = cat_cfg
        if not categoria:
            categoria = discord.utils.get(guild.categories, name="📋・RECRUTAMENTO")
        if not categoria:
            try:
                categoria = await guild.create_category(name="📋・RECRUTAMENTO")
            except Exception:
                categoria = None

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                attach_files=True,
                embed_links=True,
                read_message_history=True,
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                manage_channels=True,
                manage_messages=True,
            ),
        }

        cargos_mencionar = []
        for cid in {cfg.get("cargo_recrutador_id"), obter_cargo_permissao(guild.id, "staff")}:
            if not cid:
                continue
            role = guild.get_role(cid)
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                )
                cargos_mencionar.append(role.mention)

        nome_limpo = re.sub(r"[^a-z0-9-]", "", user.name.lower())[:14] or str(user.id)[:8]
        canal_nome = f"staff-{numero:04d}-{nome_limpo}"[:95]

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Seja Staff #{numero:04d} | Área: {area[:40]} | STAFF_APP_ID:{user.id}|",
                reason=f"Candidatura Staff #{numero:04d} de {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não foi possível criar o canal da candidatura: `{e}`",
                ephemeral=True,
            )
            return

        layout = SejaStaffInternaLayout(
            numero=numero,
            candidato=user,
            area=area,
            idade_disp=idade_disp,
            sobre=sobre,
            situacao=situacao or None,
            cor_hex=cfg.get("cor", COR_PADRAO_V2),
            cargo_mencao=" ".join(cargos_mencionar) if cargos_mencionar else None,
        )

        msg = await canal.send(
            view=layout,
            allowed_mentions=discord.AllowedMentions(users=True, roles=True, everyone=False),
        )

        async with self._lock:
            self.estado["tickets"][str(canal.id)] = {
                "guild_id": guild.id,
                "message_id": msg.id,
                "numero": numero,
                "autor_id": user.id,
                "recrutador_id": None,
                "area": area,
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Sua candidatura **#{numero:04d}** foi aberta em {canal.mention}!",
            ephemeral=True,
        )

    async def _finalizar_candidatura(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        acao: str,
        observacao: str,
    ) -> None:
        guild = interaction.guild
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild)
        info = self.estado["tickets"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        recrutador_id = info.get("recrutador_id") or interaction.user.id
        numero = int(info.get("numero") or 0)
        area = info.get("area") or "Não especificada"

        membro = guild.get_member(autor_id) if autor_id else None
        cargo_extra_msg = ""

        if acao == "aprovar" and membro:
            cargo_apr_id = cfg.get("cargo_aprovado_id")
            if cargo_apr_id:
                role_apr = guild.get_role(cargo_apr_id)
                if role_apr:
                    try:
                        await membro.add_roles(
                            role_apr,
                            reason=f"Aprovado no Seja Staff #{numero:04d} por {interaction.user.name}",
                        )
                        cargo_extra_msg = f" Cargo {role_apr.mention} entregue!"
                    except discord.Forbidden:
                        cargo_extra_msg = " ⚠️ Sem permissão para entregar o cargo (verifique a hierarquia)."

        if membro and acao in ("aprovar", "recusar"):
            titulo_dm = (
                f"✅ Parabéns! Sua candidatura para **Staff ({area})** em **{guild.name}** foi **APROVADA**!"
                if acao == "aprovar"
                else f"❌ Sua candidatura para **Staff ({area})** em **{guild.name}** não foi aprovada desta vez."
            )
            try:
                await membro.send(f"{titulo_dm}\n**Mensagem da equipe:** {observacao}")
            except discord.HTTPException:
                pass

        transcript = await gerar_transcript_txt(canal, guild.name, "CANDIDATURA SEJA STAFF")
        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                titulos_log = {
                    "aprovar": f"✅ Candidatura #{numero:04d} Aprovada",
                    "recusar": f"❌ Candidatura #{numero:04d} Recusada",
                    "fechar": f"🔒 Candidatura #{numero:04d} Fechada",
                }
                cores_log = {
                    "aprovar": Cores.SUCESSO,
                    "recusar": Cores.ERRO,
                    "fechar": Cores.INFO,
                }
                embed_log = discord.Embed(
                    title=titulos_log.get(acao, f"🛡️ Candidatura #{numero:04d}"),
                    color=cores_log.get(acao, Cores.PADRAO),
                    timestamp=discord.utils.utcnow(),
                )
                embed_log.add_field(
                    name="Candidato",
                    value=f"<@{autor_id}> (`{autor_id}`)" if autor_id else "Desconhecido",
                    inline=True,
                )
                embed_log.add_field(name="Recrutador", value=f"<@{recrutador_id}>", inline=True)
                embed_log.add_field(name="Área", value=area[:100], inline=True)
                embed_log.add_field(name="Observação", value=observacao[:500], inline=False)
                try:
                    await canal_logs.send(embed=embed_log, file=transcript)
                except discord.HTTPException:
                    pass

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs and hasattr(cog_logs, "registrar_atendimento_plantao"):
            await cog_logs.registrar_atendimento_plantao(
                guild,
                interaction.user,
                "Seja Staff",
                f"{acao.title()} #{numero:04d}",
                f"Candidato: <@{autor_id}> • Área: {area[:60]}",
            )

        async with self._lock:
            self.estado["tickets"].pop(str(canal.id), None)
            if acao == "aprovar":
                g_key = str(guild.id)
                self.estado["aprovados"][g_key] = int(self.estado["aprovados"].get(g_key, 0)) + 1
            self._salvar_estado()

        await responder_interacao(interaction, "✅ Ação registrada!", ephemeral=True)

        avisos = {
            "aprovar": f"✅ Candidatura **APROVADA** por {interaction.user.mention}!{cargo_extra_msg}\n**Obs:** {observacao}",
            "recusar": f"❌ Candidatura **RECUSADA** por {interaction.user.mention}.\n**Feedback:** {observacao}",
            "fechar": f"🔒 Candidatura encerrada por {interaction.user.mention}.\n**Obs:** {observacao}",
        }
        await canal.send(f"{avisos.get(acao, '')}\n🔒 Canal será excluído em **5 segundos**...")
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Seja Staff ({acao}) por {interaction.user.name}")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        if custom_id == "seja_staff_abrir_btn":
            if not interaction.guild:
                return
            existente = next(
                (
                    ch for ch in interaction.guild.text_channels
                    if ch.topic and f"STAFF_APP_ID:{interaction.user.id}|" in ch.topic
                ),
                None,
            )
            if existente:
                await responder_interacao(
                    interaction,
                    f"⚠️ Você já possui uma candidatura aberta em {existente.mention}!",
                    ephemeral=True,
                )
                return

            cfg = self._obter_config_guild(interaction.guild)
            await interaction.response.send_modal(
                AbrirSejaStaffModal(self, cfg.get("areas") or DEFAULT_AREAS)
            )
            return

        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        canal = interaction.channel
        if custom_id not in (
            "seja_staff_claim",
            "seja_staff_aprovar",
            "seja_staff_recusar",
            "seja_staff_transcript",
            "seja_staff_close",
        ):
            return

        info = self.estado["tickets"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        eh_recrutador = self._eh_recrutador(interaction.user, interaction.guild)

        if custom_id == "seja_staff_claim":
            if not eh_recrutador:
                await responder_interacao(
                    interaction,
                    "❌ Apenas recrutadores/administradores podem assumir esta ficha.",
                    ephemeral=True,
                )
                return

            async with self._lock:
                if str(canal.id) in self.estado["tickets"]:
                    self.estado["tickets"][str(canal.id)]["recrutador_id"] = interaction.user.id
                    self._salvar_estado()

            if interaction.message:
                try:
                    view = ui.LayoutView.from_message(interaction.message, timeout=None)
                    for item in view.walk_children():
                        if isinstance(item, ui.TextDisplay) and "Recrutador:" in (item.content or ""):
                            item.content = re.sub(
                                r"🛡️ \*\*Recrutador:\*\* .*",
                                f"🛡️ **Recrutador:** {interaction.user.mention}",
                                item.content,
                            )
                        elif isinstance(item, ui.Button) and item.custom_id == "seja_staff_claim":
                            item.label = f"Assumido ({interaction.user.display_name[:15]})"
                            item.disabled = True
                    await interaction.response.edit_message(view=view)
                except Exception:
                    await responder_interacao(
                        interaction,
                        f"🙋 Ficha assumida por {interaction.user.mention}.",
                        ephemeral=True,
                    )
            await canal.send(f"🙋 {interaction.user.mention} assumiu a análise desta candidatura!")
            return

        if custom_id == "seja_staff_transcript":
            if not (eh_recrutador or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            arquivo = await gerar_transcript_txt(canal, interaction.guild.name, "CANDIDATURA SEJA STAFF")
            await interaction.followup.send("📝 Transcript gerado:", file=arquivo, ephemeral=True)
            return

        if custom_id in ("seja_staff_aprovar", "seja_staff_recusar"):
            if not eh_recrutador:
                await responder_interacao(
                    interaction,
                    "❌ Apenas recrutadores autorizados podem aprovar ou recusar candidaturas.",
                    ephemeral=True,
                )
                return
            acao = "aprovar" if custom_id == "seja_staff_aprovar" else "recusar"
            await interaction.response.send_modal(DecisaoSejaStaffModal(self, canal, acao))
            return

        if custom_id == "seja_staff_close":
            if not (eh_recrutador or interaction.user.id == autor_id):
                await responder_interacao(
                    interaction,
                    "❌ Apenas o candidato ou recrutadores podem fechar esta candidatura.",
                    ephemeral=True,
                )
                return
            await interaction.response.send_modal(DecisaoSejaStaffModal(self, canal, "fechar"))

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="sejastaff_configurar",
        description="Configura o painel Seja Staff, áreas, textos, banner, cargos e logs.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        cargo_recrutador="Cargo responsável por analisar candidaturas Seja Staff",
        cargo_aprovado="Cargo entregue automaticamente ao aprovar a candidatura (opcional)",
        categoria="Categoria onde os canais de candidatura serão abertos",
        canal_logs="Canal de logs e transcripts do recrutamento",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def sejastaff_configurar(
        self,
        interaction: discord.Interaction,
        cargo_recrutador: Optional[discord.Role] = None,
        cargo_aprovado: Optional[discord.Role] = None,
        categoria: Optional[discord.CategoryChannel] = None,
        canal_logs: Optional[discord.TextChannel] = None,
        banner_link: Optional[str] = None,
        banner_arquivo: Optional[discord.Attachment] = None,
    ) -> None:
        if not interaction.guild:
            return

        if not (
            interaction.user.guild_permissions.manage_guild
            or tem_permissao_acao(interaction, "staff")
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de **Gerenciar Servidor** ou cargo de **Staff**.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        cfg = self._obter_config_guild(interaction.guild)

        if cargo_recrutador is not None:
            cfg["cargo_recrutador_id"] = cargo_recrutador.id
        if cargo_aprovado is not None:
            cfg["cargo_aprovado_id"] = cargo_aprovado.id
        if categoria is not None:
            cfg["categoria_id"] = categoria.id
        if canal_logs is not None:
            cfg["canal_logs_id"] = canal_logs.id

        if banner_arquivo is not None:
            ct = (banner_arquivo.content_type or "").lower()
            if not ct.startswith("image/"):
                await responder_interacao(
                    interaction,
                    "❌ O arquivo de banner precisa ser uma imagem válida (`png`, `jpg`, `webp`, `gif`).",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            BANNERS_DIR.mkdir(parents=True, exist_ok=True)
            ext = Path(banner_arquivo.filename or "banner.png").suffix.lower() or ".png"
            ext = re.sub(r"[^a-z0-9.]", "", ext) or ".png"
            nome_arq = f"staff_banner_{interaction.guild.id}{ext}"
            raw = await banner_arquivo.read()
            (BANNERS_DIR / nome_arq).write_bytes(raw)
            cfg["banner_arquivo"] = nome_arq
            cfg["banner_url"] = ""
        elif banner_link is not None:
            val = banner_link.strip()
            if val.lower() in ("remover", "limpar", "none", "off"):
                cfg["banner_url"] = ""
                cfg["banner_arquivo"] = ""
            elif re.match(r"^https?://\S+$", val):
                cfg["banner_url"] = val
                cfg["banner_arquivo"] = ""
            else:
                await responder_interacao(
                    interaction,
                    "❌ Link inválido. Use um endereço começando com `https://` ou `remover`.",
                    ephemeral=True,
                )
                return

        self._salvar_config()
        view = PainelConfigSejaStaffView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="sejastaff_painel",
        description="Envia o painel visual Seja Staff (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel Seja Staff será enviado")
    async def sejastaff_painel(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
    ) -> None:
        if not interaction.guild:
            return

        if not (
            interaction.user.guild_permissions.manage_guild
            or tem_permissao_acao(interaction, "staff")
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de **Gerenciar Servidor** ou cargo de **Staff**.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        await self._enviar_painel(interaction, canal or interaction.channel)


async def setup(bot: commands.Bot):
    await bot.add_cog(SejaStaff(bot))
