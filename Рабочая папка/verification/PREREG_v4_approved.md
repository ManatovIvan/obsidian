# Предрегистрация v4: обнаружение подмены роутера детектором, обученным только на роутере (2026-10-13)

Статус: УТВЕРЖДЕНО автором 2026-10-13 («Начинай»). Ни одна модель v4 не обучалась, признаки PARADIS
не вычислялись. Всё, что меняется после утверждения, — только через журнал отступлений.

Данные — весенние записи (4–5 мая 2026), те же, что в v3. Результаты v3 заморожены и не меняются.
Обозначения: ⟦…⟧ — цитата источника; ВЫБОР — решение, которого нет в источниках (проверяется по
§6.3, если у него есть разумные альтернативы); ВИЗУАЛЬНО — место источника без текстового слоя.

## 0. Проблема и гипотеза

**Проблема.** MAC-адрес подделывается, поэтому подмену точки доступа по нему не обнаружить; RF-отпечаток
предлагается как признак, который подделать труднее: ⟦UXHXNMQG с.7: «To guard against impostors injecting frames with forged MAC address»⟧,
⟦UXHXNMQG с.7: «the MAC address in the frame did not match the established identity»⟧.
Защитник знает свою точку доступа, но не атакующего:
⟦4WI4S249 с.6: «Because it is not practical to assume attackers are cooperative, hence, they are not available in the training stage»⟧.
Значит, детектор должен обучаться только на легитимном устройстве:
⟦4WI4S249 с.6: «In the training stage, similar to the binary classification approach, the K DUTs are treated as a single class. But differently, there is no other device required»⟧.
Открытый вопрос — работает ли это на записи бюджетного SDR (HackRF One) и не сводится ли к частоте несущей,
которая ⟦4WI4S249 с.6: «The output frequency is not stable but is subject to temperature and ageing»⟧.

**Г.** Детектор, обученный только на кадрах легитимного роутера из записей без атаки, в записи с атакой
отличает кадры атакующего, посланные от имени роутера, от кадров самого роутера.

- **Г-а.** Различение сохраняется, когда CFO снят.
- **Г-б.** Различение сохраняется, когда SNR атакующего и роутера выровнен.

## 1. Данные и метки

- Записи: R1, R2, R3 — только роутер; E1, E3 — роутер и атакующий одновременно. E2 исключена, как в v3:
  ⟦MTFI5CTD: «Значит эту сессию надо исключить из обучения»⟧.
- Атакующие — две разные платы ESP32, у каждой ровно одна запись:
  ⟦ZQSDDIQV: «Да, это были разные платы. Одна из них - без экрана, прошивка esp32 penetration tool, вторая - cyd»⟧.
  E1 — Marauder (⟦6BIKVSJR: «Я запускал команды и устройство чётко в соответствии с инструкцией в чате»⟧; в инструкции
  E1 = Marauder, E3 = Penetration Tool), Marauder и Bruce — на одной плате, Penetration Tool — на отдельной
  (⟦R24CPGW6: «Да, все правильно»⟧). Значит, E1 — плата CYD, E3 — плата без экрана.
- Роутер и приёмник неподвижны: ⟦P5JES2UM: «Роутер и приёмник зафиксированы на том же стенде, что и весной.»⟧
- Метки, кадры и окна — набор `dataset.npz` v3 без изменений (те же правила L1–L3 по содержимому кадров
  с верной FCS; мощность и CFO в разметке не используются). Объёмы:
  ⟦CCDXS9MS: «Объёмы (session, класс, правило): {"E1/router/L3": 1723, "E1/ESP32/L1": 31413, "E3/router/L3": 1953, "E3/ESP32/L1": 120, "E3/ESP32/L2": 1552, "R1/router/L3": 1289, "R2/router/L3": 1884, "R3/router/L3": 1942}»⟧.
- Вход всех моделей — последние 64 символа SYNC+SFD (1280 отсчётов), как C3 в v3. Биты этого участка у роутера
  и ESP32 совпадают (проверено в v3):
  ⟦CCDXS9MS: «E3 ESP32: кадров 1672, различных последовательностей 1, самая частая (1672 кадров) = 1101011100100011100000001111000100001101001101100000100101001001»⟧.

## 2. Разбиение

- **Обучение:** кадры роутера из R1, R2, R3. Валидация (где нужна) — последние по времени 20 % кадров
  каждой из R1–R3 (ВЫБОР; доля — как в v3).
- **Тест T1:** запись E1 — кадры роутера (отрицательный класс) и кадры ESP32 (положительный).
- **Тест T2:** запись E3 — то же.
- Кадры E1 и E3 при обучении не используются никак, в том числе для нормировки и выбора порогов.

В тесте классы записаны одновременно, поэтому различие нельзя объяснить днём или сессией записи.
Объяснить его положением атакующего — можно (см. §7).

## 3. Контроли (как в v3, код без изменений)

- **C1.** Энергия кадра нормируется к 1.
- **C2.** SNR выравнивается добавлением белого шума к кадрам роутера; варианты s0 (как есть) и s1 (выровнен).
  В обучении выравнивание не применяется (атакующего там нет, выравнивать не с чем) — ВЫБОР.
- **C4.** CFO: варианты c0 (оставлен) и c1 (снят поворотом на оценку CFO кадра) — и в обучении, и в тесте.

## 4. Реализации

Три класса подходов, которые обзор называет для обнаружения подмены без данных атакующего: расстояние до
сохранённых признаков (⟦4WI4S249 с.6: «The attacker is not registered beforehand, hence their features are largely different, which can be detected via a large feature distance»⟧),
ошибка восстановления автоэнкодера (⟦4WI4S249 с.6: «when the signal is from a rogue device, the MSE will be higher than a threshold»⟧)
и одноклассовая нейросеть (Ruff et al.). В каждой оценка аномальности тем больше, чем вероятнее атакующий.

### R-A. Признаки PARADIS и расстояние до сигнатуры роутера (Brik et al.)

- Признаки: ⟦UXHXNMQG с.6: «Ordered from most to least effective: (i) frequency error, (ii) SYNC correlation, (iii) I/Q offset, (iv) magnitude error, and (v), phase error»⟧;
  ⟦UXHXNMQG с.6: «Best results were achieved when all the metrics were combined together»⟧.
  Определения: ⟦UXHXNMQG с.5: «Phase error: the angle between the ideal and measured phasor»⟧,
  ⟦UXHXNMQG с.5: «Magnitude error: the difference in magnitudes of the ideal and measured phasor»⟧,
  ⟦UXHXNMQG с.6: «I/Q origin offset: the distance between the origin of the ideal I/Q plane and the origin of the observed symbols»⟧,
  ⟦UXHXNMQG с.6: «Frequency error: the difference between the ideal and observed carrier frequency»⟧,
  ⟦UXHXNMQG с.6: «SYNC correlation: the correlation of I/Q values from an observed and the ideal SYNC»⟧.
  Считаются по входному участку (символы SYNC+SFD после сжатия кодом Баркера); идеальные символы — по
  декодированным битам. Детали вычисления — при написании кода, по стандарту и рис. 5 Brik.
- Сигнатура и расстояние — как PARADIS-kNN: ⟦UXHXNMQG с.6: «PARADIS-kNN discards half of the signatures as outliers»⟧,
  ⟦UXHXNMQG с.6: «memorizes the per-component average of the rest»⟧; оценка кадра —
  ⟦UXHXNMQG с.6: «measured as the sum of absolute values of component-wise differences between signatures»⟧.
  ВЫБОР: признаки нормируются по среднему и с. к. о. обучающих кадров роутера (в статье «normalized» без способа);
  «выбросы» — половина кадров, дальше всех (L1) от покомпонентной медианы.
- Вариант c1 (Г-а): частотная ошибка исключается из признаков.

### R-B. Одноклассовая CNN — Deep SVDD (Ruff et al.)

- Цель обучения — One-Class Deep SVDD: ⟦P5CB3PIF с.4: «One-Class Deep SVDD simply employs a quadratic loss for penalizing the distance of every network representation»⟧;
  подходит, когда обучающие данные — один класс: ⟦P5CB3PIF с.4: «consistent with the assumption that the majority of training data is from one class»⟧.
- Оценка аномальности: ⟦P5CB3PIF с.4: «we can naturally define an anomaly score s for both variants of Deep SVDD by the distance of the point to the center of the hypersphere»⟧.
- Сеть φ — CNN «Homegrown» (как M1 v3: ⟦M8AF4MW7 с.3: «It is a very simple architecture composed by two one-dimensional (1D) convolutional layers (ConvLayers), each operating with 50 filters»⟧)
  с изменениями, которых требует Deep SVDD:
  - без смещений: ⟦P5CB3PIF с.6: «For Deep SVDD, we remove the bias terms in all network units to prevent a hypersphere collapse»⟧;
  - активации: ⟦P5CB3PIF с.7: «Leaky ReLU activations are used with leakiness α = 0.1»⟧;
  - выход φ — слой 80 (последний скрытый слой Homegrown); слой классификатора не нужен (ВЫБОР);
  - центр: ⟦P5CB3PIF с.7: «we set the hypersphere center c to the mean of the mapped data after performing an initial forward pass»⟧.
- Обучение: ⟦P5CB3PIF с.7: «we use the Adam optimizer (Kingma & Ba, 2014) with parameters as recommended in the original work and apply Batch Normalization»⟧;
  ⟦P5CB3PIF с.7: «with initial learning rate η = 10−4 , and subsequently η = 10−5»⟧; ⟦P5CB3PIF с.7: «for Deep SVDD 150 + 100»⟧ (эпохи);
  ⟦P5CB3PIF с.7: «We use a batch size of 200 and set the weight decay hyperparameter to λ = 10−6»⟧.
  Число эпох задано заранее — ранней остановки и валидации у R-B нет.
  ВЫБОР: Batch Normalization — после каждого скрытого слоя, без обучаемого сдвига (сдвиг — это смещение,
  запрещённое выше).
- Dropout не используется: в рецепте Ruff его нет (решение автора — ⟦IBQ835R2: «Делаем как в источнике»⟧).
- Предобучение (решение автора — там же): ⟦P5CB3PIF с.7: «for Deep SVDD use the weights from the trained DCAE encoder for initialization»⟧.
  Автоэнкодер: ⟦P5CB3PIF с.6: «For the DCAE encoder, we employ the same network architectures as we use for Deep SVDD»⟧;
  ⟦P5CB3PIF с.6: «The decoder is then created symmetrically, where we substitute max-pooling with upsampling»⟧;
  ⟦P5CB3PIF с.6: «We train the DCAE using the MSE loss»⟧; ⟦P5CB3PIF с.7: «For DCAE we train 250 + 100 epochs»⟧
  (те же η и размер пакета); начальные веса — ⟦P5CB3PIF с.7: «For the competing deep AD methods we initialize network weights by uniform Glorot weights»⟧.
  ВЫБОР: в Homegrown нет подвыборки, поэтому декодер — зеркальные полносвязные слои и транспонированные свёртки
  (они восстанавливают длину, которую убирают свёртки без дополнения).
- Зёрна (решение автора — там же): ⟦P5CB3PIF с.7: «Average AUCs in % with StdDevs (over 10 seeds) per method»⟧ —
  10 зёрен; зерно меняет начальные веса и порядок пакетов (и предобучения, и Deep SVDD).

### R-C. Свёрточный автоэнкодер (Yu et al.), ошибка восстановления

Как M2 v3, код без изменений: кодировщик и декодер из табл. I Yu et al., обучение только на кадрах роутера,
оценка — MSE: ⟦4WI4S249 с.6: «The mean square error (MSE) between u and u»⟧. Остановка обучения — как в v3.
ВЫБОР: 10 зёрен, как у R-B (иначе две нейросети сравнивались бы при разной проверке устойчивости).

## 5. Проверка обученности (до вывода о гипотезе)

Вырожденное решение известно для обеих нейросетей: ⟦P5CB3PIF с.5: «autoencoders with bias terms are vulnerable to converge to a constant mapping onto the mean»⟧;
в v3 так выродилась M1 в S4. Правило: если на тесте у оценки аномальности с. к. о. равно нулю (выход постоянен),
результат по этой реализации — «не определено», а не AUC 0,5. Повтор с изменённым обучением — только как
отступление, записанное в журнал до запуска.

## 6. Метрика и решения

### 6.1. Метрика
ROC AUC, положительный класс — ESP32; так же оценивает одноклассовые детекторы Ruff et al.:
⟦P5CB3PIF с.6: «evaluate the results quantitatively via AUC measure by using the ground truth labels in testing»⟧.
Смысл AUC и случайный уровень — ⟦343EFDIU с.8: «which has an area of 0.5, no realistic classifier should have an AUC less than 0.5»⟧.

### 6.2. Неопределённость
95 % интервал — блочный бутстрэп по кадрам теста, упорядоченным по времени, как §5.2 v3
(ℓ = ⌈C·n^{1/3}⌉, C ∈ {0,5; 1; 2}; B ∈ {1000; 2000}).

### 6.3. Чувствительность
Вывод засчитывается, только если он одинаков при всех 6 сочетаниях C × B (как §5.3 v3), а для R-B и R-C —
ещё и при всех 10 зёрнах (60 сочетаний). Дополнительно, как у Ruff et al., приводятся среднее и с. к. о. AUC по зёрнам.
Если хотя бы одно зерно дало «не определено» (§5), вывод по реализации — «не определено».

### 6.4. Решения (для каждой реализации отдельно)
- **Г** подтверждена, если в варианте s0c0 нижняя граница интервала AUC > 0,5 и в T1, и в T2.
- **Г-а** подтверждена, если то же выполняется в варианте s0c1.
- **Г-б** подтверждена, если то же выполняется в варианте s1c0.
- Вариант s1c1 (оба контроля сразу) — главный для вывода «отпечаток, не сводимый к CFO и SNR».
- Если условие выполнено только в одной из T1/T2 — «не подтверждена», в тексте называется, где выполнено.
- «Не определено» — по §5.

## 7. Что известно заранее (раскрывается в статье)

- В v3 одноклассовые M2 (автоэнкодер) и M3 (расстояние по CFO) уже проверялись на близких разбиениях
  (S3-A: обучение {R1, E1, R2} → тест {R3, E3}; S3-B: {R2, R3, E3} → {R1, E1}); их результаты известны автору
  и исполнителю. Разбиение v4 другое (обучение только на R1–R3), но исход для R-C и для R-A с CFO частично
  предсказуем. Новое в v4: R-A с признаками PARADIS, R-B, разбиение без записей с атакой в обучении.
- Ограничения: у каждого атакующего одна запись в одной позиции — устройство атакующего и его положение
  неразделимы; вывод формулируется как «другой передатчик», а не «другой экземпляр устройства». Две ESP32
  между собой не сравниваются. Стабильность отпечатка атакующего во времени не проверяется.

## 8. Решения автора

Приняты 2026-10-13: ⟦IBQ835R2: «Делаем как в источнике»⟧ — предобучение, отказ от dropout и 10 зёрен в R-B
(§4). Плата в E1 и E3 установлена по показаниям (§1).
