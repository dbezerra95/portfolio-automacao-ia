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
- Toda resposta traz `notice`, um aviso curto para o visitante: demo com IA, dados fictícios, o texto não é armazenado.
- Prompt injection: o texto do lead não é confiável. Tentativas óbvias (ignorar/sobrescrever instruções, marcadores de papel ou `SYSTEM:`, pedido para revelar o prompt, tags delimitadoras) não chegam ao modelo e recebem `input_rejected: true` com a pergunta fixa. O restante vai entre as marcas `<lead_message>` (marcas dentro do texto são removidas), o prompt de sistema declara que ele não altera as instruções e a saída do modelo precisa ser um objeto JSON cujas chaves sejam só os campos ausentes; qualquer outra coisa é descartada inteira, os valores têm limite de tamanho, são checados contra texto de instrução e o canal fica restrito a WhatsApp, E-mail ou Telefone.
- Nenhum texto do lead é persistido: nem log, nem DB, nem arquivo. O llm-budget grava só valores e um rótulo fixo; `GET /metrics` expõe contadores agregados em memória (requisições, qualificados, encaminhamentos, entradas rejeitadas, recusas de orçamento, erros do provider). Um teste roda uma conversa e varre todo arquivo e log gravado procurando o texto.
- O histórico é fornecido pelo integrador; a API não persiste dados pessoais. Para cada extração, envia ao modelo apenas uma mensagem do lead e os nomes dos campos ainda ausentes, sem o restante do histórico.

## Perfil agro

Um segundo schema de lead para funis do agronegócio (revendas, consultores agronômicos, cooperativas). Selecione por requisição com `"profile": "agro"` no `POST /qualify`, ou para o serviço inteiro com `LEAD_PROFILE=agro`; o padrão continua `legal`, sem mudança.

| Campo | Valores |
|---|---|
| `name` | nome da pessoa |
| `crop` (cultura) | `soybean` (soja), `corn` (milho), `coffee` (café), `cotton` (algodão), `livestock` (pecuária), `other` (outra) |
| `area_ha` | hectares, maior que 0 e até 1.000.000 (`1.200`, `2 mil ha`) |
| `location` | `Município/UF` com UF válida (`Sorriso/MT`) |
| `client_type` | `producer` (produtor), `agronomic_consultant` (consultor agronômico), `cooperative` (cooperativa), `reseller` (revenda) |
| `need` | `soil_sampling` (amostragem de solo), `satellite_monitoring` (monitoramento por satélite), `rural_credit` (crédito rural), `other` |
| `rural_credit` | `has` (tem), `none` (não tem), `planning` (pretende); só a situação: valores, bancos e contas não são pedidos nem guardados |
| `urgency` | `immediate` (imediata), `this_season` (nesta safra), `next_season` (próxima safra), `no_deadline` (sem prazo) |
| `channel` | WhatsApp, E-mail ou Telefone |

Todo valor é normalizado para um conjunto fechado ou um número limitado, então o registro do lead nunca carrega texto livre. As mesmas defesas valem: tentativas de injeção não chegam ao modelo, a saída precisa ser um objeto JSON só com os campos ausentes, e perguntas sobre preço, juros, aprovação de crédito ou dose de insumo recebem encaminhamento seguro para um consultor.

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

Variáveis em `.env.example`: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_ENABLED`, `LEAD_PROFILE` (`legal` ou `agro`) e as variáveis do llm-budget (`LLM_BUDGET_*`, `LLM_PRICE_*`, `LLM_MAX_OUTPUT_TOKENS`).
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

**Teto de gasto com LLM (llm-budget).** Com `LLM_ENABLED=true`, toda chamada ao modelo passa pelo [llm-budget](../llm-budget/README.pt-BR.md): o pior caso é reservado antes da requisição e o uso informado é liquidado depois. O teto é persistente (SQLite no volume `llm-budget`, ciclo mensal em America/Sao_Paulo) e sobrevive a reinícios. Se o teto seria ultrapassado, ou se o controle estiver indisponível (preço ausente, DB ilegível), a API responde 503 com mensagem clara e o modelo não é chamado. Escopo `demo-lead`, teto padrão US$ 10/mês (`LLM_BUDGET_USD`); as duas demos públicas somam US$ 25 (rag-normativos 15 + lead-qualifier-agent 10), cada uma com escopo e DB próprios para que uma demo não esgote a outra. Preços são obrigatórios: `LLM_PRICE_INPUT_PER_MTOK`, `LLM_PRICE_OUTPUT_PER_MTOK`. Alertas em 50% e 80%: `LLM_BUDGET_ALERT_CMD`. Os limites em memória abaixo só controlam volume de requisições.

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
