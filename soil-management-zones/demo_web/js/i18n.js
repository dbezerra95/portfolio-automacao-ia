// Dicionário bilíngue (EN padrão / PT secundário) e controlador de troca de idioma

const EXAMPLE_NAMES = {
  en: {
    cristalina: "Cristalina/GO, uniform field",
    brasilia: "Brasília/DF, 2 zones",
    "cristalina-norte": "Cristalina/GO, 3 zones"
  },
  "pt-BR": {
    cristalina: "Cristalina/GO, talhão uniforme",
    brasilia: "Brasília/DF, 2 zonas",
    "cristalina-norte": "Cristalina/GO, 3 zonas"
  }
};

const DICT = {
  en: {
    "meta.title": "Management Zones and Soil Sampling | DBC Tech",
    "meta.description":
      "Compare 3 seasons of Sentinel-2 NDVI to decide whether a center pivot needs 1 composite soil sample or separate management zones.",

    "map.stageAria": "Satellite map and management zones",
    "map.drawToolbarAria": "Polygon drawing tools",
    "map.closePoly": "Close boundary",
    "map.undoVertex": "Undo point",
    "map.resetDraw": "Clear",
    "map.scanDefault": "Processing Sentinel-2 history (last 3 seasons)",
    "map.attribution": "Satellite imagery: Esri, Maxar, Earthstar Geographics",
    "map.popupPoint": "Point {num} (Zone {zone})",
    "map.popupSubsample": " (subsample {sub})",
    "map.popupDistBorder": "Distance from border: {dist} m",

    "panel.aria": "Control and results panel",
    "panel.sheetHandleAria": "Expand or collapse panel",
    "brand.sub": "Management zones and soil sampling",
    "nav.home": "Home",
    "lang.switchAria": "Language",

    "home.aria": "Home screen",
    "home.title": "Where to sample soil on your center pivot and how many samples to take",
    "home.lead":
      "This tool compares satellite-measured NDVI (vegetation vigor index) across the last 3 seasons to show whether the field can use 1 composite sample or should be split into management zones.",
    "home.examplesKicker": "Choose a sample center pivot",
    "home.loadingExample": "Loading example...",
    "home.noExamples":
      "No examples available right now. You can still draw your field below or try refreshing the page.",
    "home.loadErrorToast": "Could not load the sample center pivots right now.",
    "home.badgeReal": "Real data",
    "home.exampleUniformVar": "Uniform field",
    "home.exampleUniformDesc":
      "Real output from 3 soybean seasons. Shows when splitting the center pivot brings no practical gain.",
    "home.exampleModVar": "Moderate variability",
    "home.exampleModDesc":
      "Real center pivot with two persistent vigor bands across 3 seasons.",
    "home.exampleHighVar": "High variability",
    "home.exampleHighDesc":
      "Real center pivot with {zones} persistent vigor zones and {zones} composite samples.",
    "home.exampleMetrics": "{zones} {zoneWord} · {points} points",
    "home.zoneSingular": "zone",
    "home.zonePlural": "zones",
    "home.exampleCta": "Open real result and sampling guide (PDF)",
    "home.hudReal": "{name} · Real data",
    "home.orDivider": "or test on your field",
    "home.startDraw": "Draw my field",
    "home.privacyHtml":
      'Limit of up to <strong class="mono">200 ha</strong> (hectares). The boundary is drawn directly on the map with no file upload, and nothing is stored after closing the page.',
    "home.stepsAria": "How it works in 3 steps",
    "home.step1": "Pick a center pivot or draw your field",
    "home.step2": "3-season history (Sentinel-2)",
    "home.step3": "Download the PDF guide and points",

    "draw.aria": "Field drawing",
    "draw.kicker": "Map drawing",
    "draw.maxHa": "Max 200 ha",
    "draw.title": "Outline the field by clicking vertices",
    "draw.lead":
      "Click the map to add points, double-click (or click the first point) to close. Area in ha updates live.",
    "draw.drawnArea": "Drawn area",
    "draw.limitHtml": 'Limit: <strong class="mono">200.0 ha</strong>',
    "draw.vertexSingular": "1 vertex",
    "draw.vertexPlural": "{count} vertices",
    "draw.statusOverHtml":
      '<strong>Above the 200 ha limit.</strong> Shrink the polygon or split the field into smaller parts to enable processing.',
    "draw.statusMinPts": "Add at least 3 points on the map to form the field boundary.",
    "draw.statusOpenOkHtml":
      '<strong>Area within limit.</strong> You can generate zones now or click "Close boundary" to lock the vertices.',
    "draw.statusClosedOkHtml":
      "<strong>Boundary closed within limit.</strong> Ready to generate management zones from the last 3 seasons.",
    "draw.paramsHtml":
      "<strong>Fixed demo parameters:</strong> soybean crop (approximate window Dec 01 to Feb 28), last 3 Sentinel-2 seasons, 20 m discarded headland buffer, and 10 subsamples per zone.",
    "draw.generateBtn": "Generate zones",
    "draw.privacy": "No polygon is stored on the server after analysis. No file uploads.",
    "draw.hudLabel": "Drawing field",

    "queue.aria": "Queued processing",
    "queue.kicker": "Analysis in progress",
    "queue.serialBadge": "Serial queue",
    "queue.title": "Calculating management zones",
    "queue.lead":
      "The public server processes one analysis at a time to keep the demo stable for all visitors.",
    "queue.posLabelQueued": "Current position",
    "queue.posLabelRunning": "Execution status",
    "queue.posInitial": "In queue",
    "queue.posRunning": "Processing your field",
    "queue.posQueued": "You are #{pos} in queue",
    "queue.etaLabel": "Estimated time",
    "queue.etaCalculating": "Calculating...",
    "queue.progressAria": "Estimated progress",
    "queue.metaHtml":
      'Area under analysis: <strong class="mono">{area}</strong> · Last 3 seasons (Sentinel-2)',
    "queue.stepsKicker": "Processing stages",
    "queue.stepsCount": "{done} of {total}",
    "queue.statusWaiting": "Waiting",
    "queue.statusDone": "Done",
    "queue.statusRunning": "Running",
    "queue.statusSeason": "Season {atual} of {total}",
    "queue.step1Title": "Fetch satellite imagery",
    "queue.step1Sub":
      "Sentinel-2 L2A scenes from the last 3 seasons, with up to 20% cloud cover over the boundary.",
    "queue.step2Title": "Calculate vigor per season",
    "queue.step2Sub":
      "Computing relative NDVI (comparing each point against the field median).",
    "queue.step3Title": "Check persistence",
    "queue.step3Sub":
      "Verifies whether a difference above 0.05 holds in at least 2 of the 3 seasons.",
    "queue.step4Title": "Place soil sampling points",
    "queue.step4Sub":
      "Distributes 10 subsamples per zone while keeping a 20 m buffer from the border.",
    "queue.fairUseHtml":
      "<strong>Fair demo usage:</strong> each visitor can run <strong>3 analyses per hour</strong> to keep access open and free. If you prefer, the sample center pivots open immediately without queuing.",
    "queue.cancelBtn": "Cancel and view sample pivots",
    "queue.hudRunning": "Processing analysis",
    "queue.scanSeason": "{title}: season {atual} of {total}",
    "queue.scanStage": "{title} (Sentinel-2)",
    "queue.scanQueued": "In Sentinel-2 processing queue (3 seasons)",

    "time.approxMinSec": "~{mins} min {rem} s",
    "time.approxMin": "~{mins} min",
    "time.approxSec": "~{s} s",
    "time.retryMins": "{mins} min",
    "time.retryOneMin": "1 min",
    "time.retrySecs": "{s} s",

    "result.aria": "Analysis result",
    "result.defaultFieldName": "Analyzed field",
    "result.locExample": "{name} · Sample center pivot",
    "result.locJob": "{name} · On-demand analysis",
    "result.badgeReal": "Real data",
    "result.badgeDone": "Completed",
    "result.sealUniform": "Uniform field",
    "result.sealZones": "{count} management zones",
    "result.sealRightUniform": "1 zone (Z1)",
    "result.headlineUniform": "Take 1 composite sample of {points} subsamples",
    "result.headlineZones": "Take {zones} composite samples ({points} subsamples)",
    "result.seasonRange": "{min} to {max}",
    "result.seasonFallback": "last 3 seasons",
    "result.whyUniform":
      "Across the {count} soybean seasons ({range}), no area kept an NDVI difference above {delta} in 2 or more seasons. Splitting the center pivot would bring no practical gain for soil sampling.",
    "result.whyZones":
      "Distinct areas of the field maintained a relative NDVI difference above {delta} across the evaluated seasons ({range}). Separating soil sampling avoids mixing low- and high-vigor soil in the same composite sample.",
    "result.kpiCompositeSingular": "composite sample",
    "result.kpiCompositePlural": "composite samples",
    "result.kpiSubsamples": "subsamples ({dist} m border)",
    "result.kpiMapped": "mapped ({total} total)",
    "result.uniformChartTitle": "Relative NDVI by season",
    "result.uniformChartSub": "Z1 mean: {mean}",
    "result.uniformChartCaptionHtml":
      'The value <strong class="mono">{one}</strong> is the field median. All cycles stayed within the uniform band, with no persistent patches to split.',
    "result.zonesCardTitle": "Summary by zone and season",
    "result.zonesCardSub": "{count} seasons ({range})",
    "result.thZone": "Zone",
    "result.thArea": "Area",
    "result.thNdvi": "Rel. NDVI",
    "result.thPoints": "Points",
    "result.tierLow": "Low",
    "result.tierMed": "Medium",
    "result.tierHigh": "High",
    "result.zoneLabel": "Z{num} {tier}",
    "result.zonePrefix": "Zone {num}",
    "result.zonesChartCaptionHtml":
      'Persistent difference above <strong class="mono">{delta}</strong> between zones in at least {req} of {total} seasons.',
    "result.downloadsTitle": "Download field guide and files",
    "result.downloadsSub": "Ready for GPS and field crew",
    "result.pdfThumbAria": "Enlarge zone map preview",
    "result.pdfThumbAlt": "Thumbnail of zones and sampling points map",
    "result.pdfTitle": "Sampling guide (PDF)",
    "result.pdfDescUniform":
      "2-page field guide (in Portuguese) with the zone map, coordinate table for all {points} points, and sampling depth box.",
    "result.pdfDescZones":
      "2-page field guide (in Portuguese) with the {zones}-zone map, coordinate table for all {points} points, and sampling depth box.",
    "result.pdfBtn": "Sampling guide (PDF, in Portuguese)",
    "result.viewMapsBtn": "View maps",
    "result.gisPoints": "{points} points",
    "result.limitsAria": "Limitations of this analysis",
    "result.limitsHead": "Limitations of this demo",
    "result.limit1Html":
      "<strong>No field agronomic validation:</strong> result generated solely from satellite history (Sentinel-2 L2A, 10 m resolution).",
    "result.limit2Html":
      "<strong>Approximate season windows:</strong> considers soybeans between Dec 01 and Feb 28 in seasons {range}{scenes}.",
    "result.limit3Html":
      "<strong>Does not replace lab testing:</strong> points guide soil sampling, while fertilizer recommendations depend on chemical lab analysis and an agronomist.",
    "result.scenesCount": " ({count} scenes analyzed)",
    "result.techBase": "Base:",
    "result.techTile": "Tile:",
    "result.techPolygon": "Polygon:",
    "result.techCenter": "Center:",
    "result.ctaTitle": "Want to bring this workflow to your consultancy or co-op?",
    "result.ctaBody":
      "DBC Tech adapts the pipeline to your field boundaries, regional cropping calendar, and team report format.",
    "result.ctaBtn": "Talk to DBC Tech",
    "result.legendTitleUniform": "Map layers",
    "result.legendUniformZ1": "Z1 (Single · 100%)",
    "result.legendSubsamples": "Subsamples",
    "result.legendPts": "{points} pts",
    "result.legendTitleZones": "Identified zones",
    "result.legendZoneTier": "Z{num} {tier} vigor",
    "result.hudSummaryUniform": "Uniform field",
    "result.hudSummaryZones": "{zones} zones · {points} points",

    "chart.seasonTick": "Season {year}",
    "chart.uniformBand": "uniform band ({delta})",
    "chart.uniformAria": "Relative NDVI chart for Zone 1 across seasons: {parts}",
    "chart.multiAria": "Relative NDVI chart by season comparing {count} zones",

    "modal.zoneMap": "Zone map",
    "modal.relNdvi": "Relative NDVI",
    "modal.defaultTitle": "Analysis map",
    "modal.defaultSubtitle": "Generated visualization",
    "modal.defaultAnalysis": "Analysis",
    "modal.defaultField": "field",
    "modal.imgAlt": "{label} for {title}",
    "modal.close": "Close",

    "error.aria": "Error and recovery state",
    "error.kickerLeft": "Could not complete right now",
    "error.kickerRight": "Recovery",
    "error.viewExamplesBtn": "View sample pivots",
    "error.examplesInfo":
      "The 3 sample center pivots are precomputed from real satellite data and open immediately without using your hourly quota.",
    "error.btnAdjustDraw": "Adjust drawing",
    "error.btnRetry": "Try again",
    "error.btnMoreAreas": "I need to analyze more fields",

    "error.area_acima_limite.title": "Area above {lim} ha",
    "error.area_acima_limite.hudHtml":
      'Polygon above limit: <strong class="mono">{ha}</strong> (max {lim} ha)',
    "error.area_acima_limite.msgHtml":
      'The drawn boundary measures <strong class="mono">{ha}</strong> and exceeds the <strong class="mono">{lim} ha</strong> limit of this public demo. Shrink the polygon or split the field into two parts.',

    "error.poligono_invalido.title": "Boundary needs adjustment",
    "error.poligono_invalido.badge": "Geometry",
    "error.poligono_invalido.hudHtml": "Invalid boundary · adjust vertices on the map",
    "error.poligono_invalido.msg":
      "The drawn polygon has self-intersections, too few vertices, or is below the minimum area. Adjust the vertices to form a simple closed boundary.",

    "error.limite_por_hora.title": "3 analyses per hour limit reached",
    "error.limite_por_hora.hudHtml":
      '3 analyses/hour limit · next slot in <strong class="mono">{wait}</strong>',
    "error.limite_por_hora.msgHtml":
      'You have already run 3 analyses this hour. To keep the public demo free and open, the next on-demand analysis unlocks in <strong class="mono">{wait}</strong>.',

    "error.fila_cheia.title": "Queue temporarily full",
    "error.fila_cheia.badge": "Please wait",
    "error.fila_cheia.hudHtml": "Processing queue full · sample pivots available",
    "error.fila_cheia.msg":
      "Too many visitors submitted analyses at the same time. While the queue clears, you can explore the sample center pivots or try again shortly.",

    "error.dados_insuficientes.title": "Insufficient satellite imagery",
    "error.dados_insuficientes.badge": "Cloud cover",
    "error.dados_insuficientes.hudHtml": "Insufficient imagery for this boundary · sample pivots available",
    "error.dados_insuficientes.msg":
      "Not enough cloud-free Sentinel-2 scenes were found for this field during the soybean window. Try another boundary or explore the precomputed sample center pivots.",

    "error.tempo_esgotado.title": "Processing timed out",
    "error.tempo_esgotado.badge": "Timeout",
    "error.tempo_esgotado.hudHtml": "Processing timed out · try a smaller area",
    "error.tempo_esgotado.msg":
      "The analysis exceeded the public server time limit. Try drawing a smaller area or explore the precomputed sample center pivots.",

    "error.falha_processamento.title": "Could not process this field",
    "error.falha_processamento.badge": "Processing",
    "error.falha_processamento.hudHtml": "Processing failed · sample pivots available",
    "error.falha_processamento.msg":
      "An unexpected error occurred while processing this boundary. You can try again, adjust the polygon, or view the sample center pivots.",

    "error.satelite_indisponivel.title": "Satellite service unavailable",
    "error.satelite_indisponivel.badge": "Sentinel-2",
    "error.satelite_indisponivel.hudHtml": "Sentinel-2 catalog unavailable · sample pivots available",
    "error.satelite_indisponivel.msg":
      "The public Sentinel-2 imagery catalog did not respond right now. While the service recovers, you can explore the precomputed sample center pivots."
  },

  "pt-BR": {
    "meta.title": "Zonas de Manejo e Amostragem de Solo | DBC Tech",
    "meta.description":
      "Compara o NDVI das últimas 3 safras no Sentinel-2 para indicar se o pivô pode receber 1 amostra composta ou se vale dividir em zonas de manejo.",

    "map.stageAria": "Mapa de satélite e zonas de manejo",
    "map.drawToolbarAria": "Ferramentas de desenho do polígono",
    "map.closePoly": "Fechar contorno",
    "map.undoVertex": "Desfazer ponto",
    "map.resetDraw": "Limpar",
    "map.scanDefault": "Processando histórico Sentinel-2 (últimas 3 safras)",
    "map.attribution": "Imagens de satélite: Esri, Maxar, Earthstar Geographics",
    "map.popupPoint": "Ponto {num} (Zona {zone})",
    "map.popupSubsample": " (subamostra {sub})",
    "map.popupDistBorder": "Distância da borda: {dist} m",

    "panel.aria": "Painel de controle e resultados",
    "panel.sheetHandleAria": "Expandir ou recolher painel",
    "brand.sub": "Zonas de manejo e coleta de solo",
    "nav.home": "Início",
    "lang.switchAria": "Idioma",

    "home.aria": "Tela inicial",
    "home.title": "Onde coletar solo no pivô e quantas amostras fazer",
    "home.lead":
      "A ferramenta compara o NDVI (índice de vigor da vegetação medido por satélite) das últimas 3 safras para indicar se o talhão pode receber 1 amostra composta ou se vale dividir em zonas.",
    "home.examplesKicker": "Escolha um pivô de exemplo",
    "home.loadingExample": "Carregando exemplo...",
    "home.noExamples":
      "Nenhum exemplo disponível no momento. Você ainda pode desenhar seu talhão abaixo ou tentar atualizar a página.",
    "home.loadErrorToast": "Não foi possível carregar os exemplos no momento.",
    "home.badgeReal": "Dado real",
    "home.exampleUniformVar": "Talhão uniforme",
    "home.exampleUniformDesc":
      "Saída real de 3 safras de soja. Mostra quando dividir o pivô não traz ganho prático.",
    "home.exampleModVar": "Variabilidade moderada",
    "home.exampleModDesc":
      "Pivô real com duas faixas persistentes de vigor ao longo de 3 safras.",
    "home.exampleHighVar": "Alta variabilidade",
    "home.exampleHighDesc":
      "Pivô real com {zones} zonas persistentes de vigor e {zones} amostras compostas.",
    "home.exampleMetrics": "{zones} {zoneWord} · {points} pontos",
    "home.zoneSingular": "zona",
    "home.zonePlural": "zonas",
    "home.exampleCta": "Abrir resultado real e guia em PDF",
    "home.hudReal": "{name} · Dado real",
    "home.orDivider": "ou teste no seu talhão",
    "home.startDraw": "Desenhar meu talhão",
    "home.privacyHtml":
      'Limite de até <strong class="mono">200 ha</strong> (hectares). O contorno é desenhado direto no mapa, sem envio de arquivo (sem upload), e nada fica guardado após fechar a página.',
    "home.stepsAria": "Como funciona em 3 etapas",
    "home.step1": "Escolha um pivô ou desenhe o talhão",
    "home.step2": "Histórico de 3 safras (Sentinel-2)",
    "home.step3": "Baixe o guia PDF e os pontos",

    "draw.aria": "Desenho do talhão",
    "draw.kicker": "Desenho no mapa",
    "draw.maxHa": "Máx. 200 ha",
    "draw.title": "Contorne o talhão clicando nos vértices",
    "draw.lead":
      "Clique no mapa para adicionar pontos, dê duplo clique (ou clique no primeiro ponto) para fechar. A área em ha atualiza ao vivo.",
    "draw.drawnArea": "Área desenhada",
    "draw.limitHtml": 'Limite: <strong class="mono">200,0 ha</strong>',
    "draw.vertexSingular": "1 vértice",
    "draw.vertexPlural": "{count} vértices",
    "draw.statusOverHtml":
      '<strong>Acima do limite de 200 ha.</strong> Reduza o polígono ou divida o talhão em partes menores para habilitar o cálculo.',
    "draw.statusMinPts": "Adicione pelo menos 3 pontos no mapa para formar o contorno do talhão.",
    "draw.statusOpenOkHtml":
      '<strong>Área dentro do limite.</strong> Você já pode gerar zonas ou clicar em "Fechar contorno" para travar os vértices.',
    "draw.statusClosedOkHtml":
      "<strong>Contorno fechado dentro do limite.</strong> Pronto para gerar zonas de manejo a partir das últimas 3 safras.",
    "draw.paramsHtml":
      "<strong>Parâmetros fixos da demonstração:</strong> cultura soja (janela aproximada de 01/12 a 28/02), últimas 3 safras do satélite Sentinel-2, bordadura descartada de 20 m e 10 subamostras por zona.",
    "draw.generateBtn": "Gerar zonas",
    "draw.privacy": "Nenhum polígono é armazenado no servidor após a análise. Sem upload de arquivos.",
    "draw.hudLabel": "Desenhando talhão",

    "queue.aria": "Processamento em fila",
    "queue.kicker": "Análise em andamento",
    "queue.serialBadge": "Fila serial",
    "queue.title": "Calculando zonas de manejo",
    "queue.lead":
      "O servidor público processa uma análise por vez para manter a demonstração estável para todos os visitantes.",
    "queue.posLabelQueued": "Posição atual",
    "queue.posLabelRunning": "Status da execução",
    "queue.posInitial": "Na fila",
    "queue.posRunning": "Processando seu talhão",
    "queue.posQueued": "Você é o {pos}º da fila",
    "queue.etaLabel": "Tempo estimado",
    "queue.etaCalculating": "Calculando...",
    "queue.progressAria": "Progresso estimado",
    "queue.metaHtml":
      'Área em análise: <strong class="mono">{area}</strong> · Últimas 3 safras (Sentinel-2)',
    "queue.stepsKicker": "Etapas do processamento",
    "queue.stepsCount": "{done} de {total}",
    "queue.statusWaiting": "Aguardando",
    "queue.statusDone": "Concluído",
    "queue.statusRunning": "Em andamento",
    "queue.statusSeason": "Safra {atual} de {total}",
    "queue.step1Title": "Buscar imagens do satélite",
    "queue.step1Sub":
      "Cenas Sentinel-2 L2A das últimas 3 safras, com até 20% de nuvem sobre o contorno.",
    "queue.step2Title": "Calcular vigor por safra",
    "queue.step2Sub":
      "Calculando NDVI relativo (comparação de cada ponto com a mediana do talhão).",
    "queue.step3Title": "Verificar persistência",
    "queue.step3Sub":
      "Confere se há diferença acima de 0,05 em pelo menos 2 das 3 safras.",
    "queue.step4Title": "Posicionar pontos de coleta",
    "queue.step4Sub":
      "Distribui 10 subamostras por zona, mantendo 20 m livres da borda.",
    "queue.fairUseHtml":
      "<strong>Uso justo da demonstração:</strong> cada pessoa pode rodar <strong>3 análises por hora</strong> para manter o acesso aberto e gratuito. Se preferir, os pivôs de exemplo ficam prontos sem fila.",
    "queue.cancelBtn": "Cancelar e ver pivôs de exemplo",
    "queue.hudRunning": "Processando análise",
    "queue.scanSeason": "{title}: safra {atual} de {total}",
    "queue.scanStage": "{title} (Sentinel-2)",
    "queue.scanQueued": "Na fila de processamento Sentinel-2 (3 safras)",

    "time.approxMinSec": "~{mins} min {rem} s",
    "time.approxMin": "~{mins} min",
    "time.approxSec": "~{s} s",
    "time.retryMins": "{mins} min",
    "time.retryOneMin": "1 min",
    "time.retrySecs": "{s} s",

    "result.aria": "Resultado da análise",
    "result.defaultFieldName": "Talhão analisado",
    "result.locExample": "{name} · Pivô de demonstração",
    "result.locJob": "{name} · Análise sob demanda",
    "result.badgeReal": "Dado real",
    "result.badgeDone": "Concluído",
    "result.sealUniform": "Talhão uniforme",
    "result.sealZones": "{count} zonas de manejo",
    "result.sealRightUniform": "1 zona (Z1)",
    "result.headlineUniform": "Coletar 1 amostra composta de {points} subamostras",
    "result.headlineZones": "Coletar {zones} amostras compostas ({points} subamostras)",
    "result.seasonRange": "{min} a {max}",
    "result.seasonFallback": "últimas 3 safras",
    "result.whyUniform":
      "Nas {count} safras de soja ({range}), nenhuma área manteve diferença de NDVI acima de {delta} em 2 ou mais safras. Dividir o pivô não traria ganho prático na coleta.",
    "result.whyZones":
      "Faixas distintas do talhão mantiveram diferença de NDVI relativo acima de {delta} nas safras avaliadas ({range}). Separar a coleta evita misturar solo de vigor baixo e alto na mesma amostra.",
    "result.kpiCompositeSingular": "amostra composta",
    "result.kpiCompositePlural": "amostras compostas",
    "result.kpiSubsamples": "subamostras ({dist} m borda)",
    "result.kpiMapped": "mapeados ({total} total)",
    "result.uniformChartTitle": "NDVI relativo por safra",
    "result.uniformChartSub": "Média Z1: {mean}",
    "result.uniformChartCaptionHtml":
      'O valor <strong class="mono">{one}</strong> é a mediana do talhão. Os ciclos ficaram dentro da faixa uniforme, sem manchas persistentes para separar.',
    "result.zonesCardTitle": "Resumo por zona e safra",
    "result.zonesCardSub": "{count} safras ({range})",
    "result.thZone": "Zona",
    "result.thArea": "Área",
    "result.thNdvi": "NDVI rel.",
    "result.thPoints": "Pontos",
    "result.tierLow": "Baixo",
    "result.tierMed": "Médio",
    "result.tierHigh": "Alto",
    "result.zoneLabel": "Z{num} {tier}",
    "result.zonePrefix": "Zona {num}",
    "result.zonesChartCaptionHtml":
      'Diferença persistente acima de <strong class="mono">{delta}</strong> entre zonas em pelo menos {req} das {total} safras.',
    "result.downloadsTitle": "Baixar guia e arquivos de campo",
    "result.downloadsSub": "Pronto para GPS e técnico",
    "result.pdfThumbAria": "Ampliar visualização do mapa de zonas",
    "result.pdfThumbAlt": "Miniatura do mapa de zonas e pontos",
    "result.pdfTitle": "Guia de Amostragem (PDF)",
    "result.pdfDescUniform":
      "2 páginas com mapa da zona, tabela de coordenadas dos {points} pontos e campo de profundidade.",
    "result.pdfDescZones":
      "2 páginas com mapa das {zones} zonas, tabela de coordenadas dos {points} pontos e campo de profundidade.",
    "result.pdfBtn": "Baixar PDF",
    "result.viewMapsBtn": "Ver mapas",
    "result.gisPoints": "{points} pontos",
    "result.limitsAria": "Limitações desta análise",
    "result.limitsHead": "Limitações desta demonstração",
    "result.limit1Html":
      "<strong>Sem validação agronômica em campo:</strong> resultado gerado apenas por histórico de satélite (Sentinel-2 L2A, resolução de 10 m).",
    "result.limit2Html":
      "<strong>Janelas de safra aproximadas:</strong> considera soja entre 01/12 e 28/02 nas safras {range}{scenes}.",
    "result.limit3Html":
      "<strong>Não substitui laboratório:</strong> os pontos orientam a coleta, mas a recomendação depende da análise química de solo e do agrônomo.",
    "result.scenesCount": " ({count} cenas analisadas)",
    "result.techBase": "Base:",
    "result.techTile": "Tile:",
    "result.techPolygon": "Polígono:",
    "result.techCenter": "Centro:",
    "result.ctaTitle": "Quer levar esse fluxo para sua consultoria ou cooperativa?",
    "result.ctaBody":
      "A DBC Tech adapta o processamento para seus limites de talhões, calendário de safras da região e padrão de laudo da equipe.",
    "result.ctaBtn": "Conversar com a DBC Tech",
    "result.legendTitleUniform": "Camadas no mapa",
    "result.legendUniformZ1": "Z1 (Única · 100%)",
    "result.legendSubsamples": "Subamostras",
    "result.legendPts": "{points} pts",
    "result.legendTitleZones": "Zonas identificadas",
    "result.legendZoneTier": "Z{num} Vigor {tier}",
    "result.hudSummaryUniform": "Talhão uniforme",
    "result.hudSummaryZones": "{zones} zonas · {points} pontos",

    "chart.seasonTick": "Safra {year}",
    "chart.uniformBand": "faixa uniforme ({delta})",
    "chart.uniformAria": "Gráfico de NDVI relativo da Zona 1 nas safras: {parts}",
    "chart.multiAria": "Gráfico de NDVI relativo por safra comparando {count} zonas",

    "modal.zoneMap": "Mapa de zonas",
    "modal.relNdvi": "NDVI relativo",
    "modal.defaultTitle": "Mapa da análise",
    "modal.defaultSubtitle": "Visualização gerada pelo processamento",
    "modal.defaultAnalysis": "Análise",
    "modal.defaultField": "talhão",
    "modal.imgAlt": "{label} de {title}",
    "modal.close": "Fechar",

    "error.aria": "Estado de erro e recuperação",
    "error.kickerLeft": "Não foi possível concluir agora",
    "error.kickerRight": "Recuperação",
    "error.viewExamplesBtn": "Ver pivôs de exemplo",
    "error.examplesInfo":
      "Os 3 pivôs de exemplo são pré-processados com dados reais de satélite e abrem instantaneamente, sem consumir o limite por hora.",
    "error.btnAdjustDraw": "Ajustar desenho",
    "error.btnRetry": "Tentar novamente",
    "error.btnMoreAreas": "Preciso analisar mais áreas",

    "error.area_acima_limite.title": "Área acima de {lim} ha",
    "error.area_acima_limite.hudHtml":
      'Polígono acima do limite: <strong class="mono">{ha}</strong> (máx. {lim} ha)',
    "error.area_acima_limite.msgHtml":
      'O contorno desenhado tem <strong class="mono">{ha}</strong> e passa do limite de <strong class="mono">{lim} ha</strong> desta demonstração pública. Reduza o polígono ou divida o talhão em duas partes.',

    "error.poligono_invalido.title": "Contorno precisa de ajuste",
    "error.poligono_invalido.badge": "Geometria",
    "error.poligono_invalido.hudHtml": "Contorno inválido · ajuste os vértices no mapa",
    "error.poligono_invalido.msg":
      "O polígono desenhado tem cruzamentos ou cobertura insuficiente. Ajuste os vértices para formar uma área fechada simples.",

    "error.limite_por_hora.title": "Limite de 3 análises por hora atingido",
    "error.limite_por_hora.hudHtml":
      'Limite de 3 análises por hora · próxima liberação em <strong class="mono">{wait}</strong>',
    "error.limite_por_hora.msgHtml":
      'Você já rodou 3 análises nesta hora. Para manter a demonstração aberta sem custo, a próxima análise sob demanda libera em <strong class="mono">{wait}</strong>.',

    "error.fila_cheia.title": "Fila temporariamente cheia",
    "error.fila_cheia.badge": "Aguarde",
    "error.fila_cheia.hudHtml": "Fila de processamento cheia · pivôs de exemplo disponíveis",
    "error.fila_cheia.msg":
      "Muitas pessoas enviaram análises ao mesmo tempo agora. Enquanto a fila esvazia, você pode explorar os pivôs de exemplo ou tentar novamente em instantes.",

    "error.dados_insuficientes.title": "Imagens insuficientes para esta área",
    "error.dados_insuficientes.badge": "Nuvens",
    "error.dados_insuficientes.hudHtml": "Imagens insuficientes para esta área · pivôs de exemplo disponíveis",
    "error.dados_insuficientes.msg":
      "Não houve cenas Sentinel-2 sem nuvens suficientes para este talhão na janela de soja. Tente outro contorno ou explore os pivôs de exemplo.",

    "error.tempo_esgotado.title": "Tempo de processamento esgotado",
    "error.tempo_esgotado.badge": "Tempo limite",
    "error.tempo_esgotado.hudHtml": "Tempo de processamento esgotado · tente uma área menor",
    "error.tempo_esgotado.msg":
      "O processamento passou do tempo limite do servidor público. Tente desenhar uma área menor ou veja os pivôs de exemplo.",

    "error.falha_processamento.title": "Não foi possível processar esta área",
    "error.falha_processamento.badge": "Processamento",
    "error.falha_processamento.hudHtml": "Falha no processamento · pivôs de exemplo disponíveis",
    "error.falha_processamento.msg":
      "Ocorreu uma falha inesperada ao processar este contorno. Você pode tentar novamente, ajustar o polígono ou ver os pivôs de exemplo.",

    "error.satelite_indisponivel.title": "Satélite indisponível no momento",
    "error.satelite_indisponivel.badge": "Sentinel-2",
    "error.satelite_indisponivel.hudHtml": "Catálogo Sentinel-2 indisponível · pivôs de exemplo disponíveis",
    "error.satelite_indisponivel.msg":
      "O catálogo público de imagens Sentinel-2 não respondeu agora. Enquanto o serviço volta, veja os pivôs de exemplo, que ficam prontos para consulta imediata."
  }
};

export function normalizeLang(lang) {
  return lang === "pt-BR" || lang === "pt" ? "pt-BR" : "en";
}

export function getLang() {
  return normalizeLang(document.documentElement.lang);
}

export function t(key, vars = {}) {
  const lang = getLang();
  const dict = DICT[lang] || DICT.en;
  const template = dict[key] ?? DICT.en[key] ?? key;
  return String(template).replace(/\{(\w+)\}/g, (_, k) =>
    Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : `{${k}}`
  );
}

export function translateExampleName(ex) {
  if (!ex) return "";
  const lang = getLang();
  const byId = EXAMPLE_NAMES[lang]?.[ex.id];
  if (byId) return byId;
  if (lang === "pt-BR") return ex.nome || ex.id || "";
  const zoneLabel = ex.zonas === 1 ? "uniform field" : `${ex.zonas} zones`;
  return ex.id ? `${ex.id}, ${zoneLabel}` : zoneLabel;
}

export function formatDate(isoDate) {
  if (!isoDate || typeof isoDate !== "string") return "";
  if (getLang() !== "pt-BR") return isoDate;
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export function applyStaticI18n() {
  const lang = getLang();
  document.title = t("meta.title");

  const metaDesc = document.querySelector('meta[name="description"]');
  if (metaDesc) metaDesc.setAttribute("content", t("meta.description"));

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.getAttribute("data-i18n"));
  });

  document.querySelectorAll("[data-i18n-html]").forEach((el) => {
    el.innerHTML = t(el.getAttribute("data-i18n-html"));
  });

  document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
    el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria")));
  });

  document.querySelectorAll("[data-set-lang]").forEach((btn) => {
    const match = normalizeLang(btn.getAttribute("data-set-lang")) === lang;
    btn.setAttribute("aria-pressed", String(match));
  });

  document.documentElement.classList.remove("i18n-pending");
}

function prefersReducedMotion() {
  return Boolean(
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function animatePillOnVisibleSwitches(fromLang) {
  if (prefersReducedMotion()) return;
  const fromX = fromLang === "pt-BR" ? "100%" : "0%";
  const switches = document.querySelectorAll(".lang-switch");
  for (let i = 0; i < switches.length; i += 1) {
    const sw = switches[i];
    if (!sw.offsetParent) continue;
    sw.classList.add("is-pill-instant");
    sw.style.setProperty("--lang-pill-x", fromX);
    void sw.offsetWidth;
    sw.classList.remove("is-pill-instant");
    sw.style.removeProperty("--lang-pill-x");
  }
}

function restoreFocusIfNeeded(wasFocusedInSwitch, targetLang) {
  if (!wasFocusedInSwitch) return;
  const buttons = document.querySelectorAll(`[data-set-lang="${targetLang}"]`);
  for (let i = 0; i < buttons.length; i += 1) {
    if (buttons[i].offsetParent) {
      buttons[i].focus({ preventScroll: true });
      return;
    }
  }
}

export function initLangSwitch({ onChange, getScrollContainer } = {}) {
  const root = document.documentElement;
  const storageKey = root.getAttribute("data-lang-storage") || "agro-lang";
  let fadeTimer = null;
  let switching = false;

  let saved = null;
  try {
    saved = localStorage.getItem(storageKey);
  } catch (e) {}

  const initial = normalizeLang(saved || root.lang || "en");
  root.lang = initial;
  applyStaticI18n();

  function applyState(lang, fromLang, wasFocusedInSwitch, savedScrollTop) {
    root.lang = lang;
    applyStaticI18n();
    onChange?.(lang);

    const scroller = getScrollContainer?.();
    if (scroller && savedScrollTop != null) {
      scroller.scrollTop = savedScrollTop;
    }

    if (fromLang && fromLang !== lang) {
      animatePillOnVisibleSwitches(fromLang);
    }
    restoreFocusIfNeeded(wasFocusedInSwitch, lang);
  }

  function switchLang(nextLang) {
    const lang = normalizeLang(nextLang);
    const current = normalizeLang(root.lang);
    if (lang === current) return;

    try {
      localStorage.setItem(storageKey, lang);
    } catch (e) {}

    const active = document.activeElement;
    const wasFocusedInSwitch = Boolean(active && active.closest && active.closest(".lang-switch"));
    const scroller = getScrollContainer?.();
    const savedScrollTop = scroller ? scroller.scrollTop : 0;

    if (fadeTimer) {
      clearTimeout(fadeTimer);
      fadeTimer = null;
      root.classList.remove("lang-fade-out", "lang-fade-in");
    }

    if (prefersReducedMotion()) {
      applyState(lang, current, wasFocusedInSwitch, savedScrollTop);
      return;
    }

    if (typeof document.startViewTransition === "function") {
      if (switching) {
        applyState(lang, current, wasFocusedInSwitch, savedScrollTop);
        return;
      }
      switching = true;
      const vt = document.startViewTransition(() => {
        applyState(lang, current, wasFocusedInSwitch, savedScrollTop);
      });
      vt.finished.finally(() => {
        switching = false;
      });
      return;
    }

    // Fallback sem View Transitions API: fade-out 120ms, troca, fade-in 200ms
    root.classList.remove("lang-fade-in");
    root.classList.add("lang-fade-out");
    fadeTimer = setTimeout(() => {
      applyState(lang, current, wasFocusedInSwitch, savedScrollTop);
      root.classList.remove("lang-fade-out");
      root.classList.add("lang-fade-in");
      fadeTimer = setTimeout(() => {
        root.classList.remove("lang-fade-in");
        fadeTimer = null;
      }, 210);
    }, 125);
  }

  document.addEventListener("click", (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest("[data-set-lang]") : null;
    if (!btn) return;
    switchLang(btn.getAttribute("data-set-lang"));
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    const btn = ev.target && ev.target.closest ? ev.target.closest(".lang-switch [data-set-lang]") : null;
    if (!btn) return;
    const sw = btn.closest(".lang-switch");
    const items = Array.prototype.slice.call(sw.querySelectorAll("[data-set-lang]"));
    const idx = items.indexOf(btn);
    if (idx < 0 || items.length < 2) return;
    ev.preventDefault();
    const nextIdx = (idx + (ev.key === "ArrowRight" ? 1 : -1) + items.length) % items.length;
    items[nextIdx].focus();
  });

  return { switchLang };
}
