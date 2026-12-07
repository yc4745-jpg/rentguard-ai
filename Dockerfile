FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY pyproject.toml README.md ./
COPY rentguard ./rentguard
RUN pip install --no-cache-dir .

COPY app.py ./
COPY .streamlit ./.streamlit
COPY tests/fixtures/contracts ./tests/fixtures/contracts
COPY data/snapshots ./data/snapshots

EXPOSE 8080

CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT} --server.headless=true"]

