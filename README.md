# 3D Print Taximeter

一个使用 Python 和 Tkinter 开发的 3D 打印报价与订单核算工具，支持耗材参数管理、报价计算、订单统计和 SQLite 历史记录。

## 主要功能

- 按总加工时长、消耗量、打印盘数和耗材类型计算报价
- 订单信息可填写填充率（0–100% 整数，默认 15%）并选择打印质量（层高 + 高质量/标准，参考 Bambu Studio 新款机型 0.4mm 喷嘴预设，默认 0.20mm 高质量）；两项随订单保存并显示在报价预览、订单详情和统计列表中，不参与报价计算
- 支持加急费、附加费用、最低计价和附加利润率
- 每种耗材拥有独立的成本与报价参数
- 默认参数统一来自配置模板：附加利润率为 `0`，计价电价为 `0.60` 元/度
- 参数必须为有限、非负数；无效输入不会被保存，也不能参与报价
- 自动生成唯一订单号：按日期递增，删除订单或清空统计后也不会复用已用过的序号
- 保存订单创建时间、最近修改时间和备注
- 统计总报价、总成本、总利润、综合利润率和平均利润率
- 统计列表分页显示（每页 100 条），支持筛选、排序和翻页
- 支持查看、编辑、删除单条订单；编辑时可“更新统计”或“取消编辑”
- 使用验证码保护“清空统计”操作
- 使用 SQLite 保存带版本标记的历史订单，关闭程序后数据仍然保留

## 项目结构

```text
项目根目录/
├─ 3DPrintTaximeterAPP/              # 打包发布目录
│  ├─ 3DPrintTaximeter.exe
│  └─ data/
│     ├─ app_settings.json
│     └─ material_profiles.template.jsonc
├─ src/
│  ├─ main.py                        # 程序入口
│  └─ taximeter/
│     ├─ app.py                      # 应用导出入口
│     ├─ domain/
│     │  ├─ pricing.py               # 报价模型、参数校验与计算规则
│     │  └─ print_options.py         # 填充率与打印质量的取值规则和显示标签
│     ├─ application/
│     │  ├─ quote_service.py         # 报价应用服务
│     │  └─ statistics_service.py    # 统计筛选、排序与汇总
│     ├─ infrastructure/
│     │  ├─ app_settings.py          # 应用配置读取
│     │  ├─ config.py                # 通用 JSON 读写
│     │  ├─ profile_repository.py    # 耗材配置加载与保存
│     │  └─ statistics_database.py   # SQLite 订单存储
│     └─ presentation/
│        ├─ main_window.py           # 主窗口和页面组装
│        └─ views/
│           ├─ quote_view.py         # 订单报价页面
│           ├─ settings_view.py      # 参数设置页面
│           ├─ details_view.py       # 内部核算明细
│           ├─ statistics_view.py    # 订单统计核算
│           ├─ date_picker_dialog.py # 统计日期选择弹窗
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
├─ tests/                            # 回归测试
├─ README.md
└─ README.en.md
```

## 运行源码

需要 Python 3.10+（代码使用了 `str | None` 等 3.10 起支持的类型标注），并确保当前 Python 环境支持 Tkinter：

```bash
python src/main.py
```

无需安装第三方依赖：项目仅使用标准库（`tkinter`、`sqlite3`、`json` 等），只有打包 exe 时才需要 PyInstaller。

## 基本使用

1. 在“参数设置”选择耗材并修改参数。参数必须为有限的非负数，输入会自动校验并保存；连续输入时合并写入，关闭窗口时也会落盘。
2. 在“订单报价”选择耗材、颜色、打印质量并填写填充率，填写总加工时长、消耗量、盘数及其他费用；需要时勾选“加急订单”并填写备注。
3. 点击“计算报价”，在“内部核算明细”查看成本、报价、附加费用和利润。修改订单输入或耗材参数后旧报价会失效，需要重新计算。
4. 点击“生成订单号”，再点击“加入统计”保存。订单号按日期递增，删除过的订单号不会被再次分配。统计页支持筛选、排序、翻页、查看、编辑和删除订单。
5. 在统计页点击“编辑订单”后，按钮会变为“更新统计”；也可点击“取消编辑”。清空订单、删除正在编辑的订单或清空统计时，会自动退出编辑状态。

### 填充与打印质量

- 填充率：0–100 的整数百分比，默认 `15%`（参考 Bambu Studio 的稀疏填充密度默认值）。
- 打印质量：参考 Bambu Studio 新款机型 0.4mm 喷嘴的预设，选项为 `0.08mm 高质量`、`0.12mm 高质量`、`0.16mm 高质量`、`0.16mm 标准`、`0.20mm 高质量`、`0.20mm 标准`、`0.24mm 标准`，默认 `0.20mm 高质量`。
- 两项仅作为订单信息保存和展示，不参与报价计算；没有记录这两项的旧订单显示为“未记录”，编辑时按默认值载入。

## 运行测试

在项目根目录执行：

```bash
python -m unittest discover -s tests -v
```

测试会在临时目录中创建隐藏的 Tk 窗口和数据库，不会修改 `data/` 下的本机配置或订单。覆盖范围包括计价与参数校验、耗材配置读写与容错、报价及编辑状态、统计筛选排序与分页、SQLite 历史记录兼容和打包路径。

## 版本号

app 版本定义在 `src/taximeter/__init__.py` 的 `__version__` 中，窗口标题会显示为 `3D 打印代打计价器 V12.3`。

发布新版本时，请同步修改 `__version__`，并创建对应的 Git tag 和 GitHub Release（例如 `APP-V12.3`）。Git tag 不会自动改变程序内显示的版本号。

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

完成后，项目根目录会生成 `3DPrintTaximeterAPP/` 发布文件夹，其中包含可直接运行的 exe 和必要配置文件：

```text
3DPrintTaximeterAPP/
├─ 3DPrintTaximeter.exe
└─ data/
   ├─ app_settings.json
   └─ material_profiles.template.jsonc
```

运行后产生的 `material_profiles.json` 和 `orders.db` 也会保存在该发布目录的 `data/` 中。

发布目录可以整体复制运行。打包时会把模板和应用设置一并内置到 exe 中；即使只复制 `3DPrintTaximeter.exe` 到其他目录，首次启动也能使用内置模板生成 `data/material_profiles.json` 和 `data/orders.db`。发布目录 `data/` 中的模板存在时仍优先使用该文件，方便修改首次启动的默认参数。

## 数据与配置

| 文件 | 作用 | 是否提交 Git |
|---|---|---|
| `data/app_settings.json` | 清空统计验证码等应用参数 | 是 |
| `data/material_profiles.template.jsonc` | 默认耗材参数模板（也是代码默认值的唯一来源） | 是 |
| `data/material_profiles.json` | 本机耗材配置 | 否 |
| `data/orders.db` | 本机 SQLite 订单数据库 | 否 |

程序启动时会从 `data/material_profiles.template.jsonc` 加载默认耗材参数；修改模板后需保持其合法的 JSONC 格式。

`data/orders.db` 除订单表外，还用 `order_no_counters` 表记录每个日期已使用的最大订单号序号。删除订单、清空统计或重启程序都不会使计数器回退，因此新生成的订单号不会填充已删除订单的编号；只有形如 `YYYYMMDD-NNN` 的订单号参与计数，手动填写的其他格式订单号不受影响。

#### 默认参数

当前模板中 PLA 与 PETG 的默认值相同（实际以模板文件为准）：

| 参数 | 模板字段 | 默认值 | 单位 |
|---|---|---:|---|
| 平均功率 | `power` | `0.25` | kW |
| 耗材成本 | `cost_material` | `0.05` | 元 / g |
| 实际电价 | `cost_electricity` | `0.60` | 元 / 度 |
| 机器折旧 | `cost_machine` | `1.00` | 元 / h |
| 耗材计价 | `quote_material` | `0.15` | 元 / g |
| 计价电价 | `quote_electricity` | `0.60` | 元 / 度 |
| 折旧计价 | `quote_machine` | `1.00` | 元 / h |
| 附加利润率 | `profit_rate` | `0` | 倍率（`0.30` = 30%） |
| 最低计价基数 | `minimum_base` | `5` | 元 |
| 每盘服务费 | `batch_fee` | `2` | 元 / 盘 |
| 加急费 | `expedite_fee` | `5` | 元 |

配置读取顺序为：本机 `data/material_profiles.json` 优先，本地文件不存在时使用模板。本地配置损坏时会保留原文件、临时使用模板并给出提示，不会在启动时自动覆盖；正常的本地配置在启动时也不会被重写。

订单保存在 `data/orders.db`，记录中包含报价输入、耗材参数快照和计算结果的版本化 JSON。没有版本号的旧记录仍可读取；无法解析、缺少字段或版本高于当前程序的记录会被跳过并在启动时提示，原始记录不会被删除。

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
      │
      └───────> infrastructure -> domain
```

- `domain`：报价模型、参数校验和计算规则，不依赖 Tkinter 或文件系统
- `application`：报价服务，以及统计筛选、排序、汇总和分页等纯应用逻辑
- `infrastructure`：负责耗材配置仓库、应用设置、通用 JSON 读写和 SQLite 订单存储
- `presentation`：负责窗口、页面、用户输入、日期弹窗和结果展示，也可直接使用 domain 中的纯校验函数与字段标签
- `app.py`：对外导出应用类
- `main.py`：启动应用

依赖约定：

- 界面层不直接编写报价公式
- 领域层不直接操作窗口或数据库
- 文件和数据库操作集中放在基础设施层；配置模板和本机配置的差异也由 `ProfileRepository` 处理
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
| `src/`、`assets/`、`packaging/`、`tests/`、`README*.md` | 是 | 源码、图标、打包脚本与回归测试 |
| `data/app_settings.json`、`data/material_profiles.template.jsonc` | 是 | 默认配置与模板 |
| `data/orders.db`、`data/material_profiles.json` | 否 | 本机业务数据，换机需手动拷贝 |
| `3DPrintTaximeterAPP/`、`build/`、`*.spec`、`__pycache__/` | 否 | PyInstaller 构建产物与 Python 运行缓存 |

换电脑继续开发只需 `git clone` + 切换分支，再按「运行源码」直接启动；如需保留历史订单，请一并拷贝 `data/orders.db`（或发布目录下的同名文件）。
