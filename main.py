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
    ATIVIDADE_TEXTO,
    Cores,
    INTENTS,
    STATUS_DISCORD,
    TOKEN,
)


def _sem_prefixo(bot_instance, message):
    """Desabilita totalmente comandos por prefixo; o bot opera 100% via Slash (/)."""
    return []


def criar_bot(intents: discord.Intents) -> commands.Bot:
    """Instancia o Bot operando 100% com Slash Commands (/) e menções seguras."""
    return commands.Bot(
        command_prefix=_sem_prefixo,
        intents=intents,
        help_command=None,
        allowed_mentions=discord.AllowedMentions(
            everyone=False,
            roles=False,
            users=True,
            replied_user=False,
        ),
    )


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
        """Tratamento global para erros em Slash Commands."""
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
            nome_cmd = interaction.command.name if interaction.command else "desconhecido"
            print(f"⚠️ [Slash Error] /{nome_cmd}: {erro_real}")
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
    async def on_app_command_completion(interaction: discord.Interaction, command: app_commands.Command):
        """Log de confirmação de Slash Command executado com sucesso."""
        canal_nome = getattr(interaction.channel, "name", "DM")
        print(f"✅ [Slash /] '/{command.name}' por {interaction.user.name} em #{canal_nome}")

    @bot_inst.event
    async def on_ready():
        """Disparado quando o bot se conecta com sucesso ao Discord."""
        print("=" * 50)
        print(f"🤖 Bot Conectado: {bot_inst.user.name} (ID: {bot_inst.user.id})")
        print(f"📡 Discord.py Versão: {discord.__version__}")
        print(f"🌐 Servidores Conectados: {len(bot_inst.guilds)}")
        for g in bot_inst.guilds:
            print(f"   🏠 {g.name} (ID: {g.id})")
        print("⚡ Modo de Comandos: 100% Slash Commands (/) — Sem prefixo")
        print(f"🛡️ Intents -> MessageContent: {bot_inst.intents.message_content} | Members: {bot_inst.intents.members} | Presences: {bot_inst.intents.presences}")
        print("=" * 50)

        atividade = discord.Game(name=ATIVIDADE_TEXTO)
        await bot_inst.change_presence(
            status=STATUS_DISCORD,
            activity=atividade,
        )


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


async def iniciar_com_fallback():
    """Tenta iniciar o bot; caso faltem Intents Privilegiadas no Portal, faz fallback seguro."""
    global bot
    try:
        async with bot:
            await carregar_modulos(bot)
            await bot.start(TOKEN)
    except discord.errors.PrivilegedIntentsRequired:
        print("=" * 60)
        print("⚠️ AVISO DE CONFORMIDADE DISCORD:")
        print("   Uma ou mais Intents Privilegiadas (Members ou Presences)")
        print("   não estão ativadas no Discord Developer Portal.")
        print("   Reiniciando automaticamente no modo seguro (Intents Padrão + Slash Commands '/')!")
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

    await iniciar_com_fallback()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Bot desligado com sucesso.")
