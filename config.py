import os
from pathlib import Path
import discord
from dotenv import load_dotenv

# Carrega o arquivo .env localizado na pasta do bot
diretorio_base = Path(__file__).resolve().parent
caminho_env = diretorio_base / ".env"
load_dotenv(dotenv_path=caminho_env)


def _env_bool(nome: str, padrao: bool) -> bool:
    """Converte variável de ambiente booleana com fallback seguro."""
    valor = os.getenv(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in ("true", "1", "sim", "yes", "on")


# ========================================================
# CONFIGURAÇÕES BÁSICAS DO BOT (100% SLASH COMMANDS '/')
# ========================================================
TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

# ========================================================
# INTENTS DO DISCORD (CONFORMIDADE COM REGRAS OFICIAIS)
# ========================================================
# Comandos Slash (/) não precisam de Message Content Intent!
# Deixamos false por padrão para total conformidade com o Discord Developer Portal.
INTENT_MESSAGE_CONTENT = _env_bool("INTENT_MESSAGE_CONTENT", False)
INTENT_MEMBERS = _env_bool("INTENT_MEMBERS", True)
INTENT_PRESENCES = _env_bool("INTENT_PRESENCES", False)

INTENTS = discord.Intents.default()
INTENTS.guilds = True
INTENTS.message_content = INTENT_MESSAGE_CONTENT
INTENTS.members = INTENT_MEMBERS
INTENTS.presences = INTENT_PRESENCES

# ========================================================
# STATUS E PRESENÇA DO BOT
# ========================================================
STATUS_TIPO = os.getenv("BOT_STATUS", "online").lower()
STATUS_MAPA = {
    "online": discord.Status.online,
    "idle": discord.Status.idle,
    "dnd": discord.Status.dnd,
    "invisivel": discord.Status.invisible,
    "invisible": discord.Status.invisible,
}
STATUS_DISCORD = STATUS_MAPA.get(STATUS_TIPO, discord.Status.online)


def obter_atividade_texto() -> str:
    """Gera o texto de atividade do bot destacando os comandos Slash (/)."""
    valor_env = os.getenv("BOT_ATIVIDADE", "").strip()
    if valor_env and "prefixo" not in valor_env.lower():
        return valor_env
    return "/ajuda • Comandos Slash"


ATIVIDADE_TEXTO = obter_atividade_texto()

# ========================================================
# FUNÇÃO AUXILIAR PARA PARSE DE CORES HEXADECIMAIS
# ========================================================
def obter_cor(env_var: str, fallback_hex: str) -> discord.Color:
    """Lê um código hexadecimal do .env ou usa o padrão se inválido."""
    valor = os.getenv(env_var, fallback_hex).strip()
    if not valor.startswith("#"):
        valor = f"#{valor}"
    try:
        return discord.Color.from_str(valor)
    except ValueError:
        return discord.Color.from_str(fallback_hex)


# ========================================================
# PALETA DE CORES PARA EMBEDS (CONFIGURÁVEL NO .ENV)
# ========================================================
class Cores:
    SUCESSO = obter_cor("COR_EMBED_SUCESSO", "#57F287")
    ERRO = obter_cor("COR_EMBED_ERRO", "#ED4245")
    AVISO = obter_cor("COR_EMBED_AVISO", "#FEE75C")
    INFO = obter_cor("COR_EMBED_INFO", "#5865F2")
    MODERACAO = obter_cor("COR_EMBED_MODERACAO", "#9B59B6")
    PADRAO = obter_cor("COR_EMBED_PADRAO", "#5865F2")
    VIP = obter_cor("COR_EMBED_VIP", "#F47FFF")


# ========================================================
# CONFIGURAÇÕES DE MODERAÇÃO E SISTEMA
# ========================================================
CARGO_MUTE_NOME = os.getenv("CARGO_MUTE_NOME", "Mutado")
LIMITE_PURGE_MAX = int(os.getenv("LIMITE_PURGE_MAX", "500"))

# ========================================================
# CONFIGURAÇÕES DO SISTEMA VIP
# ========================================================
VIP_CARGOS = {
    "prata": os.getenv("VIP_CARGO_PRATA", "VIP Prata"),
    "gold": os.getenv("VIP_CARGO_GOLD", "VIP Gold"),
    "diamante": os.getenv("VIP_CARGO_DIAMANTE", "VIP Diamante"),
}

VIP_CORES = {
    "prata": obter_cor("COR_VIP_PRATA", "#C0C0C0"),
    "gold": obter_cor("COR_VIP_GOLD", "#FFD700"),
    "diamante": obter_cor("COR_VIP_DIAMANTE", "#00E5FF"),
}

VIP_LIMITES_AMIGOS = {
    "prata": int(os.getenv("VIP_LIMITE_PRATA", "1")),
    "gold": int(os.getenv("VIP_LIMITE_GOLD", "3")),
    "diamante": int(os.getenv("VIP_LIMITE_DIAMANTE", "5")),
}

VIP_CATEGORIA_CALLS = os.getenv("VIP_CATEGORIA_CALLS", "Calls VIP")

# ========================================================
# TEMPOS DE REFERÊNCIA (SEGUNDOS)
# ========================================================
TEMPO_DELETE_ERRO = int(os.getenv("TEMPO_DELETE_ERRO", "10"))
TEMPO_DELETE_SUCESSO = int(os.getenv("TEMPO_DELETE_SUCESSO", "15"))
TEMPO_DELETE_VIP = int(os.getenv("TEMPO_DELETE_VIP", "120"))

# ========================================================
# CONFIGURAÇÕES DO CHAT COM IA (GOOGLE GEMINI)
# ========================================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODELO = os.getenv("GEMINI_MODELO", "gemini-2.5-flash").strip()
IA_SYSTEM_PROMPT = os.getenv(
    "IA_SYSTEM_PROMPT",
    "Você é o Cypher, uma Inteligência Artificial completa no Discord. "
    "REGRA OBRIGATÓRIA: Dê SEMPRE respostas MUITO CURTAS (no máximo 1 ou 2 frases breves, direto ao ponto). "
    "NUNCA mande textões, parágrafos grandes ou explicações compridas. "
    "Fale de forma calma, humilde e descontraída. "
    "Você manja de tudo (programação, matemática, biologia, valorant, zoeira), mas sempre responde de forma super curta e rápida."
).strip()
IA_MAX_HISTORICO = int(os.getenv("IA_MAX_HISTORICO", "10"))

# ========================================================
# SEGURANÇA DA API DA DASHBOARD
# ========================================================
DASHBOARD_API_KEY = os.getenv("DASHBOARD_API_KEY", "").strip()


def _parse_ids_env(*nomes_variaveis: str) -> list[int]:
    """Extrai IDs numéricos de variáveis de ambiente separadas por vírgula ou espaço."""
    ids: list[int] = []
    for nome in nomes_variaveis:
        bruto = os.getenv(nome, "").replace(";", ",").replace(" ", ",")
        for parte in bruto.split(","):
            parte = parte.strip()
            if parte.isdigit():
                uid = int(parte)
                if uid not in ids:
                    ids.append(uid)
    return ids


# ========================================================
# OWNERS DO BOT (ACESSO AO PERFIL GLOBAL E /bot_owner)
# ========================================================
BOT_OWNER_IDS: list[int] = _parse_ids_env("BOT_OWNER_IDS", "BOT_OWNER_ID")
