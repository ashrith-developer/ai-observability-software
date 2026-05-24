FROM python:3.12-slim

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/signal_mind ./signal_mind
COPY index.html app.js styles.css ./

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "signal_mind.main:app", "--host", "0.0.0.0", "--port", "8000"]
