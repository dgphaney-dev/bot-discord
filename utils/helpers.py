import asyncio
import json
from pathlib import Path
import re
import discord
from config import BOT_OWNER_IDS, Cores
from utils.v2_helpers import carregar_json_seguro, salvar_json_seguro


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


def tem_permissao_acao(interaction: discord.Interaction, acao: str) -> bool:
    """
    Verifica se o usuário da interação tem permissão para a ação especificada.
    Regra estrita:
    - O usuário precisa possuir o cargo configurado para a ação ou o cargo geral de Staff.
    """
    guild = getattr(interaction, "guild", None)
    usuario = getattr(interaction, "user", None) or getattr(interaction, "author", None)
    if not guild or not usuario or not hasattr(usuario, "roles"):
        return False

    acao_limpa = acao.lower().strip()
    guild_id = guild.id
    roles_ids = {role.id for role in usuario.roles}

    cargo_staff_id = obter_cargo_permissao(guild_id, "staff")
    if cargo_staff_id and cargo_staff_id in roles_ids:
        return True

    cargo_id = obter_cargo_permissao(guild_id, acao_limpa)
    if cargo_id and cargo_id in roles_ids:
        return True

    return False


def tem_permissao_mute(interaction: discord.Interaction) -> bool:
    """Atalho de compatibilidade para verificar permissão de mute."""
    return tem_permissao_acao(interaction, "mute")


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


async def responder_interacao(
    interaction: discord.Interaction,
    content: str | None = None,
    *,
    embed: discord.Embed | None = None,
    view: discord.ui.View | None = None,
    ephemeral: bool = False,
    auto_delete: float | None = None,
):
    """
    Envia resposta de forma segura em qualquer Slash Command (com ou sem defer prévio).
    Se auto_delete > 0 e ephemeral=False, apaga a resposta após o tempo especificado.
    """
    kwargs = {"ephemeral": ephemeral}
    if content is not None:
        kwargs["content"] = content
    if embed is not None:
        kwargs["embed"] = embed
    if view is not None:
        kwargs["view"] = view

    if interaction.response.is_done():
        msg = await interaction.followup.send(**kwargs, wait=bool(auto_delete and not ephemeral))
    else:
        await interaction.response.send_message(**kwargs)
        msg = None

    if auto_delete and not ephemeral:
        async def _apagar_depois():
            await asyncio.sleep(auto_delete)
            try:
                if msg is not None:
                    await msg.delete()
                else:
                    await interaction.delete_original_response()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

        asyncio.create_task(_apagar_depois())

    return msg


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


ARQUIVO_BOT_OWNERS = Path(__file__).resolve().parent.parent / "data" / "bot_owners.json"


def carregar_bot_owners() -> list[int]:
    """Retorna a lista deduplicada de IDs extras autorizados como Owner do bot."""
    dados = carregar_json_seguro(ARQUIVO_BOT_OWNERS, {"owners": []})
    brutos = dados.get("owners", [])
    if not isinstance(brutos, list):
        return []
    ids: list[int] = []
    for item in brutos:
        try:
            uid = int(item)
        except (TypeError, ValueError):
            continue
        if uid > 0 and uid not in ids:
            ids.append(uid)
    return ids


def salvar_bot_owners(owners: list[int]) -> list[int]:
    """Persiste a lista deduplicada de IDs extras de Owner do bot."""
    ids_limpos: list[int] = []
    for item in owners:
        try:
            uid = int(item)
        except (TypeError, ValueError):
            continue
        if uid > 0 and uid not in ids_limpos:
            ids_limpos.append(uid)
    salvar_json_seguro(ARQUIVO_BOT_OWNERS, {"owners": ids_limpos})
    return ids_limpos


async def obter_app_owner_ids(bot) -> list[int]:
    """Obtém os IDs dos donos da aplicação no Discord Developer Portal."""
    ids: list[int] = []
    if getattr(bot, "owner_id", None):
        ids.append(int(bot.owner_id))
    if getattr(bot, "owner_ids", None):
        for uid in bot.owner_ids:
            uid_int = int(uid)
            if uid_int not in ids:
                ids.append(uid_int)
    if ids:
        return ids

    try:
        app_info = await bot.application_info()
    except Exception:
        return ids

    if getattr(app_info, "team", None) and getattr(app_info.team, "members", None):
        for membro in app_info.team.members:
            if membro.id not in ids:
                ids.append(membro.id)
    elif getattr(app_info, "owner", None):
        ids.append(app_info.owner.id)
    return ids


async def eh_dono_principal_bot(bot, user: discord.abc.User) -> bool:
    """Verifica se o usuário é dono no Developer Portal ou está em BOT_OWNER_IDS."""
    if user.id in BOT_OWNER_IDS:
        return True
    try:
        return bool(await bot.is_owner(user))
    except Exception:
        return False


async def eh_owner_bot(bot, user: discord.abc.User) -> bool:
    """Verifica se o usuário tem permissão de Owner do bot (principal ou lista /bot_owner)."""
    if await eh_dono_principal_bot(bot, user):
        return True
    return user.id in carregar_bot_owners()
