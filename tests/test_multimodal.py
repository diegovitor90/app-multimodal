"""Testes sem rede e sem chave."""

import base64
import io
import wave
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from multimodal.app import criar_app
from multimodal.idiomas import TEXTOS
from multimodal.midia import LADO_MAXIMO, MidiaInvalida, preparar_imagem
from multimodal.provedores import (
    Analise,
    ProvedorDemonstracao,
    ProvedorOpenAI,
)

ANALISE = Analise(
    titulo="Placa", descricao="Uma placa.", objetos=["placa"], texto_na_imagem=None, narracao="Oi."
)


def foto(tamanho=(64, 48), formato="PNG", **opcoes) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", tamanho, "white").save(saida, formato, **opcoes)
    return saida.getvalue()


class Falso:
    nome = "falso"

    def __init__(self, falha=None):
        self.falha, self.perguntas = falha, []

    def transcrever(self, audio, nome, idioma):
        return "o que é isso?"

    def analisar(self, imagem, pergunta, idioma):
        if self.falha == "analise":
            raise RuntimeError("segredo interno")
        self.perguntas.append(pergunta)
        return ANALISE

    def narrar(self, texto, idioma):
        if self.falha == "voz":
            raise RuntimeError("x")
        return b"RIFFvoz"


def enviar(provedor, arquivos=None, **dados):
    arquivos = arquivos or {"foto": ("a.png", foto())}
    return TestClient(criar_app(provedor)).post("/analisar", files=arquivos, data=dados)


def test_imagem_perde_metadados_e_encolhe():
    exif = Image.Exif()
    exif[0x010F] = "Fabricante"
    exif.get_ifd(0x8825)[1] = "S"
    limpa = Image.open(io.BytesIO(preparar_imagem(foto((3000, 1000), "JPEG", exif=exif))))
    assert max(limpa.size) == LADO_MAXIMO
    assert not limpa.getexif()


@pytest.mark.parametrize(
    "dados", [b"", b"nao e imagem", foto()[:60], b"x" * (10 * 1024 * 1024 + 1)]
)
def test_imagem_invalida(dados):
    with pytest.raises(MidiaInvalida):
        preparar_imagem(dados)


def test_texto_e_voz_viram_uma_pergunta():
    provedor = Falso()
    arquivos = {"foto": ("a.png", foto()), "audio": ("fala.webm", b"abc")}
    corpo = enviar(provedor, arquivos, pergunta="Olhe bem.").json()
    assert provedor.perguntas == ["Olhe bem.\no que é isso?"]
    assert base64.b64decode(corpo["audio_wav_base64"]) == b"RIFFvoz"


def test_sem_pergunta_usa_a_padrao():
    provedor = Falso()
    assert enviar(provedor).status_code == 200
    assert provedor.perguntas == [TEXTOS["pt"]["pergunta_padrao"]]


def test_arquivos_recusados():
    assert enviar(Falso(), {"foto": ("a.png", b"lixo")}).status_code == 422
    arquivos = {"foto": ("a.png", foto()), "audio": ("a.exe", b"x")}
    assert enviar(Falso(), arquivos).status_code == 422


def test_falha_da_analise_nao_vaza_detalhes():
    resposta = enviar(Falso("analise"))
    assert resposta.status_code == 502
    assert "segredo" not in resposta.text


def test_falha_da_voz_mantem_a_analise():
    corpo = enviar(Falso("voz")).json()
    assert corpo["analise"]["titulo"] == "Placa"
    assert corpo["audio_wav_base64"] is None and corpo["aviso"]


def test_demonstracao_e_pagina():
    cliente = TestClient(criar_app(ProvedorDemonstracao()))
    corpo = cliente.post("/analisar", files={"foto": ("a.png", foto())}).json()
    assert "horizontal" in corpo["analise"]["descricao"]
    assert "Envie uma foto" in cliente.get("/").text


class ConexaoFalsa:
    def __init__(self, eventos):
        self.eventos, self.pedidos = eventos, []
        self.response = SimpleNamespace(create=lambda response: self.pedidos.append(response))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __iter__(self):
        return iter(self.eventos)


def narrador(eventos):
    conexao = ConexaoFalsa(eventos)
    cliente = SimpleNamespace(realtime=SimpleNamespace(connect=lambda model: conexao))
    return ProvedorOpenAI(cliente), conexao


def fim(status):
    return SimpleNamespace(type="response.done", response=SimpleNamespace(status=status))


def test_narracao_junta_os_pedacos_em_wav():
    partes = [
        SimpleNamespace(type="response.output_audio.delta", delta=base64.b64encode(p).decode())
        for p in (b"\x01\x00" * 100, b"\x02\x00" * 50)
    ]
    provedor, conexao = narrador([*partes, fim("completed")])
    with wave.open(io.BytesIO(provedor.narrar("Olá", "pt"))) as som:
        assert (som.getframerate(), som.getnframes()) == (24_000, 150)
    assert conexao.pedidos[0]["input"][0]["content"][0]["text"] == "Olá"


def test_narracao_incompleta_da_erro():
    with pytest.raises(RuntimeError):
        narrador([fim("failed")])[0].narrar("Olá", "pt")


def test_idiomas_tem_os_mesmos_textos():
    assert TEXTOS["pt"].keys() == TEXTOS["en"].keys()


def test_tudo_em_ingles():
    corpo = enviar(ProvedorDemonstracao(), idioma="en").json()
    assert corpo["pergunta"] == "Describe what is in this photo."
    assert corpo["analise"]["narracao"] == "A bright landscape photo, 64 by 48 pixels."
    recusa = enviar(Falso(), {"foto": ("a.png", b"x")}, idioma="en")
    assert recusa.json()["detail"] == "Upload a valid JPG, PNG or WebP image."
    assert "narration" in enviar(Falso("voz"), idioma="en").json()["aviso"]
    assert enviar(Falso(), idioma="fr").status_code == 422


def test_narracao_em_ingles():
    parte = SimpleNamespace(type="response.output_audio.delta", delta="AAA=")
    provedor, conexao = narrador([parte, fim("completed")])
    provedor.narrar("Hi", "en")
    assert "in English" in conexao.pedidos[0]["instructions"]
