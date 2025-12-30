#!/bin/bash
set -e

# 等待 MySQL 启动
echo "Waiting for MySQL..."

until mysql -h"$MYSQL_HOST" -u"$MYSQL_USER" -p"$MYSQL_ROOT_PASSWORD" --ssl=0 -e "SELECT 1;" &> /dev/null; do
  echo "Waiting for MySQL..."
  sleep 2
done

echo "MySQL is up."

# 执行 migrations
echo "Running Django migrations..."
python manage.py migrate --noinput

# 收集 static（可选）
# python manage.py collectstatic --noinput

# 创建向量索引目录
mkdir -p /app/rag/data/vectorstores

# 创建 Rag 向量索引库
#echo "Creating RAG vector index..."
#python /app/rag/vector.py

# 启动服务
echo "Starting server..."
# python manage.py runserver 0.0.0.0:"$DJANGO_BACKEND_PORT"

# # 启动 Celery worker 和 beat
# echo "Starting Celery..."
# celery -A backend worker -l info &
# celery -A backend beat -l info &

# 或者使用 Gunicorn 作为生产服务器
uvicorn backend.asgi:application --host 0.0.0.0 --port "$DJANGO_BACKEND_PORT"