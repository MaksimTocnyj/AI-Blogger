# AI-Blogger MAX — изменения v24

## Чистота тестового контура
- Исправлено закрытие двух SQLite-соединений, которые открывались в тестах для имитации устаревших записей.
- Полный набор тестов теперь проходит при `PYTHONWARNINGS=error::ResourceWarning`, без предупреждений о незакрытых SQLite-соединениях.

## Проверки
- `python -m compileall -q .` — успешно.
- `PYTHONWARNINGS=error::ResourceWarning python -m unittest discover -s tests -v` — 15 тестов успешно.
