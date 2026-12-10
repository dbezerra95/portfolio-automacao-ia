# Portfólio de IA aplicada e automação

[English](README.md) | **Português**

![CI](https://github.com/dbezerra95/portfolio-automacao-ia/actions/workflows/ci.yml/badge.svg)

Sistemas de automação e IA no padrão de produção, reconstruídos como réplicas testadas de projetos reais. Cada um resolve um problema operacional concreto, deixa as decisões com uma pessoa e roda com limites de custo, de dados e de falha.

## Em resumo

- **12 pacotes**, cada um com a própria suíte de testes, rodada a cada mudança pelo CI.
- **4 demos públicas** para testar agora, sem cadastro.
- **IA só onde compensa:** um dos pipelines manda ao LLM apenas os casos de baixa confiança; quatro projetos não usam LLM.
- **Controle rígido de custo:** as chamadas ao modelo nas demos públicas passam por um teto mensal em dólar que bloqueia ao estourar.
- **Nenhum código, dado ou nome de cliente:** só dados sintéticos ou públicos.

## Teste em dois minutos

| Demo | O que dá para fazer | Código |
| --- | --- | --- |
| [Zonas de manejo](https://demo-agro.dbctech.tech) | Escolha um pivô real ou desenhe um talhão: receba zonas de manejo de 3 safras de imagem de satélite, pontos de amostragem composta de solo e um guia de campo de 2 páginas (PDF, GeoJSON, KML, shapefile). | [soil-management-zones](soil-management-zones/README.md) |
| [RAG de normas](https://demo-rag.dbctech.tech) | Pela página interativa da API, pergunte sobre as leis de previdência complementar: a resposta cita o artigo, ou recusa quando não há texto que sustente. | [rag-normativos](rag-normativos/README.md) |
| [Qualificação de leads](https://demo-lead.dbctech.tech) | Pela página interativa da API, mande mensagens como um interessado: o agente pergunta só o que falta e nunca guarda o texto da conversa. | [lead-qualifier-agent](lead-qualifier-agent/README.md) |
| [Conciliação com sistema legado](https://demo-rpa.dbctech.tech) | Pela página interativa da API, rode um robô que compara registros com um sistema sem API e aponta as diferenças. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md) |

Outras vitrines do mesmo trabalho: [centro de comando de agentes de IA](https://agentes.dbctech.tech) (replay em 3D com dados sintéticos), [diagnóstico de segurança de software](https://picket.dbctech.tech) (relatório real anonimizado) e [AI Radar](https://radar.dbctech.tech) (curadoria diária de novidades de IA).

## Destaques

**Classificação em escala, com LLM só onde precisa** ([spark-ai-cascade](spark-ai-cascade/README.md))
O projeto original classificou 28,4 milhões de empresas com Spark num computador de mesa. Um modelo Spark ML resolve os casos de alta confiança e só o resto vai para um LLM. Medido no conjunto de teste original: linha de base 23,8%, Spark ML 71,7%; no subconjunto comparado com LLM, LLM sem contexto 54,9%, Spark ML 59,8%, LLM com contexto do Spark 63,9%.

**Amostragem de solo por satélite com método honesto** ([soil-management-zones](soil-management-zones/README.md))
As zonas precisam se repetir entre safras, o talhão uniforme recebe uma amostra composta só em vez de uma divisão artificial, e cada execução gera um resumo auditável das cenas usadas. No ar com três pivôs reais.

**Agentes que não estouram o orçamento nem vazam dados** ([lead-qualifier-agent](lead-qualifier-agent/README.md), [llm-budget](llm-budget/README.md))
Defesa contra prompt injection, saída validada por schema, nenhuma gravação do texto da conversa e teto mensal em dólar conferido antes de cada chamada.

**Automação sem API** ([rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.md), [judicial-monitor](judicial-monitor/README.md))
Lê telas de sistema legado e sistemas públicos do Judiciário pelo número do processo, com estado idempotente, alerta de falha e trilha de auditoria. O robô só lê; quem decide são as pessoas.

## Catálogo de projetos

| Projeto | Em uma frase | Código |
| --- | --- | --- |
| Resposta automática no Instagram | Responde comentários com palavra-chave por mensagem privada. | [instagram-auto-reply](instagram-auto-reply/README.pt-BR.md) |
| Conciliação de legado | Compara contribuições da folha com um sistema sem API e destaca divergências para revisão. | [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md) |
| Monitor judicial | Acompanha publicações do DJEN (CNJ) e movimentações do PJe (TJDFT) por número de processo, com estado idempotente, alerta de falha e auditoria, sem busca por pessoa. | [judicial-monitor](judicial-monitor/README.pt-BR.md) |
| Assistente para loja de autopeças | Faz triagem de mensagens e pausa o bot quando um humano assume. | [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) |
| Qualificação de leads | Extrai dados iniciais de mensagens e prepara resumo para revisão por advogado. | [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md) |
| Cascata de classificação | Cascata de classificação: Spark ML resolve o que tem confiança e só o resto vai para a LLM, com acurácia e custo medidos no projeto original. | [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md) |
| Roteador de LLM | Tenta outro provedor quando uma resposta falha temporariamente. | [llm-router](llm-router/README.pt-BR.md) |
| Motor de impostos | Recalcula a guia do Simples ao centavo, avisa o Fator R e projeta o ano com contratos novos. | [simples-tax-engine](simples-tax-engine/README.pt-BR.md) |
| Coletores RPA | Coleta dados públicos e identifica alterações sem duplicar registros. | [rpa-collectors](rpa-collectors/README.pt-BR.md) |
| Radar de IA | Reúne e resume notícias inéditas de fontes públicas. | [ai-radar](ai-radar/README.pt-BR.md) |
| RAG de normativos | Responde perguntas sobre a LC 108/2001 e a LC 109/2001 citando o artigo e recusando quando não encontra. | [rag-normativos](rag-normativos/README.pt-BR.md) |
| Zonas de manejo | Identifica diferenças de vegetação e sugere pontos para amostragem de solo. | [soil-management-zones](soil-management-zones/README.pt-BR.md) |
| Teto de gasto com LLM | Reserva o custo máximo antes de cada chamada ao modelo e acerta o custo real depois, com teto mensal em dólar que sobrevive a reinício. | [llm-budget](llm-budget/README.md) |

## Padrões de engenharia

- **Testes e CI** em todos os pacotes; correção sai com teste de regressão.
- **Supervisão humana** em todo ponto de decisão, com repasse para revisão.
- **Resiliência:** troca de provedor, timeouts, filas e limites de uso nas demos públicas.
- **Coleta idempotente** com detecção de mudança, sem duplicar registros.
- **Proteção de dados:** só o mínimo chega ao modelo; dado pessoal é mascarado no atendimento e o texto da conversa nunca é gravado na qualificação de leads.

<details>
<summary><b>Integrações com o Judiciário e bases públicas</b></summary>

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

</details>

<details>
<summary><b>Governança de IA por projeto</b> (risco, ponto de decisão humana, dado enviado ao modelo, auditoria)</summary>

| Projeto | Classe de risco (baixo/médio/alto, avaliação própria) | Decisão humana em | O que sai para LLM externo | Registro/auditoria |
| --- | --- | --- | --- | --- |
| [rpa-legacy-reconciliation](rpa-legacy-reconciliation/README.pt-BR.md) | Médio | Revisão de divergências e correções; robô apenas lê | Nenhum LLM | Eventos JSONL, relatório e captura em falha |
| [judicial-monitor](judicial-monitor/README.pt-BR.md) | Médio | Acompanhamento dos processos e providências | Nenhum LLM | Auditoria e estado idempotente |
| [whatsapp-ai-agent](whatsapp-ai-agent/README.pt-BR.md) | Médio | Atendimento assumido por pessoa | Mensagem do cliente com dados pessoais mascarados | Decisões em JSONL; estado em SQLite |
| [lead-qualifier-agent](lead-qualifier-agent/README.pt-BR.md) | Alto | Decisão jurídica com advogado | Uma mensagem do lead por chamada e campos ausentes; histórico reprocessado individualmente | Resumo retornado ao integrador; API não persiste dados |
| [spark-ai-cascade](spark-ai-cascade/README.pt-BR.md) | Médio | Uso dos resultados da classificação | Na réplica, dados sintéticos de casos de baixa confiança | Métricas de acurácia e custo no projeto original |
| [llm-router](llm-router/README.pt-BR.md) | Médio | Uso da resposta e configuração de provedores | Prompt informado pelo usuário | Provedor e latência na resposta; sem auditoria persistente |
| [simples-tax-engine](simples-tax-engine/README.pt-BR.md) | Baixo | Pagar guia e emitir nota ficam com uma pessoa; a ferramenta só calcula | Sem LLM | Calculado x pago por mês no painel |
| [rpa-collectors](rpa-collectors/README.pt-BR.md) | Baixo | Uso dos dados coletados | Nenhum LLM | Registros e hashes em SQLite; contagens por execução |
| [ai-radar](ai-radar/README.pt-BR.md) | Baixo | Leitura e uso do digest | Título e descrição de notícia pública | Digest, estado de links e alerta de falha |
| [rag-normativos](rag-normativos/README.pt-BR.md) | Baixo | Interpretação e resposta oficial ficam com a área responsável | Nenhum por padrão (LLM local); trechos de lei pública se configurado | Pergunta, artigos recuperados e flag grounded em JSONL |
| [soil-management-zones](soil-management-zones/README.pt-BR.md) | Médio | Escolha e análise das amostras de solo | Nenhum LLM | Mapas, pontos e resumo das cenas utilizadas |

Classificação inspirada em políticas públicas de uso de IA (risco, supervisão humana, inventário); é uma autoavaliação, não uma certificação.

</details>

## Como rodar

Em qualquer pacote: `uv sync` e depois `uv run pytest -q`. O README de cada pacote explica as funcionalidades e a configuração. Para regenerar as imagens, veja `scripts/make_screenshots.py`.

## Sobre

Feito por [Daniel Bezerra](https://github.com/dbezerra95), engenheiro de IA com base em engenharia de dados e foco em automação de processos. No Brasil (UTC-3), trabalhando remoto. Estudos de caso em [portfolio.dbctech.com.br](https://portfolio.dbctech.com.br).
