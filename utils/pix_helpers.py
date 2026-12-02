"""Utilitários para parsing de valores em BRL, geração de PIX Copia e Cola (BR Code EMV) e QR Code."""

import io
import re
import unicodedata
from typing import Optional


def normalizar_ascii_pix(texto: str, max_len: int) -> str:
    """Remove acentos e caracteres inválidos preservando ASCII limpo no padrão EMV."""
    sem_acentos = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^A-Za-z0-9 ]", "", sem_acentos).strip()
    return (limpo or "SERVIDOR")[:max_len]


def normalizar_chave_pix(chave: str) -> str:
    """Normaliza formatação comum de chaves CPF/CNPJ mantendo e-mail, telefone e EVP válidos."""
    bruta = (chave or "").strip()
    if not bruta:
        return ""
    if re.fullmatch(r"\d{3}\.\d{3}\.\d{3}-\d{2}", bruta) or re.fullmatch(
        r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}", bruta
    ):
        return re.sub(r"\D", "", bruta)
    if "@" in bruta or re.fullmatch(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
        bruta,
    ):
        return bruta.lower()
    return bruta


def parse_valor_brl(valor_raw: object) -> Optional[float]:
    """Converte strings como 'R$ 1.000,50', '50,00' ou '3000' para float."""
    if isinstance(valor_raw, (int, float)):
        val = float(valor_raw)
        return val if val > 0 else None

    s = str(valor_raw or "").strip()
    s = re.sub(r"[^0-9.,]", "", s)
    if not s:
        return None

    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")

    try:
        num = float(s)
        return round(num, 2) if num > 0 else None
    except ValueError:
        return None


def formatar_brl(valor: float) -> str:
    """Formata float em moeda brasileira sem prefixo (ex: 1.250,00)."""
    inteiro, frac = f"{valor:.2f}".split(".")
    inteiro_pts = f"{int(inteiro):,}".replace(",", ".")
    return f"{inteiro_pts},{frac}"


def calcula_crc16_ccitt(payload: str) -> str:
    """Calcula CRC16-CCITT-FALSE (polinômio 0x1021, inicial 0xFFFF)."""
    crc = 0xFFFF
    for char in payload:
        crc ^= ord(char) << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def gerar_pix_copia_cola(
    chave_pix: str,
    beneficiario: str = "SERVIDOR DISCORD",
    cidade: str = "SAO PAULO",
    valor: Optional[float] = None,
    txid: str = "***",
) -> Optional[str]:
    """Monta a string oficial EMV BR Code do PIX com CRC16 válido."""
    chave = normalizar_chave_pix(chave_pix)
    if not chave or len(chave) > 77:
        return None

    nome = normalizar_ascii_pix(beneficiario or "SERVIDOR DISCORD", 25).upper()
    cid = normalizar_ascii_pix(cidade or "SAO PAULO", 15).upper()
    txid_limpo = re.sub(r"[^A-Za-z0-9*]", "", txid or "***")[:25] or "***"

    gui = "0014br.gov.bcb.pix"
    key_field = f"01{len(chave):02d}{chave}"
    merchant_account = f"26{len(gui + key_field):02d}{gui}{key_field}"

    amount_field = ""
    if valor is not None and valor > 0:
        amount_str = f"{valor:.2f}"
        amount_field = f"54{len(amount_str):02d}{amount_str}"

    txid_field = f"05{len(txid_limpo):02d}{txid_limpo}"
    additional_data = f"62{len(txid_field):02d}{txid_field}"

    sem_crc = (
        "000201"
        + merchant_account
        + "52040000"
        + "5303986"
        + amount_field
        + "5802BR"
        + f"59{len(nome):02d}{nome}"
        + f"60{len(cid):02d}{cid}"
        + additional_data
        + "6304"
    )
    return sem_crc + calcula_crc16_ccitt(sem_crc)


def gerar_qrcode_pix_bytes(payload_pix: str) -> Optional[bytes]:
    """Gera imagem PNG de QR Code de alto contraste a partir do BR Code PIX."""
    if not payload_pix:
        return None
    try:
        import qrcode
    except ImportError:
        return None

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(payload_pix)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
