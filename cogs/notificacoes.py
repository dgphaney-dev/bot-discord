"""
Sistema de Cargo de Notificações com Painel Components V2.
Permite configurar textos, banner, botão, rodapé, cor e o cargo entregue/removido
com 1 clique pelos membros no botão 'Ativar notificações'.
"""

import asyncio
import copy
import re
from pathlib import Path
from typing import Optional

import discord
from discord import app_commands, ui
from discord.ext import commands

from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao
from utils.v2_helpers import (
    COR_PADRAO_V2,
    carregar_json_seguro,
    cor_from_hex,
    resolver_banner_midia,
    salvar_json_seguro,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BANNERS_DIR = DATA_DIR / "notificacoes_banners"
ARQUIVO_CONFIG = DATA_DIR / "notificacoes_config.json"


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo": f"🔔 | {guild_name} - Notificações",
        "descricao": (
            "Quer ficar por dentro das nossas novidades?\n"
            "Evite menções excessivas e fique ligado!\n\n"
            "**Como ser notificado?**\n\n"
            "Clique no botão abaixo e fique esperto para novas marcações."
        ),
        "texto_botao": "Ativar notificações",
        "rodape": f"Todos os direitos reservados. © {guild_name}",
        "cor": COR_PADRAO_V2,
        "banner_url": "",
        "banner_arquivo": "",
        "cargo_id": None,
        "canal_logs_id": None,
    }


# ---------------------------------------------------------------------------
# Layout Components V2 do Painel de Notificações
# ---------------------------------------------------------------------------


class NotificacoesPainelLayout(ui.LayoutView):
    """Painel visual de Notificações idêntico ao layout Components V2."""

    def __init__(self, guild_name: str, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        cor = cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or f"🔔 | {guild_name} - Notificações").strip()
        descricao = (cfg.get("descricao") or _default_config(guild_name)["descricao"]).strip()
        texto_btn = (cfg.get("texto_botao") or "Ativar notificações").strip()[:80]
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
                    custom_id="notif_toggle_btn",
                )
            )
        )

        if rodape:
            itens_container.append(ui.TextDisplay(f"-# {rodape}"[:500]))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


# ---------------------------------------------------------------------------
# Modais & Sub-Views do Configurador Admin
# ---------------------------------------------------------------------------


class ConfigTextosNotifModal(ui.Modal, title="✏️ Textos e Cor — Notificações"):
    """Modal para editar título, mensagem, botão, rodapé e cor do painel."""

    def __init__(self, cog: "Notificacoes", guild: discord.Guild, parent_view: "PainelConfigNotifView"):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = cog._obter_config_guild(guild)

        self.titulo = ui.TextInput(
            label="Título do Painel",
            default=(cfg.get("titulo") or f"🔔 | {guild.name} - Notificações")[:80],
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
            label="Texto do botão de notificação",
            default=(cfg.get("texto_botao") or "Ativar notificações")[:50],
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
            default=(cfg.get("cor") or COR_PADRAO_V2)[:7],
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
        cfg["texto_botao"] = self.texto_botao.value.strip() or "Ativar notificações"
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_V2

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerNotifModal(ui.Modal, title="🖼️ Banner — Notificações"):
    """Modal para informar link HTTPS do banner ou remover."""

    def __init__(self, cog: "Notificacoes", guild: discord.Guild, parent_view: "PainelConfigNotifView"):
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


class CargoLogsNotifView(ui.View):
    """Seletores nativos de Cargo de Notificações e Canal de Logs."""

    def __init__(self, cog: "Notificacoes", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_cargo = ui.RoleSelect(
            placeholder="🔔 Selecione o cargo de Notificações",
            min_values=0,
            max_values=1,
        )
        sel_cargo.callback = self._set_cargo
        self.add_item(sel_cargo)

        sel_logs = ui.ChannelSelect(
            placeholder="📋 Canal de logs (opcional, registra ativações/saídas)",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_logs.callback = self._set_logs
        self.add_item(sel_logs)

    async def _set_cargo(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🔔 Cargo de notificações definido para: {f'<@&{vals[0]}>' if vals else 'Desativado'}",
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


class PainelConfigNotifView(ui.View):
    """Dashboard administrativo interativo para configurar Notificações."""

    def __init__(self, cog: "Notificacoes", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/notificacoes_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        cargo_id = cfg.get("cargo_id")
        role_obj = self.guild.get_role(cargo_id) if cargo_id else None
        cargo_txt = (
            f"{role_obj.mention} (`{len(role_obj.members)} membro(s) com o cargo`)"
            if role_obj
            else "`⚠️ Não configurado (selecione ou crie automaticamente abaixo)`"
        )
        logs_txt = f"<#{cfg['canal_logs_id']}>" if cfg.get("canal_logs_id") else "`Desativado`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )

        embed = discord.Embed(
            title="🔔  CONFIGURADOR — NOTIFICAÇÕES",
            description=(
                f"**Título:** **{cfg.get('titulo')}**\n"
                f"**Botão:** `{cfg.get('texto_botao', 'Ativar notificações')}` • **Cor:** `#{cfg.get('cor', COR_PADRAO_V2)}`\n"
                f"**Banner:** {banner_txt}\n"
                f"**Rodapé:** `{cfg.get('rodape') or 'Nenhum'}`"
            ),
            color=cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🔗 Cargo & Logs",
            value=(
                f"🔔 **Cargo de Notificações:** {cargo_txt}\n"
                f"📋 **Canal de Logs:** {logs_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Configure pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosNotifModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerNotifModal(self.cog, self.guild, self))

    @ui.button(label="Cargo & Logs", emoji="🏷️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_cargo(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Selecione o cargo de notificações e (opcionalmente) o canal de logs:",
            view=CargoLogsNotifView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Criar Cargo @Notificações", emoji="✨", style=discord.ButtonStyle.secondary, row=1)
    async def btn_criar_cargo(self, interaction: discord.Interaction, button: ui.Button):
        if not self.guild.me.guild_permissions.manage_roles:
            await responder_interacao(
                interaction,
                "❌ Não tenho permissão de **Gerenciar Cargos** para criar o cargo automaticamente.",
                ephemeral=True,
            )
            return

        existente = discord.utils.find(
            lambda r: r.name.lower() in ("notificações", "notificacoes", "🔔 notificações"),
            self.guild.roles,
        )
        if not existente:
            try:
                existente = await self.guild.create_role(
                    name="Notificações",
                    colour=cor_from_hex(self.cog._obter_config_guild(self.guild).get("cor")),
                    mentionable=False,
                    reason="Cargo de notificações criado via /notificacoes_configurar",
                )
            except discord.HTTPException as e:
                await responder_interacao(
                    interaction,
                    f"❌ Não foi possível criar o cargo: `{e}`",
                    ephemeral=True,
                )
                return

        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_id"] = existente.id
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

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
        novo["cargo_id"] = atual.get("cargo_id")
        novo["canal_logs_id"] = atual.get("canal_logs_id")
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal Notificações
# ---------------------------------------------------------------------------


class Notificacoes(commands.Cog):
    """Cog responsável pelo painel e cargo de Notificações (Components V2)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = carregar_json_seguro(ARQUIVO_CONFIG)

    def _salvar_config(self) -> None:
        salvar_json_seguro(ARQUIVO_CONFIG, self.config)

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
    ) -> tuple[NotificacoesPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild)
        media_src, arquivo = resolver_banner_midia(cfg, BANNERS_DIR)
        return NotificacoesPainelLayout(guild.name, cfg, media_src=media_src), arquivo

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
                f"❌ Erro ao enviar painel de notificações (`{e.status}`). Verifique a URL do banner.",
                ephemeral=True,
            )
            return

        await responder_interacao(
            interaction,
            f"✅ Painel de **Notificações** publicado em {canal_destino.mention}!",
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        if data.get("custom_id") != "notif_toggle_btn":
            return

        guild = interaction.guild
        membro = interaction.user
        if not guild or not isinstance(membro, discord.Member):
            return

        cfg = self._obter_config_guild(guild)
        cargo_id = cfg.get("cargo_id")
        role = guild.get_role(cargo_id) if cargo_id else None

        if not role:
            await responder_interacao(
                interaction,
                "⚠️ O cargo de notificações ainda não foi configurado. Um administrador deve defini-lo em `/notificacoes_configurar`.",
                ephemeral=True,
            )
            return

        ja_tem = role in membro.roles
        try:
            if ja_tem:
                await membro.remove_roles(role, reason="Desativou notificações no painel")
                msg = f"🔕 Notificações **desativadas**! O cargo {role.mention} foi removido."
            else:
                await membro.add_roles(role, reason="Ativou notificações no painel")
                msg = f"🔔 Notificações **ativadas**! Você recebeu o cargo {role.mention}."
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                f"❌ Não consegui alterar o cargo {role.mention}. Peça para um admin deixar o cargo do bot acima dele.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await responder_interacao(
                interaction,
                f"❌ Erro ao atualizar cargo (`{e.status}`). Tente novamente.",
                ephemeral=True,
            )
            return

        await responder_interacao(interaction, msg, ephemeral=True)

        logs_id = cfg.get("canal_logs_id")
        if logs_id:
            canal_logs = guild.get_channel(logs_id)
            if isinstance(canal_logs, discord.TextChannel):
                embed_log = discord.Embed(
                    title="🔕 Notificações Desativadas" if ja_tem else "🔔 Notificações Ativadas",
                    description=f"{membro.mention} (`{membro.id}`) {'removeu' if ja_tem else 'pegou'} o cargo {role.mention}.",
                    color=Cores.AVISO if ja_tem else Cores.SUCESSO,
                    timestamp=discord.utils.utcnow(),
                )
                try:
                    await canal_logs.send(embed=embed_log)
                except discord.HTTPException:
                    pass

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="notificacoes_configurar",
        description="Configura o painel de Notificações, textos, banner, cargo e logs.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        cargo="Cargo entregue/removido quando o membro clicar no botão",
        canal_logs="Canal opcional para registrar ativações de notificações",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def notificacoes_configurar(
        self,
        interaction: discord.Interaction,
        cargo: Optional[discord.Role] = None,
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

        if cargo is not None:
            cfg["cargo_id"] = cargo.id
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
            nome_arq = f"notif_banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigNotifView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="notificacoes_painel",
        description="Envia o painel visual de Notificações (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel de notificações será enviado")
    async def notificacoes_painel(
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
    await bot.add_cog(Notificacoes(bot))
