FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py admin.html admin.js admin.css plush_pepe.json original_gifts.json bananchik_palette.b64 christmas_bear_palette.b64 christmas_bear_v2.json christmas_bear_static_palette.b64 tecno_charger.json ai_hoshino.json ./
COPY fetch_extra_gifts.py extra_gifts_sources.json upgrade_models_sources.json fetch_jester_attributes.py jester_hat_attributes_sources.json ./
RUN python fetch_extra_gifts.py
ENV TOXICGRAM_DB=/data/toxicgram.sqlite3
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
