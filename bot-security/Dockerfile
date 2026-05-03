# ./Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Копирование зависимостей
COPY requirements.txt .

# Установка Python зависимостей
RUN pip install --no-cache-dir -r requirements.txt

# Создание структуры папок
RUN mkdir -p /app/configs /app/backups /app/data

# Копирование кода
COPY . .

# Создание не-root пользователя для безопасности
RUN useradd -m -r botuser && \
    chown -R botuser:botuser /app
USER botuser

# Запуск бота
CMD ["python", "bot/main.py"]