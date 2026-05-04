import random
import re
import time
from typing import Any

import pandas as pd
import requests
import streamlit as st


# =========================
# Backend: универсальная бизнес-логика
# =========================

REVIEW_COLUMNS = [
    "app_id",
    "app_name",
    "country",
    "review_id",
    "author",
    "rating",
    "title",
    "content",
    "version",
    "date",
    "review_url",
]


class AppStoreReviewsError(Exception):
    """Понятная ошибка для пользовательского интерфейса."""


def extract_app_id(input_value: str) -> str:
    """
    Извлекает App ID из ссылки App Store или возвращает введённый ID.

    Примеры:
    - https://apps.apple.com/us/app/duolingo-language-lessons/id570060128
    - 570060128
    """
    if not input_value or not input_value.strip():
        raise AppStoreReviewsError("Введите ссылку App Store или App ID.")

    value = input_value.strip()

    if re.fullmatch(r"\d+", value):
        return value

    match = re.search(r"/id(\d+)", value)
    if not match:
        raise AppStoreReviewsError(
            "Не удалось извлечь App ID. Проверьте ссылку App Store или введите ID вручную."
        )

    return match.group(1)


def _empty_reviews_df() -> pd.DataFrame:
    return pd.DataFrame(columns=REVIEW_COLUMNS)


def _safe_get(data: dict[str, Any], path: list[str], default: str = "") -> str:
    """Безопасно достаёт вложенные значения из RSS JSON."""
    current: Any = data

    for key in path:
        if not isinstance(current, dict):
            return default
        current = current.get(key)

    if current is None:
        return default

    return str(current)


def _parse_review_entry(entry: dict[str, Any], app_id: str, country: str) -> dict[str, str]:
    """Приводит один отзыв из RSS к единому формату."""
    return {
        "app_id": app_id,
        "app_name": _safe_get(entry, ["im:name", "label"]),
        "country": country,
        "review_id": _safe_get(entry, ["id", "label"]),
        "author": _safe_get(entry, ["author", "name", "label"]),
        "rating": _safe_get(entry, ["im:rating", "label"]),
        "title": _safe_get(entry, ["title", "label"]),
        "content": _safe_get(entry, ["content", "label"]),
        "version": _safe_get(entry, ["im:version", "label"]),
        "date": _safe_get(entry, ["updated", "label"]),
        "review_url": _safe_get(entry, ["link", "attributes", "href"]),
    }


def fetch_reviews(app_id: str, country: str = "us", max_reviews: int = 500) -> pd.DataFrame:
    """
    Собирает отзывы из публичного RSS endpoint App Store.

    Остановка происходит, если:
    - достигнут max_reviews;
    - RSS больше не возвращает новые отзывы;
    - достигнут лимит страниц;
    - возникла ошибка сети.
    """
    if not app_id or not re.fullmatch(r"\d+", str(app_id)):
        raise AppStoreReviewsError("Некорректный App ID.")

    country = (country or "us").lower().strip()

    try:
        max_reviews = int(max_reviews)
    except ValueError as exc:
        raise AppStoreReviewsError("Количество отзывов должно быть числом.") from exc

    if max_reviews <= 0:
        return _empty_reviews_df()

    max_reviews = min(max_reviews, 5000)
    max_pages = 10  # RSS обычно отдаёт до 500 отзывов на страницу, 10 страниц = максимум 5000

    reviews: list[dict[str, str]] = []
    seen_review_ids: set[str] = set()

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 AppStoreReviewsCollector/1.0 "
                "(compatible; product-research)"
            )
        }
    )

    page = 1

    while len(reviews) < max_reviews and page <= max_pages:
        url = (
            f"https://itunes.apple.com/{country}/rss/customerreviews/"
            f"page={page}/id={app_id}/sortby=mostrecent/json"
        )

        try:
            response = session.get(url, timeout=20)
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise AppStoreReviewsError(f"Ошибка сети на странице {page}: {exc}") from exc
        except ValueError as exc:
            raise AppStoreReviewsError(f"Не удалось прочитать ответ App Store на странице {page}.") from exc

        entries = payload.get("feed", {}).get("entry", [])

        if not entries:
            break

        if isinstance(entries, dict):
            entries = [entries]

        new_reviews_on_page = 0

        for entry in entries:
            # Первый entry иногда содержит метаданные приложения, а не отзыв.
            if not isinstance(entry, dict) or "im:rating" not in entry:
                continue

            parsed_review = _parse_review_entry(entry, app_id, country)
            review_id = parsed_review.get("review_id", "")

            if review_id and review_id in seen_review_ids:
                continue

            if review_id:
                seen_review_ids.add(review_id)

            reviews.append(parsed_review)
            new_reviews_on_page += 1

            if len(reviews) >= max_reviews:
                break

        if new_reviews_on_page == 0:
            break

        page += 1
        time.sleep(random.uniform(0.5, 1.0))

    if not reviews:
        return _empty_reviews_df()

    df = pd.DataFrame(reviews, columns=REVIEW_COLUMNS)
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    return df


def save_to_csv(df: pd.DataFrame, filename: str) -> None:
    """Сохраняет DataFrame в CSV с UTF-8-SIG, чтобы файл корректно открывался в Excel."""
    df.to_csv(filename or "reviews.csv", index=False, encoding="utf-8-sig")


def convert_df_to_csv(df: pd.DataFrame) -> bytes:
    """Готовит CSV bytes для Streamlit download_button."""
    return df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


# =========================
# Interface layer: Streamlit UI
# =========================

def render_streamlit_app() -> None:
    st.set_page_config(
        page_title="App Store Reviews Parser",
        page_icon="📱",
        layout="wide",
    )

    st.title("📱 App Store Reviews Parser")
    st.caption("Сбор отзывов конкурентов из App Store для продуктовой аналитики")

    with st.sidebar:
        st.header("Параметры сбора")

        app_input = st.text_input(
            "Ссылка App Store или App ID",
            value="https://apps.apple.com/us/app/duolingo-language-lessons/id570060128",
            help="Можно вставить полную ссылку App Store или только числовой App ID.",
        )

        country = st.selectbox(
            "Страна App Store",
            options=[
                "us",
                "ru",
                "gb",
                "ca",
                "au",
                "de",
                "fr",
                "es",
                "it",
                "br",
                "mx",
                "jp",
                "kr",
            ],
            index=0,
        )

        max_reviews = st.slider(
            "Количество отзывов",
            min_value=100,
            max_value=5000,
            value=500,
            step=100,
        )

        filename = st.text_input("Имя CSV-файла", value="reviews.csv")

        collect_button = st.button("Собрать отзывы", type="primary", use_container_width=True)

    if not collect_button:
        st.info("Укажите параметры слева и нажмите «Собрать отзывы».")
        st.markdown(
            """
            **Пример для Duolingo:**  
            `https://apps.apple.com/us/app/duolingo-language-lessons/id570060128`
            """
        )
        return

    try:
        app_id = extract_app_id(app_input)

        with st.spinner("Собираю отзывы из App Store..."):
            df = fetch_reviews(app_id=app_id, country=country, max_reviews=max_reviews)

        if df.empty:
            st.warning("Отзывы не найдены. Попробуйте другую страну App Store или другой App ID.")
            return

        st.success(f"Готово. Собрано отзывов: {len(df)}")

        metric_app_id, metric_country, metric_reviews = st.columns(3)
        metric_app_id.metric("App ID", app_id)
        metric_country.metric("Страна", country.upper())
        metric_reviews.metric("Отзывы", len(df))

        st.subheader("Таблица отзывов")
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.download_button(
            label="Скачать CSV",
            data=convert_df_to_csv(df),
            file_name=filename or "reviews.csv",
            mime="text/csv",
            use_container_width=True,
        )

    except AppStoreReviewsError as exc:
        st.error(str(exc))
    except Exception as exc:
        st.error(f"Неожиданная ошибка: {exc}")


render_streamlit_app()
