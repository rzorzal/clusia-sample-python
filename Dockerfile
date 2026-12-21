FROM python:3.12-alpine
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/posts.db
RUN adduser -D -u 10001 app && mkdir /data && chown app:app /data
WORKDIR /srv
COPY app ./app
USER app
VOLUME ["/data"]
EXPOSE 8080
CMD ["python", "-m", "app"]
