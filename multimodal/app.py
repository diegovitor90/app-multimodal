"""API e página web: uvicorn multimodal.app:app"""

import base64
import logging
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .idiomas import Idioma, traduzir
from .midia import LIMITE_AUDIO, LIMITE_IMAGEM, MidiaInvalida, conferir_audio, preparar_imagem
from .provedores import Analise, Provedor, criar_provedor

registro = logging.getLogger("multimodal")
PAGINA = Path(__file__).parent / "pagina.html"


class Resultado(BaseModel):
    pergunta: str
    analise: Analise
    audio_wav_base64: str | None
    aviso: str | None = None
    provedor: str


def criar_app(provedor: Provedor | None = None) -> FastAPI:
    if provedor is None:
        load_dotenv()
        provedor = criar_provedor()
    app = FastAPI(title="Foto, voz e texto / Photo, voice and text")

    @app.get("/", include_in_schema=False)
    def pagina():
        return FileResponse(PAGINA)

    @app.get("/saude")
    def saude():
        return {"status": "ok", "provedor": provedor.nome}

    # Função síncrona: o FastAPI a roda em outra thread e não trava o servidor.
    @app.post("/analisar", response_model=Resultado)
    def analisar(
        foto: Annotated[UploadFile, File()],
        pergunta: Annotated[str, Form(max_length=1000)] = "",
        audio: Annotated[UploadFile | None, File()] = None,
        idioma: Annotated[Idioma, Form()] = "pt",
    ):
        try:
            # Lê um byte além do limite, o bastante para detectar o excesso.
            imagem = preparar_imagem(foto.file.read(LIMITE_IMAGEM + 1))
            fala, nome = None, ""
            if audio is not None:
                fala = audio.file.read(LIMITE_AUDIO + 1)
                nome = conferir_audio(fala, audio.filename or "")
        except MidiaInvalida as erro:
            raise HTTPException(422, traduzir(idioma, str(erro))) from erro

        try:
            partes = [pergunta.strip()]
            if fala is not None:
                partes.append(provedor.transcrever(fala, nome, idioma))
            texto = "\n".join(p for p in partes if p) or traduzir(idioma, "pergunta_padrao")
            analise = provedor.analisar(imagem, texto, idioma)
        except Exception as erro:
            registro.exception("falha na análise")
            raise HTTPException(502, traduzir(idioma, "ia_falhou")) from erro

        # Sem narração a análise ainda é útil, então a falha vira só um aviso.
        voz, aviso = None, None
        try:
            voz = provedor.narrar(analise.narracao, idioma)
        except Exception:
            registro.exception("falha na narração")
            aviso = traduzir(idioma, "voz_falhou")
        return Resultado(
            pergunta=texto,
            analise=analise,
            audio_wav_base64=base64.b64encode(voz).decode() if voz else None,
            aviso=aviso,
            provedor=provedor.nome,
        )

    return app


app = criar_app()
