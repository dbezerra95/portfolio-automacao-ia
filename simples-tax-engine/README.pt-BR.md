# Simples Tax Engine

[English](README.md) | **Português**
> Dá a uma pequena empresa a própria visão dos impostos que paga: recalcula cada guia do mês ao centavo, explica o Fator R que decide o anexo e projeta o ano com contratos novos.

**O que este projeto demonstra**
- Reproduz o DAS do Simples Nacional ao centavo, inclusive o arredondamento por tributo do cálculo oficial.
- Faz engenharia reversa de como a contabilidade calibra o pró-labore para manter o Fator R em exatos 28%, e avisa os meses que ficam abaixo.
- Projeta cenários de faturamento (contrato mensal ou anual, moeda estrangeira, isenções de exportação) até o líquido do sócio, depois dos impostos da empresa e da pessoa física.
- Consulta offline as tabelas abertas da reforma tributária da Receita Federal (cClassTrib, NBS e base legal).

## Demo
![Painel de impostos com dados sintéticos](docs/dashboard.png)

Dados sintéticos de uma empresa fictícia (`make_sample.py`). O cartão do Fator R avisa que os dois últimos meses ficam abaixo de 28%, o que levaria a empresa do Anexo III (6%) para o V (15,5%); o painel mostra os dois resultados lado a lado.

## Como funciona
- **RBT12** (faturamento dos 12 meses anteriores) define a faixa; a regra de início de atividade anualiza os primeiros meses.
- **Fator R** (folha ÷ faturamento, 12 meses) define Anexo III (≥ 28%) ou V. O motor tem a fórmula legal e a regra de soma simples da contabilidade, recuperada de nove guias que deram 28,00% cravados.
- **DAS** separado por tributo (IRPJ, CSLL, COFINS, PIS, CPP, ISS), cada parte arredondada antes da soma; exportação sem ISS, PIS e COFINS.
- **Cenários** calibram o pró-labore pela regra dos 28% e somam os impostos da pessoa física: tabela do IR 2026 com isenção até R$ 5.000 e redutor, teto do INSS e retenção de 10% sobre lucros acima de R$ 50 mil/mês (Lei 15.270/2025).

## Decisões de design
- A guia paga é a verdade: se o motor diverge de uma guia real, a correção vem com teste de regressão, nunca com número ajustado.
- `Decimal` em todo valor; nada de float em dinheiro.
- Regra ainda não conferida na fonte primária fica marcada como tal, em vez de afirmada.
- Dado privado fica fora do repositório; esta réplica traz só dados sintéticos. O original roda com guias e invoices reais.
- O que é fiscal e age no mundo (emitir nota, pagar guia) fica com uma pessoa; a ferramenta só calcula e confere.

Instalação e testes: ver a seção técnica do [README em inglês](README.md).
