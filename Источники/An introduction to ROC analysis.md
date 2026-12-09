# An introduction to ROC analysis

Источник Zotero: [343EFDIU](zotero://select/library/items/343EFDIU). Цитаты — выделения в PDF. Сгенерировано — не править вручную.

«ROC graphs are two-dimensional graphs in which tp rate is plotted on the Y axis and fp rate is plotted on the X axis» — с. 2 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=2&annotation=QQFMXTHB)
Используется в коде: [[Код roc_chart.py#^c-dc67a5|roc_chart.py:33]]; в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-2-qqfmxthb

«The false positive rate (also called false alarm rate)» — с. 2 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=2&annotation=7W6EPJWX)
в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-2-7w6epjwx

«also called hit rate and recall» — с. 2 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=2&annotation=6TGJDC8A)
в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-2-6tgjdc8a

«one point in ROC space is better than another if it is to the northwest (tp rate is higher, fp rate is lower, or both) of the first» — с. 2 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=2&annotation=BSMHHHG8)
в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-2-bsmhhhg8

«The diagonal line y = x represents the strategy of randomly guessing a class» — с. 3 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=3&annotation=J8P67JG4)
в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-3-j8p67jg4

«if the classifier output is above the threshold, the classifier produces a Y, else a N. Each threshold value produces a different point in ROC space» — с. 3 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=3&annotation=JPD37SAJ)
в заметках: [[Текст статьи#^u3-4|Текст статьи ^u3-4]] ^343efdiu-3-jpd37saj

«These are necessary in order to correctly handle sequences of equally scored instances» — с. 6 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=6&annotation=637Q8WCT)
Используется в коде: [[Код roc_chart.py#^c-f81311|roc_chart.py:32]] ^343efdiu-6-637q8wct

«can simply sort the test instances decreasing by f scores and move down the list, processing one instance at a time and updating TP and FP as we go» — с. 6 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=6&annotation=25WK3PBD)
Используется в коде: [[Код roc_chart.py#^c-a339ed|roc_chart.py:29]] ^343efdiu-6-25wk3pbd

«This is equivalent to the Wilcoxon test of ranks» — с. 8 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=8&annotation=7CSKAXIQ)
Используется в коде: [[Код metrics.py#^c-50a250|metrics.py:11]] ^343efdiu-8-7cskaxiq

«the AUC of a classifier is equivalent to the probability that the classifier will rank a randomly chosen positive instance higher than a randomly chosen negative instance» — с. 8 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=8&annotation=EM2J99S8)
Используется в коде: [[Код metrics.py#^c-50a250|metrics.py:11]], [[Код talk_figures.py#^c-e9d81f|talk_figures.py:26]], [[Код talk_figures.py#^c-c97749|talk_figures.py:28]], [[Код talk_figures.py#^c-ecdcc0|talk_figures.py:112]]; в заметках: [[Введение (черновик)#Введение|Введение (черновик) › Введение]] · [[Предрегистрация#5.1. Метрика|Предрегистрация › 5.1. Метрика]] · [[Текст статьи#^u2-5|Текст статьи ^u2-5]] · [[Текст статьи#^u4-2|Текст статьи ^u4-2]] ^343efdiu-8-em2j99s8

«which has an area of 0.5, no realistic classifier should have an AUC less than 0.5» — с. 8 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=8&annotation=EMGDRV8E)
в заметках: [[Предрегистрация v4#6.1. Метрика|Предрегистрация v4 › 6.1. Метрика]] · [[Предрегистрация#5.1. Метрика|Предрегистрация › 5.1. Метрика]] · [[Текст статьи#^u2-5|Текст статьи ^u2-5]] ^343efdiu-8-emgdrv8e

«Without a measure of variance we cannot compare the classifiers» — с. 9 [↗ PDF](zotero://open-pdf/library/items/7SDFQTKR?page=9&annotation=NWFUJPVW)
в заметках: [[Предрегистрация#5.2. Неопределённость|Предрегистрация › 5.2. Неопределённость]] ^343efdiu-9-nwfujpvw
