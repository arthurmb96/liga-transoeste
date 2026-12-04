# Liga Transoeste

Central da liga de Cartola FC entre amigos: tabela, rodadas, copas (Copa do Brasil, Libertadores, Sul-Americana), perfis com títulos e premiação, e escalações.

- `index.html` — o site (GitHub Pages).
- `scripts/robo.py` — robô que lê a API pública do Cartola e grava em `data/`.
- `.github/workflows/robo.yml` — roda o robô a cada 10 minutos (ou na hora, pelo botão *Run workflow*).
- `data/times.json` — os 20 times da liga e o `time_id` de cada um no Cartola.

Regra: a escalação de uma rodada só é gravada e mostrada depois que o mercado fecha.
