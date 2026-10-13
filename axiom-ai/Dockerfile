# Сервис Валентины (backend без React-фронта). Контекст сборки — каталог axiom-ai/.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Пользователь и /app — сразу его: дальше файлы создаются уже с нужным владельцем. Раньше в конце стоял
# `chown -R /app`, и он копировал в новый слой всю папку с моделью (~1 ГБ) при любой правке кода — выкладка
# на сервер передавала гигабайты из-за пары изменённых строк.
RUN useradd -m -u 1000 user && mkdir -p /app && chown user:user /app
WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
# torch нужен только sentence-transformers для RAG-эмбеддингов; CPU-сборка вдвое легче
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.7.1+cpu" \
    && pip install --no-cache-dir -r /app/backend/requirements.txt

USER user
# Модель эмбеддингов качается отдельным слоем до копирования кода: правки кода не
# заставляют заново тянуть ~1 ГБ. Запекается в образ, чтобы первый запрос не качал её.
ENV HF_HOME=/app/.cache/huggingface
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-base')"
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

COPY --chown=user:user backend/ /app/backend/
# Индекс методических карточек собирается из кэша модели, без сети.
RUN cd /app/backend && python -m app.pedagogy_rag --force

WORKDIR /app/backend

EXPOSE 8100
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
