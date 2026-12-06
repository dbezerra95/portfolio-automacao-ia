# Zonas de manejo para amostragem de solo

[English](README.md) | **Português**
> Identifica diferenças persistentes de vegetação em um talhão e sugere onde coletar amostras de solo.

**O que este projeto prova**
- Compara o talhão consigo mesmo em diferentes safras.
- Separa áreas de menor e maior vigor relativo e sugere pontos de coleta.
- Gera mapas, camadas de pontos para amostra composta (GeoJSON, KML, shapefile) e um resumo auditável das cenas utilizadas.

## Demonstração
![Quadros do reel da série Olho na Lavoura no Instagram](docs/reel-instagram.jpg)

O mesmo método, contado na série *Olho na Lavoura* do Instagram [@dbctech.br](https://www.instagram.com/dbctech.br/): zonas por pivô a partir de quatro safras e, nos talhões uniformes, um único ponto de coleta, sem zona inventada.

![Zonas de manejo sobre imagem em cor real](docs/zonas.png)
Zonas ordenadas do menor para o maior NDVI relativo; os pontos marcam as subamostras da amostra composta de cada zona (Zn identifica a primeira) e a legenda mostra a porcentagem da área mapeada. Neste pivô de demonstração (Cristalina/GO, janela da soja, safras 2024 a 2026) nenhuma zona difere da vizinha em 0,05 ou mais de NDVI relativo, então o resultado é uma zona e uma amostra composta de 10 subamostras; o centro do pivô encontrado pelo ajuste de círculo é o disco excluído no meio.

![NDVI relativo médio](docs/ndvi_relativo.png)
Vermelho indica valores abaixo da mediana do talhão; verde indica valores acima.

## Guia de amostragem (PDF)
`--pdf` também gera `guia-amostragem.pdf`, um Guia de Amostragem em A4 com duas páginas para a equipe de campo: a página 1 traz a identificação do talhão, o resultado (talhão uniforme ou N zonas de manejo), o número de amostras compostas (uma por zona) e de subamostras por zona, o campo de profundidade a preencher, os dois mapas e a tabela de zonas com o NDVI relativo por safra; a página 2 traz o mapa dos pontos numerados desenhado a partir das coordenadas reais, a tabela de pontos (latitude/longitude com 5 casas, caixa de coletado, observação), o método com os parâmetros reais da execução, as limitações e o bloco de assinatura do responsável técnico (CREA). Todo número sai das saídas da execução. `--field-name` e `--municipality` preenchem a identificação; `uv run soil-zones-guide <pasta>` refaz o PDF a partir de uma pasta de saída existente. O layout comporta até 60 pontos (duas colunas compactas a partir de 13 pontos); acima disso a CLI termina com erro e devem ser usadas as camadas GeoJSON/KML. A renderização usa WeasyPrint (HTML/CSS, sem navegador) com as fontes IBM Plex embutidas (SIL OFL) e não busca nada na rede. [Guia da demonstração](docs/guia-amostragem.pdf).

## Demo web (API)
`soil_zones.demo_api` serve uma demonstração pública: escolher um de três pivôs reais pré-calculados ou desenhar um polígono e receber zonas, pontos de coleta, o guia em PDF e os arquivos GeoJSON/KML/shapefile. Sem login, sem upload, sem LLM. A casca web estática em `demo_web/` (quando existe) é servida em `/`; a API fica em `/api`.

| Rota | Retorna |
|---|---|
| `GET /healthz` | `{"ok": true}` |
| `GET /api/examples` | os 3 exemplos reais (`id, nome, rotulo, area_ha, zonas, pontos, centro, poligono`) |
| `GET /api/examples/{id}` | resultado pré-calculado, lido de `examples/<id>/`; nunca consulta o satélite |
| `POST /api/jobs` | `{"poligono": Polygon ou Feature, "nome_talhao"?}` → 202 `{job_id, posicao}`, 200 `{job_id, cache: true}` ou erro 400/429/503 (`poligono_invalido`, `area_acima_limite`, `limite_por_hora`, `fila_cheia`, `satelite_indisponivel`) |
| `GET /api/jobs/{id}` | `status` (`queued`, `running`, `done`, `failed`), `posicao`, `etapa` (`buscar_imagens`, `calcular_safras`, `persistencia`, `pontos`), `eta_s`, `resultado` ou `erro` |
| `GET /api/files/{examples,jobs}/{id}/{arquivo}` | PDF, GeoJSON, KML, shapefile zip e mapas PNG |

- **Anti-abuso:** o teto de área (200 ha) e a validação do polígono rodam antes de qualquer acesso à rede; 3 jobs por IP por hora (cache e polígono recusado na validação não contam; a vaga volta se o satélite falhar ou o job estourar o tempo); cache pelo hash do polígono normalizado (arredondado a 1e-6°, sem depender da ordem nem do sentido dos vértices); um worker serial com fila limitada; timeout por job que mata o grupo de processos filho; corpo da requisição e número de vértices limitados. Atrás do Caddy, `TRUSTED_PROXY=1` usa o último salto do `X-Forwarded-For` como IP do visitante.
- **Satélite fora do ar:** falha do Planetary Computer marca o job como `failed` com código `satelite_indisponivel`, e novos jobs recebem 503 `satelite_indisponivel` durante `SATELLITE_COOLDOWN_S`; os exemplos continuam servindo porque são arquivos estáticos.
- **Execução:** `docker compose up -d --build` (porta `127.0.0.1:8104`, sistema de arquivos somente leitura, resultados em tmpfs de 512 MB, limites de memória/CPU/PIDs, healthcheck em `/healthz`). Local: `uv run uvicorn soil_zones.demo_api:create_app --factory --port 8104`.
- **Configuração (`environment` do compose):** `TRUSTED_PROXY`, `MAX_AREA_HA` (200), `MIN_AREA_HA` (1), `MAX_VERTICES` (500), `MAX_BODY_BYTES` (32768), `IP_JOBS_PER_HOUR` (3), `QUEUE_MAX` (3 na espera), `JOB_TIMEOUT_S` (240), `JOB_ETA_S` (90, estimativa inicial), `SATELLITE_COOLDOWN_S` (300), `RESULTS_MAX` (50 jobs concluídos guardados), `RESULTS_DIR`, `EXAMPLES_DIR`, `WEB_DIR`, `LLM_ENABLED=false`.

### Os três exemplos
Os três são pivôs centrais reais no Cerrado, rodados com a janela padrão da soja (`--seasons 3 --k 3 --pdf`); só aparecem município e coordenada arredondada, sem proprietário nem fazenda.

| id | Município | Centro arredondado | Polígono | Zonas (parcela da área mapeada) | Subamostras |
|---|---|---|---|---|---|
| `cristalina` | Cristalina/GO | -17,03; -47,78 | 92,6 ha | 1, talhão uniforme | 10 |
| `brasilia` | Brasília/DF | -15,67; -47,35 | 69,0 ha | 2 (12,5% / 87,5%): manchas de menor vigor dentro do pivô | 20 |
| `cristalina-norte` | Cristalina/GO | -16,34; -47,59 | 98,5 ha | 3 (9,1% / 15,2% / 75,7%): menor vigor ao longo da borda oeste e sul | 30 |

Os candidatos vieram do levantamento público de pivôs centrais da ANA com a Embrapa ([Pivôs Mapeados, 2014](https://portal1.snirh.gov.br/server/rest/services/dados_abertos/Pivos_Mapeados/FeatureServer/0), dado aberto): cerca de 130 pivôs de 60 a 150 ha sorteados em Cristalina, Luziânia e Brasília passaram pela ferramenta com o contorno do levantamento. Foram descartados os resultados cujas zonas vinham do próprio contorno (faixa ao longo de uma borda deslocada) ou de padrões retos de manejo (setores de meio pivô, faixas de plantio, carreadores); os candidatos mantidos foram redesenhados como abaixo e rodados de novo, e só ficaram os que continuaram com 2 e 3 zonas persistentes. Como os contornos de 2014 são grosseiros (cerca de 25 vértices) e às vezes deslocados, cada pivô escolhido, e também o de Cristalina, foi redesenhado como um círculo de 96 vértices ajustado à borda do talhão numa cena Sentinel-2 limpa da safra 2025/26: maior borda radial de NDVI em 720 raios a partir do centro aproximado, círculo por RANSAC nesses pontos de borda e refinamento por mínimos quadrados nos inliers, conferido visualmente sobre a imagem em cor real. O centro ajustado coincide com a torre do pivô visível na imagem.

## Como funciona
```mermaid
flowchart LR
    A[Polígono do talhão] --> B[Cenas Sentinel-2]
    B --> C[Pico e mediana por safra]
    C --> D[Média relativa entre safras]
    D --> E[Zonas persistentes entre safras]
    E --> G[Subamostras da amostra composta]
    G --> F[Mapas, GeoJSON, KML, shapefile, resumo]
```
- Para cada safra, usa o maior NDVI válido de cada pixel e divide pela mediana do talhão.
- Calcula a média entre safras e agrupa os valores em zonas ordenadas. Zonas vizinhas cuja média de NDVI relativo difere menos de 0,05 (`--min-zone-delta`) são fundidas; assim, talhão uniforme resulta em uma única zona e recomendação de 1 amostra composta. O atalho de uniformidade usa a amplitude P5 a P95 do talhão; por isso uma mancha menor que cerca de 5% da área pode ser absorvida: confira o mapa de NDVI.
- **Persistência entre safras:** duas zonas vizinhas só continuam separadas se a diferença entre elas chegar a `--min-zone-delta` em pelo menos dois terços das safras (`--min-persistence`, nunca menos de duas safras quando há duas ou mais: 2 de 2, 2 de 3, 3 de 4). Uma safra anômala isolada (granizo, seca, falha de plantio) não cria zona sozinha. O resumo traz o NDVI relativo médio de cada zona em cada safra, para auditar a decisão. Com uma safra só, a persistência não é avaliada e o resumo avisa.
- **Centro do pivô:** estimado pelo limite do talhão com ajuste de círculo (RANSAC determinístico mais mínimos quadrados), o que funciona para pivô inteiro, meio pivô e quarto de pivô, e não só no meio da extensão do polígono. Um disco de 40 m (`--center-radius-m`) em volta dele é excluído. Se o limite não for um arco de círculo (talhão retangular, ou pivô com uma faixa anexa), nenhum centro é excluído e o resumo traz um aviso; use `--pivot-center=LON,LAT` para informar o centro ou `--pivot-center none` para desligar.
- Exclui uma faixa de 20 m na borda interna (`--edge-buffer-m`). Uma mediana local reduz linhas finas e manchas menores que 2.500 m² são incorporadas às zonas vizinhas.
- **Amostra composta:** cada zona recebe uma amostra composta de 10 subamostras (`--subsamples`). Os candidatos são pixels a pelo menos 20 m (`--subsample-edge-m`) de outra zona ou de área excluída, e pixels fora do intervalo P5 a P95 de NDVI relativo da zona (rastro de roda, valores atípicos) são ignorados. Os pontos saem de um k-means sobre os pixels candidatos (semeado por amostragem do ponto mais distante, então o resultado é determinístico) e caem num pixel candidato; assim cada subamostra representa uma fatia parecida da área da zona, e uma zona dividida em manchas é amostrada em todas as manchas relevantes. Zona pequena demais para a quantidade pedida recebe menos subamostras (informado por zona no resumo); só uma zona sem nenhum pixel a essa distância relaxa o limite, e cada ponto registra a distância da borda que de fato obteve. Número de subamostras e distância da borda são decisões agronômicas; os padrões são provisórios e devem ser definidos pelo agrônomo.
- **Teto de área:** polígonos acima de 200 ha (`--max-area-ha`) são recusados antes de qualquer download, com mensagem mostrando a área do polígono.
- As zonas indicam onde amostrar o solo; não diagnosticam a causa das diferenças. A análise laboratorial investiga essa causa.

## Decisões de projeto
- Imagens públicas Sentinel-2 L2A do Microsoft Planetary Computer dispensam chave, mas dependem da disponibilidade do serviço.
- O pivô de demonstração em Cristalina, GO, é um pivô central real cujo contorno foi ajustado à borda do talhão no Sentinel-2 (veja os três exemplos acima); não representa um limite cadastral ou recomendação agronômica.
- A comparação pela mediana do próprio talhão destaca diferenças internas, sem comparar diretamente culturas ou propriedades.
- Sem validação agronômica: janelas de safra, regra de persistência, número de subamostras e distâncias de borda são padrões fundamentados, não calibrados contra laudos de solo. Verificar se as propriedades do solo variam mais entre zonas do que dentro delas exige dados de laboratório e um agrônomo.

<details>
<summary>Detalhes técnicos: stack, como rodar e testes</summary>

- Python 3.12, uv, NumPy, SciPy, scikit-learn, Rasterio, Shapely, pyshp, Pillow, PySTAC Client e planetary-computer; FastAPI e Uvicorn na demo web.
- Cada safra usa uma janela por cultura (`--crop soja`: 01/12 a 28/02; `--crop milho-safrinha`: 15/03 a 31/05; padrões aproximados para o Cerrado) ou uma janela própria com `--window MM-DD/MM-DD`, nas últimas safras já encerradas. O rótulo da safra é o ano civil em que a janela termina (soja 2024 = dez/2023 a fev/2024). São escolhidas até seis cenas com menos de `--max-scene-cloud` (padrão 60%) de nuvens na cena inteira, e cenas com mais de `--max-field-cloud` (padrão 0,2) de nuvem dentro do talhão são descartadas. Todas as cenas vêm de um único tile MGRS que cobre o polígono do talhão, com ao menos duas cenas candidatas em cada safra (mosaico não suportado), e a reflectância aplica o offset BOA (-1000) a partir da baseline de processamento 04.00. Pixels classificados como vegetação ou solo exposto são utilizados. Pixels sem observação em pelo menos metade das safras ficam fora do mapa.
- As áreas e porcentagens são aproximadas; as porcentagens usam a área mapeada como denominador. A resolução de análise é próxima de 10 m; as imagens são ampliadas para apresentação.
- Execute `uv run soil-zones --field demo/field.geojson --seasons 3 --k 3 --out out/` para gerar os arquivos. O GeoJSON deve conter um único polígono em longitude e latitude (WGS84). As opções `--crop`, `--window`, `--max-field-cloud`, `--max-scene-cloud`, `--min-zone-delta`, `--min-persistence`, `--pivot-center`, `--center-radius-m`, `--edge-buffer-m`, `--min-patch-area-m2`, `--subsamples`, `--subsample-edge-m` e `--max-area-ha` ajustam o método; `uv run soil-zones --help` lista todas.
- Saídas em `--out`: `zonas.png`, `ndvi_relativo.png`, `resumo.json`, `zonas.geojson` (um MultiPolygon por zona com área e NDVI relativo médio), `pontos_coleta.geojson` (subamostras com zona, número e distância da borda em metros), `zonas_pontos.kml` (zonas e pontos num só documento, para Google Earth ou app de campo) e `shapefile.zip` (camadas `zonas` e `pontos_coleta` com `.prj` em WGS84), além de `guia-amostragem.pdf` com `--pdf`. Todas as geometrias em longitude/latitude WGS84.
- Execute `uv run pytest -q` para rodar os testes offline: rasters e GeoTIFFs sintéticos, catálogo STAC simulado, execução ponta a ponta do CLI com o download de satélite trocado por NDVI sintético e ida e volta de cada formato de exportação. A execução real requer acesso à internet e não exige variáveis de ambiente.

</details>
