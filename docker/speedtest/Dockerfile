FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY server.py /app/server.py

EXPOSE 8080
USER 65532:65532

CMD ["python", "-u", "/app/server.py"]
