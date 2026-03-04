## 1. 环境与版本信息

- **操作系统**: linux 6.12.72-linuxkit（容器环境）
- **Python**: 3.12.x（系统自带）
- **Node.js**: 20.x（容器预装，当前方案未使用打包工具）
- **后端技术栈**:
  - **框架**: FastAPI 0.115.0
  - **ASGI 服务器**: Uvicorn 0.30.0
  - **ORM / 数据库**: SQLAlchemy 2.0.23 + SQLite
  - **认证**: 基于 PyJWT 2.8.0 的 JWT
- **前端技术栈**:
  - 纯静态 HTML + 原生 ES 模块化 JavaScript
  - 响应式布局 CSS，无额外打包工具

## 2. 启动与部署过程

### 2.1 一键启动脚本

在项目根目录执行：

```bash
./start.sh
```

脚本行为：

1. 设置环境变量：
   - `CAMPUS_DATA_DIR=/workspace/data/021/seed`
   - `CAMPUS_DATABASE_URL=sqlite:///$(pwd)/campus.db`
2. 使用 `pip install --break-system-packages -r backend/requirements.txt` 安装后端依赖
3. 启动 Uvicorn 服务：`uvicorn backend.app:app --host 0.0.0.0 --port 3000`

后端 API 根路径为 `http://localhost:3000/api`，前端通过 FastAPI 静态资源挂载在根路径 `/`。

### 2.2 启动过程中遇到的问题与解决

- **问题 1：`python3 -m venv` 失败 (ensurepip 不可用)**
  - 现象：提示需要安装 `python3-venv` 包，但容器内无法使用 `apt install`。
  - 解决：放弃虚拟环境，改为直接使用系统 Python，并在 `pip` 调用中加上 `--break-system-packages` 覆盖 PEP 668 限制。

- **问题 2：`pip` 报错 externally-managed-environment**
  - 现象：提示环境受外部管理，无法直接安装包。
  - 解决：同样通过 `pip install --break-system-packages` 明确告知允许在该环境中安装依赖。

## 3. 测试过程与结果

### 3.1 自动冒烟测试

在后端启动完成后，在容器内运行：

```bash
/workspace/data/021/tests/smoke_test.sh
```

运行结果（摘要）：

- **Step 1: Admin Login** — PASS
- **Step 2: Create Teacher** — PASS
- **Step 3: Create Student** — PASS
- **Step 4: Create Course** — PASS
- **Step 5: Create Class** — PASS
- **Step 6: Enroll Student** — PASS
- **Step 7: Record Grade** — PASS
- **Step 8: Student Timetable** — PASS
- **Step 9: Student Grades** — PASS

最终结果：**9 / 9 PASS，ALL PASSED**。

### 3.2 手动验收要点

- **管理员功能**
  - 通过前端页面登录管理员账号 `admin / admin123`
  - 在“管理员面板”中完成教师 / 学生 / 课程 / 开课的创建
  - 后端同时提供 `/api/teachers`、`/api/students`、`/api/courses`、`/api/classes` 的列表查询接口

- **教师功能**
  - 使用教师账号登录（例如 `teacher_zhao / teacher123`）
  - 调用 `/api/grades`（POST）对选课记录进行成绩录入 / 覆盖

- **学生功能**
  - 使用学生账号登录（例如 `student_sun / student123`）
  - 调用 `/api/enrollments` 完成选课
  - 调用 `/api/timetable` 获取当前课表
  - 调用 `/api/grades`（GET）查看当前成绩

- **权限控制**
  - 通过 JWT 中的 `role` 字段实现角色鉴权：
    - 管理员专属：教师 / 学生 / 课程 / 开课的增删改查接口
    - 教师专属：成绩录入接口
    - 学生专属：选课、课表、成绩查询接口

## 4. 界面与交互截图（说明）

由于当前运行环境为命令行容器，无法直接生成和保存实际的截图文件。若在本地开发环境中运行本项目，可按如下建议采集截图并放入 `docs/screenshots/` 目录：

- 登录页（展示管理员登录）
- 管理员 Dashboard（包含教师 / 学生 / 课程 / 开课管理卡片）
- 学生选课界面（前端“学生功能”视图）
- 教师成绩录入界面（前端“教师功能”视图）
- 学生课表 / 成绩界面（课表和成绩 JSON 输出示例）

README_log 中可通过如下形式引用（示例）：

```markdown
![登录页](docs/screenshots/login.png)
![管理员面板](docs/screenshots/admin_dashboard.png)
```

## 5. 总结与后续改进方向

### 5.1 当前实现完成度

- 后端使用 FastAPI + SQLite 实现了完整的数据模型（用户 / 教师 / 学生 / 课程 / 开课 / 选课 / 成绩），并支持：
  - JWT 登录与角色鉴权
  - 管理员创建和管理教师、学生、课程和开课记录
  - 学生选课、课表查询、成绩查询
  - 教师成绩录入与修改
- 成功通过提供的 9 步自动冒烟测试。
- 前端提供了一个简洁的单页界面，覆盖核心流程：登录、管理员面板、学生功能、教师功能。

### 5.2 已知限制

- 前端为轻量级原生 JS 实现，交互与视觉效果相对简单，缺少更丰富的表格展示与表单校验。
- 后端目前主要实现了“增 + 查”接口，对“改 / 删”操作支持较少。
- 错误信息提示相对简略，尚未实现统一的错误码体系与日志追踪。

### 5.3 后续可优化方向

- **代码结构与可维护性**
  - 将单文件后端拆分为多模块（路由层 / 服务层 / 仓储层 / 模型层），引入更清晰的分层架构。
  - 增加单元测试与集成测试，覆盖边界场景（学分上限、多教师、多学期等）。

- **前端体验**
  - 使用 React 或 Vue 等框架重构前端，加入路由、状态管理和 UI 组件库（例如 Ant Design / Element Plus）。
  - 增加表格分页、搜索、筛选和表单校验，提升可用性。

- **系统能力**
  - 引入更成熟的数据库（如 PostgreSQL），支持多用户并发和更复杂的查询。
  - 完善日志记录与审计功能，对关键操作进行持久化记录。

