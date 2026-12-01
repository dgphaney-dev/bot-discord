import asyncio
from typing import Optional
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from config import Cores
from utils.helpers import responder_interacao, tem_permissao_acao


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


class Customizacao(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ========================================================
    # /avatar_bot
    # ========================================================
    @app_commands.command(
        name="avatar_bot",
        description="Altera ou redefine a foto de perfil (avatar) do bot."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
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
        if not tem_permissao_acao(interaction, "customizacao") and not interaction.user.guild_permissions.administrator:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de permissão de Administrador ou do cargo configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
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
    @app_commands.default_permissions(administrator=True)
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
        if not tem_permissao_acao(interaction, "customizacao") and not interaction.user.guild_permissions.administrator:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de permissão de Administrador ou do cargo configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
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
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(novo_nome="Novo nome do bot (2 a 32 caracteres)")
    async def nome_bot(self, interaction: discord.Interaction, novo_nome: str):
        if not tem_permissao_acao(interaction, "customizacao") and not interaction.user.guild_permissions.administrator:
            await responder_interacao(
                interaction,
                embed=discord.Embed(title="❌ Sem Permissão", description="Você precisa de permissão de Administrador ou do cargo configurado.", color=Cores.ERRO),
                ephemeral=True,
            )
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


async def setup(bot):
    await bot.add_cog(Customizacao(bot))
