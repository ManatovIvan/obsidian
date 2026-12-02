# Графика и сборка презентации

- `make_talk_figures.py` — рисунки слайдов 2–5, 7, 8 (`out/`).
- `make_methods_variants.py` — рисунок методик, вариант A (`variant_A_methods.png`).
- `talk_deck.py` — сборка `Презентация ЦУОС 2026.pptx` из шаблона конференции.
- `stock/` — исходные фотографии устройств (свободные лицензии, источники — в шапке
  `make_talk_figures.py`); `*_sticker.png` — они же с убранным белым фоном.
- `work/` — промежуточные вырезки панелей реальных записей; в презентацию не идут.
- `render/` — PDF и PNG для постраничной проверки.

Сборка: `~/.venvs/cuos/bin/python make_talk_figures.py && ~/.venvs/cuos/bin/python talk_deck.py`.
