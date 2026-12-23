FROM python:3.12-slim

# 构建上下文为工程根目录：docker build -f deploy/Dockerfile -t taximeter-web:latest .

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

# 时区数据：容器内日期与日志使用 Asia/Shanghai
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/src/backend

# 先复制依赖清单并安装，充分利用镜像分层缓存
COPY src/backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

# 复制后端源码与前端构建产物（构建前需先执行 pnpm build 生成 src/frontend/dist）
COPY src/backend/ ./
COPY src/frontend/dist/ /app/src/frontend/dist/

EXPOSE 8000

# 启动时执行迁移与静态文件收集（幂等），再启动 gunicorn
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120"]
