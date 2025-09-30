# FROM python:3.10-slim
# WORKDIR /app
# COPY . /app
# RUN pip install --upgrade pip
# RUN pip install -r requirements.txt
# # Install playwright browsers
# RUN python -m playwright install --with-deps chromium
# CMD ["celery", "-A", "worker", "worker", "--loglevel=info"]
FROM mcr.microsoft.com/playwright/python:v1.45.0-jammy

WORKDIR /app

# Copy Python requirements first
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy scraper code
COPY . .

CMD ["celery", "-A", "worker", "worker", "--loglevel=info"]
