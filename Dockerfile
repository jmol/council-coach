# Stage 1: frontend
FROM node:20-alpine AS build-frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend ./
RUN npm run build

# Stage 2: backend + static frontend
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY --from=build-frontend /app/frontend/dist ./backend/static
ENV PORT=8080
CMD exec uvicorn backend.main:app --host 0.0.0.0 --port $PORT
