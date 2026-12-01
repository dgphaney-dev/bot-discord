import json
from pathlib import Path
import re
import discord
from config import Cores


def converter_tempo(tempo_str: str) -> int | None:
    """
    Converte uma string de tempo (ex: '30s', '15m', '2h', '1d') em segundos.
    Retorna None se o formato for inválido.
    """
    if not isinstance(tempo_str, str):
        return None

    tempo_str = tempo_str.strip().lower()
    match = re.match(r"^(\d+)([smhd])$", tempo_str)
    if not match:
        return None

    quantidade = int(match.group(1))
    unidade = match.group(2)

    fatores = {
        "s": 1,
        "m": 60,
        "h": 3600,
        "d": 86400
    }

    return quantidade * fatores.get(unidade, 0)


def formatar_segundos(segundos: int) -> str:
    """Formata um valor em segundos para texto legível."""
    if segundos >= 86400 and segundos % 86400 == 0:
        dias = segundos // 86400
        return f"{dias} dia(s)"
    if segundos >= 3600 and segundos % 3600 == 0:
        horas = segundos // 3600
        return f"{horas} hora(s)"
    if segundos >= 60 and segundos % 60 == 0:
        minutos = segundos // 60
        return f"{minutos} minuto(s)"
    return f"{segundos} segundo(s)"


# ========================================================
# SISTEMA DE PERMISSÕES CONFIGURÁVEIS POR CARGO
# ========================================================
ARQUIVO_PERMISSOES = Path(__file__).resolve().parent.parent / "data" / "permissoes.json"


def carregar_permissoes() -> dict:
    """Carrega o mapa de permissões salvas por servidor."""
    if not ARQUIVO_PERMISSOES.exists():
        return {}
    try:
        with open(ARQUIVO_PERMISSOES, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_permissoes(dados: dict):
    """Salva o mapa de permissões no arquivo JSON."""
    ARQUIVO_PERMISSOES.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_PERMISSOES, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)


def obter_cargo_permissao(guild_id: int, acao: str) -> int | None:
    """Retorna o ID do cargo configurado para uma determinada ação."""
    dados = carregar_permissoes()
    return dados.get(str(guild_id), {}).get(acao.lower())


def tem_permissao_acao(ctx_ou_interacao, acao: str) -> bool:
    """
    Verifica se o autor do comando/interação tem permissão para a ação especificada.
    Compatível com commands.Context (prefixo/hybrid) e discord.Interaction.
    Regra estrita:
    - O usuário precisa possuir o cargo configurado para a ação ou o cargo geral de Staff.
    """
    guild = getattr(ctx_ou_interacao, "guild", None)
    usuario = getattr(ctx_ou_interacao, "author", None) or getattr(ctx_ou_interacao, "user", None)
    if not guild or not usuario or not hasattr(usuario, "roles"):
        return False

    acao_limpa = acao.lower().strip()
    guild_id = guild.id
    roles_ids = {role.id for role in usuario.roles}

    # 1. Verifica se possui o cargo geral de Staff configurado
    cargo_staff_id = obter_cargo_permissao(guild_id, "staff")
    if cargo_staff_id and cargo_staff_id in roles_ids:
        return True

    # 2. Verifica se possui o cargo configurado especificamente para essa ação
    cargo_id = obter_cargo_permissao(guild_id, acao_limpa)
    if cargo_id and cargo_id in roles_ids:
        return True

    return False


def tem_permissao_mute(ctx_ou_interacao) -> bool:
    """Atalho de compatibilidade para verificar permissão de mute."""
    return tem_permissao_acao(ctx_ou_interacao, "mute")


def obter_avatar_url(usuario) -> str | None:
    """Retorna de forma segura a URL do avatar de um membro ou usuário."""
    if usuario is None:
        return None

    if hasattr(usuario, "display_avatar") and usuario.display_avatar:
        return usuario.display_avatar.url
    if hasattr(usuario, "avatar") and usuario.avatar:
        return usuario.avatar.url
    if hasattr(usuario, "default_avatar") and usuario.default_avatar:
        if hasattr(usuario.default_avatar, "url"):
            return usuario.default_avatar.url
        return str(usuario.default_avatar)
    return None


async def tentar_deletar_mensagem(ctx):
    """
    Tenta deletar a mensagem original apenas em comandos de texto (prefixo).
    Ignora com segurança quando chamado via Slash Command (interaction).
    """
    if getattr(ctx, "interaction", None) is not None:
        return
    try:
        if getattr(ctx, "message", None):
            await ctx.message.delete()
    except (discord.Forbidden, discord.NotFound, discord.HTTPException, AttributeError):
        pass


async def enviar_resposta(
    ctx,
    content: str | None = None,
    *,
    embed: discord.Embed | None = None,
    view: discord.ui.View | None = None,
    ephemeral: bool = False,
    delete_after: float | None = None,
):
    """
    Envia resposta de forma padronizada para comandos Hybrid (Slash e Prefixo):
    - Em Slash Command: respeita `ephemeral` e evita `delete_after` em mensagens efêmeras.
    - Em Comando de Prefixo: aplica `delete_after` para manter o chat limpo.
    """
    kwargs = {}
    if content is not None:
        kwargs["content"] = content
    if embed is not None:
        kwargs["embed"] = embed
    if view is not None:
        kwargs["view"] = view

    is_slash = getattr(ctx, "interaction", None) is not None
    if is_slash:
        kwargs["ephemeral"] = ephemeral
        if not ephemeral and delete_after is not None:
            kwargs["delete_after"] = delete_after
    else:
        if delete_after is not None:
            kwargs["delete_after"] = delete_after

    return await ctx.send(**kwargs)


def criar_embed_erro(titulo: str, descricao: str) -> discord.Embed:
    """Helper para padronizar embeds de erro."""
    return discord.Embed(
        title=f"❌ {titulo}",
        description=descricao,
        color=Cores.ERRO
    )


def criar_embed_sucesso(titulo: str, descricao: str) -> discord.Embed:
    """Helper para padronizar embeds de sucesso."""
    return discord.Embed(
        title=f"✅ {titulo}",
        description=descricao,
        color=Cores.SUCESSO
    )
