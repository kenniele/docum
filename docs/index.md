---
hide:
  - toc
  - navigation
---

# Функциональные флаги

Как микросервис выбирает форму заказа, если связь с сервисом управления прервалась?

<div class="timeline" data-demo>
<div class="time-controls" role="group" aria-label="Время после получения версии 7">
<button type="button" aria-pressed="false">59 с</button>
<button type="button" aria-pressed="true">60 с</button>
<button type="button" aria-pressed="false">61 с</button>
</div>
<div class="decision" aria-live="polite">
<strong>Обычная форма</strong>
<code>false/default/0</code>
<p>Срок снимка истёк. Микросервис применяет резерв.</p>
</div>
</div>

[Разобрать отказ и восстановление](demo.md){ .walk }

## Документы

<div class="directory" markdown="1">

[01 **Техническое задание** Границы системы, требования и сценарии приёмки](espd/tz.md)

[02 **Пояснительная записка** Выбор архитектуры, нагрузка и затраты](espd/pz.md)

[03 **Описание программы** Хранение, обмен по HTTPS и схемы](espd/op.md)

[04 **Руководство программиста** Запуск модели Go и диагностика](espd/rp.md)

</div>

## Проверка требований

Начните с [матрицы прослеживаемости](traceability.md) или [словаря](glossary.md). Двенадцать требований связаны с девятью сценариями. Пять сценариев воспроизводятся в модели Go. Остальные требуют работающего сервиса и PostgreSQL.
