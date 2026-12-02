import asyncio
from typing import Optional
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from config import BOT_OWNER_IDS, Cores
from utils.helpers import (
    carregar_bot_owners,
    eh_dono_principal_bot,
    eh_owner_bot,
    obter_app_owner_ids,
    responder_interacao,
    salvar_bot_owners,
)


async def obter_bytes_imagem(
    link: Optional[str] = None,
    anexo: Optional[discord.Attachment] = None,
) -> tuple[bytes | None, str | None]:
    """
    Extrai com segurança os bytes de uma imagem tanto de um anexo quanto de um link direto.
    Retorna (bytes, mensagem_de_erro).
    """
    if anexo is not None:
        extensao = anexo.filename.lower().split(".")[-1]
        extensoes_validas = ["png", "jpg", "jpeg", "gif", "webp"]

        if extensao not in extensoes_validas:
            return None, (
                "Formato de imagem não suportado. "
                f"Envie um arquivo `.png`, `.jpg`, `.jpeg`, `.gif` ou `.webp` (você enviou `.{extensao}`)."
            )

        if anexo.size > 10 * 1024 * 1024:
            return None, "O arquivo anexado é muito grande. O limite máximo do Discord é de **10 MB**."

        try:
            dados = await anexo.read()
            return dados, None
        except Exception as e:
            return None, f"Falha ao ler o anexo enviado: `{e}`"

    if link:
        url = link.strip("<> \t\n\r")
        if not (url.startswith("http://") or url.startswith("https://")):
            return None, "A URL informada deve começar com `http://` ou `https://`."

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            )
        }

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
                async with session.get(url) as resposta:
                    if resposta.status != 200:
                        return None, f"O servidor da imagem retornou erro HTTP `{resposta.status}`."

                    tipo_conteudo = resposta.headers.get("Content-Type", "").lower()
                    if tipo_conteudo and not any(ext in tipo_conteudo for ext in ["image", "octet-stream"]):
                        return None, (
                            "O link fornecido não parece ser de uma imagem direta. "
                            f"(Tipo detectado: `{tipo_conteudo}`)."
                        )

                    dados = await resposta.read()
                    if len(dados) > 10 * 1024 * 1024:
                        return None, "A imagem ultrapassa o limite máximo de **10 MB**."

                    return dados, None

        except asyncio.TimeoutError:
            return None, "O download da imagem demorou muito e expirou o tempo limite (Timeout)."
        except Exception as e:
            return None, f"Erro ao baixar a imagem do link fornecido:\n`{e}`"

    return None, "Você precisa **anexar uma imagem** ou **colar o link direto** dela."


class ModalAdicionarBotOwner(discord.ui.Modal, title="Adicionar Owner do Bot"):
    """Modal para adicionar um usuário à lista de Owners pelo ID do Discord."""

    user_id_input = discord.ui.TextInput(
        label="ID do Usuário (Discord)",
        placeholder="Ex: 123456789012345678",
        min_length=15,
        max_length=25,
        required=True,
    )

    def __init__(self, view_pai: "ViewPainelBotOwners"):
        super().__init__()
        self.view_pai = view_pai

    async def on_submit(self, interaction: discord.Interaction):
        if not await eh_dono_principal_bot(self.view_pai.bot, interaction.user):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="🔒 Acesso Negado",
                    description="Apenas o dono principal do bot pode gerenciar a lista de Owners.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        bruto = str(self.user_id_input.value).strip()
        limpo = bruto.replace("<@", "").replace("!", "").replace(">", "").strip()
        if not limpo.isdigit():
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="❌ ID Inválido",
                    description="Informe apenas os números do ID do usuário no Discord.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return

        uid = int(limpo)
        usuario = self.view_pai.bot.get_user(uid)
        if usuario is None:
            try:
                usuario = await self.view_pai.bot.fetch_user(uid)
            except discord.HTTPException:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(
                        title="❌ Usuário Não Encontrado",
                        description=f"Não encontrei nenhum usuário no Discord com o ID `{uid}`.",
                        color=Cores.ERRO,
                    ),
                    ephemeral=True,
                )
                return

        if usuario.bot:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="⚠️ Ação Inválida",
                    description="Contas de bot não podem ser adicionadas como Owner do bot.",
                    color=Cores.AVISO,
                ),
                ephemeral=True,
            )
            return

        sucesso, mensagem = await self.view_pai.adicionar_owner(uid, usuario)
        embed = await self.view_pai.gerar_embed(
            status_msg=mensagem,
            cor=Cores.SUCESSO if sucesso else Cores.AVISO,
        )
        try:
            await interaction.response.edit_message(embed=embed, view=self.view_pai)
        except discord.HTTPException:
            await responder_interacao(interaction, embed=embed, ephemeral=True)


class ViewPainelBotOwners(discord.ui.View):
    """Painel interativo para gerenciar quem tem acesso de Owner do bot."""

    def __init__(self, bot: commands.Bot, guild: Optional[discord.Guild], autor_id: int):
        super().__init__(timeout=300)
        self.bot = bot
        self.guild = guild
        self.autor_id = autor_id

        self.select_adicionar = discord.ui.UserSelect(
            placeholder="➕ Selecionar usuário para adicionar como Owner...",
            min_values=1,
            max_values=1,
            row=0,
        )
        self.select_adicionar.callback = self._on_adicionar_select
        self.add_item(self.select_adicionar)

        self.select_remover = discord.ui.Select(
            placeholder="➖ Remover Owner extra da lista...",
            min_values=1,
            max_values=1,
            options=[discord.SelectOption(label="Carregando...", value="vazio")],
            row=1,
        )
        self.select_remover.callback = self._on_remover_select
        self.add_item(self.select_remover)

        self._atualizar_controles()

    def _atualizar_controles(self):
        extras = carregar_bot_owners()
        if not extras:
            self.select_remover.options = [
                discord.SelectOption(
                    label="Nenhum Owner extra configurado",
                    value="vazio",
                    description="Use o seletor acima ou o botão Adicionar por ID",
                )
            ]
            self.select_remover.disabled = True
        else:
            opcoes = []
            for uid in extras[:25]:
                membro = self.guild.get_member(uid) if self.guild else None
                usuario = membro or self.bot.get_user(uid)
                rotulo = f"{usuario.display_name} (@{usuario.name})" if usuario else f"Usuário ID {uid}"
                opcoes.append(
                    discord.SelectOption(
                        label=rotulo[:95],
                        value=str(uid),
                        description=f"Remover ID {uid}"[:100],
                    )
                )
            self.select_remover.options = opcoes
            self.select_remover.disabled = False

        if hasattr(self, "btn_limpar"):
            self.btn_limpar.disabled = len(extras) == 0

    async def _validar_acesso(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id or not await eh_dono_principal_bot(self.bot, interaction.user):
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="🔒 Acesso Negado",
                    description="Apenas o dono principal que abriu este painel pode alterá-lo.",
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
            return False
        return True

    async def adicionar_owner(self, uid: int, usuario: Optional[discord.abc.User] = None) -> tuple[bool, str]:
        app_owners = await obter_app_owner_ids(self.bot)
        mencao = usuario.mention if usuario else f"<@{uid}>"

        if uid in app_owners or uid in BOT_OWNER_IDS:
            return False, f"ℹ️ {mencao} (`{uid}`) já é **Dono Principal** permanente e já possui acesso total."

        extras = carregar_bot_owners()
        if uid in extras:
            return False, f"ℹ️ {mencao} (`{uid}`) já está na lista de Owners do bot."

        extras.append(uid)
        salvar_bot_owners(extras)
        self._atualizar_controles()
        return True, f"✅ {mencao} (`{uid}`) agora está autorizado como **Owner do Bot**!"

    async def _on_adicionar_select(self, interaction: discord.Interaction):
        if not await self._validar_acesso(interaction):
            return

        selecionado = self.select_adicionar.values[0]
        if selecionado.bot:
            embed = await self.gerar_embed(
                status_msg="⚠️ Contas de bot não podem ser adicionadas como Owner.",
                cor=Cores.AVISO,
            )
            await interaction.response.edit_message(embed=embed, view=self)
            return

        sucesso, msg = await self.adicionar_owner(selecionado.id, selecionado)
        embed = await self.gerar_embed(status_msg=msg, cor=Cores.SUCESSO if sucesso else Cores.AVISO)
        await interaction.response.edit_message(embed=embed, view=self)

    async def _on_remover_select(self, interaction: discord.Interaction):
        if not await self._validar_acesso(interaction):
            return

        valor = self.select_remover.values[0]
        if valor == "vazio":
            return

        uid = int(valor)
        extras = carregar_bot_owners()
        if uid in extras:
            extras.remove(uid)
            salvar_bot_owners(extras)
            msg = f"🗑️ <@{uid}> (`{uid}`) removido da lista de Owners extras."
            cor = Cores.SUCESSO
        else:
            msg = f"⚠️ O ID `{uid}` já não estava na lista."
            cor = Cores.AVISO

        self._atualizar_controles()
        embed = await self.gerar_embed(status_msg=msg, cor=cor)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Adicionar por ID", emoji="🆔", style=discord.ButtonStyle.primary, row=2)
    async def btn_adicionar_id(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._validar_acesso(interaction):
            return
        await interaction.response.send_modal(ModalAdicionarBotOwner(self))

    @discord.ui.button(label="Atualizar", emoji="🔄", style=discord.ButtonStyle.secondary, row=2)
    async def btn_atualizar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._validar_acesso(interaction):
            return
        self._atualizar_controles()
        embed = await self.gerar_embed(status_msg="🔄 Lista atualizada.", cor=Cores.INFO)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Limpar Extras", emoji="🗑️", style=discord.ButtonStyle.danger, row=2)
    async def btn_limpar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._validar_acesso(interaction):
            return
        salvar_bot_owners([])
        self._atualizar_controles()
        embed = await self.gerar_embed(
            status_msg="🗑️ Todos os Owners extras foram removidos.",
            cor=Cores.SUCESSO,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def gerar_embed(self, status_msg: Optional[str] = None, cor: discord.Color = Cores.INFO) -> discord.Embed:
        app_owners = await obter_app_owner_ids(self.bot)
        extras = carregar_bot_owners()

        principais_txt = (
            "\n".join(f"• <@{uid}> (`{uid}`)" for uid in app_owners)
            if app_owners
            else "*Não detectado automaticamente*"
        )
        env_txt = (
            "\n".join(f"• <@{uid}> (`{uid}`)" for uid in BOT_OWNER_IDS)
            if BOT_OWNER_IDS
            else "*Nenhum ID em BOT_OWNER_IDS (.env)*"
        )
        extras_txt = (
            "\n".join(f"• <@{uid}> (`{uid}`)" for uid in extras)
            if extras
            else "*Nenhum Owner extra adicionado*"
        )

        todos_configuraveis: list[int] = []
        for uid in [*BOT_OWNER_IDS, *extras]:
            if uid not in todos_configuraveis:
                todos_configuraveis.append(uid)

        linha_env = f"BOT_OWNER_IDS={','.join(str(uid) for uid in todos_configuraveis)}" if todos_configuraveis else "BOT_OWNER_IDS="

        desc_base = (
            "Gerencie quem pode alterar **avatar, banner e nome global** do bot "
            "(`/avatar_bot`, `/banner_bot`, `/nome_bot`).\n"
            "Cargos de Staff e Administradores comuns do servidor **não** têm acesso.\n"
            "──────────────────────────────────────────────"
        )
        if status_msg:
            desc_base = f"{status_msg}\n\n{desc_base}"

        embed = discord.Embed(
            title="👑  PAINEL DE OWNERS DO BOT",
            description=desc_base,
            color=cor,
        )
        embed.add_field(name="🛡️ Dono no Developer Portal", value=principais_txt, inline=False)
        embed.add_field(name="🔐 Owners no .env (BOT_OWNER_IDS)", value=env_txt, inline=False)
        embed.add_field(name="👑 Owners Extras (/bot_owner)", value=extras_txt, inline=False)
        embed.add_field(
            name="📋 Para fixar no .env / GitHub Secrets",
            value=f"```{linha_env}```",
            inline=False,
        )
        embed.set_footer(text="Dica: donos no Developer Portal e BOT_OWNER_IDS mantêm acesso após reinícios.")
        embed.timestamp = discord.utils.utcnow()
        return embed


class Customizacao(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _garantir_owner_bot(self, interaction: discord.Interaction, somente_principal: bool = False) -> bool:
        """Garante que apenas Owners autorizados executem comandos sensíveis do bot."""
        if somente_principal:
            autorizado = await eh_dono_principal_bot(self.bot, interaction.user)
            if not autorizado:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(
                        title="🔒 Acesso Exclusivo ao Dono Principal",
                        description=(
                            "Apenas o dono da aplicação no Developer Portal ou um ID configurado em "
                            "`BOT_OWNER_IDS` pode gerenciar os Owners do bot."
                        ),
                        color=Cores.ERRO,
                    ),
                    ephemeral=True,
                )
            return autorizado

        autorizado = await eh_owner_bot(self.bot, interaction.user)
        if not autorizado:
            await responder_interacao(
                interaction,
                embed=discord.Embed(
                    title="🔒 Acesso Exclusivo ao Owner do Bot",
                    description=(
                        "Somente o dono do bot ou quem estiver autorizado em **Owner do Bot** "
                        "(`/bot_owner`) pode alterar a foto, banner ou nome global do bot."
                    ),
                    color=Cores.ERRO,
                ),
                ephemeral=True,
            )
        return autorizado

    # ========================================================
    # /avatar_bot
    # ========================================================
    @app_commands.command(
        name="avatar_bot",
        description="Altera ou redefine a foto de perfil (avatar) do bot."
    )
    @app_commands.guild_only()
    @app_commands.describe(
        link="URL da imagem ou 'remover' para redefinir",
        anexo="Arquivo de imagem anexado diretamente"
    )
    async def avatar_bot(
        self,
        interaction: discord.Interaction,
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        if not await self._garantir_owner_bot(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if link and link.lower() in ["remover", "reset", "deletar", "padrao"]:
            try:
                await self.bot.user.edit(avatar=None)
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="🖼️ Avatar Redefinido!", description=f"O avatar do bot foi redefinido por {interaction.user.mention}.", color=Cores.SUCESSO),
                    ephemeral=True,
                )
                return
            except Exception as e:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Falha ao Redefinir Avatar", description=f"Erro:\n`{e}`", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        imagem_bytes, erro = await obter_bytes_imagem(link, anexo)
        if erro:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Entrada Inválida", description=erro, color=Cores.ERRO),
                ephemeral=True,
            )
            return

        try:
            await self.bot.user.edit(avatar=imagem_bytes)

            embed_sucesso = discord.Embed(
                title="🖼️ Avatar Atualizado com Sucesso!",
                description=f"A foto de perfil do bot foi alterada por {interaction.user.mention}.",
                color=Cores.SUCESSO
            )
            embed_sucesso.set_image(url=self.bot.user.display_avatar.url)
            embed_sucesso.set_footer(text="A propagação global no Discord pode demorar alguns segundos.")
            await responder_interacao(interaction, embed=embed_sucesso, ephemeral=True)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "Invalid Form Body" in str(e):
                desc = "O formato ou as dimensões da imagem foram rejeitados. Tente PNG ou JPEG padrão."
            elif e.status == 429 or "rate limited" in str(e).lower():
                desc = "O Discord limita a frequência de troca de avatares. Aguarde alguns minutos."
            else:
                desc = f"Falha ao salvar o novo avatar:\n`{e}`"
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro ao Atualizar Avatar", description=desc, color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar avatar:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /banner_bot
    # ========================================================
    @app_commands.command(
        name="banner_bot",
        description="Altera ou remove o banner de perfil do bot."
    )
    @app_commands.guild_only()
    @app_commands.describe(
        link="URL da imagem ou 'remover' para retirar o banner",
        anexo="Arquivo de imagem anexado diretamente"
    )
    async def banner_bot(
        self,
        interaction: discord.Interaction,
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        if not await self._garantir_owner_bot(interaction):
            return

        await interaction.response.defer(ephemeral=True)

        if link and link.lower() in ["remover", "reset", "deletar", "limpar"]:
            try:
                await self.bot.user.edit(banner=None)
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="🎨 Banner Removido!", description=f"O banner do bot foi removido por {interaction.user.mention}.", color=Cores.SUCESSO),
                    ephemeral=True,
                )
                return
            except Exception as e:
                await responder_interacao(
                    interaction,
                    embed=discord.Embed(title="❌ Falha ao Remover Banner", description=f"Erro:\n`{e}`", color=Cores.ERRO),
                    ephemeral=True,
                )
                return

        imagem_bytes, erro = await obter_bytes_imagem(link, anexo)
        if erro:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Entrada Inválida", description=erro, color=Cores.ERRO),
                ephemeral=True,
            )
            return

        try:
            await self.bot.user.edit(banner=imagem_bytes)

            embed_sucesso = discord.Embed(
                title="🎨 Banner Atualizado com Sucesso!",
                description=f"O banner do bot foi alterado por {interaction.user.mention}.",
                color=Cores.SUCESSO
            )
            usuario_atualizado = await self.bot.fetch_user(self.bot.user.id)
            if usuario_atualizado.banner:
                embed_sucesso.set_image(url=usuario_atualizado.banner.url)

            embed_sucesso.set_footer(text="A alteração pode demorar alguns instantes para sincronizar no perfil.")
            await responder_interacao(interaction, embed=embed_sucesso, ephemeral=True)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "Invalid Form Body" in str(e):
                desc = "O Discord rejeitou a imagem do banner. Recomenda-se resolução retangular (ex: 600x240) em PNG ou JPEG."
            elif e.status == 429 or "rate limited" in str(e).lower():
                desc = "Muitas alterações em pouco tempo. Aguarde alguns minutos."
            else:
                desc = f"Falha ao salvar o novo banner:\n`{e}`"
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro ao Atualizar Banner", description=desc, color=Cores.ERRO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar banner:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )

    # ========================================================
    # /nome_bot
    # ========================================================
    @app_commands.command(
        name="nome_bot",
        description="Altera o nome de usuário (username) do bot no Discord."
    )
    @app_commands.guild_only()
    @app_commands.describe(novo_nome="Novo nome do bot (2 a 32 caracteres)")
    async def nome_bot(self, interaction: discord.Interaction, novo_nome: str):
        if not await self._garantir_owner_bot(interaction):
            return

        novo_nome = novo_nome.strip()

        if len(novo_nome) < 2 or len(novo_nome) > 32:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Tamanho Inválido", description="O nome do bot precisa ter entre **2 e 32** caracteres.", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        if novo_nome == self.bot.user.name:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="⚠️ Nome Idêntico", description="O nome informado já é o nome atual do bot.", color=Cores.AVISO),
                ephemeral=True,
            )
            return

        caracteres_proibidos = ["@", "#", ":", "```"]
        if any(char in novo_nome for char in caracteres_proibidos):
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Caracteres Inválidos", description="O nome do bot não pode conter: `@`, `#`, `:`, ````", color=Cores.ERRO),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        nome_antigo = self.bot.user.name

        try:
            await self.bot.user.edit(username=novo_nome)

            embed_sucesso = discord.Embed(
                title="📛 Nome Alterado com Sucesso!",
                description=f"O nome do bot foi alterado por {interaction.user.mention}.",
                color=Cores.SUCESSO
            )
            embed_sucesso.add_field(name="Nome Anterior", value=f"`{nome_antigo}`", inline=True)
            embed_sucesso.add_field(name="Nome Atual", value=f"`{novo_nome}`", inline=True)
            embed_sucesso.set_thumbnail(url=self.bot.user.display_avatar.url)
            await responder_interacao(interaction, embed=embed_sucesso, ephemeral=True)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "username" in str(e).lower():
                desc = "O Discord limita a alteração de nome de usuário para **2 vezes por hora**. Aguarde alguns minutos."
            else:
                desc = f"Não foi possível alterar o nome:\n`{e}`"
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="⚠️ Limite / Erro do Discord", description=desc, color=Cores.AVISO),
                ephemeral=True,
            )
        except Exception as e:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar nome:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
            )


    # ========================================================
    # /bot_owner
    # ========================================================
    @app_commands.command(
        name="bot_owner",
        description="Gerencia quem está na lista de Owners autorizados a editar o perfil do bot."
    )
    @app_commands.guild_only()
    async def bot_owner(self, interaction: discord.Interaction):
        if not await self._garantir_owner_bot(interaction, somente_principal=True):
            return

        view = ViewPainelBotOwners(self.bot, interaction.guild, interaction.user.id)
        embed = await view.gerar_embed()
        await responder_interacao(interaction, embed=embed, view=view, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Customizacao(bot))
