# Foto, voz e texto num só aplicativo

[English](README.en.md) · **Português**

Envie uma foto, pergunte por texto ou por voz e ouça a análise narrada em português.

```mermaid
flowchart LR
    F[Foto] --> V[Modelo de visão]
    T[Texto] --> V
    A[Voz] --> TR[Transcrição] --> V
    V --> R[Análise estruturada] --> N[Narração]
```

## Como rodar

Requer Python 3.11 ou mais novo.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # coloque sua OPENAI_API_KEY
uvicorn multimodal.app:app
```

Abra `http://localhost:8000`. O microfone só funciona em `localhost` ou em HTTPS.

A página abre no idioma do navegador e tem botões para trocar entre português e inglês. A transcrição, a análise e a narração seguem a escolha. Na API, use o campo `idioma` (`pt` ou `en`).

**Sem chave**, o aplicativo roda em modo demonstração: mede tamanho e brilho da foto, mas não entende o conteúdo, e usa a voz do navegador.

## Modelos

| Função | Modelo | Variável |
| --- | --- | --- |
| Visão | `gpt-6-luna` | `MODELO_VISAO` |
| Transcrição | `gpt-transcribe` | `MODELO_TRANSCRICAO` |
| Voz | `gpt-realtime-2.1-mini` | `MODELO_VOZ` |

O projeto não usa `whisper-1` nem `tts-1`, porque a OpenAI marcou os dois para desligamento em 2027 ([lista oficial](https://developers.openai.com/api/docs/deprecations)).

## Decisões de projeto

- **Privacidade:** a foto é recodificada antes do envio, o que remove metadados como a localização. Nada é gravado em disco pelo aplicativo.
- **Falha parcial:** se a narração falhar, a análise aparece mesmo assim e a voz do navegador assume.
- **Resposta estruturada:** o modelo devolve campos definidos (título, descrição, objetos, texto na imagem e narração).

## Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Rodam sem internet e sem chave, com os modelos simulados.

## Segurança

**Protegido**

- **Arquivos:** a foto é validada, tem limite de tamanho e perde os metadados antes de ser enviada. O áudio tem limite de tamanho e de formato.
- **Página:** as respostas do modelo entram como texto puro, então não conseguem executar código no navegador.
- **Poucos poderes:** o modelo só descreve a foto. Ele não abre links nem executa código.
- **Bibliotecas:** toda semana o GitHub procura falhas conhecidas e abre uma issue se achar alguma.

**Risco que continua**

- **Sem login nem limite de uso:** não o publique na internet assim, porque cada análise gasta créditos da sua conta.
- **Prompt injection:** um texto escrito na foto pode influenciar a resposta, apesar da instrução para ignorá-lo.
- **Dados enviados:** com a chave configurada, a foto e o áudio vão para a OpenAI. Evite documentos e imagens de outras pessoas sem autorização.

## Limitações

- Não há login nem limite de uso. Antes de publicar na internet, adicione os dois, porque cada análise gasta créditos da sua conta.
- A narração é gerada por IA e pode variar um pouco do texto.

## Licença

[MIT](LICENSE): você pode usar, modificar e distribuir o código, desde que mantenha o aviso de autoria.
