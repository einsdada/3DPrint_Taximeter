# 3D 打印计费系统

基于 Django、Django Admin、Django REST Framework 和 Vue 3 的 3D 打印报价、订单与库存管理系统。

English README: [docs/README.en.md](docs/README.en.md)

当前 Web 版本：`WEB-V26.1`

## 目录结构

```text
3DPrint_Taximeter_Web/
├── src/                     # 源码目录
│   ├── backend/             # Django 后端源码、配置、模板与静态资源
│   └── frontend/            # Vue 3 + Vite 前端源码
├── deploy/                  # Dockerfile、Compose、nginx、环境变量模板
├── docs/                    # 部署运维手册与其他文档
├── .venv/                   # 本地虚拟环境（不入库）
├── .dockerignore            # Docker 构建上下文忽略清单（必须保留在根目录）
├── AGENTS.md                # 项目协作指南
└── README.md                # 项目入口文档
```

`db.sqlite3`、`media/`、`staticfiles/` 等运行数据位于工程根目录，由程序或管理命令生成，不入库。

## 环境要求

| 组件 | 版本 | 用途 |
|---|---|---|
| Python | 3.12+ | 后端与 Django 管理命令（当前 3.15 环境已验证） |
| Node.js | 20.19+ 或 22.12+ | 前端构建（Vite 8 要求） |
| pnpm | 9+ | 前端依赖安装（`pnpm-lock.yaml` 为 lockfileVersion 9.0） |

## 本地启动（从零开始）

新克隆的仓库不含 `.venv/`、`src/frontend/node_modules/` 与 `src/frontend/dist/`，需按下面顺序初始化。

```powershell
# 1. 创建并激活虚拟环境（只需一次）
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1

# 2. 安装后端依赖
python -m pip install -r src/backend/requirements.txt

# 3. 初始化数据库（默认 SQLite，写入根目录 db.sqlite3；首次迁移会自动创建默认管理员）
python src/backend/manage.py migrate

# 4. 启动开发服务器
python src/backend/manage.py runserver
```

> 默认管理员用户名和密码均为 `admin`，仅用于本地开发；部署或公开访问前请立即修改密码。如需额外管理员账号，可运行 `python src/backend/manage.py createsuperuser`。

> 首次迁移的默认耗材只有 PLA，颜色为曜石黑、象牙白；其他材质可在后台“材质管理”中添加。

访问 `http://127.0.0.1:8000/admin/` 进入管理后台，`/` 为 Vue 前端。

前端资源需单独构建，`src/frontend/dist/` 是 Django 提供页面与静态资源的来源：

```powershell
cd src/frontend
pnpm install
pnpm build
```

> `src/frontend/dist/` 按约定不入库。刚克隆时它不存在，此时访问 `/` 会缺失页面与静态资源（`python src/backend/manage.py check` 会给出 `staticfiles.W004` 警告），但 `/admin/` 仍可正常使用；执行一次 `pnpm build` 即可恢复。前端改动后也必须重新构建。

## 分支说明

| 分支 | 用途 |
|---|---|
| `web` | 当前 Web 版本开发分支：Django + Vue 3 完整工程 |
| `app` | Tkinter 桌面版报价计算器 |
| `main` | 初始骨架提交 |

## 人员与职能权限

- 只有超级管理员可以创建、修改人员账号和职能组。
- 超级管理员在职能组中勾选平铺的业务权限，再把一个或多个职能组分配给员工。
- 员工只通过职能组继承权限，不使用用户直授权限；多个组的权限取并集。
- `is_staff` 只允许登录后台，不自动授予任何业务能力。
- 客户账号不能进入后台，也不能加入内部职能组。
- 报价、成本、利润、计价明细、经营统计和经营数据导出分别授权。
- 订单状态流转、回收与恢复均使用独立权限，并记录业务审计。

登录超级管理员账号后，可在 `/admin/` 的“人员与职能权限”及“认证和授权”区域管理人员和职能组。

## 环境变量

| 变量 | 说明 |
|---|---|
| `DJANGO_SECRET_KEY` | 生产环境密钥 |
| `DJANGO_DEBUG` | 是否开启调试模式，默认 `true` |
| `DJANGO_ALLOWED_HOSTS` | 逗号分隔的允许域名 |
| `DJANGO_DB_ENGINE` | 数据库引擎，默认 `django.db.backends.sqlite3`；使用 MySQL 时设为 `django.db.backends.mysql` |
| `DJANGO_DB_NAME` | SQLite 时为数据库文件路径（默认根目录 `db.sqlite3`）；MySQL 时为数据库名（默认 `taximeter`） |
| `DJANGO_DB_USER` | MySQL 用户名，默认 `taximeter` |
| `DJANGO_DB_PASSWORD` | MySQL 密码 |
| `DJANGO_DB_HOST` | MySQL 主机，默认 `127.0.0.1` |
| `DJANGO_DB_PORT` | MySQL 端口，默认 `3306` |

## 换机与备份（不入库的本地资产）

代码可通过 `git clone` 完整还原，但下列文件被 `.gitignore` 有意排除，**换电脑时必须手动拷贝**：

| 资产 | 内容 | 缺失后果 |
|---|---|---|
| `db.sqlite3` | 本地开发业务数据（订单、耗材、颜色库存、计价规则、人员） | 新环境为空库，历史订单丢失 |
| `media/` | 订单附件原图 | 订单详情中的附件无法下载 |
| `data_backup.json` | `dumpdata` 导出的数据快照，供 SQLite→MySQL 迁移使用 | 无法直接导入 NAS 数据库 |
| `deploy/docker-compose.nas.yml` | NAS 实际编排（含生产密钥与写死的绝对路径） | NAS 部署需按模板重建 |
| `deploy/.env` | 生产环境变量（如已创建） | 生产部署缺少密钥与数据库口令 |

`deploy/docker-compose.nas.example.yml` 是可提交的脱敏模板；真实 `deploy/.env` 与 `deploy/docker-compose.nas.yml` 含密钥，**不得提交 Git**。

不要把 `.venv/`、`src/frontend/node_modules/`、`staticfiles/` 拷到新机器——它们依赖绝对路径与平台，重新生成即可。

换机复现步骤：

```powershell
git clone https://github.com/einsdada/3DPrint_Taximeter.git
cd 3DPrint_Taximeter
git checkout web

# 按上文「本地启动」安装依赖并 migrate
# 再把 db.sqlite3、media/、data_backup.json、(可选) deploy/docker-compose.nas.yml 与 deploy/.env 拷贝进来
```

数据还可能出现在 NAS 上的 MySQL 中；以 NAS 为准时，请使用 `data_backup.json` 或 `mysqldump` 导出导入，不要直接覆盖。

## NAS + MySQL 部署

项目已支持通过环境变量切换到 NAS 上的 MySQL（依赖 PyMySQL，纯 Python 驱动，无需编译）。

> **完整的部署流程、排错手册和更新升级流程见 [`docs/DEPLOY_NAS.md`](docs/DEPLOY_NAS.md)**（飞牛 fnOS + Docker + MySQL 实测）。

### NAS 前置配置（一次性的）

1. NAS 上 MySQL 版本要求 **8.4 及以上**（Django 6.1 不再支持更低版本）；群晖/威联通常用 MariaDB，需 10.11+。
2. 建库（utf8mb4 必须，中文与 emoji 依赖它）：

   ```sql
   CREATE DATABASE taximeter CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'taximeter'@'%' IDENTIFIED BY '你的密码';
   GRANT ALL PRIVILEGES ON taximeter.* TO 'taximeter'@'%';
   FLUSH PRIVILEGES;
   ```

3. 如 MySQL 提示时区未知，需导入时区表：`mysql_tzinfo_to_sql /usr/share/zoneinfo | mysql -u root -p mysql`。

### 从 SQLite 迁移数据到 MySQL

```powershell
# 1. 本地 SQLite 导出（排除临时数据）
python src/backend/manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.Permission -e sessions -e admin.logentry -o data_backup.json
# 若在 Windows 下生成的文件非 UTF-8（loaddata 报 UnicodeDecodeError），先转成 UTF-8 再导入

# 2. 设置环境变量指向 NAS MySQL（见上表），然后：
python src/backend/manage.py migrate
python src/backend/manage.py loaddata data_backup.json
python src/backend/manage.py check
```

> 注意：`migrate` 会执行初始种子迁移（默认只创建 PLA，颜色为曜石黑和象牙白），导入前请确认与 SQLite 现有数据一致，多余种子数据需清理。

### NAS 上运行（推荐：Docker Compose 一键部署）

工程已附带 `deploy/Dockerfile`、`deploy/docker-compose.yml`、`deploy/nginx.conf`、`deploy/.env.example`，数据库使用 NAS 上已有的 MySQL。

1. **确认 NAS 支持 Docker**（群晖 Container Manager / 威联通 Container Station / 其他 NAS 的 Docker 套件均可）。
2. **把工程目录拷到 NAS** 的共享文件夹，例如群晖 `/volume1/docker/taximeter/`（用 SMB 共享或 rsync/scp 均可，不必拷贝 `.venv/`、`db.sqlite3`）。
3. **把 `media/` 目录（订单附件）拷到该目录下**，使宿主机存在 `media/orders/...`。
4. **创建环境变量文件**：
   ```bash
   cp deploy/.env.example deploy/.env
   # 编辑 deploy/.env：填入 DJANGO_SECRET_KEY、DJANGO_ALLOWED_HOSTS、MySQL 连接信息
   ```
5. **启动**（SSH 到 NAS 或群晖 Container Manager 的终端执行）：
   ```bash
   docker compose -f deploy/docker-compose.yml up -d --build
   docker compose -f deploy/docker-compose.yml logs -f web   # 查看启动日志，确认 migrate 与 collectstatic 完成
   ```
6. **访问**：`http://NAS的IP:8000` —— `/` 为 Vue 前端，`/admin/` 为管理后台。
7. 后续升级：重新 `docker compose -f deploy/docker-compose.yml up -d --build` 即可；`media/` 与 `staticfiles/` 在宿主机目录，重建容器不丢数据。

> 架构：nginx 容器对外提供 80 端口（映射到宿主 8000），负责 `/static/`、`/media/` 与反向代理；web 容器跑 gunicorn。
> 生产环境务必设置 `DJANGO_SECRET_KEY`、`DJANGO_DEBUG=false`、`DJANGO_ALLOWED_HOSTS`（详见 `deploy/.env.example`）。

#### 在 1Panel 中部署

如果 NAS 使用 1Panel（MySQL 也在 1Panel 的 Docker 中），直接用 1Panel 的「容器 → 编排」管理本项目：

1. 把工程打包上传到 NAS（**排除 `.venv/`、`db.sqlite3`、`src/frontend/node_modules/`**，可用 1Panel 文件管理上传 zip 并解压，例如放到 `/opt/taximeter/`）。
2. 1Panel → 容器 → 编排 → 创建编排 → 名称 `taximeter`，目录选择 `/opt/taximeter/deploy`（1Panel 会读取该目录下的 `docker-compose.yml`，其中构建上下文 `..` 指向工程根目录；如未自动读取则把内容粘贴进编辑器）。
3. 保存后在编排列表中点击「启动」，构建并运行 `web` + `nginx` 两个容器。
4. 1Panel → 安全 → 防火墙，放行端口 `8000`（如防火墙开启）。
5. 访问 `http://<NAS_IP>:8000` 验证。

- MySQL 连接继续使用 `<NAS_IP>:3306`（你的 MySQL 容器已把 3306 映射到宿主机，容器内同样可达）；若连接失败，可把应用编排加入 MySQL 所在的 docker 网络并用容器名作为 `DJANGO_DB_HOST`。
- 后续管理：1Panel 编排界面可直接看日志、重启、重建容器；「数据库 → MySQL → 备份」可定期备份数据。

### 不使用 Docker 的备选方案

```bash
pip install -r src/backend/requirements.txt
python src/backend/manage.py migrate
python src/backend/manage.py collectstatic --noinput
gunicorn --chdir src/backend config.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

- 记得把 `media/` 目录（订单附件）一并拷到 NAS。
- 生产模式下 Django 不会直接提供 `/static/` 与 `/media/`，需要额外用 nginx（或 whitenoise）提供，否则页面样式与订单附件 404。

## 旧数据库迁移

从使用 Django 默认 `auth.User` 的旧 SQLite 数据库迁移时，先在新数据库执行迁移，再导入旧数据：

```powershell
$env:DJANGO_DB_NAME = 'db.new.sqlite3'
python src/backend/manage.py migrate
python src/backend/manage.py import_legacy_database --source 'D:\path\to\old-db.sqlite3'
```

核对数据后再切换数据库。迁移命令不会允许源数据库和目标数据库使用同一路径。

## 检查

```powershell
python src/backend/manage.py check
cd src/backend
python manage.py test
cd ../frontend
pnpm build
```

## 版本号

Web 版本号格式为 `WEB-VYY.N`，例如 `WEB-V26.1` 表示 2026 年第 1 版。当前版本定义在 `src/backend/config/__init__.py` 的 `__version__` 和 `src/frontend/src/version.js` 中，前端 `package.json` 使用对应的 semver `26.1.0`；版本号显示在前端页脚和后台页脚。发布新版本时同步修改这些位置，并创建对应的 Git tag 和 GitHub Release。
