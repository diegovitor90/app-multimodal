"""Modelos de visão, transcrição e voz."""

import base64
import io
import os
from typing import Protocol

from PIL import Image
from pydantic import BaseModel, Field

from .idiomas import Idioma, traduzir
from .midia import pcm_para_wav


class Analise(BaseModel):
    titulo: str = Field(description="Título curto para a foto")
    descricao: str = Field(description="Resposta completa à pergunta")
    objetos: list[str] = Field(description="Principais elementos visíveis")
    texto_na_imagem: str | None = Field(description="Texto legível na foto, se houver")
    narracao: str = Field(description="Versão falada da resposta")


class Provedor(Protocol):
    nome: str

    def transcrever(self, audio: bytes, nome: str, idioma: Idioma) -> str: ...
    def analisar(self, imagem: bytes, pergunta: str, idioma: Idioma) -> Analise: ...
    def narrar(self, texto: str, idioma: Idioma) -> bytes | None: ...


class ProvedorOpenAI:
    nome = "openai"

    def __init__(self, cliente=None):
        from openai import OpenAI

        self._cliente = cliente or OpenAI(timeout=90, max_retries=2)
        self._visao = os.getenv("MODELO_VISAO", "gpt-6-luna")
        self._transcricao = os.getenv("MODELO_TRANSCRICAO", "gpt-transcribe")
        self._voz = os.getenv("MODELO_VOZ", "gpt-realtime-2.1-mini")

    def transcrever(self, audio: bytes, nome: str, idioma: Idioma) -> str:
        resposta = self._cliente.audio.transcriptions.create(
            model=self._transcricao, file=(nome, audio), languages=[idioma]
        )
        return resposta.text.strip()

    def analisar(self, imagem: bytes, pergunta: str, idioma: Idioma) -> Analise:
        endereco = "data:image/jpeg;base64," + base64.b64encode(imagem).decode()
        resposta = self._cliente.responses.parse(
            model=self._visao,
            instructions=traduzir(idioma, "instrucoes"),
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": pergunta},
                        {"type": "input_image", "image_url": endereco, "detail": "auto"},
                    ],
                }
            ],
            text_format=Analise,
        )
        if resposta.output_parsed is None:
            raise RuntimeError("O modelo não devolveu uma análise.")
        return resposta.output_parsed

    def narrar(self, texto: str, idioma: Idioma) -> bytes:
        """Gera a voz pela Realtime API, que substitui os modelos tts-1 e gpt-4o-mini-tts."""
        audio = bytearray()
        with self._cliente.realtime.connect(model=self._voz) as conexao:
            conexao.response.create(
                response={
                    "output_modalities": ["audio"],
                    "audio": {
                        "output": {
                            "format": {"type": "audio/pcm", "rate": 24000},
                            "voice": os.getenv("VOZ", "marin"),
                        }
                    },
                    "instructions": traduzir(idioma, "leitura"),
                    "input": [
                        {
                            "type": "message",
                            "role": "user",
                            "content": [{"type": "input_text", "text": texto}],
                        }
                    ],
                }
            )
            for evento in conexao:
                if evento.type == "response.output_audio.delta":
                    audio += base64.b64decode(evento.delta)
                elif evento.type == "error":
                    raise RuntimeError(f"Falha na narração: {evento.error.message}")
                elif evento.type == "response.done":
                    if evento.response.status != "completed":
                        raise RuntimeError(f"Narração incompleta: {evento.response.status}")
                    break
        if not audio:
            raise RuntimeError("A narração voltou vazia.")
        return pcm_para_wav(bytes(audio))


class ProvedorDemonstracao:
    """Funciona sem chave: mede a imagem, mas não entende o conteúdo dela."""

    nome = "demonstracao"

    def transcrever(self, audio: bytes, nome: str, idioma: Idioma) -> str:
        return traduzir(idioma, "demo_audio")

    def analisar(self, imagem: bytes, pergunta: str, idioma: Idioma) -> Analise:
        with Image.open(io.BytesIO(imagem)) as foto:
            largura, altura = foto.size
            brilho = foto.convert("L").resize((1, 1)).getpixel((0, 0))
        formato = "horizontal" if largura > altura else "vertical"
        formato = "quadrada" if largura == altura else formato
        luz = "clara" if brilho > 150 else "escura" if brilho < 90 else "media"
        frase = traduzir(
            idioma,
            "demo_frase",
            formato=traduzir(idioma, formato),
            luz=traduzir(idioma, luz),
            largura=largura,
            altura=altura,
        )
        return Analise(
            titulo=traduzir(idioma, "demo_titulo"),
            descricao=f"{frase} {traduzir(idioma, 'demo_chave')}",
            objetos=[],
            texto_na_imagem=None,
            narracao=frase,
        )

    def narrar(self, texto: str, idioma: Idioma) -> None:
        return None  # a página usa a voz do próprio navegador


def criar_provedor() -> Provedor:
    return ProvedorOpenAI() if os.getenv("OPENAI_API_KEY") else ProvedorDemonstracao()
