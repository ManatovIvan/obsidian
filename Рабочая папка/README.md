# Рабочая папка (hackrf_poc)

Перенесена 2026-11-28 со старого сервера (`/media/igr/55e8da22-e7e0-4889-9047-3caeebed42ab/hackrf_poc`,
HDD 1,4 ТБ) через обратный SSH-туннель. Это рабочая папка циклов v3 и v4: приём и обработка
DSSS-кадров, сборка набора, модели, эксперименты, артефакты прогонов и документы.

## Что здесь

| Путь | Что внутри |
|---|---|
| `verification/` | ядро: приём `dsss_rx.py`, `iq_io.py`, `dataset_build.py`, `models.py`, `svdd.py`, `rc_cdae.py`, `paradis.py`, эксперименты `experiments.py` / `experiments_v4.py`, отчёты `report.py` / `report_v4.py`, ROC `roc_v4.py` / `roc_chart.py`, снимки и синхронизация Zotero, `obsidian_export.py`, `check_citations.py` |
| `verification/out/` | результаты: `results*.jsonl`, `report*.txt`, `dataset_report.txt`, `frames_*.csv`, `roc_v4_T2_s1c1.npz` (данные рисунка 1), журналы прогонов, сохранены и остановленные прогоны `aborted_run1–3` |
| `verification/article/build_docx.py` | сборка docx статьи из хранилища |
| `*.py` в корне | ранние эксперименты (fixed position, held-out position, FFT), обучение, живой монитор, сбор сессий |
| `best_*.pt` | веса моделей (май и октябрь 2026) |
| `Images/` | рисунки SVG/PNG: стенд, конвейер, CNN, ROC, результаты |
| `Documents/` | статьи (включая v2 и текущую `Manatov_CUOS2026`), презентация v2, PDF |
| `logs/` | журналы записи, реплеев и живых тестов |
| `tools/gr_flow`, `tools/microdetect` | собственные GNU Radio-блоки и сниффер деаутентификации |
| `settings` | параметры радио: 2472 МГц (канал 13), 20 MSPS, LNA 16, VGA 6 |

Логины и пароли в репозитории не хранятся: в `autocollect_legit_day.sh` доступ к микро-ПК
задаётся переменными окружения `MICROPC_USER` и `MICROPC_PASS`.

## Что не перенесено и почему

| Что | Где осталось / как восстановить |
|---|---|
| `dataset/` (1,3 ТБ raw, ~20 ГБ `.npz`, 27 ГБ `session_*.bin`) | старый сервер: запись и обработка продолжаются там |
| `verification/out/dataset.npz` (423 МБ) | старый сервер; SHA-256 `29784eebb191bc23c57d3486c08e2c4eb1a0ad8ac80322e208393c0ec93bb21e`; пересобирается `verification/dataset_build.py` из `dataset/` и `frames_*.csv` |
| `.venv/` (7 ГБ) | пересоздаётся на новом месте (см. «Окружение») |
| `recon/`, `test4.bin` | записи, старый сервер |
| `Istochniki/` (32 PDF) | все источники — в Zotero (коллекция «ЦУОС 2026 — RF fingerprinting») |
| `obsidian/` | старая копия хранилища (коммит `2a596ea`); актуальное — в этом репозитории |
| `tools/gr-ieee802-11` | сторонний клон: <https://github.com/bastibl/gr-ieee802-11.git>, коммит `ad0598e` |
| `tools/gr-foo` | сторонний клон: <https://github.com/bastibl/gr-foo.git>, коммит `4c2a471` |
| `tools/marauder_fw` | прошивки ESP32 Marauder (`cyd_2usb.bin`, installer) — релизы проекта |
| `verification/sources_cache/` | кеш PDF из Zotero, восстанавливается |
| старые `zotero_backup_*.json` | оставлены два: последний от 22.10.2026 и `before_restructure` |

## Доступ к старому серверу

У сервера нет белого IP — соединение инициирует он. На нём лежит `~/bin/revtunnel.sh`
(цикл переподключения, ключ `~/.ssh/tunnel_ed25519`). После включения сервера:

```
nohup ~/bin/revtunnel.sh >/tmp/revtunnel.log 2>&1 &
```

На этом сервере туннель слушает `127.0.0.1:22122`; вход — `ssh oldserver`
(алиас в `~/.ssh/config`). Нужен для задач записи, тестов на оборудовании и тяжёлых вычислений.

## Окружение на этом сервере

- Python 3.11, venv `/home/opencode/.venvs/cuos` (python-pptx, matplotlib, numpy, pillow, defusedxml, lxml);
- pandoc 2.17, LibreOffice 7.4, poppler;
- Zotero — через веб-API, ключ в `~/.config/zotero/api.key` (права 600).

## Воспроизведение

Порядок: `dsss_rx.py` → `dataset_build.py` → `experiments_v4.py` → `report_v4.py` →
`roc_v4.py` / `roc_chart.py`. Сборка docx статьи — `verification/article/build_docx.py`.
Входы и выходы каждого скрипта описаны в его докстринге.
