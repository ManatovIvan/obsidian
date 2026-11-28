# Предрегистрация проверки аннотации (черновик v3, 2026-10-12)

Статус: УТВЕРЖДЕНО автором 2026-10-12 («Выглядит хорошо. Продолжай»). Ни одна модель не обучалась. Числа, полученные
после утверждения, не могут менять этот документ; любое отступление записывается отдельно
с причиной.

Изменения относительно v2: найдены источники для оценки шума (стандарт, ANIPI), снятия
модуляции (PARADIS, UXHXNMQG), архитектуры автоэнкодера (Yu et al., 8M6KI8HE), порядка
разбиения во времени (4WI4S249) и длины блока бутстрэпа (Künsch, T5MH3E88; Nordman–Lahiri,
DDSA936W). Добавлен принцип анализа чувствительности (§5.3).

Цитаты ⟦КЛЮЧ с.N: «…»⟧ проверяются `python check_citations.py PREREG_draft_v3.md`; для
скана Künsch — через OCR (в отчёте помечено). ВИЗУАЛЬНО — формулы, которые текстом не
извлекаются, сверяются по указанной странице. ВЫБОР — решение без источника.

## 0. Что проверяется

Аннотация v3 (уже подана) утверждает четыре вещи:

- **H1.** RF-отпечаток позволяет отличить кадры роутера от кадров ESP32 (в аннотации AUC 0,93
  при случайном разбиении).
- **H2.** При разбиении по сессиям AUC CNN падает (в аннотации 0,65).
- **H3.** Автоэнкодер и оценщик CFO при разбиении по сессиям близки к случайному (≈ 0,50).
- **H4.** Основное ограничение — канальные (межсессионные) эффекты при малом числе сессий.

Цифры аннотации — объект проверки, а не цель: ничего не подбирается под них.

## 1. Данные и метки

Метки — только по содержимому кадров с верной FCS (разметка GZJDPPNF). Мощность и CFO в
разметке не используются, иначе проверка физических признаков стала бы круговой.

- Сессия E2 исключается: ⟦MTFI5CTD: «Значит эту сессию надо исключить из обучения»⟧.
- Роутер: ⟦JV2GWUWN: «MAC-адрес (BSSID) легитимного роутера ZyXEL — 28:28:5d:e0:6c:c6, SSID — urfu»⟧.
- **L1 (ESP32, deauth).** Deauthentication с A1 = ff:ff:ff:ff:ff:ff, reason 2, номер 4095:
  ⟦GZJDPPNF: «28:28:5d:e0:6c:c6 | deauth | 31413 | 41 [39; 46] | -193 [-195; -191] |»⟧ (E1);
  deauth самого роутера другие — ⟦GZJDPPNF: «адресаты deauth/disassoc (A1): {'ce:8e:50:f1:69:a3': 16}»⟧ (R2).
- **L2 (ESP32, клоны beacon/probe_resp).** Метка TSF из другой семьи, чем у роутера; TSF
  считает микросекунды: ⟦JHCW99MH с.2050: «Each STA shall maintain a TSF timer with modulus 264 counting in increments of microseconds.»⟧
  Семья роутера — та, чья величина (TSF − время в записи) продолжает возрастающий ряд роутера
  из предыдущих сессий. В E3 это семья 7765 с; семья 31 с — ESP32.
- **L3 (роутер).** Остальные кадры с верной FCS и TA = MAC роутера.
- Кадры без верной FCS, OFDM и CCK не используются.

Объёмы (GZJDPPNF): ESP32 ≈ 31 413 (E1) и ≈ 1 672 (E3); роутер ≈ 1 300–2 000 на сессию.

## 2. Обязательные проверки до моделей

- **C1. Мощность.** Энергия кадра нормируется к 1, как в ⟦8B73M9ND с.4: «helperNormalizeFramePower(txWaveform)»⟧:
  ESP32 слабее роутера на ~20 дБ.
- **C2. SNR.** Влияние SNR известно: ⟦5AG9M5DK с.6: «When the model is trained with high quality data (high SNR) but tested on lower quality data (low SNR), as seen in Subtask 4B, the accuracy is low»⟧.
  Мощность шума измеряется так же, как стандарт определяет индикатор шума — на интервалах, где
  нет кадров: ⟦JHCW99MH с.159: «the average noise plus interference power measured on a channel that meets the two simultaneous»⟧
  ⟦JHCW99MH с.159: «1) the station (STA) is not transmitting a frame, and 2) the station (STA) is not receiving a frame»⟧.
  Здесь: интервалы записи, где разметка не нашла ни одного кадра (усиление приёмника
  постоянно — ⟦AFRD8SPW: «-l 16 -g 6»⟧). Выравнивание SNR — добавлением белого гауссова шума
  к кадрам роутера: ⟦ZVD6ASEA с.17: «added white Gaussian noise to the training samples to simulate the received signals with different SNRs»⟧.
  Отпечаток считается найденным, только если результат сохраняется после выравнивания.
- **C3. Содержимое.** Вход сети — последние 64 символа SYNC+SFD (1280 отсчётов): фиксированная
  известная последовательность, ⟦KA7QUMSE с.3: «long training symbol (LTS) in Wi-Fi, we choose these sequences as target symbols for RFF extraction»⟧;
  длина не меньше порога ⟦5AG9M5DK с.7: «there is no sharp increase past 800 samples»⟧.
  Проверка до моделей: сравниваются скремблированные биты SYNC роутера и ESP32 (они зависят от
  начального состояния скремблера, ⟦JHCW99MH с.2756: «The scrambler should be initialized to any state except all 1s when transmitting.»⟧).
  - Если совпадают — вход используется как есть: последовательность общая.
  - Если различаются — вход сравнивается с идеальной (восстановленной по декодированным битам)
    последовательностью, как в PARADIS для 802.11b: ⟦UXHXNMQG с.6: «SYNC correlation: the correlation of I/Q values from an observed and the ideal SYNC»⟧,
    ⟦UXHXNMQG с.5: «Modulation errors are typically measured by comparing phasors»⟧; технически —
    умножение каждого символа на его идеальный знак ±1 (ВИЗУАЛЬНО JHCW99MH с.2765, табл. 15-7).
- **C4. CFO.** Самый сильный признак в PARADIS — ⟦UXHXNMQG с.6: «Ordered from most to least effective: (i) frequency error»⟧,
  но нестабильный: ⟦4WI4S249 с.6: «The output frequency is not stable but is subject to temperature and ageing»⟧,
  ⟦ZVD6ASEA с.6: «it is unstable in many IoT devices»⟧. CNN проверяется в двух вариантах:
  (а) CFO оставлен, (б) CFO снят поворотом на оценку CFO кадра.

## 3. Модели (как в аннотации)

- **M1. CNN «Homegrown»:** ⟦M8AF4MW7 с.3: «It is a very simple architecture composed by two one-dimensional (1D) convolutional layers (ConvLayers), each operating with 50 filters»⟧,
  ⟦M8AF4MW7 с.3: «A dropout of rate 0.5 is also used to reduce overfitting.»⟧ Остальные детали — по
  тексту и рис. 1(a) этой статьи при написании кода. Выход — вероятность «ESP32».
- **M2. Свёрточный автоэнкодер, обучаемый только на кадрах роутера.** Постановка:
  ⟦4WI4S249 с.5: «Because rogue devices do not appear in the training stage»⟧; принцип —
  ⟦4WI4S249 с.6: «Autoencoder (AE) is a popular unsupervised deep learning architecture for anomaly detection»⟧,
  оценка аномальности — ⟦4WI4S249 с.6: «The mean square error (MSE) between u and u»⟧.
  Архитектура — кодировщик и декодер из табл. I работы Yu et al. (вход там тоже 1280×2):
  кодировщик ⟦8M6KI8HE с.4: «128 × (10 × 1)»⟧ → MaxPool → ⟦8M6KI8HE с.4: «128 × (3 × 2)»⟧ → MaxPool;
  декодер — зеркально с ⟦8M6KI8HE с.4: «UpSampling»⟧ и выходным слоем ⟦8M6KI8HE с.4: «1 × (3 × 1)»⟧.
  Классификатор из той работы не используется (у нас обучение без меток атакующего).
  Обучение: ⟦8M6KI8HE с.4: «using an Adam solver with a batch size of 64»⟧, ⟦8M6KI8HE с.4: «The initial learning rate was set to 0.001»⟧.
- **M3. Оценщик CFO.** Аномальность = |CFO кадра − медиана CFO роутера на обучающих сессиях|.

## 4. Разбиения

- **S1. Случайное**, 70/20/10: ⟦M8AF4MW7 с.6: «70% for training, 20% for validation, and 10% for testing»⟧.
  Постановка аннотации для H1.
- **S2. Внутри сессии по времени** (E1 и отдельно E3): первые 70 % времени — обучение, 20 % —
  валидация, последние 10 % — тест. Тест идёт после обучения, потому что детектор обучают до
  атаки, а атакующего при обучении нет: ⟦4WI4S249 с.6: «it is not practical to assume attackers are cooperative»⟧.
  Роутер и ESP32 записаны одновременно — межсессионные эффекты исключены. Самая чистая проверка H1.
- **S3. По сессиям** — аналог ⟦5AG9M5DK с.4: «In Subtask 3A, the training and the test set are collected in two different days. This aims to capture variability in channel conditions.»⟧
  Две свёртки: {R1, E1, R2} → {R3, E3} и {R2, R3, E3} → {R1, E1}. Плата ESP32 в тесте — другая,
  чем в обучении (для M1): проверка на неизвестном атакующем,
  ⟦8B73M9ND с.1: «The class "Unknown" represents any transmitting device»⟧. Отвечает на H2 и H3.
- **S4. Сессия как класс (H4).** Только кадры роутера; M1 отличает кадры сессии A от сессии B
  (все пары из R1, R2, R3, E1, E3), разбиение по времени как в S2. Усиление постоянно
  (⟦AFRD8SPW: «-l 16 -g 6»⟧), роутер и HackRF закреплены (⟦H8JPUJ7G: «Да, причём закреплены жёстко»⟧).

## 5. Метрика, неопределённость, решения

### 5.1. Метрика

ROC AUC, положительный класс — ESP32 (для S4 — сессия B):
⟦343EFDIU с.8: «the AUC of a classifier is equivalent to the probability that the classifier will rank a randomly chosen positive instance higher than a randomly chosen negative instance»⟧.
Случайный уровень: ⟦343EFDIU с.8: «which has an area of 0.5, no realistic classifier should have an AUC less than 0.5»⟧.

### 5.2. Неопределённость

Разброс обязателен: ⟦343EFDIU с.9: «Without a measure of variance we cannot compare the classifiers»⟧.
Кадры внутри сессии зависимы, поэтому — блочный бутстрэп Künsch:
⟦T5MH3E88 с.1: «Bootstrap replicates are constructed by selecting blocks of length»⟧
⟦T5MH3E88 с.1: «randomly with replacement among the blocks of observations»⟧.
Тестовые кадры упорядочены по времени, блок — ℓ подряд идущих кадров. Условия Künsch
(ВИЗУАЛЬНО T5MH3E88 с.1: l(n) → ∞, l(n)/n → 0) выполняются при ℓ порядка n^{1/3}:
это порядок MSE-оптимальной длины (ВИЗУАЛЬНО DDSA936W с.6, формула (2.3): ℓ⁰ₙ = C₀n^{1/3}).
Константа C₀ зависит от неизвестных параметров процесса, поэтому берётся сетка, как у
Nordman–Lahiri (⟦DDSA936W с.6: «we shall create a collection of block lengths»⟧):
ℓ = ⌈C·n^{1/3}⌉ при C ∈ {0,5; 1; 2} (ВЫБОР значений C, см. §5.3). 2000 повторов бутстрэпа
(ВЫБОР), интервал — 2,5 и 97,5 процентили.

### 5.3. Анализ чувствительности (принцип)

Каждое оставшееся решение ВЫБОР проверяется при всех заранее перечисленных значениях;
вывод по гипотезе считается подтверждённым, только если он одинаков при всех значениях.
Перечень: C ∈ {0,5; 1; 2} (длина блока); число повторов бутстрэпа {1000; 2000}.

### 5.4. Решения (фиксируются сейчас)

- H1 подтверждается, если в S2 (обе сессии), с выравниванием SNR и со снятым CFO, нижняя
  граница 95 % интервала AUC > 0,5. Сравнение с 0,93 аннотации — отдельной строкой.
- H2 подтверждается, если AUC M1 в S3 ниже, чем в S1, и интервалы не пересекаются.
- H3 подтверждается для модели, если 95 % интервал AUC в S3 содержит 0,5.
- H4 подтверждается, если подпись сессии (S4) различима (нижняя граница > 0,5) и провал S3
  относительно S2 не объясняется SNR (C2). Иначе H4 формулируется как «межсессионные
  эффекты», без слова «канальные».
- Публикуются все результаты, включая неудобные.

## 6. Ограничения (называются в статье прямо; это PoC и задел для дальнейшей работы)

- Две платы ESP32 и один роутер; каждая плата — в одной сессии
  (⟦R24CPGW6: «прошивки Bruce и Marauder запускались на одной плате, ESP32 Wi-Fi Penetration Tool — на отдельной»⟧).
- RF-подпись — сочетание устройства и канала:
  ⟦8B73M9ND с.1: «A wireless transmitter-receiver pair creates a unique RF signature at the receiver that is a combination of the channel and RF impairments»⟧.
- OFDM-кадры не используются.

## 7. Источники, добавленные для этой версии

343EFDIU Fawcett 2006; T5MH3E88 Künsch 1989 (скан, PDF от автора); UXHXNMQG Brik et al. 2008
(PARADIS); 8M6KI8HE Yu et al. 2019; DDSA936W Nordman, Lahiri 2014.

## 8. Оставшиеся решения ВЫБОР

- значения C для длины блока и число повторов бутстрэпа — закрыты анализом чувствительности (§5.3);
- порог «нижняя граница > 0,5» опирается на случайный уровень 0,5 (Fawcett), уровень 95 % — общепринятый, источник не добавлялся.
