"""
Loja VIP Configurável com Painel Components V2.
Cada servidor configura seus próprios planos (cargo, preço, duração, cor, emoji,
vantagens, banner), chave PIX / link de pagamento e canais de atendimento/logs.
Ao aprovar o pagamento, entrega o cargo automaticamente e integra com /vip e expiração.
"""

import asyncio
import copy
import re
import time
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
BANNERS_DIR = DATA_DIR / "vip_loja_banners"
ARQUIVO_CONFIG = DATA_DIR / "vip_loja_config.json"
ARQUIVO_ESTADO = DATA_DIR / "vip_loja_estado.json"
ARQUIVO_VIPS = DATA_DIR / "vips.json"


def _default_planos() -> list[dict]:
    return [
        {
            "id": "vip_diamante",
            "nome": "VIP Diamante",
            "emoji": "💎",
            "preco": "70,00",
            "duracao_dias": 30,
            "cor": "00E5FF",
            "cargo_id": None,
            "nivel_equivalente": "diamante",
            "vantagens": (
                "💎 *Cargo destacado no topo do servidor*\n"
                "💎 *Permissão de enviar fotos e links no chat geral*\n"
                "💎 *Call privada permanente configurável no `/vip`*\n"
                "💎 *Cargo pessoal com cor e ícone no `/vip`*\n"
                "💎 *Compartilhe seu cargo com amigos*"
            ),
            "banner_url": "",
            "banner_arquivo": "",
        },
        {
            "id": "vip_gold",
            "nome": "VIP Gold",
            "emoji": "🥇",
            "preco": "35,00",
            "duracao_dias": 30,
            "cor": "FFD000",
            "cargo_id": None,
            "nivel_equivalente": "gold",
            "vantagens": (
                "🥇 *Cargo destacado na lateral*\n"
                "🥇 *Permissão de imagens no chat geral*\n"
                "🥇 *Call privada configurável no `/vip`*\n"
                "🥇 *Cargo pessoal com cor à escolha*"
            ),
            "banner_url": "",
            "banner_arquivo": "",
        },
        {
            "id": "vip_prata",
            "nome": "VIP Prata",
            "emoji": "🥈",
            "preco": "15,00",
            "duracao_dias": 30,
            "cor": "C0C0C0",
            "cargo_id": None,
            "nivel_equivalente": "prata",
            "vantagens": (
                "🥈 *Cargo VIP na lateral*\n"
                "🥈 *Permissão de imagens no chat geral*\n"
                "🥈 *Acesso ao painel `/vip`*"
            ),
            "banner_url": "",
            "banner_arquivo": "",
        },
    ]


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo_geral": "Seja vip",
        "formato_preco": "por apenas **R$ {preco}**",
        "rodape": f"Todos os direitos reservados. © {guild_name}",
        "placeholder": "Selecione o tipo de vip",
        "chave_pix": "",
        "beneficiario": "",
        "link_pagamento": "",
        "instrucoes_pagamento": (
            "Faça o pagamento via **PIX** usando a chave acima e envie o comprovante "
            "(imagem ou PDF) aqui neste canal.\n"
            "Assim que a equipe confirmar, seu VIP será ativado automaticamente!"
        ),
        "categoria_id": None,
        "canal_logs_id": None,
        "canal_anuncio_id": None,
        "cargo_atendente_id": None,
        "planos": _default_planos(),
    }


def _sanitizar_emoji(texto: Optional[str], fallback: str = "💎") -> str:
    val = (texto or "").strip()
    if not val or len(val) > 64 or " " in val:
        return fallback
    return val


def _extrair_autor_topico(topic: Optional[str]) -> int:
    match = re.search(r"VIPLOJA_ID:(\d+)", topic or "")
    return int(match.group(1)) if match else 0


def _formatar_duracao(dias: int) -> str:
    return "Permanente" if dias <= 0 else f"{dias} dia(s)"


# ---------------------------------------------------------------------------
# Layouts Components V2 (Vitrine Multi-Containers + Checkout Ticket)
# ---------------------------------------------------------------------------


class VipLojaLoteLayout(ui.LayoutView):
    """Renderiza um lote de cards VIP V2 e, no último lote, o menu de compra."""

    def __init__(
        self,
        guild_name: str,
        cfg: dict,
        lote_cards: list[tuple[dict, Optional[str], bool]],
        incluir_select: bool,
    ):
        super().__init__(timeout=None)

        rodape = (cfg.get("rodape") or "").strip()
        formato_preco = (cfg.get("formato_preco") or "por apenas **R$ {preco}**").strip()
        titulo_geral = (cfg.get("titulo_geral") or "").strip()

        for plano, media_src, primeiro_da_vitrine in lote_cards:
            cor = cor_from_hex(plano.get("cor"))
            cargo_id = plano.get("cargo_id")
            titulo_plano = f"<@&{cargo_id}>" if cargo_id else f"**{plano.get('nome', 'VIP')}**"

            try:
                preco_txt = formato_preco.format(preco=plano.get("preco", "0,00"))
            except Exception:
                preco_txt = f"por apenas **R$ {plano.get('preco', '0,00')}**"

            prefixo_top = f"### {titulo_geral}\n\n" if (primeiro_da_vitrine and titulo_geral) else ""
            vantagens = (plano.get("vantagens") or "*Vantagens exclusivas no servidor.*").strip()

            corpo = f"{prefixo_top}{titulo_plano} {preco_txt}\nVantagens:\n\n{vantagens}"

            itens: list[ui.Item] = [ui.TextDisplay(corpo[:3500])]
            if media_src:
                itens.append(ui.MediaGallery(discord.MediaGalleryItem(media=media_src)))
            if rodape:
                itens.append(ui.TextDisplay(f"-# {rodape}"[:300]))

            self.add_item(ui.Container(*itens, accent_colour=cor))

        if incluir_select:
            planos_todos = cfg.get("planos") or []
            opcoes: list[discord.SelectOption] = []
            for p in planos_todos[:25]:
                dur_txt = _formatar_duracao(int(p.get("duracao_dias", 30)))
                desc = f"R$ {p.get('preco', '0,00')} • {dur_txt}"[:100]
                kwargs = {
                    "label": (p.get("nome") or "Plano VIP")[:100],
                    "value": str(p.get("id", "vip"))[:100],
                    "description": desc,
                }
                em = _sanitizar_emoji(p.get("emoji"), "💎")
                if em:
                    kwargs["emoji"] = em
                try:
                    opcoes.append(discord.SelectOption(**kwargs))
                except Exception:
                    kwargs.pop("emoji", None)
                    opcoes.append(discord.SelectOption(**kwargs))

            if opcoes:
                sel = ui.Select(
                    placeholder=(cfg.get("placeholder") or "Selecione o tipo de vip")[:150],
                    custom_id="viploja_select_plano",
                    min_values=1,
                    max_values=1,
                    options=opcoes,
                )
                self.add_item(ui.ActionRow(sel))


class CompraVipInternaLayout(ui.LayoutView):
    """Card dentro do canal privado de compra VIP com PIX, comprovante e aprovação."""

    def __init__(
        self,
        numero: int,
        comprador: discord.Member | discord.User,
        plano: dict,
        cfg: dict,
        cargo_mencao: Optional[str] = None,
    ):
        super().__init__(timeout=None)
        cor = cor_from_hex(plano.get("cor"))

        cargo_id = plano.get("cargo_id")
        entrega_txt = f"<@&{cargo_id}> (**{plano.get('nome')}**)" if cargo_id else f"**{plano.get('nome')}**"
        duracao_txt = _formatar_duracao(int(plano.get("duracao_dias", 30)))

        pix = (cfg.get("chave_pix") or "").strip()
        benef = (cfg.get("beneficiario") or "").strip()
        link_pag = (cfg.get("link_pagamento") or "").strip()
        instrucoes = (cfg.get("instrucoes_pagamento") or "").strip()

        bloco_pix = f"🔑 **Chave PIX:** `{pix}`" if pix else "🔑 **Chave PIX:** *Solicite a chave à equipe abaixo.*"
        if benef:
            bloco_pix += f"\n🏛️ **Beneficiário:** `{benef}`"
        if link_pag:
            bloco_pix += f"\n🔗 **Link de Pagamento:** {link_pag}"

        equipe_line = f"\n🔔 **Equipe notificada:** {cargo_mencao}" if cargo_mencao else ""

        corpo = (
            f"👤 **Comprador(a):** {comprador.mention} (`{comprador.id}`)\n"
            f"📦 **Plano Escolhido:** {entrega_txt}\n"
            f"💰 **Valor:** `R$ {plano.get('preco', '0,00')}` • ⏳ **Duração:** `{duracao_txt}`"
            f"{equipe_line}\n\n"
            f"### 💳 Dados para Pagamento\n{bloco_pix}\n\n"
            f"> {instrucoes}\n\n"
            "-# Ao confirmar o pagamento, a Staff clicará em Aprovar para liberar seu VIP automaticamente."
        )

        acoes = ui.ActionRow(
            ui.Button(label="Copiar PIX", emoji="📋", style=discord.ButtonStyle.secondary, custom_id="viploja_btn_pix"),
            ui.Button(label="Enviar Comprovante", emoji="🧾", style=discord.ButtonStyle.primary, custom_id="viploja_btn_comprovante"),
            ui.Button(label="Aprovar e Entregar", emoji="✅", style=discord.ButtonStyle.success, custom_id="viploja_btn_aprovar"),
            ui.Button(label="Transcript", emoji="📝", style=discord.ButtonStyle.secondary, custom_id="viploja_btn_transcript"),
            ui.Button(label="Cancelar", emoji="❌", style=discord.ButtonStyle.danger, custom_id="viploja_btn_cancelar"),
        )

        container = ui.Container(
            ui.TextDisplay(f"### 🛒 Compra de VIP #{numero:04d}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Views de Checkout (Prévia do Membro + Comprovante Modal)
# ---------------------------------------------------------------------------


class CheckoutConfirmarView(ui.View):
    """Confirmação efêmera mostrada quando o membro escolhe um plano no menu."""

    def __init__(self, cog: "VipLoja", plano: dict, autor_id: int, link_pag: str = ""):
        super().__init__(timeout=120)
        self.cog = cog
        self.plano = plano
        self.autor_id = autor_id

        if link_pag and re.match(r"^https?://\S+$", link_pag):
            self.add_item(
                ui.Button(label="Link de Pagamento", emoji="🔗", style=discord.ButtonStyle.link, url=link_pag)
            )

    @ui.button(label="Comprar Agora (Abrir Pagamento)", emoji="🛒", style=discord.ButtonStyle.success)
    async def btn_comprar(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.autor_id:
            await responder_interacao(interaction, "❌ Selecione um plano no painel principal.", ephemeral=True)
            return
        await self.cog._abrir_ticket_compra(interaction, self.plano)


class ComprovanteModal(ui.Modal, title="🧾 Informar Pagamento"):
    """Modal para o comprador registrar nome/banco do pagador e notificar a equipe."""

    pagador = ui.TextInput(
        label="Nome do pagador ou ID da transação",
        placeholder="Ex: João Silva / Mercado Pago / E2E12345",
        max_length=120,
        required=True,
    )
    observacao = ui.TextInput(
        label="Observação adicional (opcional)",
        placeholder="Não esqueça de anexar a foto do comprovante no chat também!",
        style=discord.TextStyle.paragraph,
        max_length=300,
        required=False,
    )

    def __init__(self, cog: "VipLoja", canal: discord.TextChannel):
        super().__init__()
        self.cog = cog
        self.canal = canal

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(interaction.guild)
        cargo_at_id = cfg.get("cargo_atendente_id")
        ping = f"<@&{cargo_at_id}>" if cargo_at_id else ""
        obs = (self.observacao.value or "").strip()
        obs_txt = f"\n> **Obs:** {obs}" if obs else ""

        await responder_interacao(
            interaction,
            "✅ Informação registrada! Agora **anexe a foto/PDF do comprovante** aqui no chat para a equipe conferir.",
            ephemeral=True,
        )
        await self.canal.send(
            f"🧾 {interaction.user.mention} informou pagamento! {ping}\n"
            f"• **Pagador / Transação:** `{self.pagador.value.strip()}`{obs_txt}\n"
            "*(Anexe a imagem do comprovante abaixo se ainda não enviou)*",
            allowed_mentions=discord.AllowedMentions(users=True, roles=True, everyone=False),
        )


# ---------------------------------------------------------------------------
# Modais & Sub-Views do Configurador da Loja (/viploja_configurar)
# ---------------------------------------------------------------------------


class CriarOuEditarPlanoModal(ui.Modal):
    """Modal para criar um plano novo ou editar nome/preço/duração/cor/emoji."""

    def __init__(
        self,
        cog: "VipLoja",
        guild: discord.Guild,
        plano: Optional[dict] = None,
        on_done_view: Optional[ui.View] = None,
    ):
        super().__init__(title="➕ Novo Plano VIP" if not plano else f"✏️ Editar {plano['nome']}"[:45])
        self.cog = cog
        self.guild = guild
        self.plano = plano
        self.on_done_view = on_done_view

        self.nome = ui.TextInput(
            label="Nome do Plano VIP",
            placeholder="Ex: VIP Diamante, OG, Owner, Black...",
            default=(plano["nome"] if plano else "")[:60],
            max_length=60,
            required=True,
        )
        self.preco = ui.TextInput(
            label="Preço (ex: 50,00 ou 100)",
            placeholder="Ex: 50,00",
            default=(str(plano["preco"]) if plano else "")[:25],
            max_length=25,
            required=True,
        )
        self.duracao = ui.TextInput(
            label="Duração em dias (0 = Permanente)",
            placeholder="Ex: 30",
            default=str(plano.get("duracao_dias", 30) if plano else 30),
            max_length=5,
            required=True,
        )
        self.cor = ui.TextInput(
            label="Cor Hex da barra lateral (ex: 00E5FF)",
            placeholder="Ex: FF00D4, FF8C00, E52424, 00E5FF",
            default=(plano.get("cor", COR_PADRAO_V2) if plano else COR_PADRAO_V2)[:7],
            max_length=7,
            required=True,
        )
        self.emoji = ui.TextInput(
            label="Emoji do Plano (opcional)",
            placeholder="Ex: 💎, 👑, 🔥",
            default=(plano.get("emoji", "💎") if plano else "💎")[:32],
            max_length=32,
            required=False,
        )

        self.add_item(self.nome)
        self.add_item(self.preco)
        self.add_item(self.duracao)
        self.add_item(self.cor)
        self.add_item(self.emoji)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        planos = cfg.setdefault("planos", [])

        nome_limpo = self.nome.value.strip()
        try:
            dias = max(0, int(self.duracao.value.strip()))
        except ValueError:
            dias = 30
        cor_limpa = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_V2
        emoji_limpo = _sanitizar_emoji(self.emoji.value, "💎")

        if self.plano is not None:
            self.plano["nome"] = nome_limpo
            self.plano["preco"] = self.preco.value.strip()
            self.plano["duracao_dias"] = dias
            self.plano["cor"] = cor_limpa
            self.plano["emoji"] = emoji_limpo
            self.cog._salvar_config()
            if isinstance(self.on_done_view, PainelEditarPlanoView):
                await self.on_done_view.atualizar_resposta(interaction)
                return
        else:
            if len(planos) >= 25:
                await responder_interacao(interaction, "❌ Limite máximo de 25 planos na loja.", ephemeral=True)
                return
            slug = re.sub(r"[^a-z0-9_]", "_", nome_limpo.lower())[:25].strip("_") or "plano"
            existentes = {p.get("id") for p in planos}
            base = slug
            i = 2
            while slug in existentes:
                slug = f"{base}_{i}"
                i += 1
            novo = {
                "id": slug,
                "nome": nome_limpo,
                "emoji": emoji_limpo,
                "preco": self.preco.value.strip(),
                "duracao_dias": dias,
                "cor": cor_limpa,
                "cargo_id": None,
                "nivel_equivalente": "",
                "vantagens": f"{emoji_limpo} *Benefícios exclusivos do {nome_limpo}*",
                "banner_url": "",
                "banner_arquivo": "",
            }
            planos.append(novo)
            self.cog._salvar_config()
            if isinstance(self.on_done_view, PainelConfigVipLojaView):
                await self.on_done_view.atualizar_resposta(interaction)
                return

        await responder_interacao(interaction, "✅ Plano salvo!", ephemeral=True)


class EditarVantagensPlanoModal(ui.Modal):
    """Modal dedicado para editar a lista completa de vantagens do plano."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, plano: dict, parent_view: "PainelEditarPlanoView"):
        super().__init__(title=f"📋 Vantagens — {plano['nome']}"[:45])
        self.cog = cog
        self.guild = guild
        self.plano = plano
        self.parent_view = parent_view

        self.vantagens = ui.TextInput(
            label="Vantagens (aceita <@&cargo>, <#canal>, etc)",
            style=discord.TextStyle.paragraph,
            default=(plano.get("vantagens") or "")[:1500],
            max_length=1500,
            required=True,
        )
        self.add_item(self.vantagens)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.plano["vantagens"] = self.vantagens.value.strip()
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class EditarBannerPlanoModal(ui.Modal):
    """Modal para colar link HTTPS de banner específico do plano."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, plano: dict, parent_view: "PainelEditarPlanoView"):
        super().__init__(title=f"🖼️ Banner — {plano['nome']}"[:45])
        self.cog = cog
        self.guild = guild
        self.plano = plano
        self.parent_view = parent_view

        self.banner_url = ui.TextInput(
            label="URL da Imagem (ou use /viploja_banner)",
            placeholder="https://i.imgur.com/... (deixe vazio para remover)",
            default=(plano.get("banner_url") or "")[:400],
            max_length=400,
            required=False,
        )
        self.add_item(self.banner_url)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        url = (self.banner_url.value or "").strip()
        if url and not re.match(r"^https?://\S+$", url):
            await responder_interacao(interaction, "❌ URL inválida. Use link começando com `https://`.", ephemeral=True)
            return
        self.plano["banner_url"] = url
        if not url:
            self.plano["banner_arquivo"] = ""
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class PainelEditarPlanoView(ui.View):
    """Sub-painel completo para configurar cargo, nível /vip, vantagens e ordem de 1 plano."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, plano_id: str, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.plano_id = plano_id
        self.autor_id = autor_id

        sel_cargo = ui.RoleSelect(
            placeholder="🏷️ Vincular cargo do servidor entregue na compra",
            min_values=0,
            max_values=1,
            row=2,
        )
        sel_cargo.callback = self._set_cargo
        self.add_item(sel_cargo)

        sel_nivel = ui.Select(
            placeholder="💎 Recursos /vip integrados (cargo pessoal, call, amigos)",
            row=3,
            options=[
                discord.SelectOption(label="Somente entregar o cargo do plano", value="none", emoji="🏷️"),
                discord.SelectOption(label="Desbloquear /vip Nível Prata (1 amigo)", value="prata", emoji="🥈"),
                discord.SelectOption(label="Desbloquear /vip Nível Gold (3 amigos)", value="gold", emoji="🥇"),
                discord.SelectOption(label="Desbloquear /vip Nível Diamante (5 amigos)", value="diamante", emoji="💎"),
            ],
        )
        sel_nivel.callback = self._set_nivel
        self.add_item(sel_nivel)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu o editor pode alterar este plano.",
                ephemeral=True,
            )
            return False
        return True

    def _get_plano(self) -> Optional[dict]:
        cfg = self.cog._obter_config_guild(self.guild)
        return next((p for p in cfg.get("planos", []) if p.get("id") == self.plano_id), None)

    def gerar_embed(self) -> discord.Embed:
        p = self._get_plano()
        if not p:
            return discord.Embed(title="❌ Plano não encontrado", color=Cores.ERRO)
        cargo_txt = f"<@&{p['cargo_id']}>" if p.get("cargo_id") else "`⚠️ Nenhum vinculado (ou crie abaixo)`"
        nivel_eq = (p.get("nivel_equivalente") or "Nenhum").upper()
        banner_txt = "Arquivo local" if p.get("banner_arquivo") else (
            f"[Link ativo]({p['banner_url']})" if p.get("banner_url") else "`Sem banner`"
        )
        embed = discord.Embed(
            title=f"✏️ EDITANDO PLANO: {p.get('emoji', '💎')} {p['nome']}",
            description=(
                f"💰 **Preço:** `R$ {p['preco']}` • ⏳ **Duração:** `{_formatar_duracao(int(p.get('duracao_dias', 30)))}`\n"
                f"🎨 **Cor:** `#{p.get('cor', COR_PADRAO_V2)}` • 🖼️ **Banner:** {banner_txt}\n"
                f"🏷️ **Cargo Entregue:** {cargo_txt}\n"
                f"👑 **Integração `/vip`:** `{nivel_eq}`"
            ),
            color=cor_from_hex(p.get("cor")),
        )
        embed.add_field(name="📋 Vantagens atuais", value=(p.get("vantagens") or "-")[:1024], inline=False)
        embed.set_footer(text="Dica: para enviar uma imagem do PC como banner deste plano, use /viploja_banner")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    async def _set_cargo(self, interaction: discord.Interaction):
        p = self._get_plano()
        if not p:
            return
        vals = (interaction.data or {}).get("values", [])
        p["cargo_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    async def _set_nivel(self, interaction: discord.Interaction):
        p = self._get_plano()
        if not p:
            return
        val = (interaction.data or {}).get("values", ["none"])[0]
        p["nivel_equivalente"] = "" if val == "none" else val
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Nome, Preço & Cor", emoji="📝", style=discord.ButtonStyle.primary, row=0)
    async def btn_dados(self, interaction: discord.Interaction, button: ui.Button):
        p = self._get_plano()
        if p:
            await interaction.response.send_modal(CriarOuEditarPlanoModal(self.cog, self.guild, plano=p, on_done_view=self))

    @ui.button(label="Editar Vantagens", emoji="📋", style=discord.ButtonStyle.secondary, row=0)
    async def btn_vantagens(self, interaction: discord.Interaction, button: ui.Button):
        p = self._get_plano()
        if p:
            await interaction.response.send_modal(EditarVantagensPlanoModal(self.cog, self.guild, p, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        p = self._get_plano()
        if p:
            await interaction.response.send_modal(EditarBannerPlanoModal(self.cog, self.guild, p, self))

    @ui.button(label="Criar Cargo Automático", emoji="✨", style=discord.ButtonStyle.secondary, row=0)
    async def btn_criar_cargo(self, interaction: discord.Interaction, button: ui.Button):
        p = self._get_plano()
        if not p:
            return
        existente = discord.utils.get(self.guild.roles, name=p["nome"])
        if not existente:
            try:
                existente = await self.guild.create_role(
                    name=p["nome"],
                    colour=cor_from_hex(p.get("cor")),
                    hoist=True,
                    mentionable=False,
                    reason="Cargo VIP criado via /viploja_configurar",
                )
            except discord.Forbidden:
                await responder_interacao(interaction, "❌ Sem permissão de Gerenciar Cargos.", ephemeral=True)
                return
        p["cargo_id"] = existente.id
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Subir Ordem", emoji="⬆️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_up(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        planos = cfg.get("planos", [])
        idx = next((i for i, x in enumerate(planos) if x.get("id") == self.plano_id), -1)
        if idx > 0:
            planos[idx - 1], planos[idx] = planos[idx], planos[idx - 1]
            self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Descer Ordem", emoji="⬇️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_down(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        planos = cfg.get("planos", [])
        idx = next((i for i, x in enumerate(planos) if x.get("id") == self.plano_id), -1)
        if 0 <= idx < len(planos) - 1:
            planos[idx + 1], planos[idx] = planos[idx], planos[idx + 1]
            self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Excluir Plano", emoji="🗑️", style=discord.ButtonStyle.danger, row=1)
    async def btn_del(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        planos = cfg.get("planos", [])
        if len(planos) <= 1:
            await responder_interacao(interaction, "❌ É necessário manter pelo menos **1 plano** na loja.", ephemeral=True)
            return
        cfg["planos"] = [x for x in planos if x.get("id") != self.plano_id]
        self.cog._salvar_config()
        await interaction.response.edit_message(content="🗑️ Plano removido da loja!", embed=None, view=None)


class EscolherPlanoSelectView(ui.View):
    """Select efêmero para abrir a edição de um plano existente."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=60)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

        cfg = cog._obter_config_guild(guild)
        opts = [
            discord.SelectOption(
                label=p["nome"][:100],
                value=p["id"][:100],
                description=f"R$ {p['preco']} • {_formatar_duracao(int(p.get('duracao_dias', 30)))}"[:100],
            )
            for p in cfg.get("planos", [])[:25]
        ]
        sel = ui.Select(placeholder="Escolha qual plano deseja editar...", options=opts)
        sel.callback = self._abrir
        self.add_item(sel)

    async def _abrir(self, interaction: discord.Interaction):
        pid = (interaction.data or {}).get("values", [""])[0]
        editor = PainelEditarPlanoView(self.cog, self.guild, pid, self.autor_id)
        await interaction.response.edit_message(content=None, embed=editor.gerar_embed(), view=editor)


class ConfigPixPagamentoModal(ui.Modal, title="💳 Configurar PIX e Pagamento"):
    """Modal para configurar chave PIX, beneficiário, link online e instruções."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, parent_view: "PainelConfigVipLojaView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.chave_pix = ui.TextInput(
            label="Chave PIX (CPF, E-mail, Aleatória, etc.)",
            placeholder="Ex: pagamentos@seuservidor.com",
            default=(cfg.get("chave_pix") or "")[:150],
            max_length=150,
            required=False,
        )
        self.beneficiario = ui.TextInput(
            label="Nome do Beneficiário (opcional)",
            placeholder="Ex: João Silva / CDL Store",
            default=(cfg.get("beneficiario") or "")[:100],
            max_length=100,
            required=False,
        )
        self.link_pagamento = ui.TextInput(
            label="Link Checkout Online opcional (MercadoPago)",
            placeholder="https://... (opcional)",
            default=(cfg.get("link_pagamento") or "")[:300],
            max_length=300,
            required=False,
        )
        self.instrucoes = ui.TextInput(
            label="Instruções dentro do carrinho de compra",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("instrucoes_pagamento") or _default_config(guild.name)["instrucoes_pagamento"])[:1000],
            max_length=1000,
            required=True,
        )

        self.add_item(self.chave_pix)
        self.add_item(self.beneficiario)
        self.add_item(self.link_pagamento)
        self.add_item(self.instrucoes)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        link = (self.link_pagamento.value or "").strip()
        if link and not re.match(r"^https?://\S+$", link):
            await responder_interacao(interaction, "❌ Link inválido (use `https://...` ou deixe vazio).", ephemeral=True)
            return

        cfg = self.cog._obter_config_guild(self.guild)
        cfg["chave_pix"] = (self.chave_pix.value or "").strip()
        cfg["beneficiario"] = (self.beneficiario.value or "").strip()
        cfg["link_pagamento"] = link
        cfg["instrucoes_pagamento"] = self.instrucoes.value.strip()
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigAparenciaLojaModal(ui.Modal, title="⚙️ Aparência Global da Loja VIP"):
    """Modal para editar título no topo, formato de preço, rodapé e placeholder."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, parent_view: "PainelConfigVipLojaView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.titulo_geral = ui.TextInput(
            label="Título no topo da loja (ex: Seja vip)",
            default=(cfg.get("titulo_geral") or "Seja vip")[:80],
            max_length=80,
            required=False,
        )
        self.formato_preco = ui.TextInput(
            label="Texto do preço (use {preco})",
            default=(cfg.get("formato_preco") or "por apenas **R$ {preco}**")[:80],
            max_length=80,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Rodapé dos cards",
            default=(cfg.get("rodape") or "")[:150],
            max_length=150,
            required=False,
        )
        self.placeholder = ui.TextInput(
            label="Texto padrão do menu de compra",
            default=(cfg.get("placeholder") or "Selecione o tipo de vip")[:100],
            max_length=100,
            required=True,
        )

        self.add_item(self.titulo_geral)
        self.add_item(self.formato_preco)
        self.add_item(self.rodape)
        self.add_item(self.placeholder)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["titulo_geral"] = (self.titulo_geral.value or "").strip()
        cfg["formato_preco"] = self.formato_preco.value.strip()
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["placeholder"] = self.placeholder.value.strip()
        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class CanaisEquipeLojaView(ui.View):
    """Seletores nativos de Categoria, Logs, Anúncio de Venda e Cargo Financeiro."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria onde os carrinhos de compra serão abertos",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de Logs, Comprovantes & Vendas",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

        sel_anuncio = ui.ChannelSelect(
            placeholder="🎉 Canal público para parabenizar novos VIPs (opcional)",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_anuncio.callback = self._set_anuncio
        self.add_item(sel_anuncio)

        sel_cargo = ui.RoleSelect(
            placeholder="💼 Cargo financeiro/Staff notificado nas compras",
            min_values=0,
            max_values=1,
        )
        sel_cargo.callback = self._set_cargo
        self.add_item(sel_cargo)

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria definida: {f'<#{vals[0]}>' if vals else 'Automática (💎・COMPRAR VIP)'}",
            ephemeral=True,
        )

    async def _set_logs(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["canal_logs_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📋 Canal de logs definido: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )

    async def _set_anuncio(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["canal_anuncio_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🎉 Canal de anúncios VIP definido: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )

    async def _set_cargo(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_atendente_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"💼 Cargo financeiro definido: {f'<@&{vals[0]}>' if vals else 'Admins/Staff (/staff)'}",
            ephemeral=True,
        )


class PainelConfigVipLojaView(ui.View):
    """Dashboard administrativo interativo para configurar toda a Loja VIP."""

    def __init__(self, cog: "VipLoja", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/viploja_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        planos = cfg.get("planos") or []

        linhas_planos = []
        for idx, p in enumerate(planos[:15], 1):
            cargo_txt = f"<@&{p['cargo_id']}>" if p.get("cargo_id") else "*sem cargo vinculado*"
            dur = _formatar_duracao(int(p.get("duracao_dias", 30)))
            linhas_planos.append(
                f"`{idx:02d}` {p.get('emoji', '💎')} **{p['nome']}** — `R$ {p['preco']}` ({dur}) → {cargo_txt}"
            )
        if len(planos) > 15:
            linhas_planos.append(f"*...e mais {len(planos) - 15} plano(s).*")

        pix_txt = f"`{cfg['chave_pix']}`" if cfg.get("chave_pix") else "`⚠️ Não configurada`"
        cat_txt = f"<#{cfg['categoria_id']}>" if cfg.get("categoria_id") else "`Automática (💎・COMPRAR VIP)`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"
        anun_txt = f"<#{cfg['canal_anuncio_id']}>" if cfg.get("canal_anuncio_id") else "`Desativado`"
        eq_txt = f"<@&{cfg['cargo_atendente_id']}>" if cfg.get("cargo_atendente_id") else "`Admins/Staff`"

        vendas = int(self.cog.estado.get("total_vendas", {}).get(str(self.guild.id), 0))

        embed = discord.Embed(
            title="🛒  CONFIGURADOR — LOJA VIP DO SERVIDOR",
            description=(
                f"**Título:** `{cfg.get('titulo_geral') or 'Nenhum'}` • **Vendas aprovadas:** `{vendas}`\n"
                f"**Chave PIX:** {pix_txt}\n"
                f"**Menu:** `{cfg.get('placeholder', 'Selecione o tipo de vip')}`"
            ),
            color=cor_from_hex(planos[0].get("cor") if planos else COR_PADRAO_V2),
        )
        embed.add_field(
            name=f"💎 Planos Configurados ({len(planos)})",
            value="\n".join(linhas_planos)[:1024] or "Nenhum plano",
            inline=False,
        )
        embed.add_field(
            name="🔗 Canais & Equipe Financeira",
            value=(
                f"📁 **Categoria:** {cat_txt}\n"
                f"📋 **Logs de Venda:** {logs_txt}\n"
                f"🎉 **Anúncios de Novos VIPs:** {anun_txt}\n"
                f"💼 **Equipe Financeira:** {eq_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Configure os planos com os cargos do seu servidor e clique em Publicar Loja Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Novo Plano VIP", emoji="➕", style=discord.ButtonStyle.primary, row=0)
    async def btn_add_plano(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(CriarOuEditarPlanoModal(self.cog, self.guild, plano=None, on_done_view=self))

    @ui.button(label="Editar Planos", emoji="✏️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_edit_plano(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Selecione o plano que deseja editar (cargo, vantagens, banner, preço, cor ou ordem):",
            view=EscolherPlanoSelectView(self.cog, self.guild, self.autor_id),
            ephemeral=True,
        )

    @ui.button(label="PIX & Pagamento", emoji="💳", style=discord.ButtonStyle.secondary, row=0)
    async def btn_pix(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigPixPagamentoModal(self.cog, self.guild, self))

    @ui.button(label="Aparência Global", emoji="⚙️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_aparencia(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigAparenciaLojaModal(self.cog, self.guild, self))

    @ui.button(label="Canais & Equipe", emoji="🏷️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_canais(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Defina os canais e cargo da equipe para compras VIP:",
            view=CanaisEquipeLojaView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Pré-visualizar Loja", emoji="👁️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_preview(self, interaction: discord.Interaction, button: ui.Button):
        await self.cog._enviar_vitrine(interaction, interaction.channel, preview=True)

    @ui.button(label="Atualizar", emoji="🔄", style=discord.ButtonStyle.secondary, row=2)
    async def btn_refresh(self, interaction: discord.Interaction, button: ui.Button):
        await self.atualizar_resposta(interaction)

    @ui.button(label="Publicar Loja Aqui", emoji="📨", style=discord.ButtonStyle.success, row=2)
    async def btn_publicar(self, interaction: discord.Interaction, button: ui.Button):
        await self.cog._enviar_vitrine(interaction, interaction.channel, preview=False)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        atual = self.cog._obter_config_guild(self.guild)
        novo = _default_config(self.guild.name)
        for k in ("chave_pix", "beneficiario", "link_pagamento", "categoria_id", "canal_logs_id", "canal_anuncio_id", "cargo_atendente_id"):
            novo[k] = atual.get(k)
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal da Loja VIP
# ---------------------------------------------------------------------------


class VipLoja(commands.Cog):
    """Cog da Loja VIP V2 configurável por servidor com entrega automática."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = carregar_json_seguro(ARQUIVO_CONFIG)
        self.estado: dict = carregar_json_seguro(
            ARQUIVO_ESTADO,
            {"contadores": {}, "carrinhos": {}, "total_vendas": {}},
        )
        self.estado.setdefault("contadores", {})
        self.estado.setdefault("carrinhos", {})
        self.estado.setdefault("total_vendas", {})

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

    def _construir_lotes_vitrine(
        self, guild: discord.Guild
    ) -> list[tuple[VipLojaLoteLayout, list[discord.File]]]:
        """Divide os planos em lotes respeitando os limites de 40 componentes e 4000 chars V2."""
        cfg = self._obter_config_guild(guild)
        planos = cfg.get("planos") or []
        if not planos:
            return []

        lotes_dados: list[list[tuple[dict, Optional[str], bool, Optional[discord.File]]]] = []
        lote_atual: list[tuple[dict, Optional[str], bool, Optional[discord.File]]] = []
        comp_atual = 0
        chars_atual = 0
        arquivos_atual = 0

        for idx, plano in enumerate(planos):
            media_src, arquivo = resolver_banner_midia(plano, BANNERS_DIR)
            # Container (1) + TextDisplay (1) + Banner opcional (1) + Rodapé opcional (1)
            comp_card = 2 + (1 if media_src else 0) + (1 if cfg.get("rodape") else 0)
            chars_card = len(plano.get("vantagens") or "") + len(plano.get("nome") or "") + 180

            # Reserva 2 componentes pro Select final caso este seja o último lote
            max_comps_lote = 36
            max_chars_lote = 3500

            if lote_atual and (
                comp_atual + comp_card > max_comps_lote
                or chars_atual + chars_card > max_chars_lote
                or arquivos_atual + (1 if arquivo else 0) > 8
            ):
                lotes_dados.append(lote_atual)
                lote_atual = []
                comp_atual = 0
                chars_atual = 0
                arquivos_atual = 0

            lote_atual.append((plano, media_src, idx == 0, arquivo))
            comp_atual += comp_card
            chars_atual += chars_card
            arquivos_atual += 1 if arquivo else 0

        if lote_atual:
            lotes_dados.append(lote_atual)

        resultado: list[tuple[VipLojaLoteLayout, list[discord.File]]] = []
        total_lotes = len(lotes_dados)
        for i, grupo in enumerate(lotes_dados):
            cards_info = [(p, m, first) for (p, m, first, _) in grupo]
            files = [f for (_, _, _, f) in grupo if f is not None]
            eh_ultimo = i == (total_lotes - 1)
            layout = VipLojaLoteLayout(guild.name, cfg, cards_info, incluir_select=eh_ultimo)
            resultado.append((layout, files))

        return resultado

    async def _enviar_vitrine(
        self,
        interaction: discord.Interaction,
        canal_destino: Optional[discord.abc.GuildChannel],
        preview: bool = False,
    ) -> None:
        if not interaction.guild or not isinstance(
            canal_destino, (discord.TextChannel, discord.Thread)
        ):
            await responder_interacao(
                interaction,
                "❌ Selecione um canal de texto válido.",
                ephemeral=True,
            )
            return

        lotes = self._construir_lotes_vitrine(interaction.guild)
        if not lotes:
            await responder_interacao(interaction, "❌ Configure pelo menos 1 plano VIP primeiro.", ephemeral=True)
            return

        if preview:
            await interaction.response.defer(ephemeral=True)
            for layout, files in lotes:
                kwargs: dict = {"view": layout, "ephemeral": True}
                if files:
                    kwargs["files"] = files
                await interaction.followup.send(**kwargs)
            return

        perms = canal_destino.permissions_for(interaction.guild.me)
        if not perms.send_messages:
            await responder_interacao(
                interaction,
                f"❌ Sem permissão para enviar mensagens em {canal_destino.mention}.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        for layout, files in lotes:
            kwargs = {
                "view": layout,
                "allowed_mentions": discord.AllowedMentions.none(),
            }
            if files:
                kwargs["files"] = files
            try:
                await canal_destino.send(**kwargs)
            except discord.HTTPException as e:
                await interaction.followup.send(
                    f"❌ Erro ao publicar vitrine VIP (`{e.status}`). Verifique as URLs dos banners e tente novamente.",
                    ephemeral=True,
                )
                return

        await interaction.followup.send(
            f"✅ Loja VIP publicada com sucesso em {canal_destino.mention}!",
            ephemeral=True,
        )

    def _eh_gestor_loja(self, membro: discord.abc.User, guild: discord.Guild) -> bool:
        if not isinstance(membro, discord.Member):
            return False
        if membro.guild_permissions.administrator or membro.guild_permissions.manage_guild:
            return True
        cfg = self._obter_config_guild(guild)
        cargo_at = cfg.get("cargo_atendente_id")
        if cargo_at and any(r.id == cargo_at for r in membro.roles):
            return True
        for mod in ("vip", "staff"):
            cid = obter_cargo_permissao(guild.id, mod)
            if cid and any(r.id == cid for r in membro.roles):
                return True
        return False

    async def _abrir_ticket_compra(self, interaction: discord.Interaction, plano: dict) -> None:
        guild = interaction.guild
        user = interaction.user
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild)

        existente = next(
            (
                ch for ch in guild.text_channels
                if ch.topic and f"VIPLOJA_ID:{user.id}|" in ch.topic
            ),
            None,
        )
        if existente:
            await interaction.followup.send(
                f"⚠️ Você já possui uma compra de VIP aberta em {existente.mention}!",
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
            categoria = discord.utils.get(guild.categories, name="💎・COMPRAR VIP")
        if not categoria:
            try:
                categoria = await guild.create_category(name="💎・COMPRAR VIP")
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
        ids_staff = {
            cfg.get("cargo_atendente_id"),
            obter_cargo_permissao(guild.id, "vip"),
            obter_cargo_permissao(guild.id, "staff"),
        }
        for cid in ids_staff:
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
        canal_nome = f"vip-compra-{numero:04d}-{nome_limpo}"[:95]

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Compra VIP #{numero:04d} | {plano['nome']} | VIPLOJA_ID:{user.id}|PLANO:{plano['id']}|",
                reason=f"Compra VIP #{numero:04d} por {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Erro ao abrir canal de compra: `{e}`", ephemeral=True)
            return

        layout = CompraVipInternaLayout(
            numero=numero,
            comprador=user,
            plano=plano,
            cfg=cfg,
            cargo_mencao=" ".join(cargos_mencionar) if cargos_mencionar else None,
        )
        msg = await canal.send(
            view=layout,
            allowed_mentions=discord.AllowedMentions(users=True, roles=True, everyone=False),
        )

        async with self._lock:
            self.estado["carrinhos"][str(canal.id)] = {
                "guild_id": guild.id,
                "message_id": msg.id,
                "numero": numero,
                "autor_id": user.id,
                "plano_id": plano["id"],
                "plano_snapshot": copy.deepcopy(plano),
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Carrinho **#{numero:04d}** criado em {canal.mention}!",
            ephemeral=True,
        )

    async def _aprovar_e_entregar(self, interaction: discord.Interaction, canal: discord.TextChannel) -> None:
        guild = interaction.guild
        if not guild:
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild)
        info = self.estado["carrinhos"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))

        plano = info.get("plano_snapshot")
        if not plano:
            m_pid = re.search(r"PLANO:([^|]+)", getattr(canal, "topic", "") or "")
            pid = m_pid.group(1) if m_pid else ""
            plano = next((p for p in cfg.get("planos", []) if p.get("id") == pid), None)

        if not plano:
            await interaction.followup.send("❌ Plano não encontrado na configuração.", ephemeral=True)
            return

        numero = int(info.get("numero") or 0)
        membro = guild.get_member(autor_id) if autor_id else None
        cargo_id = plano.get("cargo_id")
        role = guild.get_role(cargo_id) if cargo_id else None
        duracao_dias = int(plano.get("duracao_dias", 30))

        cargo_msg = ""
        if membro:
            if not role:
                try:
                    role = await guild.create_role(
                        name=plano["nome"],
                        colour=cor_from_hex(plano.get("cor")),
                        hoist=True,
                        reason=f"Cargo VIP criado na entrega para {membro.name}",
                    )
                    for p in cfg.get("planos", []):
                        if p.get("id") == plano.get("id"):
                            p["cargo_id"] = role.id
                    self._salvar_config()
                except discord.Forbidden:
                    role = None

            if role:
                try:
                    await membro.add_roles(
                        role,
                        reason=f"Compra VIP #{numero:04d} ({plano['nome']}) aprovada por {interaction.user.name}",
                    )
                    cargo_msg = f"Cargo {role.mention} entregue!"
                except discord.Forbidden:
                    cargo_msg = "⚠️ Não foi possível entregar o cargo automaticamente (verifique a hierarquia de cargos)."

            # Integra com vips.json (cog VIP) para expiração automática e /vip
            dados_vips = carregar_json_seguro(ARQUIVO_VIPS)
            g_str = str(guild.id)
            u_str = str(membro.id)
            udata = dados_vips.setdefault(g_str, {}).setdefault(u_str, {})
            if role:
                udata["cargo_plano_id"] = role.id
            udata["plano_nome"] = plano["nome"]
            if plano.get("nivel_equivalente"):
                udata["nivel_equivalente"] = plano["nivel_equivalente"]
            if duracao_dias > 0:
                expira_em = int(time.time()) + (duracao_dias * 86400)
                udata["expira_em"] = expira_em
                validade_txt = f"{duracao_dias} dias (<t:{expira_em}:R>)"
            else:
                udata.pop("expira_em", None)
                validade_txt = "Permanente"
            salvar_json_seguro(ARQUIVO_VIPS, dados_vips)

            # Atualiza cache em memória do cog VIP se estiver carregado
            vip_cog = self.bot.get_cog("VIP")
            if vip_cog is not None and hasattr(vip_cog, "dados_vips"):
                vip_cog.dados_vips = dados_vips

            try:
                await membro.send(
                    f"💎 Compra aprovada em **{guild.name}**!\n"
                    f"Você recebeu **{plano['nome']}** (Validade: **{validade_txt}**)."
                    + ("\nUse `/vip` no servidor se seu plano liberar personalização extra!" if plano.get("nivel_equivalente") else "")
                )
            except discord.HTTPException:
                pass
        else:
            validade_txt = _formatar_duracao(duracao_dias)

        # Anúncio opcional público de novo VIP
        anun_id = cfg.get("canal_anuncio_id")
        if anun_id and membro:
            canal_anun = guild.get_channel(anun_id)
            if isinstance(canal_anun, discord.TextChannel):
                embed_anun = discord.Embed(
                    title="💎  NOVO VIP NO SERVIDOR!",
                    description=(
                        f"{membro.mention} acabou de adquirir **{plano.get('emoji', '💎')} {plano['nome']}**!\n"
                        "Obrigado por apoiar e fortalecer a nossa comunidade!"
                    ),
                    color=cor_from_hex(plano.get("cor")),
                    timestamp=discord.utils.utcnow(),
                )
                embed_anun.set_thumbnail(url=membro.display_avatar.url)
                try:
                    await canal_anun.send(embed=embed_anun)
                except discord.HTTPException:
                    pass

        # Transcript e log de venda
        transcript = await gerar_transcript_txt(canal, guild.name, "COMPRA VIP")
        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                embed_log = discord.Embed(
                    title=f"✅ Venda VIP #{numero:04d} Aprovada",
                    color=Cores.SUCESSO,
                    timestamp=discord.utils.utcnow(),
                )
                embed_log.add_field(name="Comprador", value=f"<@{autor_id}> (`{autor_id}`)", inline=True)
                embed_log.add_field(name="Aprovado por", value=interaction.user.mention, inline=True)
                embed_log.add_field(name="Plano", value=f"{plano['nome']} (`R$ {plano['preco']}`)", inline=True)
                embed_log.add_field(name="Validade", value=validade_txt, inline=True)
                try:
                    await canal_logs.send(embed=embed_log, file=transcript)
                except discord.HTTPException:
                    pass

        async with self._lock:
            self.estado["carrinhos"].pop(str(canal.id), None)
            g_key = str(guild.id)
            self.estado["total_vendas"][g_key] = int(self.estado["total_vendas"].get(g_key, 0)) + 1
            self._salvar_estado()

        await responder_interacao(interaction, f"✅ VIP entregue! {cargo_msg}", ephemeral=True)
        await canal.send(
            f"✅ Pagamento confirmado por {interaction.user.mention}!\n"
            f"💎 {cargo_msg} Validade: **{validade_txt}**.\n"
            "🔒 Este canal será fechado em **5 segundos**..."
        )
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Compra VIP #{numero:04d} aprovada")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        if custom_id == "viploja_select_plano":
            if not interaction.guild:
                return
            existente = next(
                (
                    ch for ch in interaction.guild.text_channels
                    if ch.topic and f"VIPLOJA_ID:{interaction.user.id}|" in ch.topic
                ),
                None,
            )
            if existente:
                await responder_interacao(
                    interaction,
                    f"⚠️ Você já possui uma compra em andamento em {existente.mention}!",
                    ephemeral=True,
                )
                return

            pid = (data.get("values") or [""])[0]
            cfg = self._obter_config_guild(interaction.guild)
            plano = next((p for p in cfg.get("planos", []) if p.get("id") == pid), None)
            if not plano:
                await responder_interacao(interaction, "❌ Este plano não está mais disponível.", ephemeral=True)
                return

            cargo_id = plano.get("cargo_id")
            cargo_txt = f"<@&{cargo_id}>" if cargo_id else f"**{plano['nome']}**"
            dur = _formatar_duracao(int(plano.get("duracao_dias", 30)))

            embed = discord.Embed(
                title=f"{plano.get('emoji', '💎')}  Resumo do Plano: {plano['nome']}",
                description=(
                    f"🏷️ **Cargo:** {cargo_txt}\n"
                    f"💰 **Valor:** `R$ {plano['preco']}` • ⏳ **Duração:** `{dur}`\n\n"
                    f"**Vantagens incluídas:**\n{plano.get('vantagens', '')[:1200]}"
                ),
                color=cor_from_hex(plano.get("cor")),
            )
            embed.set_footer(text="Clique abaixo para abrir seu atendimento privado de pagamento.")
            view = CheckoutConfirmarView(
                self,
                plano=plano,
                autor_id=interaction.user.id,
                link_pag=(cfg.get("link_pagamento") or "").strip(),
            )
            await responder_interacao(interaction, embed=embed, view=view, ephemeral=True)
            return

        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        canal = interaction.channel
        if custom_id not in (
            "viploja_btn_pix",
            "viploja_btn_comprovante",
            "viploja_btn_aprovar",
            "viploja_btn_transcript",
            "viploja_btn_cancelar",
        ):
            return

        info = self.estado["carrinhos"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        eh_gestor = self._eh_gestor_loja(interaction.user, interaction.guild)

        if custom_id == "viploja_btn_pix":
            cfg = self._obter_config_guild(interaction.guild)
            pix = (cfg.get("chave_pix") or "").strip()
            if not pix:
                await responder_interacao(
                    interaction,
                    "⚠️ Nenhuma chave PIX cadastrada ainda. Aguarde a equipe enviar no chat!",
                    ephemeral=True,
                )
            else:
                await responder_interacao(interaction, pix, ephemeral=True)
            return

        if custom_id == "viploja_btn_comprovante":
            await interaction.response.send_modal(ComprovanteModal(self, canal))
            return

        if custom_id == "viploja_btn_aprovar":
            if not eh_gestor:
                await responder_interacao(
                    interaction,
                    "❌ Apenas administradores ou a equipe financeira podem aprovar compras.",
                    ephemeral=True,
                )
                return
            await self._aprovar_e_entregar(interaction, canal)
            return

        if custom_id == "viploja_btn_transcript":
            if not (eh_gestor or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            arquivo = await gerar_transcript_txt(canal, interaction.guild.name, "COMPRA VIP")
            await interaction.followup.send("📝 Transcript gerado:", file=arquivo, ephemeral=True)
            return

        if custom_id == "viploja_btn_cancelar":
            if not (eh_gestor or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return

            async with self._lock:
                self.estado["carrinhos"].pop(str(canal.id), None)
                self._salvar_estado()

            await responder_interacao(interaction, "❌ Compra cancelada.", ephemeral=True)
            await canal.send("🔒 Compra cancelada. Excluindo canal em **5 segundos**...")
            await asyncio.sleep(5)
            try:
                await canal.delete(reason=f"Compra VIP cancelada por {interaction.user.name}")
            except discord.HTTPException:
                pass

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="viploja_configurar",
        description="Configura os planos da Loja VIP, cargos, preços, banners, PIX e canais.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def viploja_configurar(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            return

        if not (
            interaction.user.guild_permissions.manage_guild
            or tem_permissao_acao(interaction, "vip")
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de **Gerenciar Servidor** ou cargo autorizado de **VIP**.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        view = PainelConfigVipLojaView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="viploja_painel",
        description="Publica a vitrine completa da Loja VIP (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde a vitrine da Loja VIP será publicada")
    async def viploja_painel(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
    ) -> None:
        if not interaction.guild:
            return

        if not (
            interaction.user.guild_permissions.manage_guild
            or tem_permissao_acao(interaction, "vip")
        ):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ Sem Permissão",
                    description="Você precisa de **Gerenciar Servidor** ou cargo autorizado de **VIP**.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        await self._enviar_vitrine(interaction, canal or interaction.channel, preview=False)

    async def _autocomplete_planos(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not interaction.guild:
            return []
        cfg = self._obter_config_guild(interaction.guild)
        planos = cfg.get("planos") or []
        atual = current.lower()
        return [
            app_commands.Choice(name=f"{p['nome']} (R$ {p['preco']})"[:100], value=p["id"])
            for p in planos
            if atual in p["nome"].lower() or atual in p["id"].lower()
        ][:25]

    @app_commands.command(
        name="viploja_banner",
        description="Define ou envia imagem de banner para um plano VIP específico.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.autocomplete(plano=_autocomplete_planos)
    @app_commands.describe(
        plano="Qual plano VIP receberá este banner",
        banner_arquivo="Envie a imagem de banner direto do seu dispositivo",
        banner_link="Ou cole a URL HTTPS da imagem (use 'remover' para apagar)",
    )
    async def viploja_banner(
        self,
        interaction: discord.Interaction,
        plano: str,
        banner_arquivo: Optional[discord.Attachment] = None,
        banner_link: Optional[str] = None,
    ) -> None:
        if not interaction.guild:
            return

        cfg = self._obter_config_guild(interaction.guild)
        alvo = next((p for p in cfg.get("planos", []) if p.get("id") == plano), None)
        if not alvo:
            await responder_interacao(interaction, "❌ Plano não encontrado.", ephemeral=True)
            return

        if not banner_arquivo and banner_link is None:
            await responder_interacao(
                interaction,
                "❌ Envie um arquivo em `banner_arquivo` ou informe um link em `banner_link`.",
                ephemeral=True,
            )
            return

        if banner_arquivo is not None:
            ct = (banner_arquivo.content_type or "").lower()
            if not ct.startswith("image/"):
                await responder_interacao(interaction, "❌ Envie uma imagem válida (`png`, `jpg`, `webp`, `gif`).", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            BANNERS_DIR.mkdir(parents=True, exist_ok=True)
            ext = Path(banner_arquivo.filename or "banner.png").suffix.lower() or ".png"
            ext = re.sub(r"[^a-z0-9.]", "", ext) or ".png"
            nome_arq = f"vip_{interaction.guild.id}_{alvo['id']}{ext}"
            raw = await banner_arquivo.read()
            (BANNERS_DIR / nome_arq).write_bytes(raw)
            alvo["banner_arquivo"] = nome_arq
            alvo["banner_url"] = ""
        else:
            val = (banner_link or "").strip()
            if val.lower() in ("remover", "limpar", "none", "off", ""):
                alvo["banner_url"] = ""
                alvo["banner_arquivo"] = ""
            elif re.match(r"^https?://\S+$", val):
                alvo["banner_url"] = val
                alvo["banner_arquivo"] = ""
            else:
                await responder_interacao(interaction, "❌ Link inválido. Use `https://...` ou `remover`.", ephemeral=True)
                return

        self._salvar_config()
        await responder_interacao(
            interaction,
            f"🖼️ Banner do plano **{alvo['nome']}** atualizado! Publique a vitrine com `/viploja_painel`.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(VipLoja(bot))
