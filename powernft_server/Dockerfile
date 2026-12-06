FROM node:22-alpine AS studio-check
WORKDIR /check
COPY studio.js .
RUN node --check studio.js

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py studio.py studio.html studio.css test_studio.py ./
COPY --from=studio-check /check/studio.js ./studio.js
RUN python -m unittest -q test_studio
CMD ["sh","-c","exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
