# LLM Budget

[English](README.md) | **Português**
> Teto de gasto em US$ por ciclo para chamadas de LLM. Se o controle falhar, a chamada não sai.

Módulo pequeno, só biblioteca padrão (SQLite). Ainda não está ligado a nenhuma app; é pré-requisito para ligar LLM em demos públicas.

## A regra
`reserve()` devolve uma `Reservation` ou levanta exceção. **Se não devolveu `Reservation`, a chamada ao LLM não pode ser feita.** Vale para `BudgetExceeded` (estouraria o teto) e `BudgetUnavailable` (DB inacessível, travado além do timeout, corrompido, disco cheio, escopo sem teto, valor negativo ou não finito). Falha fechada.

## Como funciona
- Teto em US$ por escopo (`{"demo-rag": 10, "demo-rpa": 5}`). Escopo sem teto é erro.
- Ciclo mensal ancorado em `cycle_start_day` no fuso informado (dia 7: 07/12 00:00 a 06/01 23:59:59). Ciclo novo começa do zero. Se o dia não existe no mês (31 em abril, 30/31 em fevereiro), o ciclo começa no último dia do mês.
- `reserve` roda em `BEGIN IMMEDIATE`: gasto liquidado + reservas abertas + máximo pedido deve ser <= teto (exatamente no teto passa).
- Reserva aberta nunca expira e conta pelo máximo até `settle` ou `release`.
- Dinheiro é `Decimal`, guardado como micro-dólares inteiros. Custos e reservas arredondam para cima, tetos para baixo. Float é rejeitado.
- Alertas (padrão 50% e 80% do comprometido = gasto + reservado) disparam uma vez por escopo, ciclo e threshold, persistidos no SQLite. Hook que falha não derruba a operação; o alerta é retentado na próxima.

## Uso (pseudocódigo)
Veja o exemplo em [README.md](README.md). Exceção dentro do `guard` sem `settle`/`release` liquida a reserva pelo máximo e propaga. `release` só quando a requisição comprovadamente não foi enviada.

## CLI
```
python -m llm_budget status --db /data/llm-budget/budget.db --caps demo-rag=10,demo-rpa=5
```

## Onde montar o volume
O caminho do DB é parâmetro; diretório e schema são criados no primeiro uso (arquivo 0600, WAL). Use um volume persistente (ex.: volume Docker em `/data/llm-budget`). Todos os processos que dividem um orçamento devem apontar para o mesmo arquivo no mesmo host (lock do SQLite não funciona em filesystem de rede). Perder o arquivo zera o gasto: faça backup junto com o volume.

## Reservas presas
Se um processo morrer depois do `reserve`, a reserva fica aberta e continua contando pelo máximo, então o teto encolhe em silêncio; ela nunca é liberada como zero. `status()` (e a CLI) mostram `open_count` e `oldest_open_age_s` (null se nenhuma). Reserva aberta além de `stale_after_s` (padrão 1800) dispara `alert_hook(scope, "stale", committed, cap, cycle_id)` uma vez por reserva (persistido, retentado se o hook falhar; verificado em reserve, settle e status; o `command_hook` redige a mensagem). Depois de conferir que a chamada realmente morreu, cobre essas reservas pelo máximo com `budget.settle_stale(scope, older_than_s)` ou `python -m llm_budget settle-stale --db PATH --caps a=10 --scope a --older-than-s 3600 --as-max` (`--as-max` é obrigatório).

## Testes
`uv run pytest -q`
