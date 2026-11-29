# Portfólio: Automação e IA aplicada

[English](README.md) | **Português**

Projetos práticos de automação, integração de sistemas e IA com supervisão humana.

![CI](https://github.com/dbezerra95/portfolio-automacao-ia/actions/workflows/ci.yml/badge.svg)

## O que este repositório prova

- Automatização de processos e coleta de dados com resultados verificáveis.
- Aplicação de IA em atendimento, triagem e análise, com decisões humanas quando necessário.
- Engenharia com testes automatizados, integração de sistemas e CI.

## Projetos

| Projeto | Em uma frase | Ver |
| --- | --- | --- |
| Resposta automática no Instagram | Responde comentários com palavra-chave por mensagem privada. | [instagram-auto-reply](instagram-auto-reply/README.pt-BR.md) |
| Conciliação de legado | Compara contribuições da folha com um sistema sem API e destaca divergências para revisão. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md) |
| Monitor judicial | Acompanha publicações do DJEN (CNJ) e movimentações do PJe (TJDFT) por número de processo, com estado idempotente, alerta de falha e auditoria, sem busca por pessoa. | [judicial-monitor](judicial-monitor/README.pt-BR.md) |
| Assistente para loja de autopeças | Faz triagem de mensagens e pausa o bot quando um humano assume. | [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) |
| Qualificação de leads | Extrai dados iniciais de mensagens e prepara resumo para revisão por advogado. | [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md) |
| Cascata de classificação | Cascata de classificação: Spark ML resolve o que tem confiança e só o resto vai para a LLM, com acurácia e custo medidos no projeto original. | [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md) |
| Roteador de LLM | Tenta outro provedor quando uma resposta falha temporariamente. | [llm-router](llm-router/README.pt-BR.md) |
| Coletores RPA | Coleta dados públicos e identifica alterações sem duplicar registros. | [rpa-collectors](rpa-collectors/README.pt-BR.md) |
| Radar de IA | Reúne e resume notícias inéditas de fontes públicas. | [ai-radar](ai-radar/README.pt-BR.md) |
| RAG de normativos | Responde perguntas sobre a LC 108/2001 e a LC 109/2001 citando o artigo e recusando quando não encontra. | [rag-normativos](rag-normativos/README.pt-BR.md) |
| Zonas de manejo | Identifica diferenças de vegetação e sugere pontos para amostragem de solo. | [soil-management-zones](soil-management-zones/README.pt-BR.md) |


## Integrações com o Judiciário e bases públicas

| Base | O que se consulta | Como | Onde |
| --- | --- | --- | --- |
| DataJud (CNJ) | Classe, assuntos, órgão julgador e movimentações por número de processo (sem texto de decisão nem partes) | API pública com chave publicada pelo CNJ | judicial-monitor |
| DJEN / Comunica (CNJ) | Comunicações e intimações publicadas | API pública | judicial-monitor |
| PJe TJDFT (consulta pública, 1º e 2º grau) | Processo e movimentações | API REST pública, sem login | judicial-monitor |
| e-SAJ TJSP | Inteiro teor de documentos do processo em PDF | Rota pública da consulta processual | Validado em projeto próprio, fora deste repo |
| Portal do STF | Andamentos e peças por incidente | Coleta no portal (cadeia TLS incompleta tratada sem desligar a verificação) | Validado em projeto próprio, fora deste repo |
| Jurisprudência do TST | Ementa e inteiro teor | API de busca textual do portal | Validado em projeto próprio, fora deste repo |
| Câmara e Senado (dados abertos) | Tramitação e inteiro teor de projetos de lei | APIs de dados abertos | Validado em projeto próprio, fora deste repo |
| CNPJ (Receita Federal, dados abertos) | Cadastro de empresas, 28,4 milhões de registros | Download em lote e Spark | spark-ai-cascade (resultados do original) |
| eproc (TRF4 e tribunais estaduais) | Inteiro teor | Bloqueado por desafio anti-robô (Cloudflare Turnstile); metadados via DataJud e DJEN | Limite documentado: não contornamos |

Todas as integrações usam rotas públicas, sem login de advogado nem certificado digital, e consultam por número de processo, nunca por pessoa.

## Governança de IA por projeto

| Projeto | Classe de risco (baixo/médio/alto, avaliação própria) | Decisão humana em | O que sai para LLM externo | Registro/auditoria |
| --- | --- | --- | --- | --- |
| [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md) | Médio | Revisão de divergências e correções; robô apenas lê | Nenhum LLM | Eventos JSONL, relatório e captura em falha |
| [judicial-monitor](judicial-monitor/README.pt-BR.md) | Médio | Acompanhamento dos processos e providências | Nenhum LLM | Auditoria e estado idempotente |
| [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) | Médio | Atendimento assumido por pessoa | Mensagem do cliente com dados pessoais mascarados | Decisões em JSONL; estado em SQLite |
| [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md) | Alto | Decisão jurídica com advogado | Uma mensagem do lead por chamada e campos ausentes; histórico reprocessado individualmente | Resumo retornado ao integrador; API não persiste dados |
| [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md) | Médio | Uso dos resultados da classificação | Na réplica, dados sintéticos de casos de baixa confiança | Métricas de acurácia e custo no projeto original |
| [llm-router](llm-router/README.pt-BR.md) | Médio | Uso da resposta e configuração de provedores | Prompt informado pelo usuário | Provedor e latência na resposta; sem auditoria persistente |
| [rpa-collectors](rpa-collectors/README.pt-BR.md) | Baixo | Uso dos dados coletados | Nenhum LLM | Registros e hashes em SQLite; contagens por execução |
| [ai-radar](ai-radar/README.pt-BR.md) | Baixo | Leitura e uso do digest | Título e descrição de notícia pública | Digest, estado de links e alerta de falha |
| [rag-normativos](rag-normativos/README.pt-BR.md) | Baixo | Interpretação e resposta oficial ficam com a área responsável | Nenhum por padrão (LLM local); trechos de lei pública se configurado | Pergunta, artigos recuperados e flag grounded em JSONL |
| [soil-management-zones](soil-management-zones/README.pt-BR.md) | Médio | Escolha e análise das amostras de solo | Nenhum LLM | Mapas, pontos e resumo das cenas utilizadas |

Classificação inspirada em políticas públicas de uso de IA (risco, supervisão humana, inventário); é uma autoavaliação, não uma certificação.

## Requisitos

| Requisito | Onde ver |
| --- | --- |
| Automação e RPA | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md), [rpa-collectors](rpa-collectors/README.pt-BR.md), [judicial-monitor](judicial-monitor/README.pt-BR.md) |
| APIs e integração | [instagram-auto-reply](instagram-auto-reply/README.pt-BR.md), [judicial-monitor](judicial-monitor/README.pt-BR.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md), [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md) |
| IA prática | Extração estruturada em [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md), [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md), [llm-router](llm-router/README.pt-BR.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) |
| Arquitetura e banco de dados | [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md), [rpa-collectors](rpa-collectors/README.pt-BR.md), [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) |
| Boas práticas e evitar over-engineering | [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md): LLM só onde compensa; [llm-router](llm-router/README.pt-BR.md) |
| Monitorar e evoluir | Auditoria JSONL em [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md), [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md) e [judicial-monitor](judicial-monitor/README.pt-BR.md); alertas de falha em [ai-radar](ai-radar/README.pt-BR.md) e [judicial-monitor](judicial-monitor/README.pt-BR.md) |

## Princípios

- Humano no loop onde há decisão, com encaminhamento para revisão.
- Fallback e resiliência diante de falhas de provedores e entregas.
- Idempotência nas coletas, com identificação de registros e alterações.
- Dados fictícios ou públicos, sem dado pessoal real.

```mermaid
flowchart LR
    A[Entrada de dados] --> B[Automação e robôs]
    B --> C[IA com guardrails]
    C --> D[Humano]
    D --> E[Sistemas e entrega]
```

## Como rodar

Em cada projeto, execute `uv sync` e `uv run pytest -q`. Consulte seu README para executar as funcionalidades e configurar integrações.

## Como regenerar as imagens

Na raiz, execute `uv run --with rich --with playwright python scripts/make_screenshots.py`; se necessário, instale o navegador com `uv run --with playwright playwright install chromium`. A página Swagger usa recursos carregados pela internet. Para a tela do legado, execute `uv run python scripts/make_screenshot.py` dentro de `rpa-legacy-reconciliation/`, com a localidade `pt_BR.UTF-8` instalada no sistema.

## Sobre

Réplicas simplificadas e reescritas de projetos reais em produção. Nenhum código, dado ou nome de cliente foi reutilizado.
