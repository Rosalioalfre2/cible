FROM python:3.14-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv

# El venv vive fuera de /app para que el bind mount de desarrollo no lo tape.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

ARG APP_ENV=production
ENV APP_ENV=$APP_ENV
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py createcachetable && python manage.py seed_permisos && python manage.py seed_crm_base && python manage.py seed_admin && ( [ $APP_ENV != development ] || python manage.py seed_demo || true ) && (python manage.py procrastinate worker -q flujos -q campanas -q social -q canales &) && if [ \"$APP_ENV\" = 'development' ]; then exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --reload; else python manage.py collectstatic --noinput && exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-2}; fi"]
