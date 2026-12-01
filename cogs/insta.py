"""
Sistema de Instagram do Servidor usando Discord Components V2.
Permite publicar fotos/mídias no estilo feed do Instagram com curtidas,
comentários via Modal e remoção pelo autor ou moderação.
"""

import asyncio
import io
import json
import os
import re
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands, ui
from discord.ext import commands

from config import Cores
from utils.helpers import responder_interacao

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
CONFIG_PATH = os.path.join(DATA_DIR, "insta_config.json")
POSTS_PATH = os.path.join(DATA_DIR, "insta_posts.json")

COR_INSTAGRAM = discord.Colour(0xFF00D4)
EXTENSOES_MIDIA = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mov", ".webm")


def _carregar_json(caminho: str) -> dict:
    """Carrega dados de um arquivo JSON retornando dict vazio se ausente."""
    if not os.path.exists(caminho):
        return {}
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
            return dados if isinstance(dados, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _salvar_json(caminho: str, dados: dict) -> None:
    """Persiste um dicionário em arquivo JSON de forma segura."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


class InstaPostLayout(ui.LayoutView):
    """Layout V2 no estilo Instagram com container magenta, galeria e 5 ações."""

    def __init__(
        self,
        titulo: str,
        autor_mention: str,
        arroba: str,
        media_src: str,
        legenda: Optional[str] = None,
        likes_count: int = 0,
        comments_count: int = 0,
    ):
        super().__init__(timeout=None)

        cabecalho = ui.TextDisplay(f"### 📸 {titulo}")
        divisor = ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)

        texto_autor = f"📷 {autor_mention}  `{arroba}`"
        if legenda:
            texto_autor += f"\n{legenda}"
        info_autor = ui.TextDisplay(texto_autor)

        galeria = ui.MediaGallery(discord.MediaGalleryItem(media=media_src))

        acoes = ui.ActionRow(
            ui.Button(
                emoji="🩷",
                label=str(likes_count),
                style=discord.ButtonStyle.secondary,
                custom_id="insta_likes_view",
            ),
            ui.Button(
                emoji="🩷",
                style=discord.ButtonStyle.secondary,
                custom_id="insta_like_toggle",
            ),
            ui.Button(
                emoji="💬",
                label=str(comments_count),
                style=discord.ButtonStyle.secondary,
                custom_id="insta_comments_view",
            ),
            ui.Button(
                emoji="💬",
                style=discord.ButtonStyle.secondary,
                custom_id="insta_comment_add",
            ),
            ui.Button(
                emoji="🗑️",
                style=discord.ButtonStyle.secondary,
                custom_id="insta_delete",
            ),
        )

        container = ui.Container(
            cabecalho,
            divisor,
            info_autor,
            galeria,
            acoes,
            accent_colour=COR_INSTAGRAM,
        )
        self.add_item(container)


class ComentarInstaModal(ui.Modal, title="💬 Comentar no Post"):
    """Modal para escrever e publicar um comentário em uma foto do Instagram."""

    comentario = ui.TextInput(
        label="Seu comentário",
        placeholder="Escreva o que achou da foto...",
        style=discord.TextStyle.paragraph,
        required=True,
        min_length=1,
        max_length=300,
    )

    def __init__(self, cog: "Insta", post_message: discord.Message):
        super().__init__()
        self.cog = cog
        self.post_message = post_message

    async def on_submit(self, interaction: discord.Interaction) -> None:
        texto = self.comentario.value.strip()
        if not texto:
            await responder_interacao(
                interaction,
                "❌ O comentário não pode ficar vazio.",
                ephemeral=True,
            )
            return

        post = self.cog._obter_ou_reconstruir_post(self.post_message)
        post["comments"].append(
            {
                "user_id": interaction.user.id,
                "autor": interaction.user.display_name,
                "texto": texto,
                "hora": datetime.now().strftime("%d/%m %H:%M"),
            }
        )
        self.cog._salvar_posts()

        view = self.cog._atualizar_contadores_view(
            self.post_message,
            likes_count=len(post["likes"]),
            comments_count=len(post["comments"]),
        )
        if view is not None:
            try:
                await self.post_message.edit(view=view)
            except discord.HTTPException:
                pass

        await responder_interacao(
            interaction,
            f"💬 Comentário publicado! Este post agora tem **{len(post['comments'])}** comentário(s).",
            ephemeral=True,
        )


class Insta(commands.Cog):
    """Cog responsável pelo feed estilo Instagram no servidor."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._lock = asyncio.Lock()
        self.config: dict = _carregar_json(CONFIG_PATH)
        self.posts: dict = _carregar_json(POSTS_PATH)

    def _salvar_config(self) -> None:
        _salvar_json(CONFIG_PATH, self.config)

    def _salvar_posts(self) -> None:
        _salvar_json(POSTS_PATH, self.posts)

    def _obter_config_guild(self, guild: discord.Guild) -> dict:
        guild_key = str(guild.id)
        cfg = self.config.get(guild_key, {})
        return {
            "canal_id": cfg.get("canal_id"),
            "titulo": cfg.get("titulo") or f"Instagram {guild.name}",
        }

    def _obter_ou_reconstruir_post(self, message: discord.Message) -> dict:
        """Recupera os dados do post ou reconstrói metadados básicos da mensagem."""
        msg_key = str(message.id)
        if msg_key in self.posts:
            return self.posts[msg_key]

        autor_id = 0
        likes_iniciais = 0
        comments_iniciais = 0

        try:
            view = ui.LayoutView.from_message(message, timeout=None)
            for item in view.walk_children():
                if isinstance(item, ui.TextDisplay):
                    match = re.search(r"<@!?(\d+)>", item.content or "")
                    if match:
                        autor_id = int(match.group(1))
                elif isinstance(item, ui.Button):
                    if item.custom_id == "insta_likes_view" and item.label and item.label.isdigit():
                        likes_iniciais = int(item.label)
                    elif item.custom_id == "insta_comments_view" and item.label and item.label.isdigit():
                        comments_iniciais = int(item.label)
        except Exception:
            pass

        post = {
            "guild_id": message.guild.id if message.guild else 0,
            "channel_id": message.channel.id,
            "autor_id": autor_id,
            "likes": [0] * likes_iniciais if likes_iniciais else [],
            "comments": [],
            "comments_offset": comments_iniciais,
        }
        self.posts[msg_key] = post
        self._salvar_posts()
        return post

    @staticmethod
    def _total_comentarios(post: dict) -> int:
        return len(post.get("comments", [])) + int(post.get("comments_offset", 0))

    @staticmethod
    def _atualizar_contadores_view(
        message: discord.Message,
        likes_count: int,
        comments_count: int,
    ) -> Optional[ui.LayoutView]:
        """Clona o LayoutView da mensagem atualizando os contadores dos botões."""
        try:
            view = ui.LayoutView.from_message(message, timeout=None)
        except Exception:
            return None

        for item in view.walk_children():
            if isinstance(item, ui.Button):
                if item.custom_id == "insta_likes_view":
                    item.label = str(likes_count)
                elif item.custom_id == "insta_comments_view":
                    item.label = str(comments_count)
        return view

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        data = interaction.data or {}
        custom_id = data.get("custom_id", "")
        if not custom_id.startswith("insta_") or not interaction.message:
            return

        if custom_id == "insta_comment_add":
            await interaction.response.send_modal(
                ComentarInstaModal(self, interaction.message)
            )
            return

        async with self._lock:
            post = self._obter_ou_reconstruir_post(interaction.message)

            if custom_id == "insta_like_toggle":
                uid = interaction.user.id
                if uid in post["likes"]:
                    post["likes"].remove(uid)
                else:
                    post["likes"].append(uid)
                self._salvar_posts()

                total_likes = len(post["likes"])
                total_comments = self._total_comentarios(post)
                view = self._atualizar_contadores_view(
                    interaction.message,
                    likes_count=total_likes,
                    comments_count=total_comments,
                )
                if view is not None:
                    await interaction.response.edit_message(view=view)
                else:
                    await responder_interacao(
                        interaction,
                        f"🩷 Curtida atualizada (**{total_likes}**).",
                        ephemeral=True,
                    )
                return

            if custom_id == "insta_likes_view":
                reais = [u for u in post["likes"] if u != 0]
                total = len(post["likes"])
                if not total:
                    desc = "Ninguém curtiu este post ainda. Clique em 🩷 para curtir!"
                elif not reais:
                    desc = f"Este post possui **{total}** curtida(s) registrada(s) antes do último reinício."
                else:
                    mencoes = [f"🩷 <@{uid}>" for uid in reais[:35]]
                    extra = f"\n*...e mais {len(reais) - 35} pessoa(s).*" if len(reais) > 35 else ""
                    desc = "\n".join(mencoes) + extra

                embed = discord.Embed(
                    title=f"🩷 Curtidas ({total})",
                    description=desc,
                    color=0xFF00D4,
                )
                await responder_interacao(interaction, embed=embed, ephemeral=True)
                return

            if custom_id == "insta_comments_view":
                comentarios = post.get("comments", [])
                total = self._total_comentarios(post)
                if not comentarios and total == 0:
                    desc = "Nenhum comentário ainda. Clique no ícone 💬 ao lado para comentar!"
                elif not comentarios:
                    desc = f"Este post possui **{total}** comentário(s) anteriores ao último reinício."
                else:
                    linhas = []
                    for c in comentarios[-20:]:
                        linhas.append(f"**{c['autor']}** (`{c['hora']}`)\n> {c['texto']}")
                    desc = "\n\n".join(linhas)
                    if len(desc) > 3900:
                        desc = desc[-3900:]

                embed = discord.Embed(
                    title=f"💬 Comentários ({total})",
                    description=desc,
                    color=0xFF00D4,
                )
                await responder_interacao(interaction, embed=embed, ephemeral=True)
                return

            if custom_id == "insta_delete":
                membro = interaction.user
                eh_autor = post.get("autor_id") == membro.id
                eh_staff = (
                    isinstance(membro, discord.Member)
                    and (
                        membro.guild_permissions.manage_messages
                        or membro.guild_permissions.administrator
                    )
                )

                if not (eh_autor or eh_staff):
                    await responder_interacao(
                        interaction,
                        "❌ Apenas quem publicou a foto ou a equipe com permissão de gerenciar mensagens pode apagar este post.",
                        ephemeral=True,
                    )
                    return

                self.posts.pop(str(interaction.message.id), None)
                self._salvar_posts()

                await responder_interacao(
                    interaction,
                    "🗑️ Postagem removida do Instagram.",
                    ephemeral=True,
                )
                try:
                    await interaction.message.delete()
                except discord.HTTPException:
                    pass

    @app_commands.command(
        name="insta",
        description="Publica uma foto no estilo Instagram do servidor",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        foto="Anexe a foto ou vídeo do seu dispositivo",
        link="Ou cole o link direto de uma imagem (https://...)",
        legenda="Legenda opcional para acompanhar a publicação",
        arroba="@ personalizada opcional (padrão: seu usuário)",
    )
    async def insta(
        self,
        interaction: discord.Interaction,
        foto: Optional[discord.Attachment] = None,
        link: Optional[str] = None,
        legenda: Optional[str] = None,
        arroba: Optional[str] = None,
    ) -> None:
        if not interaction.guild or not isinstance(
            interaction.channel, (discord.TextChannel, discord.Thread)
        ):
            await responder_interacao(
                interaction,
                "❌ Este comando só pode ser utilizado em canais de texto ou tópicos do servidor.",
                ephemeral=True,
            )
            return

        if not foto and not link:
            await responder_interacao(
                interaction,
                "❌ Envie uma **foto** em anexo ou informe um **link** de imagem no comando `/insta`.",
                ephemeral=True,
            )
            return

        cfg = self._obter_config_guild(interaction.guild)
        canal_destino = interaction.channel
        if cfg["canal_id"]:
            canal_cfg = interaction.guild.get_channel(cfg["canal_id"])
            if isinstance(canal_cfg, discord.TextChannel):
                canal_destino = canal_cfg

        perms = canal_destino.permissions_for(interaction.guild.me)
        if not perms.send_messages or not perms.attach_files:
            await responder_interacao(
                interaction,
                f"❌ Não tenho permissão de enviar mensagens ou anexar arquivos em {canal_destino.mention}.",
                ephemeral=True,
            )
            return

        arquivo: Optional[discord.File] = None
        media_src: str = ""

        if foto:
            content_type = (foto.content_type or "").lower()
            nome_lower = (foto.filename or "").lower()
            midia_valida = (
                content_type.startswith("image/")
                or content_type.startswith("video/")
                or nome_lower.endswith(EXTENSOES_MIDIA)
            )
            if not midia_valida:
                await responder_interacao(
                    interaction,
                    "❌ O arquivo anexado precisa ser uma imagem ou vídeo válido (`png`, `jpg`, `gif`, `webp`, `mp4`).",
                    ephemeral=True,
                )
                return

            if foto.size > 25 * 1024 * 1024:
                await responder_interacao(
                    interaction,
                    "❌ O arquivo ultrapassa o limite de 25 MB.",
                    ephemeral=True,
                )
                return

            await interaction.response.defer(ephemeral=True)
            raw = await foto.read()
            ext = os.path.splitext(foto.filename or "foto.png")[1].lower() or ".png"
            ext = re.sub(r"[^a-z0-9.]", "", ext) or ".png"
            nome_seguro = f"insta_{interaction.id}{ext}"
            arquivo = discord.File(io.BytesIO(raw), filename=nome_seguro)
            media_src = f"attachment://{nome_seguro}"
        else:
            url_limpa = (link or "").strip()
            if not re.match(r"^https?://\S+$", url_limpa):
                await responder_interacao(
                    interaction,
                    "❌ Informe um link válido começando com `http://` ou `https://`.",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            media_src = url_limpa

        arroba_final = (arroba or interaction.user.name).strip().lstrip("@")
        arroba_final = re.sub(r"[`\n\r]", "", arroba_final)[:32] or interaction.user.name
        legenda_final = legenda.strip()[:400] if legenda else None

        layout = InstaPostLayout(
            titulo=cfg["titulo"],
            autor_mention=interaction.user.mention,
            arroba=arroba_final,
            media_src=media_src,
            legenda=legenda_final,
        )

        try:
            kwargs: dict = {
                "view": layout,
                "allowed_mentions": discord.AllowedMentions.none(),
            }
            if arquivo is not None:
                kwargs["file"] = arquivo

            msg = await canal_destino.send(**kwargs)
        except discord.HTTPException as e:
            await responder_interacao(
                interaction,
                f"❌ Não foi possível publicar o post no Instagram (`{e.status}`). Verifique se o link ou arquivo é uma mídia válida.",
                ephemeral=True,
            )
            return

        async with self._lock:
            self.posts[str(msg.id)] = {
                "guild_id": interaction.guild.id,
                "channel_id": canal_destino.id,
                "autor_id": interaction.user.id,
                "arroba": arroba_final,
                "legenda": legenda_final,
                "likes": [],
                "comments": [],
                "comments_offset": 0,
            }
            self._salvar_posts()

        await responder_interacao(
            interaction,
            f"📸 Post publicado com sucesso em {canal_destino.mention}! ([Ver postagem]({msg.jump_url}))",
            ephemeral=True,
        )

    @app_commands.command(
        name="insta_configurar",
        description="Configura o canal e o título do Instagram do servidor",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        canal="Canal oficial onde as fotos do /insta serão publicadas",
        titulo="Nome exibido no topo dos posts (ex: Instagram CDL)",
        desativar="Voltar a publicar no canal onde o comando for usado",
    )
    async def insta_configurar(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
        titulo: Optional[str] = None,
        desativar: bool = False,
    ) -> None:
        if not interaction.guild:
            return

        guild_key = str(interaction.guild.id)
        cfg = self.config.setdefault(guild_key, {})

        if desativar:
            cfg.pop("canal_id", None)
        elif canal is not None:
            cfg["canal_id"] = canal.id

        if titulo is not None:
            titulo_limpo = titulo.strip()[:60]
            if titulo_limpo:
                cfg["titulo"] = titulo_limpo

        self._salvar_config()
        atual = self._obter_config_guild(interaction.guild)
        canal_texto = f"<#{atual['canal_id']}>" if atual["canal_id"] else "Canal onde o comando `/insta` for usado"

        embed = discord.Embed(
            title="📸 Instagram do Servidor Configurado",
            color=0xFF00D4,
        )
        embed.add_field(name="Canal de Destino", value=canal_texto, inline=False)
        embed.add_field(name="Título do Feed", value=f"**{atual['titulo']}**", inline=False)
        embed.set_footer(text="Os membros já podem publicar usando /insta")
        await responder_interacao(interaction, embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Insta(bot))
