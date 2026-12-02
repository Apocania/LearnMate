# LearnMate Web

更新日期：2026-10-20

LearnMate 的 React + TypeScript + Vite 前端应用。

## Development

```bash
npm install
cp .env.example .env
npm run dev
```

访问：

```text
http://localhost:5173
```

## Build

```bash
npm run build
```

当前路由页面使用 `React.lazy` 和 `Suspense` 懒加载，构建后会按页面拆分 chunk。

当前界面已经调整为面向儿童学习场景的明亮风格，包含彩色背景、活泼卡片、顶部品牌动效、智能伴学示例对话和适合截图展示的首页内容。课程创建、课程编辑、详情模块和个人中心已强化对齐、悬停反馈、轻量跳转动效和中文显示。

## Main Pages

- `/login`：登录和注册，公开注册仅创建学生账号，伴学师需联系管理员开通，包含确认密码和用户名规则提示。
- `/courses`：课程中心。游客和学生只看到已发布课程；学生可加入/退出课程；伴学师可查看自己创建的草稿，编辑、删除自己的课程，并进入课件管理。
- `/courses/new`：独立创建课程页。伴学师可填写标题、介绍和发布状态，创建后进入课程详情继续维护章节、课件和学生名单。
- `/courses/:courseId`：课程详情。展示真实课程信息、选课人数、章节目录和绑定课件；学生可加入/退出，课程作者可维护章节、上传课件并管理学生名单。
- `/forum`：讨论交流。游客可浏览；支持课程筛选、关键词搜索和分页；帖子列表不展示附带标签；登录用户可展开评论区直接评论和点赞，并删除自己的评论；伴学师可隐藏、恢复、删除帖子和评论。
- `/forum/new`：独立发帖页。支持标题、Markdown 正文编辑/实时预览和最多 5 个附件上传。
- `/files`：文件资料。游客和学生可浏览/下载；伴学师可按课程/章节上传课件，并删除自己上传的课件。
- `/assistant`：智能伴学。登录后可选择课程资料并向后端发送问题，回答会展示引用来源。
- `/messages`：消息中心。学生可查看点赞、评论、私信、公告提醒；伴学师可发送私信和公告。
- `/reports/me`：个人中心。学生展示学习报告；伴学师展示教学看板，包括课程建设、学生参与、章节资料、课程概览和教学建议。

## API Client Behavior

`src/api/client.ts` 会统一处理请求：

- 从 `VITE_API_BASE_URL` 读取后端 API 地址。
- 自动附加 `learnmate_access_token`。
- 上传 `FormData` 时不强制设置 JSON header。
- 遇到 `401` 会清除本地登录信息并跳转 `/login`。
- 支持 `204 No Content` 和空响应体。

用户信息存储工具位于 `src/shared/utils/currentUser.ts`，页面通过 `src/shared/utils/useCurrentUser.ts` 响应式读取登录态。顶部用户区使用圆形头像入口，头像上传后会同步更新本地用户信息。

## Docker Notes

`apps/web/Dockerfile` 会先执行 `npm run build`，再把 `dist` 复制进 nginx 镜像。Docker Compose 部署时不是 Vite 热重载，修改前端源码后需要重建 `web` 服务：

```bash
docker compose -f deploy/docker-compose.yml up -d --build web
```


## 流式协议回归测试

使用支持 TypeScript 类型擦除的 Node.js 22.6+（本轮验证版本为 22.16.0）：

```bash
npm run test:stream
```

用例覆盖 UTF-8 分块、末尾无换行、缺少完成事件、错误事件及读取器释放，不依赖浏览器或外部模型。课程中心与学习进度的浏览器回归见下文；智能伴学完整交互仍待补充。


## 课程中心与浏览器回归（2026-10-19）

课程中心使用服务端分页搜索，页码与搜索词保存在 URL 中；提供加载、空结果、失败重试和移动端布局。应用增加 404 页面及页面加载失败恢复入口。

`npm --prefix apps/web test` 运行流式解析、HTTP 工具和学习进度同步回归；`npm run build:web` 运行 TypeScript 检查与生产构建。CI 还运行 Chromium 浏览器回归：课程分页、刷新、搜索、草稿不可见、空结果、故障重试、手机布局和 404。

浏览器脚本：`apps/web/tests/browser/course-center.mjs`。在已安装 API 依赖、Node、Playwright 与 Chromium，且完成前端构建的环境，运行根目录 `python scripts/run_browser_checks.py`。若 Playwright 独立安装，设置 `LEARNMATE_PLAYWRIGHT_MODULE` 为其 `index.mjs` 完整路径。脚本自动创建临时 SQLite 测试库、启动本机服务器、执行浏览器操作、关闭服务并删除测试库；API 请求转发到本机真实后端。课程中心故障重试场景注入一次模拟 503；学习进度场景故意丢弃一笔已成功提交的响应，验证重试不会重复计时。


## 学习进度同步（2026-10-20）

已选课学生的课程详情页按可见页面时间累计学习秒数，通常每 30 秒上报。切到后台暂停累计，并尝试提交余量；回到前台继续累计。页面显示记录中、同步中、已同步和待重试状态。

`src/shared/utils/progressSync.ts` 管理页面内的上报队列：每批有独立 UUID；失败时原编号、原内容保持不变，新计时单独排队；每批不超过后端允许的 600 秒；同一队列只发送一个在途请求。`src/shared/hooks/useCourseProgress.ts` 管理页面事件和计时，检查凭据仍属于原会话，课程切换时尝试完成旧课程的待上报内容。课程详情的加载请求也增加了版本检查，避免旧课程加载结果覆盖新路由。

边界：队列只保存在内存，强制关闭或刷新后仍可能丢失未确认数据；`keepalive` 只是尽力发送。可见页面时间不能证明真实学习，多标签页/多设备也尚未统一计时。滚动百分比代表页面浏览位置，不等于章节完成率或知识掌握程度。

新增 `tests/progress-sync.test.mjs`（4 项）和 `tests/browser/learning-progress.mjs`。统一浏览器脚本现在运行课程中心与进度同步两组场景，使用受控时钟和真实本机 API，验证：30 秒写入成功但响应丢失后重试仍为 30 秒、新学习时间用新编号、后台不增加时长、回前台继续计时、同步状态可见。所有账号、课程与学习记录均为临时 SQLite 测试数据。
