"""Validação e preparo dos arquivos enviados."""

import io
import wave
from pathlib import PurePath

from PIL import Image, ImageOps, UnidentifiedImageError

LIMITE_IMAGEM = 10 * 1024 * 1024
LIMITE_AUDIO = 20 * 1024 * 1024
LIMITE_PIXELS = 40_000_000
LADO_MAXIMO = 1568
FORMATOS_IMAGEM = ("JPEG", "PNG", "WEBP")
FORMATOS_AUDIO = {".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm"}


class MidiaInvalida(Exception):
    """O arquivo não pode ser processado. Guarda a chave do texto em idiomas.py."""


def preparar_imagem(dados: bytes) -> bytes:
    """Confere a imagem, reduz o tamanho e remove metadados, como a localização da foto."""
    if len(dados) > LIMITE_IMAGEM:
        raise MidiaInvalida("imagem_grande")
    try:
        with Image.open(io.BytesIO(dados), formats=FORMATOS_IMAGEM) as original:
            if original.width * original.height > LIMITE_PIXELS:
                raise MidiaInvalida("imagem_resolucao")
            imagem = ImageOps.exif_transpose(original).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as erro:
        raise MidiaInvalida("imagem_invalida") from erro
    imagem.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    # Colar numa tela nova garante que nenhum metadado siga junto.
    limpa = Image.new("RGB", imagem.size)
    limpa.paste(imagem)
    saida = io.BytesIO()
    limpa.save(saida, "JPEG", quality=88)
    return saida.getvalue()


def conferir_audio(dados: bytes, nome: str) -> str:
    """Confere o áudio e devolve um nome de arquivo seguro para enviar à API."""
    extensao = PurePath(nome).suffix.lower()
    if extensao not in FORMATOS_AUDIO:
        raise MidiaInvalida("audio_formato")
    if not dados:
        raise MidiaInvalida("audio_vazio")
    if len(dados) > LIMITE_AUDIO:
        raise MidiaInvalida("audio_grande")
    return f"pergunta{extensao}"


def pcm_para_wav(pcm: bytes, taxa: int = 24_000) -> bytes:
    saida = io.BytesIO()
    with wave.open(saida, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        arquivo.writeframes(pcm)
    return saida.getvalue()
