"""
Sistema de Migração de Equipe / Staff com Painel Components V2.
Permite configurar título, textos, banner, rodapé, botão, cargos e logs,
abrindo formulário Modal e canal privado para análise de migração.
"""

import asyncio
import copy
import io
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
BANNERS_DIR = DATA_DIR / "migracao_banners"
ARQUIVO_CONFIG = DATA_DIR / "migracao_config.json"
ARQUIVO_ESTADO = DATA_DIR / "migracao_estado.json"

COR_PADRAO_HEX = "FF00D4"


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo": f"{guild_name} - Migração",
        "descricao": (
            "Já participa de alguma equipe e quer migrar?\n"
            "Clique no botão abaixo e preencha o formulário.\n\n"
            "**Lembre-se de ter anotado:**\n"
            "0️⃣1️⃣ O servidor de onde você está migrando;\n"
            "0️⃣2️⃣ Os seus cargos e áreas de staff no servidor."
        ),
        "texto_botao": "Abrir Ticket",
        "rodape": f"Todos os direitos reservados. © {guild_name}",
        "cor": COR_PADRAO_HEX,
        "banner_url": "",
        "banner_arquivo": "",
        "categoria_id": None,
        "canal_logs_id": None,
        "cargo_equipe_id": None,
        "cargo_aprovado_id": None,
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


def _extrair_autor_topico(topic: Optional[str]) -> int:
    match = re.search(r"MIGR_ID:(\d+)", topic or "")
    return int(match.group(1)) if match else 0


async def _gerar_transcript_arquivo(canal: discord.TextChannel, guild_name: str) -> discord.File:
    linhas = [
        f"=== TRANSCRIPT DE MIGRAÇÃO #{canal.name} ===",
        f"Servidor: {guild_name}",
        f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        "=" * 50,
        "",
    ]
    async for msg in canal.history(limit=500, oldest_first=True):
        hora = msg.created_at.strftime("%d/%m/%Y %H:%M")
        conteudo = msg.content or ""
        if msg.embeds and not conteudo:
            conteudo = f"[Embed: {msg.embeds[0].title or 'Sem título'}]"
        elif msg.components and not conteudo:
            conteudo = "[Painel/Card Components V2]"
        if msg.attachments:
            urls = ", ".join(a.url for a in msg.attachments)
            conteudo = f"{conteudo} [Anexos: {urls}]".strip()
        linhas.append(f"[{hora}] {msg.author} ({msg.author.id}): {conteudo}")

    texto = "\n".join(linhas)
    return discord.File(io.BytesIO(texto.encode("utf-8")), filename=f"transcript-{canal.name}.txt")


# ---------------------------------------------------------------------------
# Layouts Components V2 (Painel Público e Card Interno de Migração)
# ---------------------------------------------------------------------------


class MigracaoPainelLayout(ui.LayoutView):
    """Painel visual de Migração idêntico ao layout Components V2."""

    def __init__(self, guild_name: str, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        cor = _cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or f"{guild_name} - Migração").strip()
        descricao = (cfg.get("descricao") or _default_config(guild_name)["descricao"]).strip()
        texto_btn = (cfg.get("texto_botao") or "Abrir Ticket").strip()[:80]
        rodape = (cfg.get("rodape") or "").strip()

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(descricao[:3500]),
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
                    custom_id="migracao_abrir_btn",
                )
            )
        )

        if rodape:
            itens_container.append(ui.TextDisplay(f"-# {rodape}"[:500]))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class MigracaoInternaLayout(ui.LayoutView):
    """Card com os dados da ficha de migração dentro do canal privado."""

    def __init__(
        self,
        numero: int,
        autor_mention: str,
        autor_id: int,
        servidor_origem: str,
        cargos_anteriores: str,
        experiencia: str,
        provas: Optional[str] = None,
        cor_hex: str = COR_PADRAO_HEX,
        cargo_mencao: Optional[str] = None,
    ):
        super().__init__(timeout=None)
        cor = _cor_from_hex(cor_hex)

        equipe_line = f"\n🔔 **Equipe notificada:** {cargo_mencao}" if cargo_mencao else ""
        provas_line = f"\n📎 **Comprovações:** {provas}" if provas else ""

        corpo = (
            f"👤 **Candidato:** {autor_mention} (`{autor_id}`)\n"
            f"🛡️ **Avaliador:** *Aguardando análise da equipe...*"
            f"{equipe_line}\n\n"
            f"🌐 **Servidor de Origem:**\n> {servidor_origem}\n\n"
            f"🏷️ **Cargos & Áreas de Staff anteriores:**\n> {cargos_anteriores}\n\n"
            f"⏳ **Experiência & Motivo da Migração:**\n> {experiencia}"
            f"{provas_line}\n\n"
            "-# Envie prints ou provas extras aqui no chat se necessário para acelerar a análise."
        )

        acoes = ui.ActionRow(
            ui.Button(
                label="Assumir",
                emoji="🙋",
                style=discord.ButtonStyle.primary,
                custom_id="migracao_ticket_claim",
            ),
            ui.Button(
                label="Aprovar",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id="migracao_ticket_aprovar",
            ),
            ui.Button(
                label="Recusar",
                emoji="❌",
                style=discord.ButtonStyle.danger,
                custom_id="migracao_ticket_recusar",
            ),
            ui.Button(
                label="Transcript",
                emoji="📝",
                style=discord.ButtonStyle.secondary,
                custom_id="migracao_ticket_transcript",
            ),
            ui.Button(
                label="Fechar",
                emoji="🔒",
                style=discord.ButtonStyle.secondary,
                custom_id="migracao_ticket_close",
            ),
        )

        container = ui.Container(
            ui.TextDisplay(f"### ✈️ Pedido de Migração #{numero:04d}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais de Inscrição, Decisão e Configuração
# ---------------------------------------------------------------------------


class AbrirMigracaoModal(ui.Modal, title="✈️ Formulário de Migração"):
    """Formulário preenchido pelo candidato antes de abrir o ticket de migração."""

    servidor = ui.TextInput(
        label="De qual servidor está migrando?",
        placeholder="Nome do servidor, convite ou quantidade aprox. de membros",
        max_length=150,
        required=True,
    )
    cargos = ui.TextInput(
        label="Seus cargos e áreas de staff lá",
        placeholder="Ex: Moderador, Recrutador, Gestor de Eventos...",
        style=discord.TextStyle.paragraph,
        max_length=350,
        required=True,
    )
    experiencia = ui.TextInput(
        label="Experiência e motivo da migração",
        placeholder="Quanto tempo atuou como staff e por que quer migrar?",
        style=discord.TextStyle.paragraph,
        max_length=450,
        required=True,
    )
    provas = ui.TextInput(
        label="Prints / Provas (opcional agora)",
        placeholder="Links de prints (pode enviar imagens direto no ticket depois)",
        max_length=250,
        required=False,
    )

    def __init__(self, cog: "Migracao"):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._criar_canal_migracao(
            interaction=interaction,
            servidor_origem=self.servidor.value.strip(),
            cargos_anteriores=self.cargos.value.strip(),
            experiencia=self.experiencia.value.strip(),
            provas=(self.provas.value or "").strip(),
        )


class DecisaoMigracaoModal(ui.Modal):
    """Modal para aprovar, recusar ou fechar o ticket de migração com observação."""

    def __init__(self, cog: "Migracao", canal: discord.TextChannel, acao: str):
        titulos = {
            "aprovar": "✅ Aprovar Migração",
            "recusar": "❌ Recusar Migração",
            "fechar": "🔒 Fechar Ticket de Migração",
        }
        super().__init__(title=titulos.get(acao, "🔒 Encerrar Migração")[:45])
        self.cog = cog
        self.canal = canal
        self.acao = acao

        self.observacao = ui.TextInput(
            label="Observação / Motivo" if acao != "aprovar" else "Cargos / Observação da aprovação",
            placeholder=(
                "Ex: Bem-vindo à equipe! Cargo inicial atribuído."
                if acao == "aprovar"
                else "Informe o motivo ou observação (opcional)"
            )[:100],
            style=discord.TextStyle.paragraph,
            max_length=350,
            required=(acao == "recusar"),
        )
        self.add_item(self.observacao)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        obs = (self.observacao.value or "").strip() or "Sem observações adicionais."
        await self.cog._finalizar_ticket_migracao(interaction, self.canal, self.acao, obs)


class ConfigTextosMigracaoModal(ui.Modal, title="✏️ Textos e Cor da Migração"):
    """Modal para editar título, mensagem, botão, rodapé e cor do painel."""

    def __init__(self, cog: "Migracao", guild: discord.Guild, parent_view: "PainelConfigMigracaoView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.titulo = ui.TextInput(
            label="Título do Painel",
            default=(cfg.get("titulo") or f"{guild.name} - Migração")[:80],
            max_length=80,
            required=True,
        )
        self.descricao = ui.TextInput(
            label="Texto principal e orientações",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("descricao") or _default_config(guild.name)["descricao"])[:1500],
            max_length=1500,
            required=True,
        )
        self.texto_botao = ui.TextInput(
            label="Texto do botão de abertura",
            default=(cfg.get("texto_botao") or "Abrir Ticket")[:50],
            max_length=50,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Rodapé abaixo do botão (opcional)",
            default=(cfg.get("rodape") or "")[:200],
            max_length=200,
            required=False,
        )
        self.cor = ui.TextInput(
            label="Cor Hex da barra lateral (ex: FF00D4)",
            default=(cfg.get("cor") or COR_PADRAO_HEX)[:7],
            max_length=7,
            required=True,
        )

        self.add_item(self.titulo)
        self.add_item(self.descricao)
        self.add_item(self.texto_botao)
        self.add_item(self.rodape)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["titulo"] = self.titulo.value.strip()
        cfg["descricao"] = self.descricao.value.strip()
        cfg["texto_botao"] = self.texto_botao.value.strip() or "Abrir Ticket"
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_HEX

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerMigracaoModal(ui.Modal, title="🖼️ Banner da Migração"):
    """Modal para informar link HTTPS do banner ou limpar."""

    def __init__(self, cog: "Migracao", guild: discord.Guild, parent_view: "PainelConfigMigracaoView"):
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


class CargosCanaisMigracaoView(ui.View):
    """Seletores nativos de Cargos e Canais para a Migração."""

    def __init__(self, cog: "Migracao", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_equipe = ui.RoleSelect(
            placeholder="🛡️ Cargo responsável por analisar migrações",
            min_values=0,
            max_values=1,
        )
        sel_equipe.callback = self._set_equipe
        self.add_item(sel_equipe)

        sel_aprovado = ui.RoleSelect(
            placeholder="✅ Cargo entregue ao APROVAR (opcional)",
            min_values=0,
            max_values=1,
        )
        sel_aprovado.callback = self._set_aprovado
        self.add_item(sel_aprovado)

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria onde os tickets de migração abrirão",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de Logs e Transcripts de Migração",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

    async def _set_equipe(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_equipe_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🛡️ Cargo responsável definido para: {f'<@&{vals[0]}>' if vals else 'Admins/Staff (/staff)'}",
            ephemeral=True,
        )

    async def _set_aprovado(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_aprovado_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"✅ Cargo ao aprovar definido para: {f'<@&{vals[0]}>' if vals else 'Nenhum automático'}",
            ephemeral=True,
        )

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria de migração definida para: {f'<#{vals[0]}>' if vals else 'Automática (✈️・MIGRAÇÃO)'}",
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


class PainelConfigMigracaoView(ui.View):
    """Dashboard administrativo interativo para configurar o sistema de Migração."""

    def __init__(self, cog: "Migracao", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/migracao_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        cat_txt = f"<#{cfg['categoria_id']}>" if cfg.get("categoria_id") else "`Automática (✈️・MIGRAÇÃO)`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"
        eq_txt = f"<@&{cfg['cargo_equipe_id']}>" if cfg.get("cargo_equipe_id") else "`Admins/Staff (/staff)`"
        apr_txt = f"<@&{cfg['cargo_aprovado_id']}>" if cfg.get("cargo_aprovado_id") else "`Manual (sem cargo fixo)`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )

        aprovados = int(self.cog.estado.get("aprovados", {}).get(str(self.guild.id), 0))

        embed = discord.Embed(
            title="✈️  CONFIGURADOR DE MIGRAÇÃO",
            description=(
                f"**Título:** **{cfg.get('titulo')}**\n"
                f"**Botão:** `{cfg.get('texto_botao', 'Abrir Ticket')}` • **Cor:** `#{cfg.get('cor', COR_PADRAO_HEX)}`\n"
                f"**Banner:** {banner_txt} • **Migrações Aprovadas:** `{aprovados}`\n"
                f"**Rodapé:** `{cfg.get('rodape') or 'Nenhum'}`"
            ),
            color=_cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🔗 Canais & Cargos",
            value=(
                f"📁 **Categoria:** {cat_txt}\n"
                f"📋 **Canal de Logs:** {logs_txt}\n"
                f"🛡️ **Cargo Analisador:** {eq_txt}\n"
                f"✅ **Cargo ao Aprovar:** {apr_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Edite pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosMigracaoModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerMigracaoModal(self.cog, self.guild, self))

    @ui.button(label="Canais & Cargos", emoji="🏷️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_canais(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Configure os canais e cargos do sistema de migração:",
            view=CargosCanaisMigracaoView(self.cog, self.guild),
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
        await self.cog._enviar_painel_migracao(interaction, interaction.channel)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        atual = self.cog._obter_config_guild(self.guild)
        novo = _default_config(self.guild.name)
        novo["categoria_id"] = atual.get("categoria_id")
        novo["canal_logs_id"] = atual.get("canal_logs_id")
        novo["cargo_equipe_id"] = atual.get("cargo_equipe_id")
        novo["cargo_aprovado_id"] = atual.get("cargo_aprovado_id")
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal de Migração
# ---------------------------------------------------------------------------


class Migracao(commands.Cog):
    """Cog responsável pelo painel de Migração e fluxo de recrutamento de staff."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = _carregar_json(ARQUIVO_CONFIG)
        self.estado: dict = _carregar_json(
            ARQUIVO_ESTADO,
            {"contadores": {}, "tickets": {}, "aprovados": {}},
        )
        self.estado.setdefault("contadores", {})
        self.estado.setdefault("tickets", {})
        self.estado.setdefault("aprovados", {})

    def _salvar_config(self) -> None:
        _salvar_json(ARQUIVO_CONFIG, self.config)

    def _salvar_estado(self) -> None:
        _salvar_json(ARQUIVO_ESTADO, self.estado)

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
    ) -> tuple[MigracaoPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild)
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

        return MigracaoPainelLayout(guild.name, cfg, media_src=media_src), arquivo

    async def _enviar_painel_migracao(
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
                f"❌ Erro ao enviar painel de migração (`{e.status}`). Verifique a URL do banner.",
                ephemeral=True,
            )
            return

        await responder_interacao(
            interaction,
            f"✅ Painel de **Migração** enviado em {canal_destino.mention}!",
            ephemeral=True,
        )

    def _eh_avaliador(self, membro: discord.abc.User, guild: discord.Guild) -> bool:
        if not isinstance(membro, discord.Member):
            return False
        if membro.guild_permissions.administrator or membro.guild_permissions.manage_guild:
            return True
        cfg = self._obter_config_guild(guild)
        cargo_eq = cfg.get("cargo_equipe_id")
        if cargo_eq and any(r.id == cargo_eq for r in membro.roles):
            return True
        cid_staff = obter_cargo_permissao(guild.id, "staff")
        if cid_staff and any(r.id == cid_staff for r in membro.roles):
            return True
        return False

    async def _criar_canal_migracao(
        self,
        interaction: discord.Interaction,
        servidor_origem: str,
        cargos_anteriores: str,
        experiencia: str,
        provas: str,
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
                if ch.topic and f"MIGR_ID:{user.id}|" in ch.topic
            ),
            None,
        )
        if existente:
            await interaction.followup.send(
                f"⚠️ Você já possui um pedido de migração aberto em {existente.mention}!",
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
            categoria = discord.utils.get(guild.categories, name="✈️・MIGRAÇÃO")
        if not categoria:
            try:
                categoria = await guild.create_category(name="✈️・MIGRAÇÃO")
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
        for cid in {cfg.get("cargo_equipe_id"), obter_cargo_permissao(guild.id, "staff")}:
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
        canal_nome = f"migracao-{numero:04d}-{nome_limpo}"[:95]

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Migração #{numero:04d} | {user.name} | MIGR_ID:{user.id}|",
                reason=f"Ticket de migração #{numero:04d} aberto por {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não foi possível criar o canal da migração: `{e}`",
                ephemeral=True,
            )
            return

        layout = MigracaoInternaLayout(
            numero=numero,
            autor_mention=user.mention,
            autor_id=user.id,
            servidor_origem=servidor_origem,
            cargos_anteriores=cargos_anteriores,
            experiencia=experiencia,
            provas=provas or None,
            cor_hex=cfg.get("cor", COR_PADRAO_HEX),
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
                "avaliador_id": None,
                "servidor_origem": servidor_origem,
                "cargos_anteriores": cargos_anteriores,
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Seu pedido de migração **#{numero:04d}** foi aberto em {canal.mention}!",
            ephemeral=True,
        )

    async def _finalizar_ticket_migracao(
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
        avaliador_id = info.get("avaliador_id") or interaction.user.id
        numero = int(info.get("numero") or 0)
        servidor_origem = info.get("servidor_origem") or "Não informado"
        cargos_anteriores = info.get("cargos_anteriores") or "Não informado"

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
                            reason=f"Migração #{numero:04d} aprovada por {interaction.user.name}",
                        )
                        cargo_extra_msg = f" Cargo {role_apr.mention} entregue!"
                    except discord.Forbidden:
                        cargo_extra_msg = " ⚠️ Sem permissão para entregar o cargo configurado (verifique a hierarquia)."

        if membro and acao in ("aprovar", "recusar"):
            titulo_dm = (
                f"✅ Sua migração em **{guild.name}** foi **APROVADA**!"
                if acao == "aprovar"
                else f"❌ Sua migração em **{guild.name}** foi **RECUSADA**."
            )
            try:
                await membro.send(f"{titulo_dm}\n**Observação:** {observacao}")
            except discord.HTTPException:
                pass

        transcript = await _gerar_transcript_arquivo(canal, guild.name)
        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                titulos_log = {
                    "aprovar": f"✅ Migração #{numero:04d} Aprovada",
                    "recusar": f"❌ Migração #{numero:04d} Recusada",
                    "fechar": f"🔒 Migração #{numero:04d} Fechada",
                }
                cores_log = {
                    "aprovar": Cores.SUCESSO,
                    "recusar": Cores.ERRO,
                    "fechar": Cores.INFO,
                }
                embed_log = discord.Embed(
                    title=titulos_log.get(acao, f"✈️ Migração #{numero:04d}"),
                    color=cores_log.get(acao, Cores.PADRAO),
                    timestamp=discord.utils.utcnow(),
                )
                embed_log.add_field(
                    name="Candidato",
                    value=f"<@{autor_id}> (`{autor_id}`)" if autor_id else "Desconhecido",
                    inline=True,
                )
                embed_log.add_field(name="Responsável", value=f"<@{avaliador_id}>", inline=True)
                embed_log.add_field(name="Servidor Anterior", value=servidor_origem[:300], inline=False)
                embed_log.add_field(name="Cargos Anteriores", value=cargos_anteriores[:400], inline=False)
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
                "Migração",
                f"{acao.title()} #{numero:04d}",
                f"Candidato: <@{autor_id}>",
            )

        async with self._lock:
            self.estado["tickets"].pop(str(canal.id), None)
            if acao == "aprovar":
                g_key = str(guild.id)
                self.estado["aprovados"][g_key] = int(self.estado["aprovados"].get(g_key, 0)) + 1
            self._salvar_estado()

        await responder_interacao(interaction, "✅ Ação concluída!", ephemeral=True)

        avisos = {
            "aprovar": f"✅ Migração **APROVADA** por {interaction.user.mention}!{cargo_extra_msg}\n**Obs:** {observacao}",
            "recusar": f"❌ Migração **RECUSADA** por {interaction.user.mention}.\n**Motivo:** {observacao}",
            "fechar": f"🔒 Ticket de migração fechado por {interaction.user.mention}.\n**Obs:** {observacao}",
        }
        await canal.send(f"{avisos.get(acao, '')}\n🔒 Canal será excluído em **5 segundos**...")
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Migração ({acao}) por {interaction.user.name}")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        if custom_id == "migracao_abrir_btn":
            if not interaction.guild:
                return
            existente = next(
                (
                    ch for ch in interaction.guild.text_channels
                    if ch.topic and f"MIGR_ID:{interaction.user.id}|" in ch.topic
                ),
                None,
            )
            if existente:
                await responder_interacao(
                    interaction,
                    f"⚠️ Você já possui uma solicitação de migração aberta em {existente.mention}!",
                    ephemeral=True,
                )
                return

            await interaction.response.send_modal(AbrirMigracaoModal(self))
            return

        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        canal = interaction.channel
        if custom_id not in (
            "migracao_ticket_claim",
            "migracao_ticket_aprovar",
            "migracao_ticket_recusar",
            "migracao_ticket_transcript",
            "migracao_ticket_close",
        ):
            return

        info = self.estado["tickets"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        eh_staff = self._eh_avaliador(interaction.user, interaction.guild)

        if custom_id == "migracao_ticket_claim":
            if not eh_staff:
                await responder_interacao(
                    interaction,
                    "❌ Apenas membros autorizados da equipe podem assumir esta análise.",
                    ephemeral=True,
                )
                return

            async with self._lock:
                if str(canal.id) in self.estado["tickets"]:
                    self.estado["tickets"][str(canal.id)]["avaliador_id"] = interaction.user.id
                    self._salvar_estado()

            if interaction.message:
                try:
                    view = ui.LayoutView.from_message(interaction.message, timeout=None)
                    for item in view.walk_children():
                        if isinstance(item, ui.TextDisplay) and "Avaliador:" in (item.content or ""):
                            item.content = re.sub(
                                r"🛡️ \*\*Avaliador:\*\* .*",
                                f"🛡️ **Avaliador:** {interaction.user.mention}",
                                item.content,
                            )
                        elif isinstance(item, ui.Button) and item.custom_id == "migracao_ticket_claim":
                            item.label = f"Assumido ({interaction.user.display_name[:15]})"
                            item.disabled = True
                    await interaction.response.edit_message(view=view)
                except Exception:
                    await responder_interacao(
                        interaction,
                        f"🙋 Análise assumida por {interaction.user.mention}.",
                        ephemeral=True,
                    )
            await canal.send(f"🙋 {interaction.user.mention} assumiu a análise desta migração!")
            return

        if custom_id == "migracao_ticket_transcript":
            if not (eh_staff or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            arquivo = await _gerar_transcript_arquivo(canal, interaction.guild.name)
            await interaction.followup.send("📝 Transcript gerado:", file=arquivo, ephemeral=True)
            return

        if custom_id in ("migracao_ticket_aprovar", "migracao_ticket_recusar"):
            if not eh_staff:
                await responder_interacao(
                    interaction,
                    "❌ Apenas a equipe avaliadora pode aprovar ou recusar migrações.",
                    ephemeral=True,
                )
                return
            acao = "aprovar" if custom_id == "migracao_ticket_aprovar" else "recusar"
            await interaction.response.send_modal(DecisaoMigracaoModal(self, canal, acao))
            return

        if custom_id == "migracao_ticket_close":
            if not (eh_staff or interaction.user.id == autor_id):
                await responder_interacao(
                    interaction,
                    "❌ Apenas o candidato ou a equipe avaliadora pode fechar este ticket.",
                    ephemeral=True,
                )
                return
            await interaction.response.send_modal(DecisaoMigracaoModal(self, canal, "fechar"))

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="migracao_configurar",
        description="Configura o painel de Migração, textos, banner, cargos e logs.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        cargo_equipe="Cargo responsável por analisar pedidos de migração",
        cargo_aprovado="Cargo entregue automaticamente ao aprovar a migração (opcional)",
        categoria="Categoria onde os tickets de migração serão abertos",
        canal_logs="Canal de logs e transcripts das migrações",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def migracao_configurar(
        self,
        interaction: discord.Interaction,
        cargo_equipe: Optional[discord.Role] = None,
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

        if cargo_equipe is not None:
            cfg["cargo_equipe_id"] = cargo_equipe.id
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
            nome_arq = f"migr_banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigMigracaoView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="migracao_painel",
        description="Envia o painel visual de Migração (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel de migração será enviado")
    async def migracao_painel(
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

        await self._enviar_painel_migracao(interaction, canal or interaction.channel)


async def setup(bot: commands.Bot):
    await bot.add_cog(Migracao(bot))
