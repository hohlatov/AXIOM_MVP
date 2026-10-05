# Сервис Валентины (backend без React-фронта). Контекст сборки — каталог axiom-ai/.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd -m -u 1000 user
WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
# torch нужен только sentence-transformers для RAG-эмбеддингов; CPU-сборка вдвое легче
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.7.1+cpu" \
    && pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/

# Индекс методических карточек и модель эмбеддингов запекаются в образ,
# чтобы первый запрос не качал модель.
ENV HF_HOME=/app/.cache/huggingface
RUN cd /app/backend && python -m app.pedagogy_rag --force
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

RUN chown -R user:user /app
USER user
WORKDIR /app/backend

EXPOSE 8100
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
