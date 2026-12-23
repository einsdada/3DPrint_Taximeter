# NAS 部署与运维手册（飞牛 fnOS + Docker + MySQL）

> 适用：3D 打印计费系统（Django 6.1 + Vue 3），部署在飞牛(fnOS) NAS，数据库使用 1Panel 管理的 MySQL 8.4。

## 1. 系统架构

```
浏览器 ──> http://<NAS_IP>:8000
              │
              ▼
      nginx 容器 (taximeter-nginx, 宿主 8000 端口)
      ├── /static/  → staticfiles 目录（collectstatic 产物）
      ├── /media/   → media 目录（订单附件）
      └── 其余请求  ──反向代理──> gunicorn 容器 (taximeter-web:8000)
                                    │
                                    ▼ (MySQL 所在 docker 网络, 容器名)
                          MySQL 8.4 容器 (<MySQL容器名> @ <MySQL容器IP>:3306)
```

- 工程目录：`<NAS工程目录>`
- `media/`、`staticfiles/` 挂载宿主机目录，重建容器不丢数据
- 数据库：`taximeter` 库（utf8mb4），数据由 SQLite 迁移而来

## 2. 部署状态记录（示例）

| 项目 | 示例值 |
|---|---|
| 前端 | http://<NAS_IP>:8000/ |
| 管理后台 | http://<NAS_IP>:8000/admin/ |
| 超级管理员 | `admin`（默认密码 `admin`，部署后请立即修改） |
| 容器 | taximeter-web + taximeter-nginx（restart: unless-stopped） |
| 镜像 | `taximeter-web:latest`（本地构建） |

## 3. 完整部署流程（从零复现）

### 3.1 前置条件

1. 飞牛 fnOS，Docker 可用（应用中心 → Docker）。
2. **MySQL 8.4 及以上**（Django 6.1 最低要求），在 1Panel 中运行，3306 端口映射到宿主机；时区表已加载。
3. 建库（utf8mb4 必须，中文/emoji 依赖）：

   ```sql
   CREATE DATABASE taximeter CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   -- 建议专用账号（勿长期用 root）：
   CREATE USER 'taximeter'@'%' IDENTIFIED BY '<你的密码>';
   GRANT ALL PRIVILEGES ON taximeter.* TO 'taximeter'@'%';
   FLUSH PRIVILEGES;
   ```

### 3.2 代码改造（本仓库已包含，无需再做）

- `src/backend/config/settings.py`：`DJANGO_DB_ENGINE/NAME/USER/PASSWORD/HOST/PORT` 环境变量切换 MySQL；新增 `STATIC_ROOT`
- `src/backend/config/__init__.py`：`pymysql.install_as_MySQLdb()`
- `src/backend/requirements.txt`：PyMySQL、gunicorn
- `deploy/Dockerfile`：python:3.12-slim + tzdata + 清华 pip 镜像 + 启动时自动 `migrate`/`collectstatic`/gunicorn
- `deploy/nginx.conf`：/static/、/media/ 静态服务 + 反向代理（**Host 必须用 `$http_host` 保留端口**，否则 CSRF 403）
- `src/backend/accounts/migrations/0002_seed_default_admin.py`：首次迁移创建默认超级管理员 `admin / admin`（部署后请立即修改密码）
- `deploy/docker-compose.nas.yml`：绝对路径 + 内联环境变量 + web 容器加入 `1panel-network`
  - 真实文件含密钥，已加入 `.gitignore`；仓库内提交的是脱敏模板 `deploy/docker-compose.nas.example.yml`
  - 首次部署或换机时执行 `cp deploy/docker-compose.nas.example.yml deploy/docker-compose.nas.yml`，再替换所有 `<...>` 占位符（密钥、域名、NAS 工程目录、MySQL 容器名与网络名）
- 根目录 `.dockerignore`：排除 .venv、db.sqlite3、.metadata、General 等

### 3.3 数据迁移 SQLite → MySQL（一次性）

在本地 Windows 执行：

```powershell
# 1) 导出（排除临时表）
python src/backend/manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.Permission -e sessions -e admin.logentry -o data_backup.json
# 2) 注意：Windows 下 dumpdata 可能输出 GBK 编码，loaddata 报 UnicodeDecodeError 时先转 UTF-8
# 3) 切换到 NAS MySQL 环境变量后：
python src/backend/manage.py migrate
python src/backend/manage.py loaddata data_backup.json
# 4) 核对：migrate 会生成初始种子数据（默认只有 PLA，颜色为曜石黑和象牙白），需与 SQLite 对比清理多余行；逐表对比行数
```

### 3.4 上传工程到 NAS

- 位置：`<NAS工程目录>`（**工程文件直接在这一层**，不要多套目录）
- 排除：`.venv/`、`db.sqlite3`、`*.bak`、`.metadata/`、`General/`（含 DBeaver 明文凭据）、`server_start.log`
- 必须包含：`media/`（订单附件）、`src/frontend/dist/`、`src/backend/`、`deploy/Dockerfile`、`deploy/nginx.conf`、`deploy/docker-compose.nas.example.yml`、根目录 `.dockerignore`

### 3.5 构建镜像（在 NAS SSH 执行）

```bash
cd <NAS工程目录>
sudo docker build --network=host -f deploy/Dockerfile -t taximeter-web:latest .
```

> 必须加 `--network=host`：容器默认网络下 DNS 只返回 IPv6 地址且无 IPv6 路由，pip 会报 `Network is unreachable`。

### 3.6 部署

方式 A（命令行，推荐）：
```bash
cd <NAS工程目录>
sudo docker compose -f deploy/docker-compose.nas.yml up -d
```

方式 B（飞牛 UI）：Docker → Compose → 新建 → 粘贴 `deploy/docker-compose.nas.yml` 内容 → 部署。

> 若 `deploy/docker-compose.nas.yml` 尚不存在（首次部署或换到新机器），先用模板生成并填入实际值：
> ```bash
> cp deploy/docker-compose.nas.example.yml deploy/docker-compose.nas.yml
> vi deploy/docker-compose.nas.yml   # 替换所有 <...> 占位符
> ```

### 3.7 验证

- `http://<NAS_IP>:8000/` 前端页面
- `http://<NAS_IP>:8000/admin/` 后台登录
- 打开订单确认附件可下载（/media/，14MB STP 也能下）

## 4. 排错手册（本次部署踩过的坑）

| 现象 | 根因 | 解决 |
|---|---|---|
| 1Panel 编排保存报「服务内部错误」 | 1Panel compose 模块与已有 docker-compose.yml 冲突 / 缺 .env | 弃用 1Panel 编排，改用飞牛 Compose 或命令行 |
| 飞牛 Compose 构建报 `Dockerfile: no such file` | 构建上下文不是工程根目录，或漏写 `-f deploy/Dockerfile` | 在工程根目录执行 `docker build -f deploy/Dockerfile ... .`；Compose 的构建上下文为 `..` |
| `docker.fnnas.com` 返回 401 | 飞牛镜像加速瞬时故障 | 重试即可（`docker pull python:3.12-slim` 成功） |
| pip 报 `Temporary failure in name resolution` | NAS 的 DNS（IPv6 链路本地 fe80::1）解析不了 pypi.org | 改用清华 pip 镜像（Dockerfile 已内置） |
| pip 报 `Network is unreachable` | DNS 只返回 IPv6 地址，容器无 IPv6 路由 | ① `/etc/docker/daemon.json` 加 `"dns":["223.5.5.5","114.114.114.114"]`；② 构建用 `--network=host` |
| web 容器连不上 MySQL（timed out） | 飞牛 OVS 网络下容器无法访问宿主机 LAN IP | web 容器加入 MySQL 所在 docker 网络，`DJANGO_DB_HOST` 使用 MySQL 容器名 |
| 后台登录 403 CSRF | nginx `proxy_set_header Host $host;` 丢端口，Referer 与 Host 不匹配 | 改为 `$http_host`，`docker exec taximeter-nginx nginx -s reload` |
| 后台登录失败（提示密码错误） | 密码与数据库哈希不一致（迁移只搬哈希） | 容器内 `set_password` 重置 |
| SSH 连不上 5666 | 5666 是飞牛 Web 面板端口，SSH 在 22 | 用 22 端口 |

其他注意：
- `daemon.json` 里 `"dns"` 键可能被 sed 重复插入（重复键，Docker 取最后一个，无影响；可手动清理为单个）。
- 登录页面若 403，先清浏览器 Cookie / 无痕窗口排除缓存因素。

## 5. 更新升级流程

```bash
# 1) 本地改代码（前端改动后必须重新构建产物）
cd src/frontend && pnpm install && pnpm build

# 2) 将更新后的文件覆盖到 NAS 工程目录（排除项同 3.4）

# 3) NAS SSH：重新构建镜像
cd <NAS工程目录>
sudo docker build --network=host -f deploy/Dockerfile -t taximeter-web:latest .

# 4) 重新部署（自动重建有变化的容器）
sudo docker compose -f deploy/docker-compose.nas.yml up -d

# 5) 验证
```

要点：
- 数据库结构变化**无需手动操作**：容器启动时自动执行 `python manage.py migrate`。
- `media/`、`staticfiles/` 在宿主机目录，重建容器不丢；**不要删**。
- 如果通过飞牛 Compose UI 重建，**必须粘贴 `deploy/docker-compose.nas.yml` 的最新内容**（UI 里存的可能是旧版，旧版连不上数据库）。

## 6. 备份与安全

- **数据库备份**（建议定时）：
  ```bash
  mysqldump -h<NAS_IP> -uroot -p taximeter > <备份目录>/taximeter_$(date +%F).sql
  ```
  或 1Panel → 数据库 → MySQL → 备份。
- **附件备份**：定期拷贝 `media/` 目录（订单附件是唯一数据源之一）。
- **安全建议**：
  - MySQL 改用专用账号 `taximeter@'%'`，不要长期用 root；
  - 默认管理员 `admin / admin` 仅用于初始化，部署后请立即修改密码；
  - `deploy/docker-compose.nas.yml`、`deploy/.env` 含密钥，已加入 `.gitignore`，勿提交 git；仓库内仅提交脱敏模板 `deploy/docker-compose.nas.example.yml`；
  - `General/`、`.metadata/`（DBeaver 明文凭据）不要进 git / 镜像。
