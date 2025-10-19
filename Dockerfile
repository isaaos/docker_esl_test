FROM python:3.11-slim

# 安装运行时依赖
RUN apt-get update && apt-get install -y \
    libedit2 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_SYSTEM_PYTHON=1

WORKDIR /app

# 复制 ESL链接库 库
COPY esl_dependency/_ESL.so /usr/local/lib/python3.11/site-packages/
COPY esl_dependency/ESL.py /usr/local/lib/python3.11/site-packages/

# 复制依赖文件
COPY pyproject.toml ./

# 安装依赖（不使用 lock 文件，让 uv 自动解析）
RUN uv pip install --system -e .

# 复制应用代码
COPY . .

# RUN mkdir -p /app/logs

# 直接运行 Python（不使用虚拟环境）
CMD ["python", "esl_listener.py"]