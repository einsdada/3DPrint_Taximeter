# 项目协作指南

## 项目概况

本项目是一个 3D 打印计费系统，采用前后端结合的结构：

- 后端：Python 3.12+、Django 6.1.4
- 管理后台：Django Admin、django-simpleui
- 前端：Vue 3、Vite 8
- 数据库：开发环境使用 SQLite
- 默认语言：简体中文
- 默认时区：Asia/Shanghai

## 目录结构

- `src/`：前后端源码目录
  - `src/backend/`：Django 后端源码
    - `config/`：Django 项目配置、路由和部署入口
    - `taximeter/`：计费系统的 Django 业务应用
    - `accounts/`、`calculator/`、`material_management/`、`order_management/`、`pricing_rules/`：其他 Django 业务应用
    - `templates/`、`static/`：后端模板与后台静态资源
    - `manage.py`：Django 管理命令入口
    - `requirements.txt`：Python 依赖清单
  - `src/frontend/`：Vue 前端源码与构建配置
  - `src/frontend/dist/`：Vue 生产构建结果，由 Django 提供页面和静态资源
- `deploy/`：Dockerfile、Compose、nginx 配置与环境变量模板
- `docs/`：部署运维手册和其他文档
- `.dockerignore`：Docker 构建忽略清单，必须保留在工程根目录
- `db.sqlite3`、`media/`、`staticfiles/`：运行时数据，位于工程根目录且不入库

## 开发环境

项目使用根目录下的 `.venv` 虚拟环境。Windows PowerShell 激活方式：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

安装后端依赖：

```powershell
python -m pip install -r src/backend/requirements.txt
```

安装前端依赖：

```powershell
cd src/frontend
pnpm install
```

## 常用命令

启动 Django 开发服务器：

```powershell
python src/backend/manage.py runserver
```

修改 Vue 前端后必须重新构建：

```powershell
cd src/frontend
pnpm build
```

执行数据库迁移：

```powershell
python src/backend/manage.py makemigrations
python src/backend/manage.py migrate
```

运行后端测试（需在 `src/backend` 目录执行，否则从工程根目录直接运行默认发现 0 个测试）：

```powershell
cd src/backend
python manage.py test
```

## 开发约定

- 新的后端业务优先放在 `src/backend/taximeter/` 应用中。
- 首次 `migrate` 会自动创建默认超级管理员 `admin / admin`，仅用于本地开发；部署前必须修改密码。
- 默认种子耗材只有 PLA，颜色为曜石黑、象牙白。
- Django 模型发生变化时必须生成迁移文件，并验证迁移可以执行。
- Vue 页面与组件放在 `src/frontend/src/` 中，不直接编辑 `src/frontend/dist/` 的构建文件。
- Vue 构建资源以 `/static/` 为基础路径，修改 Vite 或 Django 静态资源配置时需保持两端一致。
- `/admin/` 保留给 Django 管理后台，网站根地址 `/` 由 Vue 页面提供。
- 用户可见文本默认使用简体中文。
- 不提交 `.venv/`、`node_modules/`、`.env`、`db.sqlite3`、缓存文件或密钥。
- 新增 Python 依赖后同步更新 `src/backend/requirements.txt`；新增前端依赖后提交 `src/frontend/pnpm-lock.yaml`。
- Web 版本号格式为 `WEB-VYY.N`（当前 `WEB-V26.1`）；修改版本时同步更新 `src/backend/config/__init__.py`、`src/frontend/src/version.js`、`src/frontend/package.json` 和 README。

## 完成前检查

后端改动至少运行：

```powershell
python src/backend/manage.py check
```

前端改动至少运行：

```powershell
cd src/frontend
pnpm build
```

涉及页面集成时，还应确认：

- `/` 可以加载 Vue 页面及静态资源。
- `/admin/` 可以正常打开 Simple UI 管理后台。
- 没有把本地数据库、环境变量或凭据加入 Git。

## Git 规则

- 保留用户已有的未提交修改，不覆盖或回退无关变更。
- 未经用户明确允许，不得推送任何分支到远程仓库。
