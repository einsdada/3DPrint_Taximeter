# 3D Print Taximeter

一个使用 Python 和 Tkinter 开发的 3D 打印报价与订单核算工具，支持耗材参数管理、报价计算、订单统计和 SQLite 历史记录。

## 主要功能

- 按总加工时长、消耗量、打印盘数和耗材类型计算报价
- 支持加急费、附加费用、最低计价和附加利润率
- 每种耗材拥有独立的成本与报价参数
- 自动生成并校验唯一订单号
- 保存订单创建时间、最近修改时间和备注
- 统计总报价、总成本、总利润、综合利润率和平均利润率
- 支持查看、编辑、删除单条订单
- 使用验证码保护“清空统计”操作
- 使用 SQLite 保存历史订单，关闭程序后数据仍然保留

## 项目结构

```text
项目根目录/
├─ 3DPrintTaximeter.exe              # 打包后生成的可执行文件
├─ src/
│  ├─ main.py                        # 程序入口
│  └─ taximeter/
│     ├─ app.py                      # 应用装配入口
│     ├─ domain/
│     │  └─ pricing.py               # 报价模型与计算规则
│     ├─ application/
│     │  └─ quote_service.py         # 报价应用服务
│     ├─ infrastructure/
│     │  ├─ app_settings.py          # 应用配置读取
│     │  ├─ config.py                # 通用配置读写
│     │  └─ statistics_database.py   # SQLite 订单存储
│     └─ presentation/
│        ├─ main_window.py           # 主窗口和页面组装
│        └─ views/
│           ├─ quote_view.py         # 订单报价页面
│           ├─ settings_view.py      # 参数设置页面
│           ├─ details_view.py       # 内部核算明细
│           ├─ statistics_view.py    # 订单统计核算
│           └─ profile_dialogs.py    # 耗材配置管理
├─ data/
│  ├─ app_settings.json              # 可编辑应用参数
│  └─ material_profiles.template.jsonc
├─ assets/
│  ├─ app_icon.ico                   # exe 图标
│  └─ app_icon_final.png             # 界面图标
├─ packaging/
│  ├─ build_exe.py                   # PyInstaller 打包脚本
│  ├─ build_exe.bat                  # Windows 双击入口
│  └─ build_exe.ps1                  # 实际执行的 PowerShell 脚本
├─ README.md
└─ README.en.md
```

## 运行源码

需要 Python 3.10+（代码使用了 `str | None` 等 3.10 起支持的类型标注），并确保当前 Python 环境支持 Tkinter：

```bash
python src/main.py
```

无需安装第三方依赖：项目仅使用标准库（`tkinter`、`sqlite3`、`json` 等），只有打包 exe 时才需要 PyInstaller。

## 打包 Windows exe

安装 PyInstaller：

```bash
pip install pyinstaller
```

执行打包脚本：

```bash
python packaging/build_exe.py
```

Windows 用户也可以直接双击：

```text
packaging/build_exe.bat
```

`build_exe.bat` 会启动 UTF-8 PowerShell 打包脚本，因此可以稳定显示中文。脚本会自动检查 Python 和 PyInstaller；缺少 PyInstaller 时会尝试自动安装。

完成后，项目根目录会生成 `3DPrint_Taximeter_Calculator/` 发布文件夹，其中包含可直接运行的 exe 和必要配置文件：

```text
3DPrint_Taximeter_Calculator/
├─ 3DPrintTaximeter.exe
└─ data/
   ├─ app_settings.json
   └─ material_profiles.template.jsonc
```

运行后产生的 `material_profiles.json` 和 `orders.db` 也会保存在该发布目录的 `data/` 中。

## 数据与配置

| 文件 | 作用 | 是否提交 Git |
|---|---|---|
| `data/app_settings.json` | 清空统计验证码等应用参数 | 是 |
| `data/material_profiles.template.jsonc` | 默认耗材配置模板 | 是 |
| `data/material_profiles.json` | 本机耗材配置 | 否 |
| `data/orders.db` | 本机 SQLite 订单数据库 | 否 |

修改清空统计验证码：

```json
{
  "clear_statistics_code": "123456"
}
```

## 计价说明

```text
真实基础成本 = (平均功率 × 实际电价 + 机器折旧) × 总加工时长
              + 耗材成本 × 消耗量

对外计价基础 = (平均功率 × 计价电价 + 折旧计价) × 总加工时长
              + 耗材计价 × 消耗量

附加费用 = 加急费 + 其他附加费用 + 每盘服务费 × 打印盘数
最终报价 = max(对外计价基础 + 附加费用, 最低计价基数)
          × (1 + 附加利润率)
预计利润 = 最终报价 - 实际总成本
订单利润率 = 预计利润 ÷ 最终报价
```

## 架构说明

项目采用轻量分层架构：

```text
presentation -> application -> domain
       \             |
        └──── infrastructure
```

- `domain`：报价模型、校验和计算规则，不应依赖 Tkinter
- `application`：组织报价等应用流程
- `infrastructure`：负责 JSON、SQLite 和文件系统操作
- `presentation`：负责窗口、页面、用户输入和结果展示
- `app.py`：组装应用
- `main.py`：启动应用

依赖约定：

- 界面层不直接编写报价公式
- 领域层不直接操作窗口或数据库
- 文件和数据库操作集中放在基础设施层
- 新页面放入 `presentation/views/`
- 新业务规则优先放入 `domain/`

## 开发计划

- [x] 支持点击统计列表列头，按订单号、时间、金额和利润率等字段自定义排序
- [x] 增加订单筛选与查询，支持按订单号、日期、耗材类型和备注检索
- [x] 美化“查看订单”界面，使用结构化订单详情窗口替代普通提示框

## Git 提交说明

运行时数据库、本机耗材参数、Python 缓存和打包产物均由 `.gitignore` 排除，避免将本机数据提交到远程仓库。

| 路径 | 是否提交 | 说明 |
|---|---|---|
| `src/`、`assets/`、`packaging/`、`README*.md` | 是 | 源码、图标与打包脚本 |
| `data/app_settings.json`、`data/material_profiles.template.jsonc` | 是 | 默认配置与模板 |
| `data/orders.db`、`data/material_profiles.json`、`data/app_settings.json` 之外的运行态文件 | 否 | 本机业务数据，换机需手动拷贝 |
| `3DPrint_Taximeter_Calculator/`、`build/`、`*.spec` | 否 | PyInstaller 构建产物，`spec` 由打包脚本自动生成 |

换电脑继续开发只需 `git clone` + 切换分支，再按「运行源码」直接启动；如需保留历史订单，请一并拷贝 `data/orders.db`（或发布目录下的同名文件）。
