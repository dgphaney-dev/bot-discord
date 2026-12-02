"""
Sistema Completo de Suporte & Tickets (Components V2).
Painel visual personalizável estilo Suporte V2, formulário por categoria,
gerenciamento de atendimento e sistema de avaliação/feedback ao encerrar.
"""

import asyncio
import copy
import io
import json
import os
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
BANNERS_DIR = DATA_DIR / "suporte_banners"
ARQUIVO_CONFIG = DATA_DIR / "tickets_config.json"
ARQUIVO_ESTADO = DATA_DIR / "tickets_estado.json"

COR_PADRAO_HEX = "FF00D4"

DEFAULT_OPCOES = [
    {
        "id": "denuncia",
        "label": "Denunciar Membro",
        "emoji": "🚨",
        "description": "Reportar quebra de regras, assédio ou spam",
        "pergunta": "Quem você está denunciando (ID/@) e o que aconteceu?",
    },
    {
        "id": "suporte_geral",
        "label": "Suporte & Dúvidas",
        "emoji": "🛠️",
        "description": "Ajuda técnica, dúvidas sobre o servidor ou cargos",
        "pergunta": "Descreva sua dúvida ou problema detalhadamente:",
    },
    {
        "id": "vip_parcerias",
        "label": "VIP & Parcerias",
        "emoji": "💎",
        "description": "Ativar benefícios VIP, compras ou propor parcerias",
        "pergunta": "Informe detalhes do seu VIP/pedido ou proposta:",
    },
    {
        "id": "revisao_punicao",
        "label": "Revisão / Apelação",
        "emoji": "⚖️",
        "description": "Solicitar revisão de advertência, mute ou banimento",
        "pergunta": "Explique o ocorrido e por que solicita revisão:",
    },
]

DEFAULT_CONFIG = {
    "titulo": "Suporte",
    "emoji_titulo": "🛡️",
    "descricao": (
        "Alguém no servidor está te incomodando?\n"
        "Utilize esse sistema para reportar um membro ou pedir suporte.\n\n"
        "**Como usar:**\n"
        "0️⃣1️⃣ Escolha uma das opções abaixo;\n"
        "0️⃣2️⃣ Preencha o formulário;\n"
        "0️⃣3️⃣ Aguarde nosso atendimento."
    ),
    "rodape": "Horário de atendimento garantido: 13:00 até às 23:00.",
    "placeholder": "Escolha o tipo de suporte...",
    "cor": COR_PADRAO_HEX,
    "banner_url": "",
    "banner_arquivo": "",
    "categoria_id": None,
    "canal_logs_id": None,
    "canal_feedback_id": None,
    "cargo_suporte_id": None,
    "opcoes": DEFAULT_OPCOES,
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


def _sanitizar_emoji(texto: Optional[str], fallback: Optional[str] = None) -> Optional[str]:
    val = (texto or "").strip()
    if not val:
        return fallback
    if len(val) > 64 or " " in val:
        return fallback
    return val


def _extrair_autor_topico(topic: Optional[str]) -> int:
    match = re.search(r"ID:\s*(\d+)", topic or "")
    return int(match.group(1)) if match else 0


async def _gerar_transcript_arquivo(canal: discord.TextChannel, guild_name: str) -> discord.File:
    linhas = [
        f"=== TRANSCRIPT DO ATENDIMENTO #{canal.name} ===",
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
# Layouts V2 (Painel de Abertura, Card Interno do Ticket, Feedback DM/Canal)
# ---------------------------------------------------------------------------


class SuportePainelLayout(ui.LayoutView):
    """Painel principal de Suporte com visual Components V2 configurável."""

    def __init__(self, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        cor = _cor_from_hex(cfg.get("cor"))
        emoji_t = (cfg.get("emoji_titulo") or "🛡️").strip()
        titulo = (cfg.get("titulo") or "Suporte").strip()
        descricao = (cfg.get("descricao") or DEFAULT_CONFIG["descricao"]).strip()
        rodape = (cfg.get("rodape") or "").strip()

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {emoji_t} {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
        ]

        corpo = descricao
        if rodape:
            corpo += f"\n\n-# {rodape}"
        itens_container.append(ui.TextDisplay(corpo[:3900]))

        if media_src:
            itens_container.append(
                ui.MediaGallery(discord.MediaGalleryItem(media=media_src))
            )

        opcoes_cfg = cfg.get("opcoes") or DEFAULT_OPCOES
        select_options = []
        for idx, opt in enumerate(opcoes_cfg[:25]):
            emoji_opt = _sanitizar_emoji(opt.get("emoji"))
            kwargs = {
                "label": (opt.get("label") or f"Opção {idx + 1}")[:100],
                "value": (opt.get("id") or f"opt_{idx}")[:100],
                "description": ((opt.get("description") or "")[:100] or None),
            }
            if emoji_opt:
                kwargs["emoji"] = emoji_opt
            try:
                select_options.append(discord.SelectOption(**kwargs))
            except Exception:
                kwargs.pop("emoji", None)
                select_options.append(discord.SelectOption(**kwargs))

        select = ui.Select(
            placeholder=(cfg.get("placeholder") or "Escolha o tipo de suporte...")[:150],
            custom_id="suporte_abrir_select",
            min_values=1,
            max_values=1,
            options=select_options,
        )
        itens_container.append(ui.ActionRow(select))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class TicketInternoLayout(ui.LayoutView):
    """Card principal exibido dentro do canal privado do atendimento."""

    def __init__(
        self,
        numero: int,
        categoria_label: str,
        categoria_emoji: str,
        autor_mention: str,
        autor_id: int,
        assunto: str,
        detalhes: str,
        envolvidos: Optional[str] = None,
        cor_hex: str = COR_PADRAO_HEX,
        atendente_mention: Optional[str] = None,
        cargo_mencao: Optional[str] = None,
    ):
        super().__init__(timeout=None)
        cor = _cor_from_hex(cor_hex)

        cabecalho = ui.TextDisplay(f"### {categoria_emoji} Atendimento #{numero:04d} — {categoria_label}")
        divisor = ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)

        status_atendente = atendente_mention or "*Aguardando membro da equipe...*"
        equipe_line = f"\n🔔 **Equipe notificada:** {cargo_mencao}" if cargo_mencao else ""
        detalhes_fmt = "\n".join(f"> {linha}" for linha in detalhes.strip().splitlines())
        envolvidos_line = f"\n👥 **Envolvidos / Provas:** `{envolvidos.strip()}`" if (envolvidos and envolvidos.strip()) else ""

        corpo = (
            f"👤 **Solicitante:** {autor_mention} (`{autor_id}`)\n"
            f"🛠️ **Atendente:** {status_atendente}"
            f"{equipe_line}\n"
            f"📌 **Assunto:** {assunto}"
            f"{envolvidos_line}\n\n"
            f"**Detalhes enviados:**\n{detalhes_fmt[:1500]}"
        )

        acoes = ui.ActionRow(
            ui.Button(
                label="Assumir",
                emoji="🙋",
                style=discord.ButtonStyle.primary,
                custom_id="suporte_ticket_claim",
                disabled=bool(atendente_mention),
            ),
            ui.Button(
                label="Add Membro",
                emoji="👥",
                style=discord.ButtonStyle.secondary,
                custom_id="suporte_ticket_add",
            ),
            ui.Button(
                label="Transcript",
                emoji="📝",
                style=discord.ButtonStyle.secondary,
                custom_id="suporte_ticket_transcript",
            ),
            ui.Button(
                label="Encerrar Suporte",
                emoji="🔒",
                style=discord.ButtonStyle.danger,
                custom_id="suporte_ticket_close",
            ),
        )

        container = ui.Container(
            cabecalho,
            divisor,
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


class FeedbackSolicitacaoLayout(ui.LayoutView):
    """Cartão de avaliação enviado ao usuário no encerramento (DM ou canal)."""

    def __init__(
        self,
        guild_id: int,
        guild_name: str,
        numero: int,
        categoria_label: str,
        autor_id: int,
        staff_id: int,
        cor_hex: str = COR_PADRAO_HEX,
        incluir_fechar_canal: bool = False,
        channel_id: int = 0,
    ):
        super().__init__(timeout=None)
        cor = _cor_from_hex(cor_hex)

        atendente_txt = f"<@{staff_id}>" if staff_id else "Equipe de Suporte"
        texto = (
            f"Seu atendimento **#{numero:04d}** em **{guild_name}** foi encerrado!\n\n"
            f"📂 **Categoria:** {categoria_label}\n"
            f"🛠️ **Atendido por:** {atendente_txt}\n\n"
            "Como você avalia o atendimento recebido? Clique em uma nota abaixo para deixar seu feedback:"
        )

        botoes_estrelas = [
            ui.Button(
                emoji="⭐",
                label=str(n),
                style=discord.ButtonStyle.secondary,
                custom_id=f"sup_fb:{guild_id}:{autor_id}:{n}:{staff_id}:{numero}",
            )
            for n in range(1, 6)
        ]

        itens: list[ui.Item] = [
            ui.TextDisplay("### ⭐ Avalie o Atendimento"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(texto),
            ui.ActionRow(*botoes_estrelas),
        ]

        if incluir_fechar_canal and channel_id:
            itens.append(
                ui.ActionRow(
                    ui.Button(
                        label="Fechar Canal Sem Avaliar",
                        emoji="🗑️",
                        style=discord.ButtonStyle.danger,
                        custom_id=f"sup_fb_skip:{channel_id}:{autor_id}",
                    )
                )
            )

        self.add_item(ui.Container(*itens, accent_colour=cor))


class FeedbackPublicadoLayout(ui.LayoutView):
    """Card publicado no canal oficial de feedbacks do servidor."""

    def __init__(
        self,
        autor_mention: str,
        autor_tag: str,
        estrelas: int,
        comentario: str,
        categoria_label: str,
        staff_id: int,
        numero: int,
        media: float,
        total: int,
        cor_hex: str = COR_PADRAO_HEX,
    ):
        super().__init__(timeout=None)
        estrelas_str = "⭐" * estrelas + "☆" * (5 - estrelas)
        atendente_txt = f"<@{staff_id}>" if staff_id else "Equipe de Suporte"
        comentario_fmt = "\n".join(f"> {linha}" for linha in (comentario or "Sem comentário adicional.").splitlines())

        corpo = (
            f"👤 **Avaliador:** {autor_mention} (`{autor_tag}`)\n"
            f"🛠️ **Atendente:** {atendente_txt}\n"
            f"📂 **Categoria:** {categoria_label}\n"
            f"✨ **Nota:** {estrelas_str} **({estrelas}/5)**\n\n"
            f"**Comentário:**\n{comentario_fmt[:1500]}\n\n"
            f"-# Atendimento #{numero:04d} • Média do servidor: {media:.1f}★ ({total} avaliação/ões)"
        )

        container = ui.Container(
            ui.TextDisplay("### 🌟 Novo Feedback de Suporte"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            accent_colour=_cor_from_hex(cor_hex),
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais de Abertura, Fechamento e Feedback
# ---------------------------------------------------------------------------


class AbrirSuporteModal(ui.Modal):
    """Formulário preenchido pelo usuário após escolher a categoria do suporte."""

    def __init__(self, cog: "Tickets", opt: dict):
        titulo_modal = f"Suporte • {opt.get('label', 'Atendimento')}"[:45]
        super().__init__(title=titulo_modal)
        self.cog = cog
        self.opt = opt

        self.assunto = ui.TextInput(
            label="Assunto do Atendimento",
            placeholder="Resuma em poucas palavras...",
            max_length=100,
            required=True,
        )
        self.detalhes = ui.TextInput(
            label="Descreva sua solicitação",
            placeholder=(opt.get("pergunta") or "Explique detalhadamente o que precisa...")[:100],
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=True,
        )
        self.envolvidos = ui.TextInput(
            label="Envolvidos / ID / Provas (opcional)",
            placeholder="Ex: @membro, ID ou link de print (se houver)",
            max_length=250,
            required=False,
        )

        self.add_item(self.assunto)
        self.add_item(self.detalhes)
        self.add_item(self.envolvidos)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._criar_canal_ticket(
            interaction=interaction,
            opt=self.opt,
            assunto=self.assunto.value.strip(),
            detalhes=self.detalhes.value.strip(),
            envolvidos=(self.envolvidos.value or "").strip(),
        )


class EncerrarSuporteModal(ui.Modal, title="🔒 Encerrar Atendimento"):
    """Modal rápido ao clicar em Encerrar Suporte para registrar motivo opcional."""

    motivo = ui.TextInput(
        label="Motivo / Observação (opcional)",
        placeholder="Ex: Dúvida resolvida! (Pode deixar em branco)",
        style=discord.TextStyle.short,
        max_length=250,
        required=False,
    )

    def __init__(self, cog: "Tickets", canal: discord.TextChannel):
        super().__init__()
        self.cog = cog
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction) -> None:
        motivo_txt = (self.motivo.value or "").strip() or "Atendimento finalizado."
        await self.cog._encerrar_ticket_fluxo(interaction, self.canal, motivo_txt)


class FeedbackComentarioModal(ui.Modal):
    """Modal para o usuário escrever o comentário ao avaliar de 1 a 5 estrelas."""

    comentario = ui.TextInput(
        label="Seu comentário sobre o atendimento",
        placeholder="Conte como foi o atendimento (opcional)...",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False,
    )

    def __init__(
        self,
        cog: "Tickets",
        guild_id: int,
        autor_id: int,
        estrelas: int,
        staff_id: int,
        numero: int,
        card_message: Optional[discord.Message],
    ):
        super().__init__(title=f"⭐ Avaliação: {estrelas}/5")
        self.cog = cog
        self.guild_id = guild_id
        self.autor_id = autor_id
        self.estrelas = estrelas
        self.staff_id = staff_id
        self.numero = numero
        self.card_message = card_message

    async def on_submit(self, interaction: discord.Interaction) -> None:
        comentario_txt = (self.comentario.value or "").strip() or "Nenhum comentário adicional."
        await self.cog._registrar_feedback(
            interaction=interaction,
            guild_id=self.guild_id,
            autor_id=self.autor_id,
            estrelas=self.estrelas,
            staff_id=self.staff_id,
            numero=self.numero,
            comentario=comentario_txt,
            card_message=self.card_message,
        )


# ---------------------------------------------------------------------------
# Views Auxiliares (Adicionar Membro + Configurador Interativo do Admin)
# ---------------------------------------------------------------------------


class AddMembroTicketView(ui.View):
    """Seletor efêmero para adicionar alguém ao canal do ticket."""

    def __init__(self, canal: discord.TextChannel):
        super().__init__(timeout=60)
        self.canal = canal

        sel = ui.UserSelect(
            placeholder="Escolha quem adicionar ao atendimento...",
            min_values=1,
            max_values=5,
        )
        sel.callback = self._ao_selecionar
        self.add_item(sel)

    async def _ao_selecionar(self, interaction: discord.Interaction):
        membros = [
            interaction.guild.get_member(int(uid))
            for uid in (interaction.data or {}).get("values", [])
            if interaction.guild
        ]
        adicionados = []
        for membro in membros:
            if not membro:
                continue
            await self.canal.set_permissions(
                membro,
                view_channel=True,
                send_messages=True,
                attach_files=True,
                read_message_history=True,
            )
            adicionados.append(membro.mention)

        await interaction.response.edit_message(
            content=f"✅ Adicionado(s) ao ticket: {', '.join(adicionados) or 'ninguém'}.",
            view=None,
        )
        if adicionados:
            await self.canal.send(f"👥 {interaction.user.mention} adicionou {', '.join(adicionados)} ao atendimento.")


class ConfigTextosModal(ui.Modal, title="✏️ Textos e Cor do Painel"):
    """Modal para editar título, textos, rodapé, placeholder e cor do painel."""

    def __init__(self, cog: "Tickets", guild: discord.Guild, parent_view: "PainelConfigSuporteView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild.id)

        self.titulo = ui.TextInput(
            label="Título + Emoji (ex: 🛡️ Suporte)",
            default=f"{cfg.get('emoji_titulo', '🛡️')} {cfg.get('titulo', 'Suporte')}"[:80],
            max_length=80,
            required=True,
        )
        self.descricao = ui.TextInput(
            label="Mensagem principal e passos",
            style=discord.TextStyle.paragraph,
            default=cfg.get("descricao", DEFAULT_CONFIG["descricao"])[:1500],
            max_length=1500,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Subtexto / Horário (opcional)",
            default=(cfg.get("rodape") or "")[:200],
            max_length=200,
            required=False,
        )
        self.placeholder = ui.TextInput(
            label="Texto padrão do menu seletor",
            default=(cfg.get("placeholder") or "Escolha o tipo de suporte...")[:100],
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
        self.add_item(self.rodape)
        self.add_item(self.placeholder)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild.id)

        raw_titulo = self.titulo.value.strip()
        partes = raw_titulo.split(" ", 1)
        if len(partes) == 2 and len(partes[0]) <= 32 and not partes[0].isalnum():
            cfg["emoji_titulo"] = partes[0]
            cfg["titulo"] = partes[1].strip() or "Suporte"
        else:
            cfg["titulo"] = raw_titulo

        cfg["descricao"] = self.descricao.value.strip()
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["placeholder"] = self.placeholder.value.strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_HEX

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerModal(ui.Modal, title="🖼️ Configurar Banner do Painel"):
    """Modal para informar link HTTPS do banner ou remover o banner atual."""

    def __init__(self, cog: "Tickets", guild: discord.Guild, parent_view: "PainelConfigSuporteView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild.id)

        self.banner_url = ui.TextInput(
            label="URL da Imagem (deixe vazio para remover)",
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


class AdicionarOpcaoModal(ui.Modal, title="➕ Nova Categoria de Suporte"):
    """Modal para adicionar uma categoria ao dropdown do painel de suporte."""

    emoji = ui.TextInput(
        label="Emoji da opção (opcional)",
        placeholder="Ex: 🎮 ou 💰",
        max_length=32,
        required=False,
    )
    nome = ui.TextInput(
        label="Nome da Opção",
        placeholder="Ex: Compra de VIP / Dúvida Financeira",
        max_length=80,
        required=True,
    )
    descricao = ui.TextInput(
        label="Descrição curta no menu",
        placeholder="Ex: Tire dúvidas sobre planos e entregas",
        max_length=95,
        required=False,
    )
    pergunta = ui.TextInput(
        label="Pergunta guia no formulário",
        placeholder="Ex: Informe o comprovante ou dúvida:",
        max_length=100,
        required=False,
    )

    def __init__(self, cog: "Tickets", guild: discord.Guild, parent_view: "PainelConfigSuporteView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild.id)
        opcoes = cfg.setdefault("opcoes", copy.deepcopy(DEFAULT_OPCOES))
        if len(opcoes) >= 25:
            await responder_interacao(
                interaction,
                "❌ Limite máximo de 25 opções atingido.",
                ephemeral=True,
            )
            return

        nome_limpo = self.nome.value.strip()
        slug = re.sub(r"[^a-z0-9_]", "_", nome_limpo.lower())[:30].strip("_") or f"opt_{len(opcoes)}"
        existentes = {o.get("id") for o in opcoes}
        base_slug = slug
        contador = 2
        while slug in existentes:
            slug = f"{base_slug}_{contador}"
            contador += 1

        opcoes.append(
            {
                "id": slug,
                "label": nome_limpo,
                "emoji": _sanitizar_emoji(self.emoji.value, "📌"),
                "description": (self.descricao.value or "").strip() or "Abrir atendimento nesta categoria",
                "pergunta": (self.pergunta.value or "").strip() or "Descreva detalhadamente sua solicitação:",
            }
        )
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class RemoverOpcaoView(ui.View):
    """Seletor temporário para excluir uma opção de suporte configurada."""

    def __init__(self, cog: "Tickets", guild: discord.Guild, parent_view: "PainelConfigSuporteView"):
        super().__init__(timeout=60)
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view

        cfg = cog._obter_config_guild(guild.id)
        opcoes = cfg.get("opcoes") or []
        opts = [
            discord.SelectOption(
                label=(o.get("label") or o["id"])[:100],
                value=o["id"][:100],
                description=(o.get("description") or "")[:100] or None,
            )
            for o in opcoes[:25]
        ]
        sel = ui.Select(placeholder="Escolha qual categoria remover...", options=opts)
        sel.callback = self._remover
        self.add_item(sel)

    async def _remover(self, interaction: discord.Interaction):
        cfg = self.cog._obter_config_guild(self.guild.id)
        opcoes = cfg.get("opcoes") or []
        if len(opcoes) <= 1:
            await interaction.response.edit_message(
                content="❌ É necessário manter pelo menos **1 opção** no painel de suporte.",
                view=None,
            )
            return

        alvo_id = (interaction.data or {}).get("values", [""])[0]
        cfg["opcoes"] = [o for o in opcoes if o.get("id") != alvo_id]
        self.cog._salvar_config()
        await interaction.response.edit_message(
            content=f"🗑️ Opção removida! Agora existem **{len(cfg['opcoes'])}** categorias.",
            view=None,
        )


class CanaisCargoConfigView(ui.View):
    """Subpainel com seletores nativos de Categoria, Logs, Feedback e Cargo."""

    def __init__(self, cog: "Tickets", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria onde os tickets serão abertos",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_fb = ui.ChannelSelect(
            placeholder="⭐ Canal onde os feedbacks serão publicados",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_fb.callback = self._set_fb
        self.add_item(sel_fb)

        sel_logs = ui.ChannelSelect(
            placeholder="📝 Canal de logs e transcripts",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

        sel_role = ui.RoleSelect(
            placeholder="🛡️ Cargo da equipe de Suporte",
            min_values=0,
            max_values=1,
        )
        sel_role.callback = self._set_role
        self.add_item(sel_role)

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria de tickets definida para: {f'<#{vals[0]}>' if vals else 'Automática (🎟️・ATENDIMENTO)'}",
            ephemeral=True,
        )

    async def _set_fb(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["canal_feedback_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"⭐ Canal de feedbacks definido para: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )

    async def _set_logs(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["canal_logs_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📝 Canal de logs definido para: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )

    async def _set_role(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild.id)
        cfg["cargo_suporte_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🛡️ Cargo de suporte definido para: {f'<@&{vals[0]}>' if vals else 'Padrão (/staff)'}",
            ephemeral=True,
        )


class PainelConfigSuporteView(ui.View):
    """Dashboard interativo administrativo para configurar todo o sistema de Suporte."""

    def __init__(self, cog: "Tickets", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/suporte_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild.id)
        opcoes = cfg.get("opcoes") or []
        lista_opcoes = "\n".join(
            f"• {o.get('emoji') or '📌'} **{o.get('label')}** — *{o.get('description') or ''}*"
            for o in opcoes[:10]
        )
        if len(opcoes) > 10:
            lista_opcoes += f"\n*...e mais {len(opcoes) - 10} opção(ões).*"

        cat_txt = f"<#{cfg['categoria_id']}>" if cfg.get("categoria_id") else "`Automática (🎟️・ATENDIMENTO)`"
        fb_txt = f"<#{cfg['canal_feedback_id']}>" if cfg.get("canal_feedback_id") else "`⚠️ Não configurado`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Não configurado`"
        cargo_txt = f"<@&{cfg['cargo_suporte_id']}>" if cfg.get("cargo_suporte_id") else "`Usar padrão (/staff)`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )

        stats = self.cog.estado.get("avaliacoes", {}).get(str(self.guild.id), [])
        media_txt = (
            f"{sum(a['estrelas'] for a in stats) / len(stats):.1f}★ ({len(stats)} avaliações)"
            if stats
            else "Nenhuma avaliação ainda"
        )

        embed = discord.Embed(
            title="⚙️  CONFIGURADOR DO SUPORTE & FEEDBACK",
            description=(
                f"**Título:** {cfg.get('emoji_titulo', '🛡️')} **{cfg.get('titulo', 'Suporte')}**\n"
                f"**Cor da Borda:** `#{cfg.get('cor', COR_PADRAO_HEX)}` • **Banner:** {banner_txt}\n"
                f"**Subtexto:** `{cfg.get('rodape') or 'Nenhum'}`\n"
                f"**Avaliações recebidas:** {media_txt}"
            ),
            color=_cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🔗 Canais & Equipe",
            value=(
                f"📁 **Categoria:** {cat_txt}\n"
                f"⭐ **Canal de Feedbacks:** {fb_txt}\n"
                f"📝 **Canal de Logs:** {logs_txt}\n"
                f"🛡️ **Cargo Suporte:** {cargo_txt}"
            ),
            inline=False,
        )
        embed.add_field(
            name=f"📋 Categorias no Menu ({len(opcoes)})",
            value=(lista_opcoes or "Nenhuma")[:1024],
            inline=False,
        )
        embed.set_footer(text="Edite pelos botões abaixo e clique em Publicar Painel quando terminar.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerModal(self.cog, self.guild, self))

    @ui.button(label="Canais & Cargo", emoji="🏷️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_canais(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Selecione abaixo os canais e o cargo de suporte (atualiza automaticamente):",
            view=CanaisCargoConfigView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Add Opção", emoji="➕", style=discord.ButtonStyle.secondary, row=1)
    async def btn_add_opt(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(AdicionarOpcaoModal(self.cog, self.guild, self))

    @ui.button(label="Remover Opção", emoji="🗑️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_rem_opt(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Escolha qual opção do menu deseja remover:",
            view=RemoverOpcaoView(self.cog, self.guild, self),
            ephemeral=True,
        )

    @ui.button(label="Pré-visualizar", emoji="👁️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_preview(self, interaction: discord.Interaction, button: ui.Button):
        layout, arquivo = self.cog._construir_painel_e_arquivo(self.guild.id)
        kwargs: dict = {"view": layout, "ephemeral": True}
        if arquivo:
            kwargs["file"] = arquivo
        await interaction.response.send_message(**kwargs)

    @ui.button(label="Publicar Painel Aqui", emoji="📨", style=discord.ButtonStyle.success, row=2)
    async def btn_publicar(self, interaction: discord.Interaction, button: ui.Button):
        await self.cog._enviar_painel_suporte(interaction, interaction.channel)

    @ui.button(label="Atualizar", emoji="🔄", style=discord.ButtonStyle.secondary, row=2)
    async def btn_refresh(self, interaction: discord.Interaction, button: ui.Button):
        await self.atualizar_resposta(interaction)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        self.cog.config[str(self.guild.id)] = copy.deepcopy(DEFAULT_CONFIG)
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal
# ---------------------------------------------------------------------------


class Tickets(commands.Cog):
    """Sistema completo de suporte configurável com Components V2 e feedback final."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = _carregar_json(ARQUIVO_CONFIG)
        self.estado: dict = _carregar_json(
            ARQUIVO_ESTADO,
            {
                "contadores": {},
                "tickets": {},
                "avaliacoes": {},
                "feedbacks_enviados": [],
                "feedbacks_meta": {},
            },
        )
        self.estado.setdefault("contadores", {})
        self.estado.setdefault("tickets", {})
        self.estado.setdefault("avaliacoes", {})
        self.estado.setdefault("feedbacks_enviados", [])
        self.estado.setdefault("feedbacks_meta", {})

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
        self, guild_id: int
    ) -> tuple[SuportePainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild_id)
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

        return SuportePainelLayout(cfg, media_src=media_src), arquivo

    async def _enviar_painel_suporte(
        self,
        interaction: discord.Interaction,
        canal_destino: Optional[discord.abc.GuildChannel],
    ) -> None:
        if not interaction.guild or not isinstance(
            canal_destino, (discord.TextChannel, discord.Thread)
        ):
            await responder_interacao(
                interaction,
                "❌ Selecione um canal de texto válido para enviar o painel.",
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

        layout, arquivo = self._construir_painel_e_arquivo(interaction.guild.id)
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
                f"❌ Erro ao enviar o painel de suporte (`{e.status}`). Verifique se a URL do banner é uma imagem pública válida.",
                ephemeral=True,
            )
            return

        await responder_interacao(
            interaction,
            f"✅ Painel de Suporte enviado com sucesso em {canal_destino.mention}!",
            ephemeral=True,
        )

    def _usuario_eh_atendente(self, membro: discord.abc.User, guild: discord.Guild) -> bool:
        if not isinstance(membro, discord.Member):
            return False
        if membro.guild_permissions.manage_channels or membro.guild_permissions.administrator:
            return True
        cfg = self._obter_config_guild(guild.id)
        cargo_sup = cfg.get("cargo_suporte_id")
        if cargo_sup and any(r.id == cargo_sup for r in membro.roles):
            return True
        for mod in ("staff", "tickets"):
            cid = obter_cargo_permissao(guild.id, mod)
            if cid and any(r.id == cid for r in membro.roles):
                return True
        return False

    async def _criar_canal_ticket(
        self,
        interaction: discord.Interaction,
        opt: dict,
        assunto: str,
        detalhes: str,
        envolvidos: str = "",
    ) -> None:
        guild = interaction.guild
        user = interaction.user
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild.id)

        existente = next(
            (
                ch for ch in guild.text_channels
                if (ch.topic and f"ID: {user.id})" in ch.topic)
            ),
            None,
        )
        if existente:
            await interaction.followup.send(
                f"⚠️ Você já possui um atendimento aberto em {existente.mention}!",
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
            categoria = discord.utils.get(guild.categories, name="🎟️・ATENDIMENTO")
        if not categoria:
            try:
                categoria = await guild.create_category(name="🎟️・ATENDIMENTO")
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
        ids_cargos = {
            cfg.get("cargo_suporte_id"),
            obter_cargo_permissao(guild.id, "staff"),
            obter_cargo_permissao(guild.id, "tickets"),
        }
        for cid in ids_cargos:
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
        canal_nome = f"suporte-{numero:04d}-{nome_limpo}"[:95]
        opt_label = opt.get("label") or "Suporte"
        opt_emoji = opt.get("emoji") or "🎟️"

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Suporte #{numero:04d} | {opt_label} | {user.name} (ID: {user.id})",
                reason=f"Ticket #{numero:04d} aberto por {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não foi possível criar o canal do suporte: `{e}`",
                ephemeral=True,
            )
            return

        layout = TicketInternoLayout(
            numero=numero,
            categoria_label=opt_label,
            categoria_emoji=opt_emoji,
            autor_mention=user.mention,
            autor_id=user.id,
            assunto=assunto,
            detalhes=detalhes,
            envolvidos=envolvidos,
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
                "staff_id": None,
                "categoria_label": opt_label,
                "categoria_emoji": opt_emoji,
                "assunto": assunto,
                "detalhes": detalhes,
                "envolvidos": envolvidos,
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Seu atendimento **#{numero:04d}** foi aberto em {canal.mention}!",
            ephemeral=True,
        )

    async def _encerrar_ticket_fluxo(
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

        info = self.estado["tickets"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        staff_id = info.get("staff_id") or 0
        numero = int(info.get("numero") or 0)
        categoria_label = info.get("categoria_label") or "Suporte"

        # Trava envio de mensagens para o solicitante durante encerramento
        autor_member = guild.get_member(autor_id) if autor_id else None
        if autor_member:
            try:
                await canal.set_permissions(
                    autor_member,
                    view_channel=True,
                    send_messages=False,
                    read_message_history=True,
                )
            except discord.HTTPException:
                pass

        # Gera transcript e envia para o canal de logs se configurado
        transcript = await _gerar_transcript_arquivo(canal, guild.name)
        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                embed_log = discord.Embed(
                    title=f"🔒 Suporte #{numero:04d} Encerrado",
                    color=_cor_from_hex(cfg.get("cor")),
                    timestamp=discord.utils.utcnow(),
                )
                embed_log.add_field(
                    name="Solicitante",
                    value=f"<@{autor_id}> (`{autor_id}`)" if autor_id else "Desconhecido",
                    inline=True,
                )
                embed_log.add_field(
                    name="Atendido por",
                    value=f"<@{staff_id}>" if staff_id else "Não assumido",
                    inline=True,
                )
                embed_log.add_field(name="Encerrado por", value=interaction.user.mention, inline=True)
                embed_log.add_field(name="Categoria", value=categoria_label, inline=True)
                embed_log.add_field(name="Motivo", value=motivo[:500], inline=False)
                try:
                    await canal_logs.send(embed=embed_log, file=transcript)
                except discord.HTTPException:
                    pass

        # Remove ticket dos ativos e guarda metadados da categoria para o feedback
        async with self._lock:
            self.estado["tickets"].pop(str(canal.id), None)
            if numero > 0:
                meta = self.estado["feedbacks_meta"]
                meta[f"{guild.id}:{numero}"] = categoria_label
                if len(meta) > 500:
                    for old_k in list(meta.keys())[:-500]:
                        meta.pop(old_k, None)
            self._salvar_estado()

        # Envia pedido de feedback em DM (ou fallback no canal se DMs bloqueadas)
        dm_enviada = False
        if autor_id:
            usuario_alvo = autor_member or self.bot.get_user(autor_id)
            if not usuario_alvo:
                try:
                    usuario_alvo = await self.bot.fetch_user(autor_id)
                except discord.HTTPException:
                    usuario_alvo = None

            if usuario_alvo:
                feedback_dm = FeedbackSolicitacaoLayout(
                    guild_id=guild.id,
                    guild_name=guild.name,
                    numero=numero,
                    categoria_label=categoria_label,
                    autor_id=autor_id,
                    staff_id=staff_id,
                    cor_hex=cfg.get("cor", COR_PADRAO_HEX),
                )
                try:
                    await usuario_alvo.send(view=feedback_dm)
                    dm_enviada = True
                except discord.HTTPException:
                    dm_enviada = False

        await responder_interacao(
            interaction,
            "🔒 Encerramento processado.",
            ephemeral=True,
        )

        if dm_enviada:
            await canal.send(
                f"🔒 Atendimento encerrado por {interaction.user.mention} (**{motivo}**).\n"
                f"⭐ Enviamos o formulário de **feedback** na DM de <@{autor_id}>! Canal será apagado em **5 segundos**..."
            )
            await asyncio.sleep(5)
            try:
                await canal.delete(reason=f"Suporte encerrado por {interaction.user.name}")
            except discord.HTTPException:
                pass
        elif autor_id:
            feedback_canal = FeedbackSolicitacaoLayout(
                guild_id=guild.id,
                guild_name=guild.name,
                numero=numero,
                categoria_label=categoria_label,
                autor_id=autor_id,
                staff_id=staff_id,
                cor_hex=cfg.get("cor", COR_PADRAO_HEX),
                incluir_fechar_canal=True,
                channel_id=canal.id,
            )
            await canal.send(
                f"🔒 Atendimento encerrado por {interaction.user.mention}. Não consegui enviar DM para <@{autor_id}>.\n"
                "Você tem **60 segundos** para enviar seu **feedback** abaixo antes deste canal ser fechado:"
            )
            await canal.send(view=feedback_canal)
            await asyncio.sleep(60)
            try:
                if guild.get_channel(canal.id):
                    await canal.delete(reason="Tempo de avaliação no canal encerrado")
            except discord.HTTPException:
                pass
        else:
            await canal.send("🔒 Atendimento encerrado. Excluindo canal em **5 segundos**...")
            await asyncio.sleep(5)
            try:
                await canal.delete(reason=f"Suporte encerrado por {interaction.user.name}")
            except discord.HTTPException:
                pass

    async def _registrar_feedback(
        self,
        interaction: discord.Interaction,
        guild_id: int,
        autor_id: int,
        estrelas: int,
        staff_id: int,
        numero: int,
        comentario: str,
        card_message: Optional[discord.Message],
    ) -> None:
        chave_unica = f"{guild_id}:{numero}:{autor_id}"
        async with self._lock:
            if chave_unica in self.estado["feedbacks_enviados"] and numero > 0:
                await responder_interacao(
                    interaction,
                    "✅ Você já enviou seu feedback para este atendimento. Obrigado!",
                    ephemeral=True,
                )
                return

            self.estado["feedbacks_enviados"].append(chave_unica)
            if len(self.estado["feedbacks_enviados"]) > 500:
                self.estado["feedbacks_enviados"] = self.estado["feedbacks_enviados"][-500:]

            lista = self.estado["avaliacoes"].setdefault(str(guild_id), [])
            lista.append(
                {
                    "autor_id": autor_id,
                    "staff_id": staff_id,
                    "estrelas": estrelas,
                    "comentario": comentario,
                    "numero": numero,
                    "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
                }
            )
            total = len(lista)
            media = sum(a["estrelas"] for a in lista) / total
            self._salvar_estado()

        # Desabilita botões na mensagem de avaliação
        if card_message:
            try:
                view = ui.LayoutView.from_message(card_message, timeout=None)
                for item in view.walk_children():
                    if isinstance(item, ui.Button):
                        item.disabled = True
                await card_message.edit(view=view)
            except Exception:
                pass

        # Publica no canal de feedbacks do servidor
        cfg = self._obter_config_guild(guild_id)
        guild = self.bot.get_guild(guild_id)
        fb_canal_id = cfg.get("canal_feedback_id")
        cat_label = self.estado.get("feedbacks_meta", {}).pop(f"{guild_id}:{numero}", "Suporte")
        if guild and fb_canal_id:
            canal_fb = guild.get_channel(fb_canal_id)
            if isinstance(canal_fb, discord.TextChannel):
                card_publico = FeedbackPublicadoLayout(
                    autor_mention=interaction.user.mention,
                    autor_tag=interaction.user.name,
                    estrelas=estrelas,
                    comentario=comentario,
                    categoria_label=cat_label,
                    staff_id=staff_id,
                    numero=numero,
                    media=media,
                    total=total,
                    cor_hex=cfg.get("cor", COR_PADRAO_HEX),
                )
                try:
                    await canal_fb.send(
                        view=card_publico,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                except discord.HTTPException:
                    pass

        await responder_interacao(
            interaction,
            f"🌟 Feedback **{estrelas}/5 ⭐** registrado com sucesso! Muito obrigado pela sua avaliação.",
            ephemeral=True,
        )

        # Se foi avaliado dentro do canal fallback (no servidor), apaga o canal em seguida
        if interaction.guild and isinstance(interaction.channel, discord.TextChannel):
            if interaction.channel.name.startswith(("suporte-", "ticket-")):
                await asyncio.sleep(3)
                try:
                    await interaction.channel.delete(reason="Feedback recebido no canal")
                except discord.HTTPException:
                    pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        # 1) Usuário escolheu uma categoria no Select do Painel de Suporte
        if custom_id == "suporte_abrir_select":
            if not interaction.guild:
                return
            existente = next(
                (
                    ch for ch in interaction.guild.text_channels
                    if ch.topic and f"ID: {interaction.user.id})" in ch.topic
                ),
                None,
            )
            if existente:
                await responder_interacao(
                    interaction,
                    f"⚠️ Você já possui um atendimento aberto em {existente.mention}!",
                    ephemeral=True,
                )
                return

            valores = data.get("values") or []
            opt_id = valores[0] if valores else ""
            cfg = self._obter_config_guild(interaction.guild.id)
            opt = next(
                (o for o in (cfg.get("opcoes") or DEFAULT_OPCOES) if o.get("id") == opt_id),
                DEFAULT_OPCOES[0],
            )
            await interaction.response.send_modal(AbrirSuporteModal(self, opt))
            return

        # 2) Botões dentro do canal do ticket
        if custom_id in ("suporte_ticket_claim", "suporte_ticket_add", "suporte_ticket_transcript", "suporte_ticket_close"):
            if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
                return

            canal = interaction.channel
            info = self.estado["tickets"].get(str(canal.id), {})
            autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
            eh_staff = self._usuario_eh_atendente(interaction.user, interaction.guild)

            if custom_id == "suporte_ticket_claim":
                if not eh_staff:
                    await responder_interacao(
                        interaction,
                        "❌ Apenas membros da equipe de Suporte podem assumir este atendimento.",
                        ephemeral=True,
                    )
                    return

                async with self._lock:
                    if str(canal.id) in self.estado["tickets"]:
                        self.estado["tickets"][str(canal.id)]["staff_id"] = interaction.user.id
                        self._salvar_estado()

                if interaction.message:
                    try:
                        view = ui.LayoutView.from_message(interaction.message, timeout=None)
                        for item in view.walk_children():
                            if isinstance(item, ui.TextDisplay) and "Atendente:" in (item.content or ""):
                                item.content = re.sub(
                                    r"🛠️ \*\*Atendente:\*\* .*",
                                    f"🛠️ **Atendente:** {interaction.user.mention}",
                                    item.content,
                                )
                            elif isinstance(item, ui.Button) and item.custom_id == "suporte_ticket_claim":
                                item.label = f"Assumido ({interaction.user.display_name[:18]})"
                                item.disabled = True
                        await interaction.response.edit_message(view=view)
                    except Exception:
                        await responder_interacao(
                            interaction,
                            f"🙋 Atendimento assumido por {interaction.user.mention}.",
                            ephemeral=True,
                        )
                await canal.send(f"🙋 {interaction.user.mention} assumiu seu atendimento e responderá em instantes!")
                cog_logs = self.bot.get_cog("Logs")
                if cog_logs and hasattr(cog_logs, "registrar_atendimento_plantao"):
                    await cog_logs.registrar_atendimento_plantao(
                        guild,
                        interaction.user,
                        "Tickets",
                        "Assumiu Ticket",
                        f"Canal {canal.mention}",
                    )
                return

            if custom_id == "suporte_ticket_add":
                if not eh_staff:
                    await responder_interacao(
                        interaction,
                        "❌ Apenas a equipe de suporte pode adicionar membros ao ticket.",
                        ephemeral=True,
                    )
                    return
                await responder_interacao(
                    interaction,
                    "Selecione o(s) membro(s) para adicionar:",
                    view=AddMembroTicketView(canal),
                    ephemeral=True,
                )
                return

            if custom_id == "suporte_ticket_transcript":
                if not (eh_staff or interaction.user.id == autor_id):
                    await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                    return
                await interaction.response.defer(ephemeral=True)
                arquivo = await _gerar_transcript_arquivo(canal, interaction.guild.name)
                await interaction.followup.send("📝 Transcript gerado:", file=arquivo, ephemeral=True)
                return

            if custom_id == "suporte_ticket_close":
                if not (eh_staff or interaction.user.id == autor_id):
                    await responder_interacao(
                        interaction,
                        "❌ Apenas o solicitante ou a equipe de suporte pode encerrar este ticket.",
                        ephemeral=True,
                    )
                    return
                await interaction.response.send_modal(EncerrarSuporteModal(self, canal))
                return

        # 3) Botões de Avaliação (Estrelas 1-5) — DM ou Canal Fallback
        if custom_id.startswith("sup_fb:"):
            partes = custom_id.split(":")
            if len(partes) != 6:
                return
            guild_id = int(partes[1])
            autor_id = int(partes[2])
            estrelas = int(partes[3])
            staff_id = int(partes[4])
            numero = int(partes[5])

            if interaction.user.id != autor_id:
                await responder_interacao(
                    interaction,
                    "❌ Apenas o autor deste atendimento pode enviar a avaliação.",
                    ephemeral=True,
                )
                return

            chave_unica = f"{guild_id}:{numero}:{autor_id}"
            if chave_unica in self.estado.get("feedbacks_enviados", []) and numero > 0:
                await responder_interacao(
                    interaction,
                    "✅ Você já avaliou este atendimento!",
                    ephemeral=True,
                )
                return

            await interaction.response.send_modal(
                FeedbackComentarioModal(
                    cog=self,
                    guild_id=guild_id,
                    autor_id=autor_id,
                    estrelas=estrelas,
                    staff_id=staff_id,
                    numero=numero,
                    card_message=interaction.message,
                )
            )
            return

        # 4) Fechar canal fallback sem avaliar
        if custom_id.startswith("sup_fb_skip:"):
            partes = custom_id.split(":")
            if len(partes) != 3 or not interaction.guild:
                return
            canal_id = int(partes[1])
            autor_id = int(partes[2])
            eh_staff = self._usuario_eh_atendente(interaction.user, interaction.guild)
            if interaction.user.id != autor_id and not eh_staff:
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await responder_interacao(interaction, "🗑️ Fechando canal...", ephemeral=True)
            canal = interaction.guild.get_channel(canal_id)
            if isinstance(canal, discord.TextChannel):
                try:
                    await canal.delete(reason="Canal fechado sem avaliação")
                except discord.HTTPException:
                    pass

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="suporte_configurar",
        description="Configura o painel de Suporte, banner, categorias, logs e canal de feedback.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        canal_feedback="Canal onde as avaliações de atendimento serão publicadas",
        canal_logs="Canal de logs e transcripts de atendimentos encerrados",
        categoria="Categoria onde os canais de suporte serão abertos",
        cargo_suporte="Cargo da equipe responsável pelo atendimento",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def suporte_configurar(
        self,
        interaction: discord.Interaction,
        canal_feedback: Optional[discord.TextChannel] = None,
        canal_logs: Optional[discord.TextChannel] = None,
        categoria: Optional[discord.CategoryChannel] = None,
        cargo_suporte: Optional[discord.Role] = None,
        banner_link: Optional[str] = None,
        banner_arquivo: Optional[discord.Attachment] = None,
    ) -> None:
        if not interaction.guild:
            return

        if not (
            interaction.user.guild_permissions.manage_guild
            or tem_permissao_acao(interaction, "tickets")
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de **Gerenciar Servidor** ou cargo de **Staff/Tickets**.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        cfg = self._obter_config_guild(interaction.guild.id)

        if canal_feedback is not None:
            cfg["canal_feedback_id"] = canal_feedback.id
        if canal_logs is not None:
            cfg["canal_logs_id"] = canal_logs.id
        if categoria is not None:
            cfg["categoria_id"] = categoria.id
        if cargo_suporte is not None:
            cfg["cargo_suporte_id"] = cargo_suporte.id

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
            nome_arq = f"banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigSuporteView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="suporte_painel",
        description="Envia o painel visual de Suporte (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(canal="Canal onde o painel será enviado (padrão: canal atual)")
    async def suporte_painel(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
    ) -> None:
        if not tem_permissao_acao(interaction, "tickets"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa possuir cargo de Staff ou Tickets configurado.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        await self._enviar_painel_suporte(interaction, canal or interaction.channel)

    @app_commands.command(
        name="painelticket",
        description="Envia o painel interativo de suporte e tickets no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    async def painelticket(self, interaction: discord.Interaction) -> None:
        if not tem_permissao_acao(interaction, "tickets"):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa possuir cargo de Staff ou Tickets configurado.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        await self._enviar_painel_suporte(interaction, interaction.channel)


async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
