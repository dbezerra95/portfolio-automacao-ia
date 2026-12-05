# Qualificação de leads

[English](README.md) | **Português**
> Coleta informações iniciais para um escritório fictício e entrega um resumo para revisão jurídica.

**O que este projeto prova**
- Extrai informações de mensagens livres e completa a coleta com perguntas fixas.
- Filtra padrões de resposta inadequados e oferece encaminhamento seguro.
- Entrega dados estruturados para avaliação por advogado.

## Demonstração
![Conversa de qualificação](docs/conversa.png)

A triagem extrai vários dados de uma mensagem e sinaliza uma dúvida jurídica.

![Resumo estruturado para advogado](docs/handoff.svg)

O resumo reúne os dados coletados para revisão humana.

## Como funciona
```mermaid
flowchart LR
    A[Formulário ou mensagem] --> B[n8n ilustrativo]
    B --> C[API de qualificação]
    C --> D[Provedor de LLM]
    D --> E[Validação e pergunta fixa]
    E --> F[Resumo para advogado]
    F --> G[Helpdesk e notificação]
```
- A API reconstrói a conversa a partir do histórico fornecido pelo integrador.
- O modelo extrai campos em JSON; a pergunta exibida é fixa e dúvidas jurídicas recebem encaminhamento seguro.
- Ao completar os campos, a API retorna um resumo; o fluxo n8n é ilustrativo.

## Decisões de projeto
- Campos obrigatórios e resumo são validados com Pydantic; o valor da dívida deve ser numérico e não negativo.
- O filtro de expressões é uma defesa parcial, não uma garantia semântica. Perguntas fixas impedem a exposição de texto arbitrário do modelo; as decisões jurídicas permanecem com o advogado.
- O histórico é fornecido pelo integrador; a API não persiste dados pessoais. Para cada extração, envia ao modelo apenas uma mensagem do lead e os nomes dos campos ainda ausentes, sem o restante do histórico.

<details>
<summary>Detalhes técnicos: stack, como rodar e testes</summary>

Stack: Python 3.12, FastAPI, Pydantic v2, HTTPX, pytest e uv.

```bash
uv sync
cp .env.example .env
# Exporte as variáveis preenchidas no ambiente antes de iniciar.
uv run uvicorn qualifier.api:app --reload
```
Envie `POST /qualify` com `{"history": [], "message": "Ana"}`. Em cada turno seguinte, preserve no histórico a mensagem do usuário e a resposta do assistente, incluindo `field` igual ao `next_field` recebido. O resumo final é retornado em `handoff`; `needs_handoff` sinaliza dúvidas jurídicas ou saída inadequada do modelo. O exemplo n8n exige adaptação dos endereços, autenticação e persistência do histórico antes do uso.

Testes:
```bash
uv run pytest -q
```
Os testes usam provedor fictício e não acessam a rede.

Variáveis em `.env.example`: `LLM_API_KEY`, `LLM_BASE_URL` e `LLM_MODEL`.
</details>

## Rodar com Docker (modo demo)

```bash
docker compose up -d --build
```

A API fica em `http://127.0.0.1:8102`; consulte `GET /healthz` para verificar o estado.
`LLM_ENABLED` tem padrão `false`: nenhuma chamada a LLM ou embeddings é feita,
nenhuma chave é necessária e as respostas incluem `X-Demo-Mode: 1`. A demo
extrai por regras apenas o primeiro campo ausente por mensagem (nome, empresa,
valor da dívida em formato brasileiro, situação e canal de contato). Envie uma
resposta por turno e preserve o histórico. Apenas `LLM_ENABLED=true` seleciona
o provider OpenAI-compatível, que exige `LLM_API_KEY` e aceita `LLM_BASE_URL` /
`LLM_MODEL` opcionais no ambiente.

Configure os limites no `compose.yaml`: `RATE_PER_MIN=20` por IP em 60 segundos,
`DAILY_CAP=500` global por dia civil em America/Sao_Paulo,
`MAX_BODY_BYTES=32768` e `REQUEST_TIMEOUT_S=20`. Mensagens aceitam 1–1000 caracteres;
o histórico aceita até 20 mensagens, com conteúdo de até 1000 caracteres cada.
`GET /healthz` fica fora dos limites. Os contadores ficam em memória, reiniciam
com o processo e exigem um único worker. O timeout retorna 504; uma operação
síncrona já iniciada pode continuar na thread até terminar.

O container usa usuário não-root e filesystem somente leitura. A porta fica
restrita ao loopback; coloque Caddy à frente para acesso público. O compose define
`TRUSTED_PROXY=1` para usar o último valor de `X-Forwarded-For` acrescentado pelo
proxy local. Sem essa flag, a app usa o IP do socket; a interpretação automática
de proxy headers pelo Uvicorn está desligada no container.
