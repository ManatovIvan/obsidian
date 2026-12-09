# Exposing the Fingerprint  Dissecting the Impact of the Wireless Channel on Radio Fingerprinting

Источник Zotero: [M8AF4MW7](zotero://select/library/items/M8AF4MW7). Цитаты — выделения в PDF. Сгенерировано — не править вручную.

«Radio fingerprinting uniquely identifies wireless devices by leveraging tiny hardware-level imperfections inevitably present in off-the-shelf radio circuitry.» — с. 1 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=1&annotation=MHKJVMMF)
в заметках: [[Введение (черновик)#Введение|Введение (черновик) › Введение]] · [[План презентации]] · [[Текст статьи#^u1-1|Текст статьи ^u1-1]] ^m8af4mw7-1-mhkjvmmf

«A dropout of rate 0.5 is also used to reduce overfitting.» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=T7PJDBSJ)
Используется в коде: [[Код models.py#^c-be1a2b|models.py:47]]; в заметках: [[Предрегистрация#3. Модели (как в аннотации)|Предрегистрация › 3. Модели (как в аннотации)]] ^m8af4mw7-3-t7pjdbsj

«By using the categorical cross-entropy as loss function» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=RMCJGPDD)
Используется в коде: [[Код models.py#^c-30b154|models.py:136]] ^m8af4mw7-3-rmcjgpdd

«It is a very simple architecture composed by two one-dimensional (1D) convolutional layers (ConvLayers), each operating with 50 filters» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=D7UA9P5G)
Используется в коде: [[Код models.py#^c-be1a2b|models.py:47]], [[Код svdd.py#^c-7942ea|svdd.py:25]]; в заметках: [[Предрегистрация v4#R-B. Одноклассовая CNN — Deep SVDD (Ruff et al.)|Предрегистрация v4 › R-B. Одноклассовая CNN — Deep SVDD (Ruf…]] · [[Предрегистрация#3. Модели (как в аннотации)|Предрегистрация › 3. Модели (как в аннотации)]] · [[Текст статьи#^u2-3|Текст статьи ^u2-3]] ^m8af4mw7-3-d7ua9p5g

«The output of the ConvLayers is then fed to two dense layers of 256, and 80 neurons, respectively.» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=5SD89KF8)
Используется в коде: [[Код models.py#^c-be1a2b|models.py:47]], [[Код svdd.py#^c-ac4ec8|svdd.py:18]], [[Код svdd.py#^c-7942ea|svdd.py:25]]; в заметках: [[Текст статьи#^u2-3|Текст статьи ^u2-3]] ^m8af4mw7-3-5sd89kf8

«a softmax layer is used to get the classification probability» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=XFUN3CRC)
Используется в коде: [[Код models.py#^c-be1a2b|models.py:47]] ^m8af4mw7-3-xfun3crc

«and rectified linear units (ReLU) as activation function» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=W9EXZXST)
Используется в коде: [[Код models.py#^c-ba3076|models.py:60]] ^m8af4mw7-3-w9exzxst

«of size 1x7 and 2x7 for the first and second ConvLayer, respectively» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=WATM7KBZ)
Используется в коде: [[Код models.py#^c-be1a2b|models.py:47]], [[Код svdd.py#^c-7942ea|svdd.py:25]], [[Код svdd.py#^c-1fe43e|svdd.py:34]], [[Код svdd.py#^c-b91f4a|svdd.py:36]] ^m8af4mw7-3-watm7kbz

«we force each kernel to jointly learn a pattern across the I and Q components» — с. 3 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=3&annotation=QFBXFMH9)
Используется в коде: [[Код models.py#^c-0caa6b|models.py:38]] ^m8af4mw7-3-qfbxfmh9

«70% for training, 20% for validation, and 10% for testing» — с. 6 [↗ PDF](zotero://open-pdf/library/items/FHVB2WDX?page=6&annotation=9MC327QF)
в заметках: [[Предрегистрация#4. Разбиения|Предрегистрация › 4. Разбиения]] ^m8af4mw7-6-9mc327qf
