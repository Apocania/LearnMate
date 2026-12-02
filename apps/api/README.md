# LearnMate API

更新日期：2026-10-20

LearnMate 的 FastAPI 后端应用。

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问：

```text
http://localhost:8000/api/health
http://localhost:8000/docs
```

## Configuration

常用环境变量在 `.env.example` 中维护。当前后端会读取数据库、Redis、JWT、CORS、存储后端、MinIO、大模型和上传限制配置。

上传相关默认值：

```text
UPLOAD_MAX_SIZE_MB=200
UPLOAD_ALLOWED_TYPES=application/pdf,image/png,image/jpeg,image/webp,text/plain,text/markdown,text/csv,application/csv,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/zip,application/x-zip-compressed,video/mp4
UPLOAD_ALLOWED_EXTENSIONS=.pdf,.png,.jpg,.jpeg,.webp,.txt,.md,.csv,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.zip,.mp4
STORAGE_BACKEND=local
```

本机开发可从 `apps/api/.env.example` 复制 `.env`；Docker Compose 运行时建议从 `deploy/env.example` 复制到 `deploy/.env`，因为容器网络中的数据库、Redis、MinIO 主机名分别是 `postgres`、`redis`、`minio`。

## Main Modules

- `auth/users`：注册、登录、当前用户解析、可选用户解析、角色权限工具和个人头像上传。用户名会去空格、小写化，并限制为 3-32 位英文、数字或下划线。
- `courses`：课程浏览、伴学师课程管理、学生加入/退出课程、课程学生名单管理、章节目录维护，响应会返回 `enrollment_count` 和 `joined_by_me`。草稿课程仅创建它的伴学师可见。
- `forum`：游客浏览帖子和评论，支持分页、课程筛选、关键词搜索。登录用户使用 Markdown 正文和最多 5 个附件发帖、评论、点赞并删除自己的评论，伴学师可隐藏、恢复、删除帖子和评论；草稿课程关联帖子仅课程创建者可见。
- `messages`：登录用户查看消息和未读数；点赞/评论会给帖子作者生成提醒；伴学师可发送私信和面向学生的公告。
- `files`：课件列表、上传、下载、删除。课件可绑定课程和章节，上传后会抽取文本并写入知识库 chunk。只有伴学师可上传，且只能删除自己上传的课件；草稿课程课件仅课程创建者可见。
- `assistant`：登录后调用 `/api/assistant/messages`，按课程资料检索知识库，返回回答、会话 ID 和引用来源；配置大模型后使用 OpenAI 兼容接口，否则使用本地检索式回答。
- `reports`：登录后返回个人中心统计。学生获得学习报告；伴学师获得教学看板数据，包括课程数、学生数、章节数、课件数、课程概览、教学动态和建议。
- `learning_records`：统一记录选课、发帖、评论、点赞、上传资料、AI 提问等学习事件，并提供个人时间线接口。

## API Summary

```text
POST   /api/auth/register
POST   /api/auth/login
GET    /api/users/me
POST   /api/users/me/avatar
GET    /api/courses
POST   /api/courses
GET    /api/courses/{course_id}
PUT    /api/courses/{course_id}
DELETE /api/courses/{course_id}
POST   /api/courses/{course_id}/enroll
DELETE /api/courses/{course_id}/enroll
GET    /api/courses/{course_id}/enrollments
DELETE /api/courses/{course_id}/enrollments/{enrollment_id}
GET    /api/courses/{course_id}/chapters
POST   /api/courses/{course_id}/chapters
PUT    /api/courses/{course_id}/chapters/{chapter_id}
DELETE /api/courses/{course_id}/chapters/{chapter_id}
GET    /api/forum/posts
POST   /api/forum/posts
GET    /api/forum/attachments/{stored_name}/download
GET    /api/forum/posts/{post_id}/comments
POST   /api/forum/posts/{post_id}/comments
DELETE /api/forum/comments/{comment_id}
POST   /api/forum/posts/{post_id}/like
DELETE /api/forum/posts/{post_id}
PATCH  /api/forum/posts/{post_id}/status
GET    /api/messages
GET    /api/messages/unread-count
GET    /api/messages/student-recipients
POST   /api/messages/{message_id}/read
POST   /api/messages/read-all
POST   /api/messages/private
POST   /api/messages/announcements
GET    /api/files
POST   /api/files/upload
GET    /api/files/{file_id}/download
DELETE /api/files/{file_id}
POST   /api/assistant/messages
GET    /api/learning-records
POST   /api/learning-records/course-progress
POST   /api/learning-records
GET    /api/reports/me
```

## Tests

测试依赖已写入 `requirements.txt`。运行：

```bash
APP_ENV=test .venv/bin/python -m pytest tests
```

`APP_ENV=test` 会跳过启动时的数据库初始化，便于运行不依赖真实数据库的轻量测试。

## Demo Data

截图展示前可运行演示数据脚本，它会生成儿童学习主题课程、章节、课件、讨论、评论、消息、AI 会话、学习轨迹和演示头像：

```bash
.venv/bin/python scripts/seed_demo_data.py
```

演示账号：`demo_student / password123`，`demo_mentor / password123`。

脚本会写入本地数据库并生成少量本地课件文本文件；重复运行会更新演示账号、课程和部分演示记录，适合作为截图前的数据重置入口。

## Storage Notes

当前后端上传分为三类：

- 个人头像：写入后端本地头像目录，并通过用户 `avatar_url` 返回给前端。
- 课件文件：默认写入后端本地上传目录，数据库保存文件元数据；`STORAGE_BACKEND=minio` 时会写入 MinIO。文本、Markdown、DOCX 和安装 `pypdf` 后的 PDF 会进入 AI 知识库。
- 论坛附件：写入 `storage/forum-attachments`，帖子表保存附件 JSON 元数据和下载地址。

MinIO 配置和 Compose 服务已经预留。Docker 场景建议使用 `STORAGE_BACKEND=minio`，本机开发默认 `local`，便于不启动 MinIO 时也能跑完整闭环。

## 智能伴学说明

智能伴学当前已经具备轻量 RAG 闭环：课件上传后抽取文本、切分 chunk、写入知识库；提问时按课程资料做本地 embedding + 关键词混合检索，并返回引用来源。未配置大模型时使用本地检索式回答；配置 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 后会调用 OpenAI 兼容接口。

接入真实模型前建议继续补齐：输入长度限制、每用户限流、`max_tokens`、拒答边界、输出安全检查和模型调用审计。


## 2026-10-19：注册权限与问答可靠性

公开注册接口只允许创建学生账号；请求 `role=mentor` 返回 403。已有伴学师账号继续正常登录。新伴学师由可信服务器终端创建：在本目录激活虚拟环境、确认 `.env` 指向目标数据库后执行：

```bash
python scripts/create_mentor.py teacher_name
```

密码通过终端隐藏输入并二次确认，不支持密码命令行参数。此命令会写入目标数据库，但不会初始化数据库、覆盖已有账号、重置密码或提升已有账号角色。不要用演示数据脚本代替正式账号开通。

一次问答的问题、答案和学习事件统一提交，失败整体回滚；会话记录可以提前创建，因此失败后可能存在空会话。流式写入使用独立短生命周期数据库会话。外部模型输出后中断不再自动重试或追加本地答案；本地兜底会明确标注来源，模型错误详情不进入兜底文本。

`/api/system/status` 的“已配置”仅表示模型参数齐全，不代表已完成网络连通性检查。

### 真实 PostgreSQL 回归测试

新增用例默认在 SQLite 上运行；如需同时验证 PostgreSQL，通过安全的本地环境变量设置 `LEARNMATE_TEST_DATABASE_URL`（SQLAlchemy 的 `postgresql+psycopg` 连接地址），然后执行：

```bash
APP_ENV=test DATABASE_URL=sqlite:// LLM_API_KEY='' LLM_BASE_URL='' LLM_MODEL='' STORAGE_BACKEND=local python -m pytest tests -q
```

`DATABASE_URL=sqlite://` 避免应用默认数据库连接误指业务库；只有专用夹具读取 `LEARNMATE_TEST_DATABASE_URL`。PostgreSQL 夹具要求建 schema 权限，在随机 `learnmate_test_*` schema 内建表，`search_path` 不包含 public。被测服务的提交进入保存点，整个测试结束后回滚外层事务，撤销临时表、数据和 schema。测试覆盖实际 SQL、约束和回滚，不代替数据库崩溃恢复或进程重启后的持久性验收。

截至 2026-10-20，未设置专用连接变量时，32 项 PostgreSQL 用例会明确跳过。不要为了运行这些测试调用 `init_db()` 或重置实际业务表。


## 生产迁移、可观测性与回归检查（2026-10-19）

- `APP_ENV` 仅支持 `development/test/staging/production`。生产和预发布启动只检查 Alembic 是否到达 `head`，不会执行开发环境自动建表。
- 新库：在 `apps/api` 运行 `alembic upgrade head`。已有数据、没有 `alembic_version` 的旧库先运行 `python scripts/check_database_baseline.py`；该命令不写目标数据库。检查通过仅说明基础结构兼容，仍需备份恢复演练和基线审阅，不能直接把旧库当空库升级。
- `/api/health` 表示进程可响应；`/api/ready` 实际执行数据库查询，失败返回 503。它不代表对象存储、模型供应商或整条业务链路都可用。
- 所有 API 响应带 `X-Request-ID`。使用 `uvicorn app.main:app --log-config logging.json --no-access-log` 输出请求结构化日志；Docker 默认使用该配置。日志记录路由模板、状态、耗时和异常类型，不记录请求正文、令牌和查询参数。
- `GET /api/courses/page?page=1&page_size=12&keyword=...` 支持服务端分页搜索，`page_size` 最大 50。旧数组接口保留兼容，但已消除逐课程查询选课统计的问题。
- 课件、附件、头像共用限量读取。仍需反向代理请求体上限；这不是从网络到对象存储的完整流式上传。
- 真实 PostgreSQL 回归：`APP_ENV=test DATABASE_URL=sqlite:// LEARNMATE_TEST_DATABASE_URL='<专用 PostgreSQL 测试连接>' python -m pytest -q`。常规测试的随机 schema 包裹在外层事务中并回滚；跨连接并发测试使用下文说明的独立临时 schema，不访问 `public` 业务表。
- 浏览器种子脚本仅接受 `APP_ENV=test`、空 SQLite 库；不能用于业务初始化。

本轮没有实现服务端登录撤销、密码修改或多设备管理；相关批量改动被自动审批拒绝。现有登录机制保持原状，待单独审批并分阶段验证。


## 学习进度一致性与讨论区统计（2026-10-20）

- `POST /api/learning-records/course-progress` 增加可选 UUID 字段 `request_id`。同一用户、同一编号、完全相同的业务内容重试，只记一次时长，并返回当前进度；同一编号用于不同内容返回 409。旧客户端不传编号仍可使用，但无法获得重试去重保证。
- 时长通过数据库 `INSERT ... ON CONFLICT DO UPDATE` 原子累加。进度取较大值，较旧的低进度不会覆盖已记录的位置。收据与进度在一个事务提交，失败一起回滚。课程转回草稿后，已选课学生也不能继续上报。
- 新迁移 `20261020_0003` 创建 `course_progress_receipts`。正式发布先升级后端数据库，再更新应用；旧库的只读基线仍为 `20261020_0002`，不能直接把旧库标记成最新版本。收据暂不自动清理，需要后续约定有效重试窗口与保留策略。
- 讨论列表批量查询点赞、评论和本人点赞状态。在有课程及作者的测试数据中，1 条和 30 条帖子均为 6 次业务 SELECT（不含认证）；这证明查询次数不随帖子数线性增加，不代表压测吞吐。关键词 `%`、`_` 按字面查找；删帖及其点赞、评论一起提交或回滚。
- 跨连接并发用例 `test_progress_concurrency.py` 在随机 `learnmate_concurrency_<uuid>` schema 中提交建表和测试数据，再用 6 个独立连接验证；结束时仅删除该随机 schema。它不使用外层事务回滚，因为跨连接必须看到已提交数据。常规夹具依然用随机 `learnmate_test_*` schema 加外层事务回滚。异常终止进程可能跳过清理，CI 建议使用独立可销毁的 PostgreSQL 实例。
- 本轮验收：后端 155 项通过，其中 32 项使用真实 PostgreSQL；包括 4 种并发组合、迁移升级/回滚、提交失败回滚和幂等冲突。实际业务库未执行升级。
