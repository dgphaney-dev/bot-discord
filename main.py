import asyncio
import sys
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands

# Força a codificação UTF-8 no console do Windows para evitar erros com emojis
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Garante que o diretório base do bot esteja no sys.path
diretorio_base = Path(__file__).resolve().parent
if str(diretorio_base) not in sys.path:
    sys.path.insert(0, str(diretorio_base))

from config import (
    AUTO_DELETE_COMANDOS,
    Cores,
    INTENTS,
    STATUS_DISCORD,
    TEMPO_DELETE_ERRO,
    TOKEN,
    obter_atividade_texto,
    obter_prefixo_salvo,
)


def get_prefix(bot_instance, message):
    """Resolve o prefixo dinamicamente para cada mensagem em tempo real."""
    prefix = getattr(bot_instance, "custom_prefix", None) or obter_prefixo_salvo()
    return commands.when_mentioned_or(prefix)(bot_instance, message)


def criar_bot(intents: discord.Intents) -> commands.Bot:
    """Instancia o Bot seguindo boas práticas e segurança contra menções em massa."""
    bot_inst = commands.Bot(
        command_prefix=get_prefix,
        intents=intents,
        case_insensitive=True,
        help_command=None,
        allowed_mentions=discord.AllowedMentions(
            everyone=False,
            roles=False,
            users=True,
            replied_user=False,
        ),
    )
    bot_inst.custom_prefix = obter_prefixo_salvo()
    return bot_inst


bot = criar_bot(INTENTS)


def registrar_eventos(bot_inst: commands.Bot):
    """Registra hooks, eventos e handlers globais na instância do bot."""

    async def setup_hook():
        """Sincroniza os comandos Slash (/) globalmente uma única vez na inicialização."""
        try:
            print("🔄 Sincronizando comandos Slash (/) globalmente com o Discord...")
            sincronizados = await bot_inst.tree.sync()
            print(f"✨ {len(sincronizados)} comandos Slash sincronizados globalmente!")
        except Exception as e:
            print(f"⚠️ Erro ao sincronizar comandos globalmente: {e}")

    bot_inst.setup_hook = setup_hook

    @bot_inst.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
        """Tratamento global para erros em Slash Commands (evita 'O aplicativo não respondeu')."""
        erro_real = getattr(error, "original", error)

        if isinstance(error, app_commands.MissingPermissions):
            perms = ", ".join(error.missing_permissions)
            embed = discord.Embed(
                title="❌ Permissão Negada",
                description=f"Você não possui as permissões necessárias (`{perms}`) para usar este comando.",
                color=Cores.ERRO,
            )
        elif isinstance(error, app_commands.BotMissingPermissions):
            perms = ", ".join(error.missing_permissions)
            embed = discord.Embed(
                title="❌ Permissão Insuficiente do Bot",
                description=f"Eu preciso das permissões `{perms}` neste servidor para executar esta ação.",
                color=Cores.ERRO,
            )
        elif isinstance(error, app_commands.NoPrivateMessage):
            embed = discord.Embed(
                title="⚠️ Apenas em Servidores",
                description="Este comando só pode ser executado dentro de um servidor do Discord.",
                color=Cores.AVISO,
            )
        elif isinstance(error, app_commands.CommandOnCooldown):
            embed = discord.Embed(
                title="⏳ Aguarde um Pouco",
                description=f"Você poderá usar este comando novamente em **{error.retry_after:.1f}s**.",
                color=Cores.AVISO,
            )
        elif isinstance(error, app_commands.CheckFailure):
            embed = discord.Embed(
                title="❌ Acesso Restrito",
                description="Você não atende aos requisitos necessários para executar este comando.",
                color=Cores.ERRO,
            )
        else:
            print(f"⚠️ [Slash Error] /{interaction.command.name if interaction.command else 'desconhecido'}: {erro_real}")
            embed = discord.Embed(
                title="❌ Erro ao Executar Comando",
                description=f"Ocorreu uma falha inesperada:\n`{erro_real}`",
                color=Cores.ERRO,
            )

        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            pass

    @bot_inst.event
    async def on_ready():
        """Disparado quando o bot se conecta com sucesso ao Discord."""
        print("=" * 50)
        print(f"🤖 Bot Conectado: {bot_inst.user.name} (ID: {bot_inst.user.id})")
        print(f"📡 Discord.py Versão: {discord.__version__}")
        print(f"🌐 Servidores Conectados: {len(bot_inst.guilds)}")
        for g in bot_inst.guilds:
            print(f"   🏠 {g.name} (ID: {g.id})")
        prefixo_atual = getattr(bot_inst, "custom_prefix", obter_prefixo_salvo())
        print(f"⚡ Prefixo Atual: {prefixo_atual}")
        print(f"🛡️ Intents Privilegiadas -> MessageContent: {bot_inst.intents.message_content} | Members: {bot_inst.intents.members} | Presences: {bot_inst.intents.presences}")
        print("=" * 50)

        texto_atividade = obter_atividade_texto(prefixo_atual)
        atividade = discord.Game(name=texto_atividade)
        await bot_inst.change_presence(
            status=STATUS_DISCORD,
            activity=atividade,
        )

    @bot_inst.event
    async def on_message(message: discord.Message):
        """Monitora mensagens apenas quando Message Content Intent está ativa."""
        if message.author.bot:
            return

        prefixo_atual = getattr(bot_inst, "custom_prefix", None) or obter_prefixo_salvo()
        if message.content and message.content.startswith(prefixo_atual):
            canal_nome = getattr(message.channel, "name", "DM")
            print(f"⚡ [Comando Recebido] {message.author.name} em #{canal_nome}: '{message.content}'")

        await bot_inst.process_commands(message)

    @bot_inst.before_invoke
    async def auto_deletar_comando(ctx):
        """Apaga automaticamente a mensagem de comandos por texto (nunca em Slash Commands)."""
        if AUTO_DELETE_COMANDOS and getattr(ctx, "interaction", None) is None:
            try:
                if ctx.message:
                    await ctx.message.delete()
            except (discord.Forbidden, discord.NotFound, discord.HTTPException, AttributeError):
                pass

    @bot_inst.event
    async def on_command_completion(ctx):
        """Log de confirmação de comando executado com sucesso."""
        canal_nome = getattr(ctx.channel, "name", "DM")
        tipo = "/" if getattr(ctx, "interaction", None) else "texto"
        print(f"✅ [Comando Executado ({tipo})] '{ctx.command.name}' por {ctx.author.name} em #{canal_nome}")

    @bot_inst.event
    async def on_command_error(ctx, error):
        """Tratamento global de exceções para comandos híbridos e de texto."""
        if hasattr(ctx.command, "on_error"):
            return

        cog = ctx.cog
        if cog and cog._get_overridden_method(cog.cog_command_error) is not None:
            return

        if isinstance(error, commands.CommandNotFound):
            return

        erro_real = getattr(error, "original", error)

        if isinstance(error, commands.NoPrivateMessage):
            embed = discord.Embed(
                title="⚠️ Apenas em Servidores",
                description="Este comando só pode ser utilizado dentro de um servidor.",
                color=Cores.AVISO,
            )
        elif isinstance(error, commands.MissingPermissions):
            embed = discord.Embed(
                title="❌ Sem Permissão",
                description="Você não tem permissão para executar este comando.",
                color=Cores.ERRO,
            )
        elif isinstance(error, commands.BotMissingPermissions):
            embed = discord.Embed(
                title="❌ Permissão Insuficiente do Bot",
                description="O bot não possui as permissões necessárias no servidor para executar esta ação.",
                color=Cores.ERRO,
            )
        elif isinstance(error, commands.MissingRequiredArgument):
            embed = discord.Embed(
                title="❌ Argumento Faltando",
                description=f"Uso incorreto: está faltando o parâmetro `{error.param.name}`.",
                color=Cores.ERRO,
            )
        elif isinstance(error, commands.BadArgument):
            embed = discord.Embed(
                title="❌ Argumento Inválido",
                description="Verifique os valores informados e tente novamente.",
                color=Cores.ERRO,
            )
        elif isinstance(error, commands.CommandOnCooldown):
            embed = discord.Embed(
                title="⏳ Aguarde um Pouco",
                description=f"Tente novamente em **{error.retry_after:.1f}s**.",
                color=Cores.AVISO,
            )
        else:
            print(f"⚠️ Erro no comando '{ctx.command}': {erro_real}")
            embed = discord.Embed(
                title="❌ Erro no Comando",
                description=f"Ocorreu uma falha inesperada:\n`{erro_real}`",
                color=Cores.ERRO,
            )

        try:
            if getattr(ctx, "interaction", None):
                if ctx.interaction.response.is_done():
                    await ctx.interaction.followup.send(embed=embed, ephemeral=True)
                else:
                    await ctx.interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await ctx.send(embed=embed, delete_after=TEMPO_DELETE_ERRO)
        except discord.HTTPException:
            pass


registrar_eventos(bot)


async def carregar_modulos(bot_inst: commands.Bot):
    """Carrega dinamicamente todos os Cogs presentes na pasta 'cogs'."""
    pasta_cogs = diretorio_base / "cogs"

    if not pasta_cogs.exists():
        print(f"❌ Pasta de cogs não encontrada: {pasta_cogs}")
        return

    print("📦 Carregando módulos (Cogs)...")
    for arquivo in sorted(pasta_cogs.glob("*.py")):
        if arquivo.name.startswith("_"):
            continue
        nome_extensao = f"cogs.{arquivo.stem}"
        try:
            await bot_inst.load_extension(nome_extensao)
            print(f"  ✅ Módulo [{arquivo.name}] carregado com sucesso.")
        except Exception as e:
            print(f"  ❌ Falha ao carregar o módulo [{arquivo.name}]: {e}")


async def iniciar_com_fallback(intents_iniciais: discord.Intents):
    """Tenta iniciar o bot; caso faltem Intents Privilegiadas no Portal, faz fallback seguro."""
    global bot
    try:
        async with bot:
            await carregar_modulos(bot)
            await bot.start(TOKEN)
    except discord.errors.PrivilegedIntentsRequired:
        print("=" * 60)
        print("⚠️ AVISO DE CONFORMIDADE DISCORD:")
        print("   Uma ou mais Intents Privilegiadas (Message Content, Members ou Presences)")
        print("   não estão ativadas no Discord Developer Portal.")
        print("   Reiniciando automaticamente no modo seguro (apenas Intents Padrão + Slash Commands '/')!")
        print("=" * 60)

        intents_seguras = discord.Intents.default()
        intents_seguras.guilds = True
        bot = criar_bot(intents_seguras)
        registrar_eventos(bot)
        async with bot:
            await carregar_modulos(bot)
            await bot.start(TOKEN)


async def main():
    """Ponto de entrada assíncrono para inicialização."""
    if not TOKEN or TOKEN == "seu_token_aqui":
        print("❌ ERRO: O Token do bot não foi configurado!")
        print("👉 Preencha o arquivo .env com seu DISCORD_TOKEN.")
        return

    await iniciar_com_fallback(INTENTS)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Bot desligado com sucesso.")
