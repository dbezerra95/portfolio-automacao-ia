# Conciliação de contribuições no sistema legado

[English](README.md) | **Português**
> Compara as contribuições da folha de pagamento com um sistema de previdência complementar sem API e destaca diferenças para revisão.

**O que este projeto prova**
- Automação de navegação e exportação em um sistema sem API.
- Retentativas, evidência de falha e auditoria da execução.
- Conciliação de valores e registros ausentes em planilha.

## Demonstração
![Tela do sistema legado fictício](docs/sistema.png)
Tela paginada de contribuições com nomes mascarados e dados fictícios.

![Resumo da conciliação fictícia](docs/conciliacao.svg)
Exemplo de resultados e diferenças que precisam de revisão.

## Como funciona
```mermaid
flowchart LR
    A[Entrar no sistema] --> B[Consultar competência]
    B --> C[Exportar CSV]
    C --> D[Comparar com folha]
    D --> E[Revisar relatório]
```
- O robô acessa a tela e baixa todas as contribuições da competência em CSV.
- A comparação usa participante e competência, com tolerância configurável para valores.
- O relatório XLSX mostra os registros conciliados, ausentes e divergentes; o terminal apresenta um resumo.
- Todas as informações incluídas são fictícias.

## Decisões de projeto
- Uma pessoa revisa as divergências antes de decidir qualquer correção.
- O robô apenas lê e exporta dados: não altera o sistema legado.
- Credenciais vêm do ambiente para evitar incluí-las no código ou na auditoria.

## Demo pública
```bash
docker compose up -d --build
```
A API escuta em `http://127.0.0.1:8103` (só loopback, pensada para ficar atrás de um proxy reverso). Não usa LLM e todos os dados são fictícios.
- `GET /healthz` retorna `{"status":"ok"}` e fica fora dos limites.
- `POST /reconcile` recebe `{"competencia": "2026-10"}` e, opcionalmente, `"folha"`: até 50 itens `{"participant_id": "P001", "valor": "100.00"}` (valor de 0 a 1.000.000, duas casas). Sem `folha`, usa `data/folha.xlsx`. Executa o robô Playwright de verdade contra o sistema fictício (servido em 127.0.0.1 dentro do contêiner) e devolve resumo, linhas, passos do robô e duração. Nada é armazenado.
- Um job do robô roda por vez, em processo filho encerrado após `JOB_TIMEOUT_S` (504); até `QUEUE_MAX` pedidos esperam e os demais recebem 503 com `Retry-After`.

| Variável | Padrão | Significado |
| --- | --- | --- |
| `RATE_PER_MIN` | `5` | Requisições por IP por minuto (429 com `Retry-After`) |
| `DAILY_CAP` | `100` | Requisições por dia em America/Sao_Paulo (503) |
| `MAX_BODY_BYTES` | `8192` | Tamanho máximo do corpo (413) |
| `REQUEST_TIMEOUT_S` | `150` | Timeout total da requisição (504); deve superar (1 + `QUEUE_MAX`) x `JOB_TIMEOUT_S`; a app não inicia se não superar |
| `JOB_TIMEOUT_S` | `45` | Timeout do job do robô (504) |
| `QUEUE_MAX` | `2` | Pedidos esperando o job em execução |
| `TRUSTED_PROXY` | vazio | `1` usa o último `X-Forwarded-For` como IP do cliente |

<details>
<summary>Detalhes técnicos: stack, como rodar e testes</summary>

- Python, FastAPI, Playwright síncrono, openpyxl e uv.
- Execute na pasta deste projeto: `cp .env.example .env`, `uv sync` e `uv run playwright install chromium`.
- Rode `uv run rpa-conciliar --competencia 2026-10`. Por padrão, inicia o sistema fictício local e usa `data/folha.xlsx`.
- Use `--url` para um sistema compatível já iniciado, `--folha` para outra planilha e `--saida` para outra pasta. A folha deve ter as colunas `participant_id`, `competencia` e `valor`.
- A saída contém `sistema.csv`, `conciliacao.xlsx` e `audit.jsonl`; em falha de navegação, inclui `falha.png`. A captura pode conter dados da tela e deve ser protegida.
- Configure `LEGACY_USER`, `LEGACY_PASSWORD`, `LEGACY_SECRET`, `LEGACY_DELAY_SECONDS` e `RPA_TOLERANCE` no `.env`. A demora simulada é em segundos e a tolerância é em reais.
- Testes: `uv run pytest -q`. Os testes de navegador são marcados `e2e` e são ignorados quando o Chromium não está instalado.
</details>
