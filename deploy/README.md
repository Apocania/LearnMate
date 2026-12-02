# LearnMate Deploy

更新日期：2026-10-20

本目录存放 LearnMate 部署相关配置。

第一次使用 Docker Compose 前，请先准备后端环境变量：

```bash
cp env.example .env
```

然后启动基础服务：

```bash
docker compose up -d postgres redis minio
```

启动全部服务：

```bash
docker compose up -d --build
```

只重建前端：

```bash
docker compose up -d --build web
```

常用地址：

```text
前端：http://localhost:5173
后端：http://localhost:8000
接口文档：http://localhost:8000/docs
MinIO 控制台：http://localhost:9001
```

注意：

- `docker-compose.yml` 会读取本目录的 `.env`；以下 Compose 命令均在 `deploy` 目录执行。
- Compose 环境请优先使用本目录的 `env.example`，其中数据库、Redis、MinIO 地址使用容器服务名。
- 如果从 `apps/api/.env.example` 复制 `.env`，需要确认 `DATABASE_URL`、`REDIS_URL`、`MINIO_ENDPOINT` 是否适合容器网络。
- `web` 服务使用 nginx 托管构建后的静态文件，不是 Vite 开发服务器；修改前端源码后不会热重载，需要重建 `web` 镜像并强刷浏览器。

当前课件和新上传的论坛附件支持 `STORAGE_BACKEND=local` 和 `STORAGE_BACKEND=minio` 两种模式；头像仍使用本地目录。API 已配置命名卷 `api_storage:/app/storage`，保存本地课件、论坛附件和头像。MinIO 文件继续使用原有的 `minio_data` 卷。

### 已有部署首次启用 API 持久化卷

新卷不会自动带入旧容器可写层中的上传文件。在维护窗口中，先备份旧容器文件，再重建容器、恢复文件。备份目录须选一个尚不存在的新路径，备份失败时不要继续重建。

```bash
# 在 deploy 目录执行；先停止写入，保留旧容器用于复制
backup_dir="./learnmate-storage-backup-$(date +%Y%m%d-%H%M%S)"
docker compose stop api
docker cp learnmate-api:/app/storage "$backup_dir"
# 确认备份中的 avatars、uploads 等目录及文件完整后继续
# create 只创建容器，恢复完成后再启动 API
docker compose build api web
docker compose create --no-deps api
docker cp "$backup_dir"/. learnmate-api:/app/storage
docker compose up -d api web
```

验证一份旧头像、旧课件、旧论坛附件均可访问，再上传新文件并重建 API 验证持久化。保留备份直至验收完成。如果此前已经挂载其他存储卷，应沿用原挂载或从原卷迁移，避免把新卷当作旧卷。

普通 `docker compose down` 保留命名卷；`docker compose down -v` 会删除卷，包括数据库和上传文件。命名卷提供跨容器重建的持久化，不能替代异机备份。

API 和 Web 构建上下文新增 `.dockerignore`，排除 `.env`、依赖缓存和运行时文件。API 镜像仅保留仓库自带的三张演示头像，用户上传文件应从持久化卷恢复。历史镜像中若曾包含敏感配置，需要另行清理旧镜像并按实际暴露情况处理凭据。

当前前端已包含独立创建课程页、课程学生名单、学生学习报告和伴学师教学看板。部署验收时建议使用 `demo_student` 与 `demo_mentor` 分别检查学生端和伴学师端页面。

截图展示前可在后端容器或本机后端环境运行：

```bash
cd apps/api
.venv/bin/python scripts/seed_demo_data.py
```


## 发布门槛补充（2026-10-19）

1. 在预发布副本验证数据库和对象存储备份可恢复，记录恢复时间和备份时间点。
2. 旧库先执行 `apps/api/scripts/check_database_baseline.py`（工作目录 `apps/api`）。无版本记录的旧库不能直接运行初始建表迁移。确认基线结构、默认值、索引与实际数据兼容后，由发布操作登记基线 `20261020_0002`；基线登记不是建表或修复命令。
3. 新库通过 `alembic upgrade head` 初始化；已有版本记录的数据库按迁移链升级。应用 `APP_ENV=production/staging` 只校验版本，不自动修改表结构。
4. 本轮只读检查确认当前业务库基础结构兼容上述基线，但尚未执行基线登记、升级或部署。生产启动保护会拒绝无版本记录的旧库，这是发布前必须处理的事项。
5. 容器启动使用 `logging.json`，请求日志避免记录 query、token 和 body。将 `/api/ready` 用于流量就绪检查，将 `/api/health` 用于进程探活；对象存储与模型还需要独立监控。
6. GitHub CI 定义已提供，需提交并推送后才会在远端运行。分支保护、依赖扫描、镜像验证、备份恢复、压力测试和告警演练仍需实际完成。

登录撤销与密码修改尚未落地，不应把本轮当作认证安全升级发布。


## 2026-10-20 增量迁移

最新迁移为 `20261020_0003`，新增学习进度上报收据表。旧库基线审阅仍以 `20261020_0002` 为准；基线登记完成后还必须升级到 `head`。不要直接 `stamp head`，否则应用版本看似正确但收据表并不存在。

在备份副本完成迁移与回滚验证后，发布顺序为：数据库升级到 `head` → 后端 → 前端 → 冒烟验收。新后端兼容不携带 `request_id` 的旧前端，但旧前端没有幂等去重保证。回退迁移到 `0002` 会删除收据、保留学习进度；因此必须先停止新版进度写入，并明确处理中途请求重试的策略，不能当作无损在线回滚。

本轮已经在隔离 PostgreSQL schema 中验证升级/回滚保留历史进度，并验证 6 个独立连接的并发上报。没有迁移或重启现有业务服务。业务库尚无 `alembic_version`，上线前仍须完成上述基线登记与正式升级流程。
