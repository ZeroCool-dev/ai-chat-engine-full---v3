FROM python:3.10-slim
WORKDIR /app
COPY . /app
RUN pip install --upgrade pip
RUN pip install -r requirements.txt
EXPOSE 9000
CMD ["uvicorn", "mock_server:app", "--host", "0.0.0.0", "--port", "9000"]