FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY --chown=10001:10001 webapp/ ./webapp/
COPY --chown=10001:10001 data/lotto_draws.json data/lotto_draws.csv data/metadata.json ./data/
COPY --chown=10001:10001 data/analysis/event_statistics.json \
    data/analysis/monthly_number_statistics.csv \
    data/analysis/event_number_statistics.csv \
    data/analysis/event_draw_memberships.csv ./data/analysis/
COPY --chown=10001:10001 data/events/calendar_metadata.json \
    data/events/holiday_periods.json data/events/elections.csv ./data/events/

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import json, urllib.request; r = json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)); assert r['status'] == 'ok' and r['draw_count'] > 0"]

CMD ["python", "-m", "webapp.server", "--host", "0.0.0.0", "--port", "8000"]
