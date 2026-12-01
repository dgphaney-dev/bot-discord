import asyncio
from typing import Optional
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from config import (
    Cores,
    STATUS_DISCORD,
    TEMPO_DELETE_ERRO,
    TEMPO_DELETE_SUCESSO,
    obter_atividade_texto,
    obter_prefixo_salvo,
    salvar_prefixo_arquivo,
)
from utils.helpers import enviar_resposta, tem_permissao_acao, tentar_deletar_mensagem


async def obter_bytes_imagem(
    ctx,
    link: str = None,
    anexo_direto: Optional[discord.Attachment] = None,
) -> tuple[bytes | None, str | None]:
    """
    Extrai com segurança os bytes de uma imagem tanto de um anexo quanto de um link direto.
    Retorna (bytes, mensagem_de_erro).
    """
    anexo = anexo_direto
    if anexo is None and getattr(ctx, "message", None) and ctx.message.attachments:
        anexo = ctx.message.attachments[0]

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


class Customizacao(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ========================================================
    # COMANDO: AVATAR DO BOT (/avatar_bot)
    # ========================================================
    @commands.hybrid_command(
        name="avatar_bot",
        aliases=["foto_bot", "setavatar"],
        description="Altera ou redefine a foto de perfil (avatar) do bot."
    )
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        link="URL da imagem ou 'remover' para redefinir",
        anexo="Arquivo de imagem anexado diretamente"
    )
    async def avatar_bot(
        self,
        ctx,
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        """Altera a foto de perfil (avatar) do bot."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "customizacao") and not ctx.author.guild_permissions.administrator:
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa de permissão de Administrador ou do cargo configurado para alterar o avatar do bot.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if getattr(ctx, "interaction", None):
            await ctx.defer(ephemeral=True)

        if link and link.lower() in ["remover", "reset", "deletar", "padrao"]:
            try:
                await self.bot.user.edit(avatar=None)
                embed_reset = discord.Embed(
                    title="🖼️ Avatar Redefinido!",
                    description=f"O avatar do bot foi redefinido para o padrão por {ctx.author.mention}.",
                    color=Cores.SUCESSO
                )
                await enviar_resposta(ctx, embed=embed_reset, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)
                return
            except Exception as e:
                embed_erro = discord.Embed(
                    title="❌ Falha ao Redefinir Avatar",
                    description=f"Ocorreu um erro:\n`{e}`",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

        imagem_bytes, erro = await obter_bytes_imagem(ctx, link, anexo)
        if erro:
            embed_erro = discord.Embed(
                title="❌ Entrada Inválida",
                description=erro,
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        try:
            await self.bot.user.edit(avatar=imagem_bytes)

            embed_sucesso = discord.Embed(
                title="🖼️ Avatar Atualizado com Sucesso!",
                description=f"A foto de perfil do bot foi alterada por {ctx.author.mention}.",
                color=Cores.SUCESSO
            )
            embed_sucesso.set_image(url=self.bot.user.display_avatar.url)
            embed_sucesso.set_footer(text="A propagação global no Discord pode demorar alguns segundos.")
            await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "Invalid Form Body" in str(e):
                desc = "O formato ou as dimensões da imagem foram rejeitados. Tente PNG ou JPEG padrão."
            elif e.status == 429 or "rate limited" in str(e).lower():
                desc = "O Discord limita a frequência de troca de avatares. Aguarde alguns minutos."
            else:
                desc = f"Falha ao salvar o novo avatar:\n`{e}`"
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="❌ Erro ao Atualizar Avatar", description=desc, color=Cores.ERRO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )
        except Exception as e:
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar avatar:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )

    # ========================================================
    # COMANDO: BANNER DO BOT (/banner_bot)
    # ========================================================
    @commands.hybrid_command(
        name="banner_bot",
        aliases=["banner", "setbanner"],
        description="Altera ou remove o banner de perfil do bot."
    )
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        link="URL da imagem ou 'remover' para retirar o banner",
        anexo="Arquivo de imagem anexado diretamente"
    )
    async def banner_bot(
        self,
        ctx,
        link: Optional[str] = None,
        anexo: Optional[discord.Attachment] = None,
    ):
        """Altera o banner de perfil do bot."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "customizacao") and not ctx.author.guild_permissions.administrator:
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa de permissão de Administrador ou do cargo configurado para alterar o banner do bot.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if getattr(ctx, "interaction", None):
            await ctx.defer(ephemeral=True)

        if link and link.lower() in ["remover", "reset", "deletar", "limpar"]:
            try:
                await self.bot.user.edit(banner=None)
                embed_reset = discord.Embed(
                    title="🎨 Banner Removido!",
                    description=f"O banner do bot foi removido por {ctx.author.mention}.",
                    color=Cores.SUCESSO
                )
                await enviar_resposta(ctx, embed=embed_reset, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)
                return
            except Exception as e:
                embed_erro = discord.Embed(
                    title="❌ Falha ao Remover Banner",
                    description=f"Ocorreu um erro ao retirar o banner:\n`{e}`",
                    color=Cores.ERRO
                )
                await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
                return

        imagem_bytes, erro = await obter_bytes_imagem(ctx, link, anexo)
        if erro:
            embed_erro = discord.Embed(
                title="❌ Entrada Inválida",
                description=erro,
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        try:
            await self.bot.user.edit(banner=imagem_bytes)

            embed_sucesso = discord.Embed(
                title="🎨 Banner Atualizado com Sucesso!",
                description=f"O banner do bot foi alterado por {ctx.author.mention}.",
                color=Cores.SUCESSO
            )
            usuario_atualizado = await self.bot.fetch_user(self.bot.user.id)
            if usuario_atualizado.banner:
                embed_sucesso.set_image(url=usuario_atualizado.banner.url)

            embed_sucesso.set_footer(text="A alteração pode demorar alguns instantes para sincronizar no perfil.")
            await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "Invalid Form Body" in str(e):
                desc = "O Discord rejeitou a imagem do banner. Recomenda-se resolução retangular (ex: 600x240) em PNG ou JPEG."
            elif e.status == 429 or "rate limited" in str(e).lower():
                desc = "Muitas alterações em pouco tempo. Aguarde alguns minutos antes de trocar o banner novamente."
            else:
                desc = f"Falha ao salvar o novo banner:\n`{e}`"
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="❌ Erro ao Atualizar Banner", description=desc, color=Cores.ERRO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )
        except Exception as e:
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar banner:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )

    # ========================================================
    # COMANDO: NOME DO BOT (/nome_bot)
    # ========================================================
    @commands.hybrid_command(
        name="nome_bot",
        aliases=["setname", "nomebot"],
        description="Altera o nome de usuário (username) do bot no Discord."
    )
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(novo_nome="Novo nome do bot (2 a 32 caracteres)")
    async def nome_bot(self, ctx, *, novo_nome: Optional[str] = None):
        """Altera o nome de usuário (username) do bot."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "customizacao") and not ctx.author.guild_permissions.administrator:
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa de permissão de Administrador ou do cargo configurado para alterar o nome do bot.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if not novo_nome or not novo_nome.strip():
            embed_erro = discord.Embed(
                title="❌ Nome Não Informado",
                description="Informe o novo nome! Exemplo: `/nome_bot Cypher`",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        novo_nome = novo_nome.strip()

        if len(novo_nome) < 2 or len(novo_nome) > 32:
            embed_erro = discord.Embed(
                title="❌ Tamanho Inválido",
                description="O nome do bot precisa ter entre **2 e 32** caracteres.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if novo_nome == self.bot.user.name:
            embed_aviso = discord.Embed(
                title="⚠️ Nome Idêntico",
                description="O nome informado já é o nome atual do bot.",
                color=Cores.AVISO
            )
            await enviar_resposta(ctx, embed=embed_aviso, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        caracteres_proibidos = ["@", "#", ":", "```"]
        if any(char in novo_nome for char in caracteres_proibidos):
            embed_erro = discord.Embed(
                title="❌ Caracteres Inválidos",
                description="O nome do bot não pode conter: `@`, `#`, `:`, ````",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if getattr(ctx, "interaction", None):
            await ctx.defer(ephemeral=True)

        nome_antigo = self.bot.user.name

        try:
            await self.bot.user.edit(username=novo_nome)

            embed_sucesso = discord.Embed(
                title="📛 Nome Alterado com Sucesso!",
                description=f"O nome do bot foi alterado por {ctx.author.mention}.",
                color=Cores.SUCESSO
            )
            embed_sucesso.add_field(name="Nome Anterior", value=f"`{nome_antigo}`", inline=True)
            embed_sucesso.add_field(name="Nome Atual", value=f"`{novo_nome}`", inline=True)
            embed_sucesso.set_thumbnail(url=self.bot.user.display_avatar.url)
            await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)

        except discord.HTTPException as e:
            if getattr(e, "code", None) == 50035 or "username" in str(e).lower():
                desc = "O Discord limita a alteração de nome de usuário para **2 vezes por hora**. Aguarde alguns minutos."
            else:
                desc = f"Não foi possível alterar o nome:\n`{e}`"
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="⚠️ Limite / Erro do Discord", description=desc, color=Cores.AVISO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )
        except Exception as e:
            await enviar_resposta(
                ctx,
                embed=discord.Embed(title="❌ Erro Inesperado", description=f"Falha ao alterar nome:\n`{e}`", color=Cores.ERRO),
                ephemeral=True,
                delete_after=TEMPO_DELETE_ERRO,
            )

    # ========================================================
    # COMANDO: PREFIXO DO BOT (/setprefix)
    # ========================================================
    @commands.hybrid_command(
        name="setprefix",
        aliases=["prefixo", "prefix", "set_prefix"],
        description="Altera o prefixo de comandos de texto e atualiza o status do bot."
    )
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(novo_prefixo="Novo prefixo (até 5 caracteres, sem espaços)")
    async def setprefix(self, ctx, novo_prefixo: Optional[str] = None):
        """Altera o prefixo de comandos do bot e atualiza a presença no Discord."""
        await tentar_deletar_mensagem(ctx)

        if not tem_permissao_acao(ctx, "customizacao") and not ctx.author.guild_permissions.administrator:
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você precisa de autorização de Administrador ou do cargo configurado para alterar o prefixo.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        prefixo_atual = getattr(self.bot, "custom_prefix", None) or obter_prefixo_salvo()

        if not novo_prefixo or not novo_prefixo.strip():
            embed_info = discord.Embed(
                title="⚙️ Prefixo do Bot",
                description=(
                    f"O prefixo atual dos comandos de texto é: `{prefixo_atual}`\n"
                    "Todos os comandos também funcionam nativamente via **Slash (`/`)**!\n\n"
                    f"**Como alterar:** `/setprefix novo_prefixo:.`"
                ),
                color=Cores.INFO
            )
            await enviar_resposta(ctx, embed=embed_info, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)
            return

        novo_prefixo = novo_prefixo.strip()

        if len(novo_prefixo) > 5 or any(char.isspace() for char in novo_prefixo):
            embed_erro = discord.Embed(
                title="❌ Prefixo Inválido",
                description="O prefixo pode ter no máximo **5 caracteres** e não pode conter espaços.",
                color=Cores.ERRO
            )
            await enviar_resposta(ctx, embed=embed_erro, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        if novo_prefixo == prefixo_atual:
            embed_aviso = discord.Embed(
                title="⚠️ Prefixo Idêntico",
                description=f"O prefixo informado já é o prefixo atual do bot (`{prefixo_atual}`).",
                color=Cores.AVISO
            )
            await enviar_resposta(ctx, embed=embed_aviso, ephemeral=True, delete_after=TEMPO_DELETE_ERRO)
            return

        salvar_prefixo_arquivo(novo_prefixo)
        self.bot.custom_prefix = novo_prefixo

        novo_status_texto = obter_atividade_texto(novo_prefixo)
        try:
            await self.bot.change_presence(
                status=STATUS_DISCORD,
                activity=discord.Game(name=novo_status_texto)
            )
        except Exception as e:
            print(f"⚠️ Falha ao atualizar presença do bot no Discord: {e}")

        embed_sucesso = discord.Embed(
            title="⚡  Prefixo Atualizado com Sucesso!",
            description=(
                f"> O prefixo de comandos foi alterado por {ctx.author.mention}.\n\n"
                f"• **Prefixo Anterior:** `{prefixo_atual}`\n"
                f"• **Novo Prefixo:** `{novo_prefixo}`\n"
                f"• **Status no Discord:** `Jogando {novo_status_texto}`\n\n"
                f"💡 *Você pode usar* `{novo_prefixo}painel` *ou os comandos Slash* `/ajuda`!"
            ),
            color=Cores.SUCESSO
        )
        embed_sucesso.set_author(name="Configuração de Sistema", icon_url=self.bot.user.display_avatar.url)
        if ctx.guild.icon:
            embed_sucesso.set_thumbnail(url=ctx.guild.icon.url)
        embed_sucesso.set_footer(text=f"{ctx.guild.name} • Alterado por {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
        embed_sucesso.timestamp = discord.utils.utcnow()
        await enviar_resposta(ctx, embed=embed_sucesso, ephemeral=True, delete_after=TEMPO_DELETE_SUCESSO)


async def setup(bot):
    await bot.add_cog(Customizacao(bot))
