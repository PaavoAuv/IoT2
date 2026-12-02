FROM python:3.12-slim
WORKDIR /app
COPY backend ./backend
COPY frontend ./frontend
COPY pico/control.py ./pico/control.py
ENV HOST=0.0.0.0 DB_PATH=/data/lighting.db
EXPOSE 8080
CMD ["python", "backend/server.py"]
