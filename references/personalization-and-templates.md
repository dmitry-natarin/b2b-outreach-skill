# ICP, оффер, персонализация и шаблоны

## ICP и offer

Использовать валидный JSON без изменений, если он уже есть. Для сырого материала сначала восстановить структурированный draft, затем `prepare_icp` или `prepare_offer` задаёт только отсутствующие критические вопросы. Не заполнять отрасль, роль, проблему, решение, claim или ограничение догадкой.

Сегмент всегда имеет вид `company type | LPR role | trigger`; это допускает разный pain/value и разные шаблоны для ролей.

## Personalization

Факт допускается в кандидаты только с типом, evidence ID, URL или source ID, датой получения и пятью оценками от 0 до 1: freshness, specificity, offer relevance, source reliability и confidence. Неполный или устаревший факт исключается. Ranking выбирает один `SELECTED` и не более трёх `ALTERNATE`, сохраняя причину и evidence ID.

Генерация получает выбранный факт и подтверждённый solution offer. Текст не добавляет диагноз, кейс, метрику или факт; при отсутствии условия возвращается `INSUFFICIENT_EVIDENCE`. Не использовать закрытые личные данные. Проверить, что итог содержит 1–2 предложения, не пересказывает главную страницу и имеет источник и дату.

## Шаблоны и последовательность

Шаблон имеет разрешённые segments и personalization types, три письма, subject/body, один CTA, angle и delay. До использования валидировать:

- Email 1: день 0 и буквальная строка `{{персонализация}}`;
- Email 2: +3 дня и другой angle;
- Email 3: +5 дней после второго и `soft_close=true`;
- каждое body не длиннее 120 слов; без CAPS, `!!` и агрессивных обещаний.

Стандартный шаблон хранит `{{персонализация}}` буквально. Не заменять её автоматически: персонализация остаётся отдельным проверяемым полем до ручной проверки. `sequence generate` создаёт CSV-ready JSON, но не отправляет письма.

Локальные маршруты:

```text
python scripts/runtime/outreach.py personalization rank --company-id company_1 --facts facts.json
python scripts/runtime/outreach.py icp check --input icp-draft.json
python scripts/runtime/outreach.py offer check --input offer-draft.json
python scripts/runtime/outreach.py templates validate --input template.json
python scripts/runtime/outreach.py sequence generate --record record.json --template template.json --personalization personalization.json
```
