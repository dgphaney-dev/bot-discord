"""Utilitários compartilhados para painéis Components V2 (JSON, cores, banners e transcripts)."""

import copy
import io
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import discord

COR_PADRAO_V2 = "FF00D4"


def carregar_json_seguro(caminho: Path, padrao: Optional[dict] = None) -> dict:
    """Lê um JSON retornando uma cópia do padrão caso ausente ou corrompido."""
    if not caminho.exists():
        return copy.deepcopy(padrao) if padrao is not None else {}
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
            if isinstance(dados, dict):
                return dados
    except Exception:
        pass
    return copy.deepcopy(padrao) if padrao is not None else {}


def salvar_json_seguro(caminho: Path, dados: dict) -> None:
    """Persiste um dicionário JSON garantindo criação da pasta pai."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)


def cor_from_hex(hex_str: Optional[str], fallback: str = COR_PADRAO_V2) -> discord.Colour:
    """Converte código hexadecimal (com ou sem #) em discord.Colour."""
    limpo = re.sub(r"[^0-9A-Fa-f]", "", hex_str or "")
    if len(limpo) == 6:
        return discord.Colour(int(limpo, 16))
    return discord.Colour(int(fallback, 16))


def resolver_banner_midia(
    cfg: dict, banners_dir: Path
) -> tuple[Optional[str], Optional[discord.File]]:
    """Resolve URL ou arquivo local de banner para uso em MediaGallery."""
    banner_arq = cfg.get("banner_arquivo") or ""
    if banner_arq:
        caminho = banners_dir / banner_arq
        if caminho.exists():
            return f"attachment://{banner_arq}", discord.File(caminho, filename=banner_arq)

    url = (cfg.get("banner_url") or "").strip()
    if url:
        return url, None

    return None, None


async def gerar_transcript_txt(
    canal: discord.TextChannel,
    guild_name: str,
    titulo_doc: str = "TRANSCRIPT",
) -> discord.File:
    """Gera arquivo .txt com o histórico recente do canal privado."""
    linhas = [
        f"=== {titulo_doc} #{canal.name} ===",
        f"Servidor: {guild_name}",
        f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        "=" * 50,
        "",
    ]
    async for msg in canal.history(limit=500, oldest_first=True):
        hora = msg.created_at.strftime("%d/%m/%Y %H:%M")
        conteudo = msg.content or ""
        if msg.embeds and not conteudo:
            conteudo = f"[Embed: {msg.embeds[0].title or 'Sem título'}]"
        elif msg.components and not conteudo:
            conteudo = "[Painel/Card Components V2]"
        if msg.attachments:
            urls = ", ".join(a.url for a in msg.attachments)
            conteudo = f"{conteudo} [Anexos: {urls}]".strip()
        linhas.append(f"[{hora}] {msg.author} ({msg.author.id}): {conteudo}")

    texto = "\n".join(linhas)
    return discord.File(
        io.BytesIO(texto.encode("utf-8")),
        filename=f"transcript-{canal.name}.txt",
    )
