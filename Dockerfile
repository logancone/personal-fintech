# Stage 1: build the React frontend
FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend_test/package.json frontend_test/package-lock.json ./
RUN npm ci
COPY frontend_test/ ./
RUN npm run build

# Stage 2: Python backend that also serves the built frontend
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend.py backend_helper.py database.py ./
COPY --from=frontend /build/dist ./frontend_test/dist
EXPOSE 8000
CMD ["uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8000"]
