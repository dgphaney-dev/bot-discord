"""
Sistema de Verificação com Painel Components V2.
Permite configurar verificadores específicos, textos, banner, cargo de verificado,
logs privados (sem vazar provas) e abertura de canal exclusivo entre membro e verificador.
"""

import asyncio
import copy
import json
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

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BANNERS_DIR = DATA_DIR / "verificacao_banners"
ARQUIVO_CONFIG = DATA_DIR / "verificacao_config.json"
ARQUIVO_ESTADO = DATA_DIR / "verificacao_estado.json"

COR_PADRAO_HEX = "FF00D4"

DEFAULT_CONFIG = {
    "titulo": "☑️ | Verificação",
    "descricao": (
        "A verificação garante a veracidade das postagens.\n"
        "Verifique-se para ter acesso aos canais de mídia.\n\n"
        "**Como funciona?**\n"
        "0️⃣1️⃣ Você terá que mostrar seu rosto para um admin;\n"
        "0️⃣2️⃣ Ninguém terá acesso às provas da sua verificação."
    ),
    "subtitulo_verificadores": "Escolha um verificador",
    "placeholder": "Selecione um verificador...",
    "cor": COR_PADRAO_HEX,
    "banner_url": "",
    "banner_arquivo": "",
    "verificadores_ids": [],
    "cargo_verificado_id": None,
    "cargo_remover_id": None,
    "cargo_verificador_id": None,
    "categoria_id": None,
    "canal_logs_id": None,
}


def _carregar_json(caminho: Path, padrao: Optional[dict] = None) -> dict:
    if not caminho.exists():
        return copy.deepcopy(padrao) if padrao else {}
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
            return dados if isinstance(dados, dict) else (copy.deepcopy(padrao) if padrao else {})
    except Exception:
        return copy.deepcopy(padrao) if padrao else {}


def _salvar_json(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)


def _cor_from_hex(hex_str: Optional[str]) -> discord.Colour:
    limpo = re.sub(r"[^0-9A-Fa-f]", "", hex_str or "")
    if len(limpo) == 6:
        return discord.Colour(int(limpo, 16))
    return discord.Colour(int(COR_PADRAO_HEX, 16))


def _extrair_ids_topico(topic: Optional[str]) -> tuple[int, int]:
    """Extrai (autor_id, verificador_id) do tópico do canal de verificação."""
    t = topic or ""
    m_autor = re.search(r"VERIF_ID:(\d+)", t)
    m_verif = re.search(r"VERIFICADOR:(\d+)", t)
    return (
        int(m_autor.group(1)) if m_autor else 0,
        int(m_verif.group(1)) if m_verif else 0,
    )


# ---------------------------------------------------------------------------
# Layouts Components V2 (Painel Público e Card Interno de Verificação)
# ---------------------------------------------------------------------------


class VerificacaoPainelLayout(ui.LayoutView):
    """Painel principal de Verificação idêntico ao layout Components V2."""

    def __init__(
        self,
        guild: discord.Guild,
        cfg: dict,
        media_src: Optional[str] = None,
    ):
        super().__init__(timeout=None)

        cor = _cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or DEFAULT_CONFIG["titulo"]).strip()
        descricao = (cfg.get("descricao") or DEFAULT_CONFIG["descricao"]).strip()
        subtitulo_v = (cfg.get("subtitulo_verificadores") or "Escolha um verificador").strip()
        verif_ids = [int(v) for v in (cfg.get("verificadores_ids") or []) if v]

        if verif_ids:
            mencoes_str = " | ".join(f"<@{uid}>" for uid in verif_ids[:25])
        elif cfg.get("cargo_verificador_id"):
            mencoes_str = f"<@&{cfg['cargo_verificador_id']}>"
        else:
            mencoes_str = "*Equipe de Verificação disponível*"

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(descricao[:3000]),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(f"### {subtitulo_v}\n{mencoes_str}"[:1500]),
        ]

        if media_src:
            itens_container.append(
                ui.MediaGallery(discord.MediaGalleryItem(media=media_src))
            )

        opcoes_select: list[discord.SelectOption] = []
        for uid in verif_ids[:25]:
            membro = guild.get_member(uid)
            nome = membro.display_name if membro else f"Verificador {uid}"
            opcoes_select.append(
                discord.SelectOption(
                    label=nome[:100],
                    value=str(uid),
                    emoji="☑️",
                    description=f"Iniciar verificação privada com {nome}"[:100],
                )
            )

        if not opcoes_select:
            opcoes_select.append(
                discord.SelectOption(
                    label="Qualquer Verificador Disponível",
                    value="any",
                    emoji="☑️",
                    description="Abrir atendimento privado com um verificador disponível",
                )
            )

        select = ui.Select(
            placeholder=(cfg.get("placeholder") or "Selecione um verificador...")[:150],
            custom_id="verif_select_verificador",
            min_values=1,
            max_values=1,
            options=opcoes_select,
        )
        itens_container.append(ui.ActionRow(select))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class VerificacaoInternaLayout(ui.LayoutView):
    """Card exibido dentro do canal privado exclusivo de verificação."""

    def __init__(
        self,
        autor_mention: str,
        autor_id: int,
        verificador_txt: str,
        cor_hex: str = COR_PADRAO_HEX,
    ):
        super().__init__(timeout=None)
        cor = _cor_from_hex(cor_hex)

        corpo = (
            f"👤 **Solicitante:** {autor_mention} (`{autor_id}`)\n"
            f"🛡️ **Verificador Escolhido:** {verificador_txt}\n\n"
            "> **Como prosseguir:**\n"
            "> • Envie aqui sua comprovação conforme orientado ou combine a call com o verificador.\n"
            "> • Apenas você e o verificador têm acesso a este canal privado.\n\n"
            "-# Assim que concluído, o verificador aprovará e este canal será apagado com segurança."
        )

        acoes = ui.ActionRow(
            ui.Button(
                label="Aprovar Verificação",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id="verif_btn_aprovar",
            ),
            ui.Button(
                label="Recusar",
                emoji="❌",
                style=discord.ButtonStyle.danger,
                custom_id="verif_btn_recusar",
            ),
            ui.Button(
                label="Trocar Verificador",
                emoji="🔄",
                style=discord.ButtonStyle.secondary,
                custom_id="verif_btn_trocar",
            ),
            ui.Button(
                label="Cancelar / Fechar",
                emoji="🔒",
                style=discord.ButtonStyle.secondary,
                custom_id="verif_btn_cancelar",
            ),
        )

        container = ui.Container(
            ui.TextDisplay("### ☑️ Verificação Privada em Andamento"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais e Sub-Views (Recusa, Troca de Verificador, Configurador Admin)
# ---------------------------------------------------------------------------


class RecusarVerifModal(ui.Modal, title="❌ Recusar Verificação"):
    """Modal para o verificador informar o motivo ao recusar."""

    motivo = ui.TextInput(
        label="Motivo da recusa",
        placeholder="Ex: Foto ilegível / Não compareceu / Conta suspeita",
        style=discord.TextStyle.paragraph,
        max_length=300,
        required=True,
    )

    def __init__(self, cog: "Verificacao", canal: discord.TextChannel):
        super().__init__()
        self.cog = cog
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._finalizar_recusa(interaction, self.canal, self.motivo.value.strip())


class TrocarVerificadorView(ui.View):
    """Select temporário para trocar o verificador responsável pelo canal."""

    def __init__(self, cog: "Verificacao", canal: discord.TextChannel, guild: discord.Guild):
        super().__init__(timeout=60)
        self.cog = cog
        self.canal = canal
        cfg = cog._obter_config_guild(guild.id)
        verif_ids = [int(v) for v in (cfg.get("verificadores_ids") or []) if v]

        opts = []
        for uid in verif_ids[:25]:
            membro = guild.get_member(uid)
            if membro:
                opts.append(
                    discord.SelectOption(
                        label=membro.display_name[:100],
                        value=str(uid),
                        emoji="🛡️",
                    )
                )

        if not opts:
            opts.append(
                discord.SelectOption(
                    label="Liberar para Equipe Geral",
                    value="any",
                    emoji="🛡️",
                )
            )

        sel = ui.Select(placeholder="Escolha o novo verificador...", options=opts)
        sel.callback = self._trocar
        self.add_item(sel)

    async def _trocar(self, interaction: discord.Interaction):
        val = (interaction.data or {}).get("values", [""])[0]
        await self.cog._executar_troca_verificador(interaction, self.canal, val)


class GerenciarVerificadoresView(ui.View):
    """Permite escolher até 25 verificadores usando o seletor nativo de usuários."""

    def __init__(self, cog: "Verificacao", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_users = ui.UserSelect(
            placeholder="Selecione os verificadores que aparecerão no painel...",
            min_values=0,
            max_values=25,
        )
        sel_users.callback = self._ao_selecionar_users
        self.add_item(sel_users)

    async def _ao_selecionar_users(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        ids_validos = []
        for raw_id in vals:
            uid = int(raw_id)
            membro = self.guild.get_member(uid)
            if membro and not membro.bot:
                ids_validos.append(uid)

        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["verificadores_ids"] = ids_validos
        self.cog._salvar_config()

        if ids_validos:
            lista = " | ".join(f"<@{u}>" for u in ids_validos)
            msg = f"✅ Verificadores salvos (**{len(ids_validos)}**): {lista}"
        else:
            msg = "✅ Lista de verificadores específicos limpa (modo equipe geral)."

        await responder_interacao(interaction, msg, ephemeral=True)


class CargosCanaisVerifView(ui.View):
    """Seletores nativos de Cargos e Canais para a Verificação."""

    def __init__(self, cog: "Verificacao", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_aprovado = ui.RoleSelect(
            placeholder="✅ Cargo entregue ao APROVAR verificação",
            min_values=0,
            max_values=1,
        )
        sel_aprovado.callback = self._set_cargo_aprovado
        self.add_item(sel_aprovado)

        sel_remover = ui.RoleSelect(
            placeholder="➖ Cargo REMOVIDO ao aprovar (opcional, ex: @NãoVerificado)",
            min_values=0,
            max_values=1,
        )
        sel_remover.callback = self._set_cargo_remover
        self.add_item(sel_remover)

        sel_verificador = ui.RoleSelect(
            placeholder="🛡️ Cargo geral de Verificador/Staff (opcional)",
            min_values=0,
            max_values=1,
        )
        sel_verificador.callback = self._set_cargo_verif
        self.add_item(sel_verificador)

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria onde os canais privados serão abertos",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de Logs (apenas registro, sem enviar provas)",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

    async def _set_cargo_aprovado(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["cargo_verificado_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"✅ Cargo de Verificado definido para: {f'<@&{vals[0]}>' if vals else 'Nenhum'}",
            ephemeral=True,
        )

    async def _set_cargo_remover(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["cargo_remover_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"➖ Cargo a remover definido para: {f'<@&{vals[0]}>' if vals else 'Nenhum'}",
            ephemeral=True,
        )

    async def _set_cargo_verif(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["cargo_verificador_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🛡️ Cargo de Verificador definido para: {f'<@&{vals[0]}>' if vals else 'Apenas Admins/Staff'}",
            ephemeral=True,
        )

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria de verificação definida para: {f'<#{vals[0]}>' if vals else 'Automática (☑️・VERIFICAÇÃO)'}",
            ephemeral=True,
        )

    async def _set_logs(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["canal_logs_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📋 Canal de logs definido para: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )


class ConfigTextosVerifModal(ui.Modal, title="✏️ Textos e Cor da Verificação"):
    """Modal para editar título, regras, subtítulo dos verificadores, placeholder e cor."""

    def __init__(self, cog: "Verificacao", guild: discord.Guild, parent_view: "PainelConfigVerificacaoView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild.id)

        self.titulo = ui.TextInput(
            label="Título do Painel",
            default=(cfg.get("titulo") or DEFAULT_CONFIG["titulo"])[:80],
            max_length=80,
            required=True,
        )
        self.descricao = ui.TextInput(
            label="Mensagem e instruções (Como funciona?)",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("descricao") or DEFAULT_CONFIG["descricao"])[:1500],
            max_length=1500,
            required=True,
        )
        self.subtitulo = ui.TextInput(
            label="Título acima dos verificadores",
            default=(cfg.get("subtitulo_verificadores") or "Escolha um verificador")[:80],
            max_length=80,
            required=True,
        )
        self.placeholder = ui.TextInput(
            label="Texto padrão do menu seletor",
            default=(cfg.get("placeholder") or "Selecione um verificador...")[:100],
            max_length=100,
            required=True,
        )
        self.cor = ui.TextInput(
            label="Cor Hex da barra lateral (ex: FF00D4)",
            default=(cfg.get("cor") or COR_PADRAO_HEX)[:7],
            max_length=7,
            required=True,
        )

        self.add_item(self.titulo)
        self.add_item(self.descricao)
        self.add_item(self.subtitulo)
        self.add_item(self.placeholder)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["titulo"] = self.titulo.value.strip()
        cfg["descricao"] = self.descricao.value.strip()
        cfg["subtitulo_verificadores"] = self.subtitulo.value.strip()
        cfg["placeholder"] = self.placeholder.value.strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_HEX

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerVerifModal(ui.Modal, title="🖼️ Banner da Verificação"):
    """Modal para informar link HTTPS do banner ou remover."""

    def __init__(self, cog: "Verificacao", guild: discord.Guild, parent_view: "PainelConfigVerificacaoView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild.id)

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

        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["banner_url"] = url
        if not url:
            cfg["banner_arquivo"] = ""
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class PainelConfigVerificacaoView(ui.View):
    """Dashboard administrativo interativo para configurar o sistema de Verificação."""

    def __init__(self, cog: "Verificacao", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/verificacao_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild.id)
        verif_ids = cfg.get("verificadores_ids") or []
        verif_txt = (
            " | ".join(f"<@{uid}>" for uid in verif_ids[:15])
            if verif_ids
            else "`Nenhum fixo (usa equipe geral)`"
        )
        if len(verif_ids) > 15:
            verif_txt += f" *(+{len(verif_ids) - 15})*"

        cargo_v = f"<@&{cfg['cargo_verificado_id']}>" if cfg.get("cargo_verificado_id") else "`⚠️ Não definido`"
        cargo_r = f"<@&{cfg['cargo_remover_id']}>" if cfg.get("cargo_remover_id") else "`Nenhum`"
        cargo_staff = f"<@&{cfg['cargo_verificador_id']}>" if cfg.get("cargo_verificador_id") else "`Padrão (Admins/Staff)`"
        cat_txt = f"<#{cfg['categoria_id']}>" if cfg.get("categoria_id") else "`Automática (☑️・VERIFICAÇÃO)`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )

        total_aprovados = int(self.cog.estado.get("totais_aprovados", {}).get(str(self.guild.id), 0))

        embed = discord.Embed(
            title="☑️  CONFIGURADOR DE VERIFICAÇÃO",
            description=(
                f"**Título:** **{cfg.get('titulo', DEFAULT_CONFIG['titulo'])}**\n"
                f"**Cor da Borda:** `#{cfg.get('cor', COR_PADRAO_HEX)}` • **Banner:** {banner_txt}\n"
                f"**Membros Verificados:** `{total_aprovados}`"
            ),
            color=_cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="👥 Verificadores Exibidos no Painel",
            value=verif_txt[:1024],
            inline=False,
        )
        embed.add_field(
            name="🔗 Cargos & Canais",
            value=(
                f"✅ **Cargo Verificado:** {cargo_v}\n"
                f"➖ **Cargo a Remover:** {cargo_r}\n"
                f"🛡️ **Cargo Verificador:** {cargo_staff}\n"
                f"📁 **Categoria:** {cat_txt}\n"
                f"📋 **Logs (sem provas):** {logs_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Configure pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosVerifModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerVerifModal(self.cog, self.guild, self))

    @ui.button(label="Verificadores", emoji="👥", style=discord.ButtonStyle.secondary, row=0)
    async def btn_verifs(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Selecione abaixo até 25 membros que serão listados como verificadores:",
            view=GerenciarVerificadoresView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Cargos & Canais", emoji="🏷️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_cargos_canais(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Selecione os cargos e canais do sistema de verificação:",
            view=CargosCanaisVerifView(self.cog, self.guild),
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
        await self.cog._enviar_painel_verificacao(interaction, interaction.channel)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        atual = self.cog._obter_config_guild(self.guild.id)
        novo = copy.deepcopy(DEFAULT_CONFIG)
        # Mantém verificadores, cargos e canais já selecionados se desejar apenas resetar visual
        novo["verificadores_ids"] = atual.get("verificadores_ids", [])
        novo["cargo_verificado_id"] = atual.get("cargo_verificado_id")
        novo["cargo_remover_id"] = atual.get("cargo_remover_id")
        novo["cargo_verificador_id"] = atual.get("cargo_verificador_id")
        novo["categoria_id"] = atual.get("categoria_id")
        novo["canal_logs_id"] = atual.get("canal_logs_id")
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal de Verificação
# ---------------------------------------------------------------------------


class Verificacao(commands.Cog):
    """Cog de Verificação com escolha de verificador e aprovação em canal privado."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = _carregar_json(ARQUIVO_CONFIG)
        self.estado: dict = _carregar_json(
            ARQUIVO_ESTADO,
            {"canais": {}, "totais_aprovados": {}},
        )
        self.estado.setdefault("canais", {})
        self.estado.setdefault("totais_aprovados", {})

    def _salvar_config(self) -> None:
        _salvar_json(ARQUIVO_CONFIG, self.config)

    def _salvar_estado(self) -> None:
        _salvar_json(ARQUIVO_ESTADO, self.estado)

    def _obter_config_guild(self, guild_id: int) -> dict:
        key = str(guild_id)
        if key not in self.config:
            self.config[key] = copy.deepcopy(DEFAULT_CONFIG)
            self._salvar_config()
            return self.config[key]

        cfg = self.config[key]
        for k, v in DEFAULT_CONFIG.items():
            if k not in cfg:
                cfg[k] = copy.deepcopy(v)
        return cfg

    def _construir_painel_e_arquivo(
        self, guild: discord.Guild
    ) -> tuple[VerificacaoPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild.id)
        arquivo: Optional[discord.File] = None
        media_src: Optional[str] = None

        banner_arq = cfg.get("banner_arquivo") or ""
        if banner_arq:
            caminho_arq = BANNERS_DIR / banner_arq
            if caminho_arq.exists():
                arquivo = discord.File(caminho_arq, filename=banner_arq)
                media_src = f"attachment://{banner_arq}"

        if not media_src and cfg.get("banner_url"):
            media_src = cfg["banner_url"]

        return VerificacaoPainelLayout(guild, cfg, media_src=media_src), arquivo

    async def _enviar_painel_verificacao(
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
                f"❌ Erro ao enviar painel de verificação (`{e.status}`). Verifique a URL do banner.",
                ephemeral=True,
            )
            return

        await responder_interacao(
            interaction,
            f"✅ Painel de **Verificação** enviado em {canal_destino.mention}!",
            ephemeral=True,
        )

    def _pode_julgar_verificacao(
        self,
        membro: discord.abc.User,
        guild: discord.Guild,
        autor_id: int,
        verif_escolhido_id: int,
    ) -> bool:
        if not isinstance(membro, discord.Member):
            return False
        if membro.guild_permissions.administrator or membro.guild_permissions.manage_roles:
            return True
        # Impede o próprio solicitante de se aprovar mesmo se por acaso estiver na lista
        if membro.id == autor_id:
            return False
        if verif_escolhido_id and membro.id == verif_escolhido_id:
            return True
        cfg = self._obter_config_guild(guild.id)
        if membro.id in (cfg.get("verificadores_ids") or []):
            return True
        if cfg.get("cargo_verificador_id") and any(
            r.id == cfg["cargo_verificador_id"] for r in membro.roles
        ):
            return True
        cid_staff = obter_cargo_permissao(guild.id, "staff")
        if cid_staff and any(r.id == cid_staff for r in membro.roles):
            return True
        return False

    async def _abrir_canal_verificacao(
        self,
        interaction: discord.Interaction,
        escolha: str,
    ) -> None:
        guild = interaction.guild
        user = interaction.user
        if not guild or not isinstance(user, discord.Member):
            return

        cfg = self._obter_config_guild(guild.id)
        cargo_verificado_id = cfg.get("cargo_verificado_id")
        if cargo_verificado_id and any(r.id == cargo_verificado_id for r in user.roles):
            await responder_interacao(
                interaction,
                "✅ Você já possui o cargo de verificado neste servidor!",
                ephemeral=True,
            )
            return

        existente = next(
            (
                ch for ch in guild.text_channels
                if ch.topic and f"VERIF_ID:{user.id}|" in ch.topic
            ),
            None,
        )
        if existente:
            await responder_interacao(
                interaction,
                f"⚠️ Você já possui uma verificação aberta em {existente.mention}!",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        verif_id = int(escolha) if escolha.isdigit() else 0
        verif_member = guild.get_member(verif_id) if verif_id else None

        categoria = None
        if cfg.get("categoria_id"):
            cat_cfg = guild.get_channel(cfg["categoria_id"])
            if isinstance(cat_cfg, discord.CategoryChannel):
                categoria = cat_cfg
        if not categoria:
            categoria = discord.utils.get(guild.categories, name="☑️・VERIFICAÇÃO")
        if not categoria:
            try:
                categoria = await guild.create_category(name="☑️・VERIFICAÇÃO")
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

        if verif_member:
            overwrites[verif_member] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                attach_files=True,
                read_message_history=True,
                manage_messages=True,
            )
            verificador_txt = verif_member.mention
        else:
            # Se modo equipe geral (sem verificador fixo), libera para cargo de verificador ou staff
            verif_role_id = cfg.get("cargo_verificador_id") or obter_cargo_permissao(guild.id, "staff")
            if verif_role_id:
                role_v = guild.get_role(verif_role_id)
                if role_v:
                    overwrites[role_v] = discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        read_message_history=True,
                    )
                    verificador_txt = role_v.mention
                else:
                    verificador_txt = "Equipe de Verificação"
            else:
                verificador_txt = "Equipe de Verificação"

        nome_limpo = re.sub(r"[^a-z0-9-]", "", user.name.lower())[:18] or str(user.id)[:8]
        canal_nome = f"verif-{nome_limpo}"[:95]

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Verificação | VERIF_ID:{user.id}|VERIFICADOR:{verif_id}|",
                reason=f"Verificação iniciada por {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não foi possível criar o canal privado: `{e}`",
                ephemeral=True,
            )
            return

        layout = VerificacaoInternaLayout(
            autor_mention=user.mention,
            autor_id=user.id,
            verificador_txt=verificador_txt,
            cor_hex=cfg.get("cor", COR_PADRAO_HEX),
        )
        msg = await canal.send(
            view=layout,
            allowed_mentions=discord.AllowedMentions(users=True, roles=True, everyone=False),
        )

        async with self._lock:
            self.estado["canais"][str(canal.id)] = {
                "guild_id": guild.id,
                "message_id": msg.id,
                "autor_id": user.id,
                "verificador_id": verif_id,
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Canal privado de verificação criado em {canal.mention}!",
            ephemeral=True,
        )

    async def _registrar_log_verificacao(
        self,
        guild: discord.Guild,
        cfg: dict,
        aprovado: bool,
        autor_id: int,
        verificador: discord.abc.User,
        motivo: Optional[str] = None,
    ) -> None:
        logs_id = cfg.get("canal_logs_id")
        if not logs_id:
            return
        canal_logs = guild.get_channel(logs_id)
        if not isinstance(canal_logs, discord.TextChannel):
            return

        embed = discord.Embed(
            title="✅ Verificação Aprovada" if aprovado else "❌ Verificação Recusada",
            color=Cores.SUCESSO if aprovado else Cores.ERRO,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Membro", value=f"<@{autor_id}> (`{autor_id}`)", inline=True)
        embed.add_field(name="Verificador", value=verificador.mention, inline=True)
        if motivo:
            embed.add_field(name="Motivo", value=motivo[:500], inline=False)
        embed.set_footer(text="Registro sigiloso • nenhuma mídia foi encaminhada")
        try:
            await canal_logs.send(embed=embed)
        except discord.HTTPException:
            pass

        cog_logs = self.bot.get_cog("Logs")
        if cog_logs and hasattr(cog_logs, "registrar_atendimento_plantao"):
            await cog_logs.registrar_atendimento_plantao(
                guild,
                verificador,
                "Verificação",
                "Aprovada" if aprovado else "Recusada",
                f"Membro: <@{autor_id}>",
            )

    async def _aprovar_verificacao(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
    ) -> None:
        guild = interaction.guild
        if not guild:
            return

        info = self.estado["canais"].get(str(canal.id), {})
        t_autor, t_verif = _extrair_ids_topico(getattr(canal, "topic", ""))
        autor_id = info.get("autor_id") or t_autor
        verif_id = info.get("verificador_id") or t_verif

        if not self._pode_julgar_verificacao(interaction.user, guild, autor_id, verif_id):
            await responder_interacao(
                interaction,
                "❌ Apenas o verificador selecionado ou a administração pode aprovar esta verificação.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild.id)

        membro = guild.get_member(autor_id)
        cargo_dado_txt = ""
        if membro:
            cargo_v_id = cfg.get("cargo_verificado_id")
            if cargo_v_id:
                role_v = guild.get_role(cargo_v_id)
                if role_v:
                    try:
                        await membro.add_roles(role_v, reason=f"Verificado por {interaction.user.name}")
                        cargo_dado_txt = f" Cargo {role_v.mention} entregue!"
                    except discord.Forbidden:
                        cargo_dado_txt = " ⚠️ Não tive permissão para entregar o cargo de verificado (verifique a hierarquia)."

            cargo_r_id = cfg.get("cargo_remover_id")
            if cargo_r_id:
                role_r = guild.get_role(cargo_r_id)
                if role_r and role_r in membro.roles:
                    try:
                        await membro.remove_roles(role_r, reason=f"Verificado por {interaction.user.name}")
                    except discord.Forbidden:
                        pass

            try:
                await membro.send(
                    f"☑️ Parabéns! Sua verificação em **{guild.name}** foi **aprovada** por {interaction.user.mention}."
                )
            except discord.HTTPException:
                pass

        async with self._lock:
            self.estado["canais"].pop(str(canal.id), None)
            g_key = str(guild.id)
            self.estado["totais_aprovados"][g_key] = int(self.estado["totais_aprovados"].get(g_key, 0)) + 1
            self._salvar_estado()

        await self._registrar_log_verificacao(guild, cfg, True, autor_id, interaction.user)
        await responder_interacao(interaction, "✅ Verificação aprovada!", ephemeral=True)
        await canal.send(
            f"☑️ Verificação de <@{autor_id}> **APROVADA** por {interaction.user.mention}!{cargo_dado_txt}\n"
            "🔒 Este canal será excluído em **5 segundos** para preservar sua privacidade..."
        )
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Verificação aprovada por {interaction.user.name}")
        except discord.HTTPException:
            pass

    async def _finalizar_recusa(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        motivo: str,
    ) -> None:
        guild = interaction.guild
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild.id)
        info = self.estado["canais"].get(str(canal.id), {})
        t_autor, _ = _extrair_ids_topico(getattr(canal, "topic", ""))
        autor_id = info.get("autor_id") or t_autor

        membro = guild.get_member(autor_id)
        if membro:
            try:
                await membro.send(
                    f"❌ Sua verificação em **{guild.name}** foi recusada por {interaction.user.mention}.\n"
                    f"**Motivo:** {motivo}"
                )
            except discord.HTTPException:
                pass

        async with self._lock:
            self.estado["canais"].pop(str(canal.id), None)
            self._salvar_estado()

        await self._registrar_log_verificacao(guild, cfg, False, autor_id, interaction.user, motivo=motivo)
        await responder_interacao(interaction, "❌ Verificação recusada.", ephemeral=True)
        await canal.send(
            f"❌ Verificação recusada por {interaction.user.mention}.\n"
            f"**Motivo:** {motivo}\n"
            "🔒 Excluindo canal em **5 segundos**..."
        )
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Verificação recusada por {interaction.user.name}")
        except discord.HTTPException:
            pass

    async def _executar_troca_verificador(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        novo_val: str,
    ) -> None:
        guild = interaction.guild
        if not guild:
            return

        cfg = self._obter_config_guild(guild.id)
        info = self.estado["canais"].get(str(canal.id), {})
        t_autor, t_verif = _extrair_ids_topico(getattr(canal, "topic", ""))
        autor_id = info.get("autor_id") or t_autor
        antigo_verif_id = info.get("verificador_id") or t_verif

        if antigo_verif_id and antigo_verif_id != autor_id:
            antigo = guild.get_member(antigo_verif_id)
            if antigo:
                try:
                    await canal.set_permissions(antigo, overwrite=None)
                except discord.HTTPException:
                    pass

        novo_id = int(novo_val) if novo_val.isdigit() else 0
        novo_member = guild.get_member(novo_id) if novo_id else None
        if novo_member:
            await canal.set_permissions(
                novo_member,
                view_channel=True,
                send_messages=True,
                attach_files=True,
                read_message_history=True,
                manage_messages=True,
            )
            verif_txt = novo_member.mention
        else:
            verif_role_id = cfg.get("cargo_verificador_id") or obter_cargo_permissao(guild.id, "staff")
            role_v = guild.get_role(verif_role_id) if verif_role_id else None
            if role_v:
                await canal.set_permissions(
                    role_v,
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                )
                verif_txt = role_v.mention
            else:
                verif_txt = "Equipe de Verificação"

        try:
            await canal.edit(topic=f"Verificação | VERIF_ID:{autor_id}|VERIFICADOR:{novo_id}|")
        except discord.HTTPException:
            pass

        msg_id = info.get("message_id")
        async with self._lock:
            if str(canal.id) in self.estado["canais"]:
                self.estado["canais"][str(canal.id)]["verificador_id"] = novo_id
                self._salvar_estado()

        if msg_id:
            try:
                card_msg = await canal.fetch_message(msg_id)
                view = ui.LayoutView.from_message(card_msg, timeout=None)
                for item in view.walk_children():
                    if isinstance(item, ui.TextDisplay) and "Verificador Escolhido:" in (item.content or ""):
                        item.content = re.sub(
                            r"🛡️ \*\*Verificador Escolhido:\*\* .*",
                            f"🛡️ **Verificador Escolhido:** {verif_txt}",
                            item.content,
                        )
                await card_msg.edit(view=view)
            except Exception:
                pass

        await interaction.response.edit_message(
            content=f"🔄 Verificador alterado para {verif_txt}!",
            view=None,
        )
        await canal.send(
            f"🔄 {interaction.user.mention} alterou o verificador responsável para {verif_txt}!",
            allowed_mentions=discord.AllowedMentions(users=True, roles=True, everyone=False),
        )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        if custom_id == "verif_select_verificador":
            valores = data.get("values") or []
            escolha = valores[0] if valores else "any"
            await self._abrir_canal_verificacao(interaction, escolha)
            return

        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        canal = interaction.channel

        if custom_id == "verif_btn_aprovar":
            await self._aprovar_verificacao(interaction, canal)
            return

        if custom_id == "verif_btn_recusar":
            info = self.estado["canais"].get(str(canal.id), {})
            t_autor, t_verif = _extrair_ids_topico(getattr(canal, "topic", ""))
            autor_id = info.get("autor_id") or t_autor
            verif_id = info.get("verificador_id") or t_verif

            if not self._pode_julgar_verificacao(interaction.user, interaction.guild, autor_id, verif_id):
                await responder_interacao(
                    interaction,
                    "❌ Apenas o verificador ou a administração pode recusar.",
                    ephemeral=True,
                )
                return

            await interaction.response.send_modal(RecusarVerifModal(self, canal))
            return

        if custom_id == "verif_btn_trocar":
            info = self.estado["canais"].get(str(canal.id), {})
            t_autor, t_verif = _extrair_ids_topico(getattr(canal, "topic", ""))
            autor_id = info.get("autor_id") or t_autor
            verif_id = info.get("verificador_id") or t_verif
            eh_autor = interaction.user.id == autor_id
            pode_gerenciar = eh_autor or self._pode_julgar_verificacao(
                interaction.user, interaction.guild, autor_id, verif_id
            )
            if not pode_gerenciar:
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return

            await responder_interacao(
                interaction,
                "Selecione o novo verificador para assumir este canal:",
                view=TrocarVerificadorView(self, canal, interaction.guild),
                ephemeral=True,
            )
            return

        if custom_id == "verif_btn_cancelar":
            info = self.estado["canais"].get(str(canal.id), {})
            t_autor, t_verif = _extrair_ids_topico(getattr(canal, "topic", ""))
            autor_id = info.get("autor_id") or t_autor
            verif_id = info.get("verificador_id") or t_verif
            eh_autor = interaction.user.id == autor_id
            pode_gerenciar = eh_autor or self._pode_julgar_verificacao(
                interaction.user, interaction.guild, autor_id, verif_id
            )
            if not pode_gerenciar:
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return

            async with self._lock:
                self.estado["canais"].pop(str(canal.id), None)
                self._salvar_estado()

            await responder_interacao(interaction, "🔒 Cancelando verificação...", ephemeral=True)
            await canal.send("🔒 Verificação cancelada. Este canal será excluído em **5 segundos**...")
            await asyncio.sleep(5)
            try:
                await canal.delete(reason=f"Verificação cancelada por {interaction.user.name}")
            except discord.HTTPException:
                pass

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="verificacao_configurar",
        description="Configura o painel de Verificação, verificadores, banner e cargo verificado.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        cargo_verificado="Cargo entregue automaticamente ao aprovar a verificação",
        cargo_remover="Cargo removido ao aprovar (opcional, ex: @NãoVerificado)",
        categoria="Categoria onde os canais privados de verificação serão abertos",
        canal_logs="Canal privado de logs (registra aprovações/recusas sem enviar provas)",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def verificacao_configurar(
        self,
        interaction: discord.Interaction,
        cargo_verificado: Optional[discord.Role] = None,
        cargo_remover: Optional[discord.Role] = None,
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

        cfg = self._obter_config_guild(interaction.guild.id)

        if cargo_verificado is not None:
            cfg["cargo_verificado_id"] = cargo_verificado.id
        if cargo_remover is not None:
            cfg["cargo_remover_id"] = cargo_remover.id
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
            nome_arq = f"verif_banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigVerificacaoView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="verificacao_painel",
        description="Envia o painel visual de Verificação (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel de verificação será enviado")
    async def verificacao_painel(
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

        await self._enviar_painel_verificacao(interaction, canal or interaction.channel)


async def setup(bot: commands.Bot):
    await bot.add_cog(Verificacao(bot))
