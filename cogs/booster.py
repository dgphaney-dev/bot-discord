"""
Sistema Seja Booster com Painel Components V2.
Exibe banner, vantagens configuráveis, botão opcional de resgate/cargo próprio,
além de agradecimento automático e entrega/remoção de cargo extra ao impulsionar.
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
BANNERS_DIR = DATA_DIR / "booster_banners"
ARQUIVO_CONFIG = DATA_DIR / "booster_config.json"
ARQUIVO_ESTADO = DATA_DIR / "booster_estado.json"


def _default_config(guild_name: str = "Servidor") -> dict:
    return {
        "titulo": "💎 | Seja Booster",
        "vantagens": (
            "0️⃣1️⃣ Cargo destacado no servidor para Boosters;\n"
            "0️⃣2️⃣ Enviar imagens e anexos no chat geral;\n"
            "0️⃣3️⃣ Permissão para entrar em calls e canais exclusivos;\n"
            "0️⃣4️⃣ Cargos adicionais e benefícios especiais."
        ),
        "rodape": f"Todos os direitos reservados. © {guild_name}",
        "cor": COR_PADRAO_V2,
        "banner_url": "",
        "banner_arquivo": "",
        "mostrar_botao": False,
        "texto_botao": "Resgatar Benefícios Booster",
        "cargo_personalizado_ativo": False,
        "canal_aviso_id": None,
        "cargo_bonus_id": None,
    }


def _usuario_eh_booster(membro: discord.Member) -> bool:
    if membro.premium_since is not None:
        return True
    sub_role = membro.guild.premium_subscriber_role
    return bool(sub_role and sub_role in membro.roles)


# ---------------------------------------------------------------------------
# Layouts Components V2 (Painel Seja Booster e Card de Agradecimento)
# ---------------------------------------------------------------------------


class BoosterPainelLayout(ui.LayoutView):
    """Painel visual Seja Booster no estilo Components V2 (banner acima de Vantagens)."""

    def __init__(self, guild_name: str, cfg: dict, media_src: Optional[str] = None):
        super().__init__(timeout=None)

        padrao = _default_config(guild_name)
        cor = cor_from_hex(cfg.get("cor"))
        titulo = (cfg.get("titulo") or padrao["titulo"]).strip()
        vantagens = (cfg.get("vantagens") or padrao["vantagens"]).strip()
        rodape = (cfg.get("rodape") or "").strip()

        itens_container: list[ui.Item] = [
            ui.TextDisplay(f"## {titulo}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
        ]

        if media_src:
            itens_container.append(
                ui.MediaGallery(discord.MediaGalleryItem(media=media_src))
            )

        itens_container.append(
            ui.TextDisplay(f"### 💠 Vantagens\n{vantagens}"[:3500])
        )

        if cfg.get("mostrar_botao"):
            texto_btn = (cfg.get("texto_botao") or "Resgatar Benefícios Booster").strip()[:80]
            itens_container.append(
                ui.ActionRow(
                    ui.Button(
                        label=texto_btn,
                        emoji="💎",
                        style=discord.ButtonStyle.secondary,
                        custom_id="booster_resgatar_btn",
                    )
                )
            )

        if rodape:
            itens_container.append(ui.TextDisplay(f"-# {rodape}"[:500]))

        self.add_item(ui.Container(*itens_container, accent_colour=cor))


class BoostAgradecimentoLayout(ui.LayoutView):
    """Card enviado automaticamente quando alguém impulsiona o servidor."""

    def __init__(self, membro: discord.Member, guild: discord.Guild, cor_hex: str = COR_PADRAO_V2):
        super().__init__(timeout=None)
        qtd = guild.premium_subscription_count or 1
        nivel = guild.premium_tier

        corpo = (
            f"🚀 Muito obrigado, {membro.mention}, por impulsionar **{guild.name}**!\n\n"
            f"💎 **Impulsos ativos do servidor:** `{qtd}` (Nível `{nivel}`)\n"
            "-# Confira todas as suas vantagens exclusivas no canal de Boosters."
        )

        container = ui.Container(
            ui.TextDisplay("### 💎 Novo Server Boost!"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(corpo),
            accent_colour=cor_from_hex(cor_hex),
        )
        self.add_item(container)


# ---------------------------------------------------------------------------
# Modais e Sub-Views (Personalizar Cargo Booster + Configurador Admin)
# ---------------------------------------------------------------------------


class PersonalizarCargoBoosterModal(ui.Modal, title="🎨 Seu Cargo Personalizado Booster"):
    """Permite ao Booster criar ou atualizar o próprio cargo exclusivo."""

    def __init__(self, cog: "Booster", role_atual: Optional[discord.Role]):
        super().__init__()
        self.cog = cog

        cor_atual = f"{role_atual.colour.value:06X}" if (role_atual and role_atual.colour.value) else COR_PADRAO_V2
        self.nome = ui.TextInput(
            label="Nome do seu cargo",
            placeholder="Ex: ★ Booster VIP",
            default=(role_atual.name if role_atual else "")[:50],
            max_length=50,
            required=True,
        )
        self.cor = ui.TextInput(
            label="Cor Hex do cargo (ex: FF00D4)",
            placeholder="Ex: FF00D4 ou 00E5FF",
            default=cor_atual,
            max_length=7,
            required=True,
        )
        self.add_item(self.nome)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog._aplicar_cargo_personalizado(
            interaction,
            nome=self.nome.value.strip(),
            cor_hex=self.cor.value.strip(),
        )


class ConfigTextosBoosterModal(ui.Modal, title="✏️ Textos e Cor — Seja Booster"):
    """Modal para editar título, vantagens, texto do botão, rodapé e cor."""

    def __init__(self, cog: "Booster", guild: discord.Guild, parent_view: "PainelConfigBoosterView"):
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
        self.vantagens = ui.TextInput(
            label="Lista de Vantagens (aceita <@&id>/<#id>)",
            style=discord.TextStyle.paragraph,
            default=(cfg.get("vantagens") or padrao["vantagens"])[:1500],
            max_length=1500,
            required=True,
        )
        self.texto_botao = ui.TextInput(
            label="Texto do botão (se botão estiver ativo)",
            default=(cfg.get("texto_botao") or "Resgatar Benefícios Booster")[:50],
            max_length=50,
            required=True,
        )
        self.rodape = ui.TextInput(
            label="Rodapé do painel (opcional)",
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
        self.add_item(self.vantagens)
        self.add_item(self.texto_botao)
        self.add_item(self.rodape)
        self.add_item(self.cor)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["titulo"] = self.titulo.value.strip()
        cfg["vantagens"] = self.vantagens.value.strip()
        cfg["texto_botao"] = self.texto_botao.value.strip() or "Resgatar Benefícios Booster"
        cfg["rodape"] = (self.rodape.value or "").strip()
        cfg["cor"] = re.sub(r"[^0-9A-Fa-f]", "", self.cor.value) or COR_PADRAO_V2

        self.cog._salvar_config()
        await self.parent_view.atualizar_resposta(interaction)


class ConfigBannerBoosterModal(ui.Modal, title="🖼️ Banner — Seja Booster"):
    """Modal para informar link HTTPS do banner ou remover."""

    def __init__(self, cog: "Booster", guild: discord.Guild, parent_view: "PainelConfigBoosterView"):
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


class CanalCargoBoosterView(ui.View):
    """Seletores nativos de Canal de Avisos de Boost e Cargo Extra."""

    def __init__(self, cog: "Booster", guild: discord.Guild):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild

        sel_canal = ui.ChannelSelect(
            placeholder="📢 Canal de agradecimento quando alguém der Boost",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=1,
        )
        sel_canal.callback = self._set_canal
        self.add_item(sel_canal)

        sel_cargo = ui.RoleSelect(
            placeholder="🎁 Cargo adicional entregue automaticamente aos Boosters",
            min_values=0,
            max_values=1,
        )
        sel_cargo.callback = self._set_cargo
        self.add_item(sel_cargo)

    async def _set_canal(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["canal_aviso_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"📢 Canal de agradecimento definido para: {f'<#{vals[0]}>' if vals else 'Desativado'}",
            ephemeral=True,
        )

    async def _set_cargo(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values", [])
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["cargo_bonus_id"] = int(vals[0]) if vals else None
        self.cog._salvar_config()
        await responder_interacao(
            interaction,
            f"🎁 Cargo extra para Boosters definido para: {f'<@&{vals[0]}>' if vals else 'Nenhum'}",
            ephemeral=True,
        )


class PainelConfigBoosterView(ui.View):
    """Dashboard administrativo interativo para configurar Seja Booster."""

    def __init__(self, cog: "Booster", guild: discord.Guild, autor_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.autor_id = autor_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await responder_interacao(
                interaction,
                "❌ Apenas quem abriu este painel pode modificá-lo. Use `/booster_configurar`.",
                ephemeral=True,
            )
            return False
        return True

    def gerar_embed(self) -> discord.Embed:
        cfg = self.cog._obter_config_guild(self.guild)
        aviso_txt = f"<#{cfg['canal_aviso_id']}>" if cfg.get("canal_aviso_id") else "`Desativado`"
        cargo_txt = f"<@&{cfg['cargo_bonus_id']}>" if cfg.get("cargo_bonus_id") else "`Nenhum`"
        banner_txt = "Arquivo local" if cfg.get("banner_arquivo") else (
            f"[Link ativo]({cfg['banner_url']})" if cfg.get("banner_url") else "`Sem banner`"
        )
        btn_txt = "✅ Ativado" if cfg.get("mostrar_botao") else "🔕 Desativado (igual à imagem)"
        custom_txt = "✅ Permitido" if cfg.get("cargo_personalizado_ativo") else "❌ Desativado"

        boosts = self.guild.premium_subscription_count or 0
        boosters = len(self.guild.premium_subscribers)

        embed = discord.Embed(
            title="💎  CONFIGURADOR — SEJA BOOSTER",
            description=(
                f"**Título:** **{cfg.get('titulo')}**\n"
                f"**Cor da Borda:** `#{cfg.get('cor', COR_PADRAO_V2)}` • **Banner:** {banner_txt}\n"
                f"**Status do Servidor:** `{boosts}` impulso(s) • `{boosters}` booster(s)\n"
                f"**Rodapé:** `{cfg.get('rodape') or 'Nenhum'}`"
            ),
            color=cor_from_hex(cfg.get("cor")),
        )
        embed.add_field(
            name="🎁 Automação & Perks",
            value=(
                f"📢 **Avisos de Novo Boost:** {aviso_txt}\n"
                f"🏷️ **Cargo Extra Automático:** {cargo_txt}\n"
                f"🔘 **Botão Resgatar no Painel:** {btn_txt}\n"
                f"🎨 **Cargo Personalizado Booster:** {custom_txt}"
            ),
            inline=False,
        )
        embed.set_footer(text="Configure pelos botões abaixo e clique em Publicar Painel Aqui.")
        return embed

    async def atualizar_resposta(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(embed=self.gerar_embed(), view=self)

    @ui.button(label="Textos & Cor", emoji="✏️", style=discord.ButtonStyle.primary, row=0)
    async def btn_textos(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigTextosBoosterModal(self.cog, self.guild, self))

    @ui.button(label="Banner (URL)", emoji="🖼️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_banner(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ConfigBannerBoosterModal(self.cog, self.guild, self))

    @ui.button(label="Avisos & Cargo Extra", emoji="🏷️", style=discord.ButtonStyle.secondary, row=0)
    async def btn_canal_cargo(self, interaction: discord.Interaction, button: ui.Button):
        await responder_interacao(
            interaction,
            content="Defina o canal de agradecimento de boost e o cargo adicional automático:",
            view=CanalCargoBoosterView(self.cog, self.guild),
            ephemeral=True,
        )

    @ui.button(label="Botão Painel (ON/OFF)", emoji="🔘", style=discord.ButtonStyle.secondary, row=1)
    async def btn_toggle_btn(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        cfg["mostrar_botao"] = not bool(cfg.get("mostrar_botao", False))
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)

    @ui.button(label="Cargo Custom (ON/OFF)", emoji="🎨", style=discord.ButtonStyle.secondary, row=1)
    async def btn_toggle_custom(self, interaction: discord.Interaction, button: ui.Button):
        cfg = self.cog._obter_config_guild(self.guild)
        novo = not bool(cfg.get("cargo_personalizado_ativo", False))
        cfg["cargo_personalizado_ativo"] = novo
        if novo:
            cfg["mostrar_botao"] = True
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
        novo["canal_aviso_id"] = atual.get("canal_aviso_id")
        novo["cargo_bonus_id"] = atual.get("cargo_bonus_id")
        self.cog.config[str(self.guild.id)] = novo
        self.cog._salvar_config()
        await self.atualizar_resposta(interaction)


# ---------------------------------------------------------------------------
# Cog Principal Seja Booster
# ---------------------------------------------------------------------------


class Booster(commands.Cog):
    """Cog responsável pelo painel Seja Booster e vantagens automáticas."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = carregar_json_seguro(ARQUIVO_CONFIG)
        self.estado: dict = carregar_json_seguro(ARQUIVO_ESTADO, {"cargos_pessoais": {}})
        self.estado.setdefault("cargos_pessoais", {})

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
    ) -> tuple[BoosterPainelLayout, Optional[discord.File]]:
        cfg = self._obter_config_guild(guild)
        media_src, arquivo = resolver_banner_midia(cfg, BANNERS_DIR)
        return BoosterPainelLayout(guild.name, cfg, media_src=media_src), arquivo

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
            f"✅ Painel **Seja Booster** publicado em {canal_destino.mention}!",
            ephemeral=True,
        )

    async def _aplicar_cargo_personalizado(
        self,
        interaction: discord.Interaction,
        nome: str,
        cor_hex: str,
    ) -> None:
        guild = interaction.guild
        membro = interaction.user
        if not guild or not isinstance(membro, discord.Member):
            return

        if not _usuario_eh_booster(membro):
            await responder_interacao(
                interaction,
                "💎 Apenas membros que estão impulsionando o servidor podem ter cargo personalizado!",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        cfg = self._obter_config_guild(guild)
        cor = cor_from_hex(cor_hex)
        chave = f"{guild.id}:{membro.id}"
        role_id = self.estado["cargos_pessoais"].get(chave)
        role = guild.get_role(role_id) if role_id else None

        try:
            if role:
                await role.edit(name=nome, colour=cor, reason=f"Cargo Booster atualizado por {membro.name}")
            else:
                role = await guild.create_role(
                    name=nome,
                    colour=cor,
                    reason=f"Cargo personalizado Booster criado por {membro.name}",
                )
                async with self._lock:
                    self.estado["cargos_pessoais"][chave] = role.id
                    self._salvar_estado()

            if role not in membro.roles:
                await membro.add_roles(role, reason="Cargo personalizado Booster")

            cargo_bonus_id = cfg.get("cargo_bonus_id")
            if cargo_bonus_id:
                bonus = guild.get_role(cargo_bonus_id)
                if bonus and bonus not in membro.roles:
                    await membro.add_roles(bonus, reason="Cargo bônus Booster")

            await responder_interacao(
                interaction,
                f"💎 Cargo personalizado {role.mention} configurado com sucesso!",
                ephemeral=True,
            )
        except discord.Forbidden:
            await responder_interacao(
                interaction,
                "❌ Não tenho permissão para gerenciar cargos acima do meu cargo atual.",
                ephemeral=True,
            )
        except discord.HTTPException as e:
            await responder_interacao(
                interaction,
                f"❌ Não foi possível salvar o cargo (`{e.status}`).",
                ephemeral=True,
            )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        """Detecta início/fim de Server Boost para entregar cargo extra e agradecer."""
        if before.premium_since is None and after.premium_since is not None:
            cfg = self._obter_config_guild(after.guild)
            cargo_bonus_id = cfg.get("cargo_bonus_id")
            if cargo_bonus_id:
                role = after.guild.get_role(cargo_bonus_id)
                if role and role not in after.roles:
                    try:
                        await after.add_roles(role, reason="Iniciou Server Boost")
                    except discord.HTTPException:
                        pass

            canal_id = cfg.get("canal_aviso_id")
            if canal_id:
                canal = after.guild.get_channel(canal_id)
                if isinstance(canal, discord.TextChannel):
                    try:
                        await canal.send(
                            view=BoostAgradecimentoLayout(after, after.guild, cfg.get("cor", COR_PADRAO_V2)),
                            allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
                        )
                    except discord.HTTPException:
                        pass

        elif before.premium_since is not None and after.premium_since is None:
            cfg = self._obter_config_guild(after.guild)
            cargo_bonus_id = cfg.get("cargo_bonus_id")
            if cargo_bonus_id:
                role = after.guild.get_role(cargo_bonus_id)
                if role and role in after.roles:
                    try:
                        await after.remove_roles(role, reason="Encerrou Server Boost")
                    except discord.HTTPException:
                        pass

            chave = f"{after.guild.id}:{after.id}"
            personal_id = self.estado.get("cargos_pessoais", {}).pop(chave, None)
            if personal_id:
                self._salvar_estado()
                personal_role = after.guild.get_role(personal_id)
                if personal_role:
                    try:
                        await personal_role.delete(reason="Membro deixou de impulsionar o servidor")
                    except discord.HTTPException:
                        pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return
        if (interaction.data or {}).get("custom_id") != "booster_resgatar_btn":
            return

        guild = interaction.guild
        membro = interaction.user
        if not guild or not isinstance(membro, discord.Member):
            return

        if not _usuario_eh_booster(membro):
            await responder_interacao(
                interaction,
                "💎 Esse benefício é exclusivo para membros que estão impulsionando o servidor!",
                ephemeral=True,
            )
            return

        cfg = self._obter_config_guild(guild)

        if cfg.get("cargo_personalizado_ativo"):
            chave = f"{guild.id}:{membro.id}"
            role_id = self.estado.get("cargos_pessoais", {}).get(chave)
            role_atual = guild.get_role(role_id) if role_id else None
            await interaction.response.send_modal(PersonalizarCargoBoosterModal(self, role_atual))
            return

        cargo_bonus_id = cfg.get("cargo_bonus_id")
        if cargo_bonus_id:
            role = guild.get_role(cargo_bonus_id)
            if role:
                if role in membro.roles:
                    await responder_interacao(
                        interaction,
                        f"💎 Você já possui seu cargo bônus {role.mention} ativo! Obrigado pelo Boost!",
                        ephemeral=True,
                    )
                    return
                try:
                    await membro.add_roles(role, reason="Resgatou cargo bônus Booster pelo painel")
                    await responder_interacao(
                        interaction,
                        f"💎 Benefício resgatado! Você recebeu o cargo {role.mention}.",
                        ephemeral=True,
                    )
                except discord.Forbidden:
                    await responder_interacao(
                        interaction,
                        f"❌ Sem permissão para entregar o cargo {role.mention} (verifique a hierarquia).",
                        ephemeral=True,
                    )
                return

        await responder_interacao(
            interaction,
            "💎 Obrigado por impulsionar o servidor! Suas vantagens de Booster estão ativas.",
            ephemeral=True,
        )

    # -----------------------------------------------------------------------
    # Comandos Slash (/)
    # -----------------------------------------------------------------------

    @app_commands.command(
        name="booster_configurar",
        description="Configura o painel Seja Booster, banner, vantagens, avisos e cargo extra.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        canal_avisos="Canal para agradecer automaticamente quando alguém der Boost",
        cargo_bonus="Cargo adicional entregue automaticamente para quem impulsionar",
        banner_link="Link HTTPS da imagem de banner (ou 'remover' para apagar)",
        banner_arquivo="Ou envie uma imagem de banner em anexo",
    )
    async def booster_configurar(
        self,
        interaction: discord.Interaction,
        canal_avisos: Optional[discord.TextChannel] = None,
        cargo_bonus: Optional[discord.Role] = None,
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

        if canal_avisos is not None:
            cfg["canal_aviso_id"] = canal_avisos.id
        if cargo_bonus is not None:
            cfg["cargo_bonus_id"] = cargo_bonus.id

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
            nome_arq = f"boost_banner_{interaction.guild.id}{ext}"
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
        view = PainelConfigBoosterView(self, interaction.guild, interaction.user.id)
        await responder_interacao(interaction, embed=view.gerar_embed(), view=view, ephemeral=True)

    @app_commands.command(
        name="booster_painel",
        description="Envia o painel visual Seja Booster (Components V2) no canal.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(canal="Canal onde o painel Seja Booster será enviado")
    async def booster_painel(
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
    await bot.add_cog(Booster(bot))
