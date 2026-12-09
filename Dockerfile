# Local demo image: the scripted stand-in by default, so it runs with no key and costs $0.
#   docker build -t s18-concierge .
#   docker run --rm --name s18-concierge -p 18018:18018 s18-concierge
# Live mode needs S18_PROVIDER_MODE=live, ANTHROPIC_API_KEY (a stage-only key) and S18_SPEND_CAP_USD via --env-file.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    S18_NO_DOTENV=1 \
    S18_PROVIDER_MODE=scripted \
    S18_TODAY=2026-11-02 \
    S18_NOW=2026-11-02T10:00:00 \
    S18_DATABASE_URL=sqlite:////app/runtime/s18.db

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY config ./config
COPY data ./data

RUN useradd --create-home --uid 10001 s18 && mkdir -p /app/runtime && chown s18 /app/runtime
USER s18
EXPOSE 18018
CMD ["uvicorn", "guestmem.web:app", "--host", "0.0.0.0", "--port", "18018"]
