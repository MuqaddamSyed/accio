FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY twiggy_genie_v1 ./twiggy_genie_v1
COPY backend/app ./app
COPY backend/evals ./evals

ENV TWIGGY_DATA_DIR=/app/twiggy_genie_v1
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
