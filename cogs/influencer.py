"""
Sistema Seja Influencer com Painel Components V2.
Exibe Requisitos, Benefícios, Banner e Contato configuráveis no estilo V2,
com modo opcional de botão de candidatura (Modal + canal privado de análise).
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
BANNERS_DIR = DATA_DIR / "influencer_banners"
ARQUIVO_CONFIG = DATA_DIR / "influencer_config.json"
ARQUIVO_ESTADO = DATA_DIR / "influencer_estado.json"


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo": "👑 | Seja Influencer",
        "requisitos": (
            "0️⃣1️⃣ Possuir 1000 ou mais seguidores;\n"
            "0️⃣2️⃣ Possuir perfil público ativo em alguma plataforma (TikTok ou Instagram);\n"
            "0️⃣3️⃣ Divulgar o servidor (bio, stories, conteúdos);\n"
            "0️⃣4️⃣ Comparecer no servidor frequentemente;\n"
            "0️⃣5️⃣ Postagens semanais na categoria social do servidor;\n"
            "0️⃣6️⃣ Link do servidor na bio por tempo indeterminado;\n"
            "0️⃣7️⃣ Um story por semana divulgando o servidor;\n"
            "0️⃣8️⃣ Ser verificada(o)."
        ),
        "beneficios": (
            "0️⃣1️⃣ Tag destacada de Influencer na lateral;\n"
            "0️⃣2️⃣ Influencers com mais de 3000 seguidores ganham tag especial;\n"
            "0️⃣3️⃣ Divulgação fixa no canal de influencers;\n"
            "0️⃣4️⃣ Permissão de imagens no chat geral;\n"
            "0️⃣5️⃣ Permissão para divulgar suas redes sociais;\n"
            "0️⃣6️⃣ Acesso a calls exclusivas de criadores;\n"
            "0️⃣7️⃣ Cargos e vantagens exclusivas fixas;\n"
            "0️⃣8️⃣ Direito a VIP especial por mérito e engajamento."
        ),
        "contato_user_id": None,
        "rodape": f"Para mais informações, procure a administração de {guild_name}.",
        "mostrar_botao": False,
        "texto_botao": "Solicitar Cargo Influencer",
        "cor": COR_PADRAO_V2,
        "banner_url": "",
        "banner_arquivo": "",
        "categoria_id": None,
        "canal_logs_id": None,
        "cargo_equipe_id": None,
        "cargo_influencer_id": None,
    }


def _extrair_autor_topico(topic: Optional[str]) -> int:
    match = re.search(r"INFL_ID:(\d+)", topic or "")
    return int(match.group(1)) if match else 0


# ---------------------------------------------------------------------------
# Layouts Components V2 (Painel Público e Ficha Interna Opcional)
# ---------------------------------------------------------------------------


class InfluencerPainelLayout(ui.LayoutView):
    """Painel visual Seja Influencer idêntico ao layout Components V2."""

    def __init__(self, guild_name: str, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        padrao = _default_config(guild_name)
        cor = cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or padrao["titulo"]).strip()
        requisitos = (cfg.get("requisitos") or padrao["requisitos"]).strip()
        beneficios = (cfg.get("beneficios") or padrao["beneficios"]).strip()

        corpo = f"### Requisitos\n{requisitos}\n\n### Benefícios\n{beneficios}"

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3800]),
        ]

        if media_src:
            itens_container.append(
                ui.MediaGallery(discord.MediaGalleryItem(media=media_src))
            )

        if cfg.get("mostrar_botao"):
            texto_btn = (cfg.get("texto_botao") or "Solicitar Cargo Influencer").strip()[:80]
            itens_container.append(
                ui.ActionRow(
                    ui.Button(
                        label=texto_btn,
                        emoji="👑",
                        style=discord.ButtonStyle.secondary,
                        custom_id="infl_abrir_btn",
                    )
                )
            )

        contato_id = cfg.get("contato_user_id")
        if contato_id:
            linha_rodape = f"Para mais informações, contate <@{contato_id}>."
        else:
            linha_rodape = (cfg.get("rodape") or "").strip()

        if linha_rodape:
            itens_container.append(ui.TextDisplay(linha_rodape[:500]))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class InfluencerInternaLayout(ui.LayoutView):
    """Ficha de candidatura a Influencer quando o modo botão está ativo."""

    def __init__(
        self,
        numero: int,
        candidato: discord.Member | discord.User,
        plataforma: str,
        link_perfil: str,
        seguidores: str,
        frequencia: str,
        cor_hex: str = COR_PADRAO_V2,
        cargo_mencao: Optional[str] = None,
    ):
        super().__init__(timeout=None)
        cor = cor_from_hex(cor_hex)
        equipe_line = f"\n🔔 **Equipe notificada:** {cargo_mencao}" if cargo_mencao else ""

        corpo = (
            f"👤 **Criador(a):** {candidato.mention} (`{candidato.id}`)\n"
            f"🛡️ **Avaliador:** *Aguardando análise...*"
            f"{equipe_line}\n\n"
            f"📱 **Plataforma & @:** `{plataforma}`\n"
            f"🔗 **Link do Perfil:** {link_perfil}\n"
            f"📊 **Seguidores:** `{seguidores}`\n\n"
            f"📝 **Divulgação & Frequência:**\n> {frequencia}\n\n"
            "-# Envie prints comprovando métricas/divulgação aqui no canal caso solicitado."
        )

        acoes = ui.ActionRow(
            ui.Button(label="Assumir", emoji="🙋", style=discord.ButtonStyle.primary, custom_id="infl_ticket_claim"),
            ui.Button(label="Aprovar", emoji="✅", style=discord.ButtonStyle.success, custom_id="infl_ticket_aprovar"),
            ui.Button(label="Recusar", emoji="❌", style=discord.ButtonStyle.danger, custom_id="infl_ticket_recusar"),
            ui.Button(label="Transcript", emoji="📝", style=discord.ButtonStyle.secondary, custom_id="infl_ticket_transcript"),
            ui.Button(label="Fechar", emoji="🔒", style=discord.ButtonStyle.secondary, custom_id="infl_ticket_close"),
        )

        container = ui.Container(
            ui.TextDisplay(f"### 👑 Candidatura Influencer #{numero:04d}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo[:3900]),
            acoes,
            accent_colour=cor,
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais de Candidatura, Decisão e Configuração
# ---------------------------------------------------------------------------


class AbrirInfluencerModal(ui.Modal, title="👑 Candidatura — Seja Influencer"):
    """Formulário enviado quando o botão opcional de candidatura está ativo."""

    plataforma = ui.TextInput(
        label="Plataforma principal e seu @",
        placeholder="Ex: TikTok @seunome ou Instagram @seunome",
        max_length=100,
        required=True,
    )
    link_perfil = ui.TextInput(
        label="Link do seu perfil público",
        placeholder="https://www.tiktok.com/@... ou https://instagram.com/...",
        max_length=250,
        required=True,
    )
    seguidores = ui.TextInput(
        label="Quantidade atual de seguidores",
        placeholder="Ex: 2.500 seguidores",
        max_length=60,
        required=True,
    )
    frequencia = ui.TextInput(
        label="Como pretende divulgar o servidor?",
        placeholder="Bio, stories semanais, vídeos, participação nas calls...",
        style=discord.TextStyle.paragraph,
        max_length=400,
        required=True,
    )

    def __init__(self, cog: "Influencer"):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._criar_canal_candidatura(
            interaction=interaction,
            plataforma=self.plataforma.value.strip(),
            link_perfil=self.link_perfil.value.strip(),
            seguidores=self.seguidores.value.strip(),
            frequencia=self.frequencia.value.strip(),
        )


class DecisaoInfluencerModal(ui.Modal):
    """Modal para aprovar, recusar ou fechar uma candidatura Influencer."""

    def __init__(self, cog: "Influencer", canal: discord.TextChannel, acao: str):
        titulos = {
            "aprovar": "✅ Aprovar Influencer",
            "recusar": "❌ Recusar Candidatura",
            "fechar": "🔒 Fechar Atendimento",
        }
        super().__init__(title=titulos.get(acao, "🔒 Encerrar")[:45])
        self.cog = cog
        self.canal = canal
        self.acao = acao

        self.observacao = ui.TextInput(
            label="Observação / Mensagem ao criador(a)",
            placeholder=(
                "Ex: Bem-vindo(a) ao time de Influencers!"
                if acao == "aprovar"
                else "Informe o motivo ou feedback (opcional para fechar)"
            )[:100],
            style=discord.TextStyle.paragraph,
            max_length=350,
            required=(acao == "recusar"),
        )
        self.add_item(self.observacao)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        obs = (self.observacao.value or "").strip() or "Sem observações adicionais."
        await self.cog._finalizar_candidatura(interaction, self.canal, self.acao, obs)


class ConfigTextosInfluencerModal(ui.Modal, title="✏️ Textos e Cor — Seja Influencer"):
    """Modal para editar título, requisitos, benefícios, rodapé e cor."""

    def __init__(self, cog: "Influencer", guild: discord.Guild, parent_view: "PainelConfigInfluencerView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)
        padrao = _default_config(guild.name)

        self.titulo = ui.TextInput(
            label="Título do Painel",
            default=(cfg.get("titulo") or padrao["titulo"])[:80],
            max_length=80,
            required=True,
        )
        self.requisitos = ui.TextInput(
            label="Lista de Requisitos",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("requisitos") or padrao["requisitos"])[:1500],
            max_length=1500,
            required=True,
        )
        self.beneficios = ui.TextInput(
            label="Lista de Benefícios (aceita <#id>/<@&id>)",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("beneficios") or padrao["beneficios"])[:1500],
            max_length=1500,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Texto final (usado se sem contato fixo)",
            default=(cfg.get("rodape") or "")[:200],
            max_length=200,
            required=False,
        )
        self.cor = ui.TextInput(
            label="Cor Hex da barra lateral (ex: FF00D4)",
            default=(cfg.get("cor") or COR_PADRAO_V2)[:7],
            max_length=7,
            required=True,
        )

        self.add_item(self.titulo)
        self.add_item(self.requisitos)
        self.add_item(self.beneficios)
        self.add_item(self.rodape)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["titulo"] = self.titulo.value.strip()
        cfg["requisitos"] = self.requisitos.value.strip()
        cfg["beneficios"] = self.beneficios.value.strip()
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_V2

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerInfluencerModal(ui.Modal, title="🖼️ Banner — Seja Influencer"):
    """Modal para informar link HTTPS do banner ou limpar."""

    def __init__(self, cog: "Influencer", guild: discord.Guild, parent_view: "PainelConfigInfluencerView"):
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


class ContatoInfluencerView(ui.View):
    """Seletor de membro exibido no rodapé ('Para mais informações, contate @...')."""

    def __init__(self, cog: "Influencer", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel = ui.UserSelect(
            placeholder="Escolha quem será mencionado no rodapé (vazio = texto livre)",
            min_values=0,
            max_values=1,
        )
        sel.callback = self._set_contato
        self.add_item(sel)

    async def _set_contato(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["contato_user_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"👤 Contato definido para: {f'<@{vals[0]}>' if vals else 'Texto personalizado de rodapé'}",
            ephemeral=True,
        )


class CargosCanaisInfluencerView(ui.View):
    """Seletores nativos de Cargos e Canais para candidaturas Influencer."""

    def __init__(self, cog: "Influencer", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_infl = ui.RoleSelect(
            placeholder="👑 Cargo entregue ao Aprovar Influencer",
            min_values=0,
            max_values=1,
        )
        sel_infl.callback = self._set_influencer_role
        self.add_item(sel_infl)

        sel_eq = ui.RoleSelect(
            placeholder="🛡️ Cargo responsável por analisar candidaturas",
            min_values=0,
            max_values=1,
        )
        sel_eq.callback = self._set_equipe
        self.add_item(sel_eq)

        sel_cat = ui.ChannelSelect(
            placeholder="📁 Categoria dos tickets (quando botão ativo)",
            channel_types=[discord.ChannelType.category],
            min_values=0,
            max_values=1,
        )
        sel_cat.callback = self._set_cat
        self.add_item(sel_cat)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de Logs e Transcripts",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

    async def _set_influencer_role(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_influencer_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"👑 Cargo Influencer definido para: {f'<@&{vals[0]}>' if vals else 'Nenhum automático'}",
            ephemeral=True,
        )

    async def _set_equipe(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_equipe_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🛡️ Cargo avaliador definido para: {f'<@&{vals[0]}>' if vals else 'Admins/Staff (/staff)'}",
            ephemeral=True,
        )

    async def _set_cat(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["categoria_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📁 Categoria definida para: {f'<#{vals[0]}>' if vals else 'Automática (👑・INFLUENCERS)'}",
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


class PainelConfigInfluencerView(ui.View):
    """Dashboard administrativo interativo para configurar Seja Influencer."""

    def __init__(self, cog: "Influencer", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/influencer_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        contato_txt = f"<@{cfg['contato_user_id']}>" if cfg.get("contato_user_id") else f"`{cfg.get('rodape') or 'Não definido'}`"
        botao_txt = "✅ Ativado (abre formulário/ticket)" if cfg.get("mostrar_botao") else "🔕 Desativado (somente informativo, igual à imagem)"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )
        cargo_inf = f"<@&{cfg['cargo_influencer_id']}>" if cfg.get("cargo_influencer_id") else "`Manual`"
        cargo_eq = f"<@&{cfg['cargo_equipe_id']}>" if cfg.get("cargo_equipe_id") else "`Admins/Staff (/staff)`"
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"

        embed = discord.Embed(
            title="👑  CONFIGURADOR — SEJA INFLUENCER",
            description=(
                f"**Título:** **{cfg.get('titulo')}**\n"
                f"**Cor da Borda:** `#{cfg.get('cor', COR_PADRAO_V2)}` • **Banner:** {banner_txt}\n"
                f"**Contato/Rodapé:** {contato_txt}\n"
                f"**Botão Candidatura:** {botao_txt}"
            ),
            color=cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🔗 Cargos & Logs (para candidaturas via botão)",
            value=(
                f"👑 **Cargo Influencer:** {cargo_inf}\n"
                f"🛡️ **Cargo Avaliador:** {cargo_eq}\n"
                f"📋 **Canal de Logs:** {logs_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Edite pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosInfluencerModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerInfluencerModal(self.cog, self.guild, self))

    @ui.button(label="Definir Contato", emoji="👤", style=discord.ButtonStyle.secondary, row=0)
    async def btn_contato(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Escolha o membro responsável exibido no rodapé (`Para mais informações, contate @...`):",
            view=ContatoInfluencerView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Cargos & Logs", emoji="🏷️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_cargos(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Configure os cargos e canais de candidaturas Influencer:",
            view=CargosCanaisInfluencerView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Botão Candidatura (ON/OFF)", emoji="🔘", style=discord.ButtonStyle.secondary, row=1)
    async def btn_toggle_botao(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["mostrar_botao"] = not bool(cfg.get("mostrar_botao", False))
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Pré-visualizar", emoji="👁️", style=discord.ButtonStyle.secondary, row=1)
    async def btn_preview(self, interaction: discord.Interaction, button: ui.Button):
        layout, arquivo = self.cog._construir_painel_e_arquivo(self.guild)
        kwargs: dict = {"view": layout, "ephemeral": True}
        if arquivo:
            kwargs["file"] = arquivo
        await interaction.response.send_message(**kwargs)

    @ui.button(label="Atualizar", emoji="🔄", style=discord.ButtonStyle.secondary, row=2)
    async def btn_refresh(self, interaction: discord.Interaction, button: ui.Button):
        await self.atualizar_resposta(interaction)

    @ui.button(label="Publicar Painel Aqui", emoji="📨", style=discord.ButtonStyle.success, row=2)
    async def btn_publicar(self, interaction: discord.Interaction, button: ui.Button):
        await self.cog._enviar_painel(interaction, interaction.channel)

    @ui.button(label="Restaurar Padrões", emoji="♻️", style=discord.ButtonStyle.danger, row=2)
    async def btn_reset(self, interaction: discord.Interaction, button: ui.Button):
        atual = self.cog._obter_config_guild(self.guild)
        novo = _default_config(self.guild.name)
        for chave in ("contato_user_id", "categoria_id", "canal_logs_id", "cargo_equipe_id", "cargo_influencer_id"):
            novo[chave] = atual.get(chave)
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal Seja Influencer
# ---------------------------------------------------------------------------


class Influencer(commands.Cog):
    """Cog responsável pelo painel Seja Influencer (Components V2)."""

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
    ) -> tuple[InfluencerPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild)
        media_src, arquivo = resolver_banner_midia(cfg, BANNERS_DIR)
        return InfluencerPainelLayout(guild.name, cfg, media_src=media_src), arquivo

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
            f"✅ Painel **Seja Influencer** publicado em {canal_destino.mention}!",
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

    async def _criar_canal_candidatura(
        self,
        interaction: discord.Interaction,
        plataforma: str,
        link_perfil: str,
        seguidores: str,
        frequencia: str,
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
                if ch.topic and f"INFL_ID:{user.id}|" in ch.topic
            ),
            None,
        )
        if existente:
            await interaction.followup.send(
                f"⚠️ Você já possui uma solicitação Influencer aberta em {existente.mention}!",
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
            categoria = discord.utils.get(guild.categories, name="👑・INFLUENCERS")
        if not categoria:
            try:
                categoria = await guild.create_category(name="👑・INFLUENCERS")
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
        canal_nome = f"influencer-{numero:04d}-{nome_limpo}"[:95]

        try:
            canal = await guild.create_text_channel(
                name=canal_nome,
                category=categoria,
                overwrites=overwrites,
                topic=f"Influencer #{numero:04d} | {user.name} | INFL_ID:{user.id}|",
                reason=f"Candidatura Influencer #{numero:04d} de {user.name}",
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Não foi possível criar o canal: `{e}`",
                ephemeral=True,
            )
            return

        layout = InfluencerInternaLayout(
            numero=numero,
            candidato=user,
            plataforma=plataforma,
            link_perfil=link_perfil,
            seguidores=seguidores,
            frequencia=frequencia,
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
                "avaliador_id": None,
                "plataforma": plataforma,
                "aberto_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
            }
            self._salvar_estado()

        await interaction.followup.send(
            f"✅ Sua solicitação **#{numero:04d}** foi aberta em {canal.mention}!",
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
        avaliador_id = info.get("avaliador_id") or interaction.user.id
        numero = int(info.get("numero") or 0)
        plataforma = info.get("plataforma") or "Não informada"

        membro = guild.get_member(autor_id) if autor_id else None
        cargo_extra_msg = ""

        if acao == "aprovar" and membro:
            cargo_inf_id = cfg.get("cargo_influencer_id")
            if cargo_inf_id:
                role_inf = guild.get_role(cargo_inf_id)
                if role_inf:
                    try:
                        await membro.add_roles(
                            role_inf,
                            reason=f"Aprovado como Influencer #{numero:04d} por {interaction.user.name}",
                        )
                        cargo_extra_msg = f" Cargo {role_inf.mention} entregue!"
                    except discord.Forbidden:
                        cargo_extra_msg = " ⚠️ Sem permissão para entregar o cargo Influencer (verifique a hierarquia)."

        if membro and acao in ("aprovar", "recusar"):
            titulo_dm = (
                f"👑 Parabéns! Sua parceria como **Influencer** em **{guild.name}** foi **APROVADA**!"
                if acao == "aprovar"
                else f"❌ Sua candidatura para **Influencer** em **{guild.name}** não foi aprovada desta vez."
            )
            try:
                await membro.send(f"{titulo_dm}\n**Observação:** {observacao}")
            except discord.HTTPException:
                pass

        transcript = await gerar_transcript_txt(canal, guild.name, "CANDIDATURA INFLUENCER")
        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                titulos_log = {
                    "aprovar": f"✅ Influencer #{numero:04d} Aprovado",
                    "recusar": f"❌ Influencer #{numero:04d} Recusado",
                    "fechar": f"🔒 Influencer #{numero:04d} Fechado",
                }
                cores_log = {"aprovar": Cores.SUCESSO, "recusar": Cores.ERRO, "fechar": Cores.INFO}
                embed_log = discord.Embed(
                    title=titulos_log.get(acao, f"👑 Influencer #{numero:04d}"),
                    color=cores_log.get(acao, Cores.PADRAO),
                    timestamp=discord.utils.utcnow(),
                )
                embed_log.add_field(
                    name="Criador(a)",
                    value=f"<@{autor_id}> (`{autor_id}`)" if autor_id else "Desconhecido",
                    inline=True,
                )
                embed_log.add_field(name="Avaliador", value=f"<@{avaliador_id}>", inline=True)
                embed_log.add_field(name="Plataforma", value=plataforma[:120], inline=True)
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
                "Seja Influencer",
                f"{acao.title()} #{numero:04d}",
                f"Criador(a): <@{autor_id}> • Plataforma: {plataforma[:60]}",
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
            "recusar": f"❌ Candidatura **RECUSADA** por {interaction.user.mention}.\n**Motivo:** {observacao}",
            "fechar": f"🔒 Atendimento fechado por {interaction.user.mention}.\n**Obs:** {observacao}",
        }
        await canal.send(f"{avisos.get(acao, '')}\n🔒 Canal será excluído em **5 segundos**...")
        await asyncio.sleep(5)
        try:
            await canal.delete(reason=f"Influencer ({acao}) por {interaction.user.name}")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")

        if custom_id == "infl_abrir_btn":
            if not interaction.guild:
                return
            existente = next(
                (
                    ch for ch in interaction.guild.text_channels
                    if ch.topic and f"INFL_ID:{interaction.user.id}|" in ch.topic
                ),
                None,
            )
            if existente:
                await responder_interacao(
                    interaction,
                    f"⚠️ Você já possui uma solicitação Influencer aberta em {existente.mention}!",
                    ephemeral=True,
                )
                return

            await interaction.response.send_modal(AbrirInfluencerModal(self))
            return

        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return

        canal = interaction.channel
        if custom_id not in (
            "infl_ticket_claim",
            "infl_ticket_aprovar",
            "infl_ticket_recusar",
            "infl_ticket_transcript",
            "infl_ticket_close",
        ):
            return

        info = self.estado["tickets"].get(str(canal.id), {})
        autor_id = info.get("autor_id") or _extrair_autor_topico(getattr(canal, "topic", ""))
        eh_staff = self._eh_avaliador(interaction.user, interaction.guild)

        if custom_id == "infl_ticket_claim":
            if not eh_staff:
                await responder_interacao(
                    interaction,
                    "❌ Apenas membros da equipe podem assumir esta análise.",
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
                        elif isinstance(item, ui.Button) and item.custom_id == "infl_ticket_claim":
                            item.label = f"Assumido ({interaction.user.display_name[:15]})"
                            item.disabled = True
                    await interaction.response.edit_message(view=view)
                except Exception:
                    await responder_interacao(
                        interaction,
                        f"🙋 Análise assumida por {interaction.user.mention}.",
                        ephemeral=True,
                    )
            await canal.send(f"🙋 {interaction.user.mention} assumiu a análise desta candidatura!")
            return

        if custom_id == "infl_ticket_transcript":
            if not (eh_staff or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            arquivo = await gerar_transcript_txt(canal, interaction.guild.name, "CANDIDATURA INFLUENCER")
            await interaction.followup.send("📝 Transcript gerado:", file=arquivo, ephemeral=True)
            return

        if custom_id in ("infl_ticket_aprovar", "infl_ticket_recusar"):
            if not eh_staff:
                await responder_interacao(
                    interaction,
                    "❌ Apenas a equipe avaliadora pode aprovar ou recusar.",
                    ephemeral=True,
                )
                return
            acao = "aprovar" if custom_id == "infl_ticket_aprovar" else "recusar"
            await interaction.response.send_modal(DecisaoInfluencerModal(self, canal, acao))
            return

        if custom_id == "infl_ticket_close":
            if not (eh_staff or interaction.user.id == autor_id):
                await responder_interacao(interaction, "❌ Sem permissão.", ephemeral=True)
                return
            await interaction.response.send_modal(DecisaoInfluencerModal(self, canal, "fechar"))

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="influencer_configurar",
        description="Configura o painel Seja Influencer, requisitos, benefícios, banner e contato.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        contato="Membro mencionado no rodapé ('Para mais informações, contate @...')",
        cargo_influencer="Cargo entregue ao aprovar (se ativar o botão de candidatura)",
        cargo_equipe="Cargo responsável por analisar candidaturas Influencer",
        canal_logs="Canal de logs e transcripts das candidaturas",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def influencer_configurar(
        self,
        interaction: discord.Interaction,
        contato: Optional[discord.Member] = None,
        cargo_influencer: Optional[discord.Role] = None,
        cargo_equipe: Optional[discord.Role] = None,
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

        if contato is not None:
            cfg["contato_user_id"] = contato.id
        if cargo_influencer is not None:
            cfg["cargo_influencer_id"] = cargo_influencer.id
        if cargo_equipe is not None:
            cfg["cargo_equipe_id"] = cargo_equipe.id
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
            nome_arq = f"infl_banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigInfluencerView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="influencer_painel",
        description="Envia o painel visual Seja Influencer (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel Seja Influencer será enviado")
    async def influencer_painel(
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
    await bot.add_cog(Influencer(bot))
