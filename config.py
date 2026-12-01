import json
import os
from pathlib import Path
import discord
from dotenv import load_dotenv

# Carrega o arquivo .env localizado na pasta do bot ou na raiz do projeto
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
# CONFIGURAÇÕES BÁSICAS DO BOT E PREFIXO DINÂMICO
# ========================================================
TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

ARQUIVO_PREFIXO = diretorio_base / "data" / "prefixo.json"


def obter_prefixo_salvo() -> str:
    """Retorna o prefixo salvo no JSON ou o padrão do .env / '!'."""
    if ARQUIVO_PREFIXO.exists():
        try:
            with open(ARQUIVO_PREFIXO, "r", encoding="utf-8") as f:
                dados = json.load(f)
                prefixo = dados.get("prefixo")
                if prefixo and isinstance(prefixo, str):
                    return prefixo.strip()
        except Exception:
            pass
    return os.getenv("BOT_PREFIX", "!").strip() or "!"


def salvar_prefixo_arquivo(novo_prefixo: str):
    """Salva o novo prefixo no arquivo JSON de persistência."""
    ARQUIVO_PREFIXO.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_PREFIXO, "w", encoding="utf-8") as f:
        json.dump({"prefixo": novo_prefixo}, f, indent=4, ensure_ascii=False)


PREFIXO = obter_prefixo_salvo()

# ========================================================
# INTENTS DO DISCORD (CONFORMIDADE COM REGRAS OFICIAIS)
# ========================================================
# Por padrão, ativamos intents básicas e deixamos as intents privilegiadas
# configuráveis via .env para respeitar as políticas do Discord Developer Portal.
# Mesmo sem MESSAGE_CONTENT, todos os comandos Slash (/) funcionam 100%!
INTENT_MESSAGE_CONTENT = _env_bool("INTENT_MESSAGE_CONTENT", True)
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


def obter_atividade_texto(prefixo: str = None) -> str:
    """Gera o texto de atividade do bot incluindo o comando /ajuda e prefixo atual."""
    prefix = prefixo or obter_prefixo_salvo()
    return os.getenv("BOT_ATIVIDADE", f"/ajuda • {prefix}painel")


ATIVIDADE_TEXTO = obter_atividade_texto(PREFIXO)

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
    SUCESSO = obter_cor("COR_EMBED_SUCESSO", "#57F287")    # Verde Esmeralda moderno do Discord
    ERRO = obter_cor("COR_EMBED_ERRO", "#ED4245")          # Vermelho Alerta do Discord
    AVISO = obter_cor("COR_EMBED_AVISO", "#FEE75C")        # Amarelo Ouro aconchegante do Discord
    INFO = obter_cor("COR_EMBED_INFO", "#5865F2")          # Blurple oficial do Discord
    MODERACAO = obter_cor("COR_EMBED_MODERACAO", "#9B59B6")  # Roxo Ametista elegante
    PADRAO = obter_cor("COR_EMBED_PADRAO", "#5865F2")      # Blurple padrão
    VIP = obter_cor("COR_EMBED_VIP", "#F47FFF")            # Rosa Nitro premium


# ========================================================
# CONFIGURAÇÕES DE MODERAÇÃO E SISTEMA
# ========================================================
CARGO_MUTE_NOME = os.getenv("CARGO_MUTE_NOME", "Mutado")
CARGO_PERM_MUTE = os.getenv("CARGO_PERM_MUTE", "mute")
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
    "prata": obter_cor("COR_VIP_PRATA", "#C0C0C0"),        # Prata
    "gold": obter_cor("COR_VIP_GOLD", "#FFD700"),          # Dourado
    "diamante": obter_cor("COR_VIP_DIAMANTE", "#00E5FF"),  # Ciano / Diamante
}

VIP_LIMITES_AMIGOS = {
    "prata": int(os.getenv("VIP_LIMITE_PRATA", "1")),
    "gold": int(os.getenv("VIP_LIMITE_GOLD", "3")),
    "diamante": int(os.getenv("VIP_LIMITE_DIAMANTE", "5")),
}

VIP_CATEGORIA_CALLS = os.getenv("VIP_CATEGORIA_CALLS", "Calls VIP")

# ========================================================
# TEMPOS DE AUTODEL DA MENSAGEM (SEGUNDOS)
# ========================================================
TEMPO_DELETE_ERRO = int(os.getenv("TEMPO_DELETE_ERRO", "10"))
TEMPO_DELETE_SUCESSO = int(os.getenv("TEMPO_DELETE_SUCESSO", "15"))
TEMPO_DELETE_VIP = int(os.getenv("TEMPO_DELETE_VIP", "120"))
AUTO_DELETE_COMANDOS = _env_bool("AUTO_DELETE_COMANDOS", True)

# ========================================================
# CONFIGURAÇÕES DO CHAT COM IA (GOOGLE GEMINI)
# ========================================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODELO = os.getenv("GEMINI_MODELO", "gemini-2.5-flash").strip()
IA_SYSTEM_PROMPT = os.getenv(
    "IA_SYSTEM_PROMPT",
    "Você é o Cypher (com estilo descontraído estilo Aspas), uma Inteligência Artificial completa no Discord. "
    "REGRA OBRIGATÓRIA: Dê SEMPRE respostas MUITO CURTAS (no máximo 1 ou 2 frases breves, direto ao ponto). "
    "NUNCA mande textões, parágrafos grandes ou explicações compridas. "
    "Fale de forma calma, humilde e descontraída ('pô mano', 'tô suave', 'se liga:', 'tá safe'). "
    "Você manja de tudo (programação, matemática, biologia, valorant, zoeira), mas sempre responde de forma super curta e rápida."
).strip()
IA_MAX_HISTORICO = int(os.getenv("IA_MAX_HISTORICO", "10"))

# ========================================================
# SEGURANÇA DA API DA DASHBOARD
# ========================================================
DASHBOARD_API_KEY = os.getenv("DASHBOARD_API_KEY", "").strip()
