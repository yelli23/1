# App Store Reviews Parser

Streamlit-приложение для сбора отзывов пользователей из App Store через публичный RSS endpoint.

## Что собирает

- app_id
- app_name
- country
- review_id
- author
- rating
- title
- content
- version
- date
- review_url

## Локальный запуск

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Запуск на Streamlit Cloud

1. Создайте GitHub-репозиторий.
2. Загрузите в него файлы:
   - `app.py`
   - `requirements.txt`
   - `README.md`
3. В Streamlit Cloud выберите репозиторий и файл запуска `app.py`.

## Пример App Store ссылки

```text
https://apps.apple.com/us/app/duolingo-language-lessons/id570060128
```
