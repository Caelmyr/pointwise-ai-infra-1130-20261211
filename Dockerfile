FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY src /app/src
COPY tests /app/tests
RUN mkdir /data
VOLUME ["/data"]
EXPOSE 8080
CMD ["python", "-m", "duomark", "--db", "/data/press.sqlite3", "serve", "--port", "8080"]
