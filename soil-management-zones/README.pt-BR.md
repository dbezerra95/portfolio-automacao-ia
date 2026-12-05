# Zonas de manejo para amostragem de solo

[English](README.md) | **Português**
> Identifica diferenças persistentes de vegetação em um talhão e sugere onde coletar amostras de solo.

**O que este projeto prova**
- Compara o talhão consigo mesmo em diferentes safras.
- Separa áreas de menor e maior vigor relativo e sugere pontos de coleta.
- Gera mapas, pontos geográficos e um resumo auditável das cenas utilizadas.

## Demonstração
![Quadros do reel da série Olho na Lavoura no Instagram](docs/reel-instagram.jpg)

O mesmo método em produção, contado na série *Olho na Lavoura* do Instagram [@dbctech.br](https://www.instagram.com/dbctech.br/): zonas por pivô a partir de quatro safras e, nos talhões uniformes, um único ponto de coleta, sem zona inventada.

![Zonas de manejo sobre imagem em cor real](docs/zonas.png)
Zonas ordenadas do menor para o maior NDVI relativo; cada Zn marca um ponto de coleta sugerido e a legenda mostra a porcentagem da área mapeada. Neste pivô de demonstração (Cristalina/GO, janela da soja, safras 2024 a 2026) nenhuma zona difere da vizinha em 0,05 ou mais de NDVI relativo, então o resultado é uma zona e uma amostra composta.

![NDVI relativo médio](docs/ndvi_relativo.png)
Vermelho indica valores abaixo da mediana do talhão; verde indica valores acima.

## Como funciona
```mermaid
flowchart LR
    A[Polígono do talhão] --> B[Cenas Sentinel-2]
    B --> C[Pico e mediana por safra]
    C --> D[Média relativa entre safras]
    D --> E[Zonas e pontos de coleta]
    E --> F[Mapas e resumo]
```
- Para cada safra, usa o maior NDVI válido de cada pixel e divide pela mediana do talhão.
- Calcula a média entre safras e agrupa os valores em zonas ordenadas. Zonas vizinhas cuja média de NDVI relativo difere menos de 0,05 (`--min-zone-delta`) são fundidas; assim, talhão uniforme resulta em uma única zona e recomendação de 1 amostra composta. O atalho de uniformidade usa a amplitude P5 a P95 do talhão; por isso uma mancha menor que cerca de 5% da área pode ser absorvida: confira o mapa de NDVI.
- Exclui um disco de 40 m no centro do pivô e uma faixa de 20 m na borda interna. Uma mediana local reduz linhas finas e manchas menores que 2.500 m² são incorporadas às zonas vizinhas. O ponto de coleta fica no pixel mais distante da borda do maior componente de cada zona.
- As zonas indicam onde amostrar o solo; não diagnosticam a causa das diferenças. A análise laboratorial investiga essa causa.

## Decisões de projeto
- Imagens públicas Sentinel-2 L2A do Microsoft Planetary Computer dispensam chave, mas dependem da disponibilidade do serviço.
- A área circular aproximada em Cristalina, GO, foi escolhida apenas para demonstração; não representa um limite cadastral ou recomendação agronômica.
- A comparação pela mediana do próprio talhão destaca diferenças internas, sem comparar diretamente culturas ou propriedades.

<details>
<summary>Detalhes técnicos: stack, como rodar e testes</summary>

- Python 3.12, uv, NumPy, SciPy, scikit-learn, Rasterio, Pillow, PySTAC Client e planetary-computer.
- Cada safra usa uma janela por cultura (`--crop soja`: 01/12 a 28/02; `--crop milho-safrinha`: 15/03 a 31/05; padrões aproximados para o Cerrado) ou uma janela própria com `--window MM-DD/MM-DD`, nas últimas safras já encerradas. O rótulo da safra é o ano civil em que a janela termina (soja 2024 = dez/2023 a fev/2024). São escolhidas até seis cenas com menos de `--max-scene-cloud` (padrão 60%) de nuvens na cena inteira, e cenas com mais de `--max-field-cloud` (padrão 0,2) de nuvem dentro do talhão são descartadas. Todas as cenas vêm de um único tile MGRS que cobre o polígono do talhão, com ao menos duas cenas candidatas em cada safra (mosaico não suportado), e a reflectância aplica o offset BOA (-1000) a partir da baseline de processamento 04.00. Pixels classificados como vegetação ou solo exposto são utilizados. Pixels sem observação em pelo menos metade das safras ficam fora do mapa.
- As áreas e porcentagens são aproximadas; as porcentagens usam a área mapeada como denominador. A resolução de análise é próxima de 10 m; as imagens são ampliadas para apresentação.
- Execute `uv run soil-zones --field demo/field.geojson --seasons 3 --k 3 --out out/` para gerar os arquivos. O GeoJSON deve conter um único polígono em longitude e latitude (WGS84). As opções `--crop`, `--window`, `--max-field-cloud`, `--max-scene-cloud`, `--min-zone-delta`, `--center-radius-m`, `--edge-buffer-m` e `--min-patch-area-m2` ajustam as exclusões e a área mínima; o centro do pivô é estimado pelo centro da extensão do polígono.
- Execute `uv run pytest -q` para rodar os testes offline. A execução real requer acesso à internet e não exige variáveis de ambiente.

</details>
