``aiignore
# 或者直接构建
docker compose down
docker compose build --no-cache
docker compose up 
```

```
docker stop esl-listener
docker rm esl-listener
docker compose down && docker compose up -d

# 实时查看日志
docker compose logs -f esl-listener

# 查看最近的日志
docker compose logs --tail 100 esl-listener

# 查看容器状态
docker compose ps

# 查看资源使用
docker stats esl-listener
```