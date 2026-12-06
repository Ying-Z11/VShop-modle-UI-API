# VShop-AutoTest

一个基于 **pytest + requests + Allure** 的电商接口自动化测试框架，配套 **FastAPI + SQLite/MySQL** 的 Mock 被测服务；另含一套 Playwright Web UI 用例（可选依赖）。

> 目标：让接口回归从"靠人记得跑、靠人看日志"，变成"随时可跑、结论可读、失败可查"。

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![pytest](https://img.shields.io/badge/pytest-8.0%2B-orange)
![Allure](https://img.shields.io/badge/Allure-2.13%2B-yellow)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-green)
![SQLite](https://img.shields.io/badge/DB-SQLite%20%7C%20MySQL-lightgrey)

---

## 📋 项目概况

| 维度 | 说明 |
|---|---|
| **被测系统** | VShop Mock 电商服务（FastAPI + SQLite/MySQL 双驱动持久化，另含 3 个 HTML 页面） |
| **接口用例** | **55 条**，覆盖认证 / 用户 / 商品 / 订单 / 文件 5 个模块 |
| **Web 用例** | 14 条，POM 模式（需 Playwright + chromium） |
| **分级执行** | smoke 11 / P0 11 / P1 36 / P2 9（标记可叠加，如 1 条同时标 P1、P2） |
| **断言能力** | 19 个断言方法，覆盖 HTTP / 业务码 / 字段 / 列表 / Schema / DB |
| **执行耗时** | 接口全量约 2~3 秒（本机实测） |
| **技术栈** | Python 3 / pytest / requests / allure-pytest / loguru / PyYAML / SQLite·MySQL / FastAPI / Playwright（可选） |

---

## 🚀 快速开始

### 1. 环境要求

- **Python 3.10+**（开发环境实测 3.15）
- **数据库**：二选一
  - **SQLite**（Python 内置）：`database.driver: "sqlite"`，开箱即用，文件落在 `mock_server/vshop_mock.db`
  - **MySQL 5.7+**：`database.driver: "mysql"`，需要 PyMySQL + 本机 MySQL 服务；库和表由 Mock 服务首次连接时自动创建（`CREATE DATABASE IF NOT EXISTS`）
- 可选：**Allure CLI 2.13+**（生成 HTML 报告）
- 可选：**Playwright + chromium**（仅 Web 用例需要）

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

Web 用例额外需要浏览器（接口测试可跳过）：

```bash
# conftest 里用的是 Playwright 自带的 chromium（未指定 channel），装一次即可
python -m playwright install chromium
```

### 3. 启动 Mock 服务

```bash
python -m uvicorn mock_server.app:app --host 127.0.0.1 --port 8000
```

- Swagger 文档：<http://127.0.0.1:8000/docs>
- HTML 页面：`/`（首页）、`/login.html`（登录页）、`/cart.html`（购物车页）
- 数据库：由 `config/<env>.yaml` 的 `database.driver` 决定
  - SQLite：`mock_server/vshop_mock.db`，首次连接自动建表；删除后下次启动自动重建（数据清空）
  - MySQL：库名取 `database.database`（默认 `vshop_dev`），首次连接自动建库建表；切库前先确认 MySQL 已启动
- 启动日志会打印实际连接的后端，例如 `[Mock DB] 已连接 mysql 127.0.0.1:3306/vshop_dev`

### 4. 执行测试

```bash
# 接口全量 + 生成 HTML 报告（最常用）
python run.py --api --html

# 只跑冒烟（提测前卡点）
python run.py --api --level smoke

# 接口 + Web 全量
python run.py --level all

# 只跑 Web
python run.py --web

# 清理历史报告/日志后再执行
python run.py --clean --api --html
```

`run.py` 参数：

| 参数 | 说明 |
|---|---|
| `--level {smoke,p0,p1,p2,all}` | 按优先级筛选，默认 `all` |
| `--api` / `--web` | 只跑接口 / 只跑 Web；都不传则两者都跑 |
| `--html` | 执行完调用 `allure generate` 生成 `reports/html` |
| `--clean` | 执行前清理 `reports/allure`、`reports/screenshots`、`logs` |

也可以直接用 pytest：

```bash
python -m pytest testcases/api -v
python -m pytest testcases/api/test_login.py -m smoke
python -m pytest testcases/api -k "delete or update" --tb=long
```

> `--html` 依赖本机安装 **Allure CLI**；未安装时仍会产出 `reports/allure` 下的 JSON 结果。

### 5. 环境切换

```bash
# Windows CMD
set TEST_ENV=test && python run.py --api

# PowerShell
$env:TEST_ENV="test"; python run.py --api

# Bash / CI
export TEST_ENV=test && python run.py --api
```

仓库内置 `config/dev.yaml`、`config/test.yaml`；`prod.yaml` 被 `.gitignore` 忽略，需要时自行创建。

---

## 📁 目录结构

```
vshop-autotest/
├── run.py                        # 一键执行入口（参数解析 + Allure 报告生成）
├── conftest.py                   # 全局配置：sys.path、日志初始化、Allure 环境信息、失败截图
├── pytest.ini                    # 标记注册、失败重跑、alluredir、-s（loguru 日志可见）
├── requirements.txt
├── README.md
├── 问题.md                        # 调试记录（6 个已解决问题）
│
├── config/                       # 配置层
│   ├── settings.py               #   单例配置加载器（TEST_ENV → dev/test/prod）
│   ├── dev.yaml                  #   开发环境（Mock 服务 + 本地 MySQL/SQLite）
│   └── test.yaml                 #   测试环境（CI / MySQL）
│
├── common/                       # 基础设施层
│   ├── http_client.py            #   HttpClient + BizResponse（Session/Token/重试/Allure 附件）
│   ├── assertion.py              #   19 个断言方法（含 Schema、DB 一致性、YAML 组合断言）
│   ├── db_utils.py               #   数据库工具（SQLite/MySQL 双驱动、%s→? 适配）
│   ├── logger.py                 #   Loguru 日志（控制台 + 文件，滚动/保留）
│   ├── retry.py                  #   函数级重试装饰器
│   └── allure_helper.py          #   step / 附件 / case_param（Allure historyId 唯一）
│
├── apis/                         # 接口封装层（业务对象）
│   ├── base_api.py               #   BaseApi：可注入 HttpClient，默认用全局 client
│   ├── login_api.py              #   /api/auth/*：注册、登录、me、过期 Token
│   ├── user_api.py               #   /api/user/*：列表、更新、删除
│   ├── product_api.py            #   /api/product/*：CRUD、搜索
│   ├── order_api.py              #   /api/order/*：下单、列表、详情、取消
│   ├── upload_api.py             #   /api/file/*：上传、下载
│   └── cart_api.py               #   /api/cart（占位，暂无用例）
│
├── pages/                        # POM 页面对象层（Web 用例）
│   ├── base_page.py              #   页面基类（导航、等待、点击、截图）
│   ├── login_page.py
│   ├── home_page.py
│   └── cart_page.py
│
├── testcases/                    # 用例层
│   ├── conftest.py               #   API fixture：api 对象、logged_in、admin_client 等
│   ├── api/                      #   接口用例（55 条）
│   │   ├── test_login.py         #     26 条（6 个函数 × YAML 数据驱动）
│   │   ├── test_product.py       #     12 条
│   │   ├── test_order.py         #     8 条
│   │   ├── test_upload.py        #     5 条
│   │   └── test_user.py          #     4 条
│   └── web/                      #   Web 用例（14 条，需 Playwright）
│       ├── conftest.py           #     browser / context / page 三层 fixture
│       ├── test_login_ui.py      #     8 条
│       ├── test_search_ui.py     #     3 条
│       └── test_cart_ui.py       #     3 条
│
├── testdata/                     # YAML 测试数据
│   ├── login_data.yaml           #   登录/注册 26 条数据驱动用例
│   └── user_data.yaml            #   预留（暂未接入）
│
├── data/
│   └── data_load.py              # YAML/CSV 数据加载器（返回 list[dict]）
│
├── utils/
│   ├── data_generator.py         #   随机用户名/密码/邮箱/手机号（含长度控制）
│   ├── jwt_parser.py             #   JWT 解析
│   ├── encrypt_utils.py          #   MD5 / Base64
│   ├── time_utils.py             #   时间工具
│   └── file_utils.py             #   文件读写 / JSON / Schema 读取
│
├── mock_server/                  # Mock 被测服务
│   ├── app.py                    #   路由注册 + 3 个 HTML 页面
│   ├── db.py                     #   数据层：SQLite/MySQL 双驱动、建库建表、? → %s 适配
│   ├── models.py                 #   业务 CRUD、JWT 签发/校验、MD5
│   ├── routers/                  #   auth / user / product / order / file
│   ├── templates/                #   index.html / login.html / cart.html
│   └── uploads/                  #   上传文件落盘目录
│
├── scripts/
│   └── clean_reports.py          # 清理 Allure、截图、日志、pytest 缓存
│
├── .github/workflows/ci.yml      # GitHub Actions（矩阵 3.10~3.12；push/PR 自动跑，也支持网页手动触发并选 level / 是否含 Web）
│
├── logs/                         # 运行日志（test_run.log）
└── reports/
    ├── allure/                   # Allure JSON 结果
    ├── html/                     # Allure HTML 报告
    └── screenshots/              # Web 失败截图（自动挂到 Allure）
```

---

## 🏗️ 架构分层

```
testcases（用例层）
   ├── apis（接口封装：AuthApi / UserApi / ProductApi / OrderApi / FileApi）
   └── pages（POM 页面对象，仅 Web）
        ↓
common（基础设施：HTTP / 断言 / DB / 日志 / 重试 / Allure）
        ↑
config（YAML 配置）      utils（数据生成 / 加解密 / 文件 / 时间）
        ↓
mock_server（被测服务：FastAPI + SQLite/MySQL，数据层见 db.py）
```

**依赖方向：上层依赖下层，下层不感知上层。**

| 层 | 职责 | 关键文件 |
|---|---|---|
| 用例层 | 业务断言、数据驱动、场景编排 | `testcases/**` |
| 接口/页面层 | 一个方法对应一个接口/页面动作 | `apis/*.py`、`pages/*.py` |
| 基础设施层 | HTTP、断言、DB、日志、重试、报告 | `common/*.py` |
| 工具/配置层 | 随机数据、加解密、环境配置 | `utils/`、`config/` |
| 被测服务 | 提供真实可落库的接口与页面 | `mock_server/` |

---

## 🔧 核心设计

### 1. 统一 HTTP 客户端（`common/http_client.py`）

- **Session 复用**：底层 keep-alive，减少重复握手
- **Token 自动注入**：`set_token()` / `clear_token()` 写 Session 公共头
- **双层重试**：urllib3 `Retry` 只对 `GET/HEAD/OPTIONS` 的 5xx 重试；`common/retry.py` 提供函数级兜底
- **统一响应对象 `BizResponse`**：`code / message / data / detail / status_code`，失败也不抛 `AttributeError`
- **日志 + Allure 附件**：每个请求自动记录方法、URL、耗时，并把请求/响应挂到报告；`Authorization` 只保留前 30 字符
- **文件上传/下载**：`upload()` / `download()` 封装 multipart 与二进制落盘

### 2. 断言体系（`common/assertion.py`，19 个方法）

| 层级 | 方法 | 用途 |
|---|---|---|
| HTTP | `status_code` | HTTP 状态码 |
| 业务 | `biz_success` / `biz_code` / `message_equal` / `detail_equal` / `not_none` | 业务码、提示语、错误详情 |
| 字段 | `field_exists` / `field_equal` / `field_contains` / `field_not_empty` / `field_in` / `field_type` / `token_valida` | 支持 `a.b.c` 点号路径；区分"字段不存在"和"值不匹配" |
| 列表 | `list_not_empty` / `list_length` / `list_length_gte` | 列表长度与内容 |
| 结构 | `json_schema` | 简化版 Schema（`required` + `properties` 类型），不引入第三方库 |
| 数据 | `db_consistency` | 接口返回与 DB 记录逐字段比对（以接口字段为准） |
| 组合 | `assert_excepted` | 按 YAML 的 `expected` 一次性断言 |

示例：

```python
biz = auth_api.login("Test", "123456")
A.status_code(biz, 200)            # HTTP 200
A.biz_code(biz, 0)                 # 业务 code == 0
A.field_type(biz.data, "user_id", int)
A.token_valida(biz.data)           # token 是标准 JWT 三段式
```

### 3. 数据驱动（YAML + parametrize）

`testdata/login_data.yaml` 中一条用例的结构：

```yaml
- title: 注册密码长度<6
  description: 密码边界测试，密码长度 5 低于下限 6
  module: register
  priority: P1
  tags: [datadriven]
  mark: 1                    # 1 = 按 auto 规则生成随机数据
  auto:
    len_u: null              # 用户名不随机
    len_p: 5                 # 生成 5 位密码
  request:
    username: newuser01
    password: fmf3B
  expected:
    http_status: 422
    detail: {type: string_too_short}
```

- `prepared_case` fixture 按 `mark` / `auto`（`pre_u`、`vai_p`、`len_u`、`len_p`）生成随机数据，用例代码与测试数据解耦
- `expected` 支持 `http_status` / `code` / `message` / `detail`，由 `A.assert_excepted()` 统一处理
- 数据驱动用例显式调用 `case_param(case)`，保证 Allure `historyId` 唯一，避免多条数据行被当成"重试"合并成一条

### 4. 多身份 fixture（`testcases/conftest.py`）

| fixture | 作用域 | 说明 |
|---|---|---|
| `auth_api` / `user_api` / `product_api` / `order_api` / `file_api` | class | 绑定全局 client 的业务对象 |
| `logged_in` | class | 注册随机用户 → 登录 → 注入 Token；结束时删除该用户并清 Token |
| `admin_client` | session | 管理员独立 `HttpClient`，账号读 `admin.username/password`，会话内只登录一次 |
| `admin_user_api` | session | 管理员视角的业务对象：`UserApi(client=admin_client)` |
| `test_product_data` | function | 随机商品数据（名称唯一） |
| `prepared_case` | function | 按 YAML 规则生成随机请求数据 |

> 原则：**一个身份一个 client**。`login_and_set_token()` 改的是该 client 实例自己的 Token，用全局 client 切身份会污染其他用例。

### 5. 数据库校验（`common/db_utils.py`）

- 单例连接池 + 懒连接；驱动由 `database.driver` 决定（sqlite / mysql）
- `%s` 占位符自动适配 SQLite 的 `?`（Mock 侧 `mock_server/db.py` 相反：写 `?`、MySQL 下换 `%s`）
- MySQL 只读查询后自动 `commit()` 释放 MVCC 快照，否则长连接会停在 REPEATABLE READ 的旧快照上，看不到 Mock 新插入的行
- 提供 `execute_query` / `execute_query_one` / `execute_update` / `table_exists` / `count`
- 用例中用于"接口返回成功但数据没落库"这类漏测：

```python
row = db.execute_query_one("SELECT id, total_price FROM orders WHERE id = %s", (order_id,))
A.db_consistency(biz.data, row)
```

### 6. 日志（`common/logger.py`）

- Loguru 双输出：控制台 + `logs/test_run.log`（`rotation` 滚动、`retention` 保留）
- 模块导入时 `init_default()` 接管 loguru 出厂 handler，`pytest_configure` 再按 YAML 升级为正式配置
- **控制台 handler 不使用 `enqueue=True`**，并在 `pytest.ini` 加 `-s`：否则 pytest 的捕获机制会把异步写入的日志吞掉

### 7. Allure 报告

- 用例按 `epic → feature → story` 分层，关键操作用 `step()` 包裹
- 每个请求/响应自动作为 `API Request` / `API Response` 附件
- `conftest.py` 写入 `environment.properties`（环境、Base URL、浏览器、Python 版本）
- Web 用例失败时自动附上 `reports/screenshots/FAILED_*.png`

### 8. 稳定性

- HTTP 层：只重试幂等请求的 5xx，指数退避
- pytest 层：`--reruns 2 --reruns-delay 1`（`pytest.ini`）
- 测试数据唯一化（随机用户名/商品名），降低重复执行与环境脏数据影响

---

## 📊 测试覆盖

| 模块 | 用例数 | 标记 | 覆盖场景 |
|---|---|---|---|
| `test_login.py` | 26 | smoke / P0 / P1 | 注册/登录正向、长度边界、类型错误、重复注册、Token 过期与非法格式 |
| `test_product.py` | 12 | smoke / P0 / P1 / P2 | 商品 CRUD、搜索、价格/库存边界、Unicode |
| `test_order.py` | 8 | smoke / P0 / P1 / P2 | 单品/多品下单、总价计算、库存不足、取消、用户订单隔离 |
| `test_upload.py` | 5 | P1 / upload | 文本/JSON 上传、下载一致性、不存在文件 |
| `test_user.py` | 4 | P2 | 用户列表、更新、删除（删除使用管理员身份） |
| **接口合计** | **55** | | |
| `test_login_ui.py` | 8 | P0 / P1 / P2 / web | 页面加载、登录/注册模式切换、登录成功与失败 |
| `test_search_ui.py` | 3 | P1 / web | 商品列表、搜索、无结果 |
| `test_cart_ui.py` | 3 | P2 / web | 购物车加载、空状态、商品展示 |
| **总计** | **69**（接口 55 + Web 14） | | |

> Web 用例未安装 Playwright/浏览器时会在收集阶段报 `ModuleNotFoundError`，接口回归请用 `--api` 或 `-m "not web"`。

---

## 🔌 Mock 服务接口一览

响应统一为 `{"code": 0, "message": "...", "data": ...}`，错误走 FastAPI 的 `detail`。

| 模块 | 方法与路径 | 说明 |
|---|---|---|
| 认证 | `POST /api/auth/register` | 注册，返回 `token` + `user_id` |
| | `POST /api/auth/login` | 登录，返回 `token` + `user_id` |
| | `GET /api/auth/me` | 当前用户信息（需 Token） |
| | `GET /api/auth/expired_token?username=` | 签发过期 Token（测试专用） |
| 用户 | `GET /api/user/list` | 用户列表（需登录） |
| | `PUT /api/user/{id}` | 更新邮箱/手机号 |
| | `DELETE /api/user/{id}` | 删除用户 |
| 商品 | `GET /api/product/list` | 商品列表 |
| | `GET /api/product/search?keyword=` | 关键词搜索 |
| | `POST /api/product/create` | 创建商品 |
| | `GET /api/product/{id}` | 商品详情 |
| | `PUT /api/product/{id}` | 更新商品 |
| | `DELETE /api/product/{id}` | 删除商品 |
| 订单 | `POST /api/order/create` | 下单（校验库存、计算总价） |
| | `GET /api/order/list` | 当前用户订单列表 |
| | `GET /api/order/{id}` | 订单详情 |
| | `PUT /api/order/{id}/cancel` | 取消订单 |
| 文件 | `POST /api/file/upload` | 上传（multipart） |
| | `GET /api/file/download/{filename}` | 下载 |
| 页面 | `GET /`、`/login.html`、`/cart.html` | Web 用例入口 |

---

## ⚙️ 配置说明

`config/<env>.yaml` 主要节点：

| 节点 | 说明 |
|---|---|
| `api.base_url` / `api.timeout` | 被测服务地址与超时 |
| `admin.username` / `admin.password` | 管理员账号（`admin_client` 使用） |
| `database.driver` | `sqlite` 或 `mysql`（Mock 服务与测试框架读同一份配置） |
| `database.file` | SQLite 文件路径（相对项目根，仅 `driver: sqlite` 生效） |
| `database.host/port/user/password/database` | MySQL 连接参数（`driver: mysql` 生效） |
| `log.level` / `log.stderr_level` | 文件 / 控制台日志级别 |
| `log.rotation` / `log.retention` / `log.format` / `log.file` | 滚动、保留、格式、文件路径 |
| `retry.max_attempts` / `retry.backoff_factor` | HTTP 层重试次数与退避 |
| `web.browser` / `web.headless` / `web.viewport_*` / `web.slow_mo` | Web 用例浏览器参数 |

> 报告输出路径由 `pytest.ini`（`--alluredir=reports/allure`）和 `run.py` 固定，不读取 YAML 中的 `report.*`。

---

## 🧹 维护脚本

```bash
# 清理 Allure 结果、失败截图、日志、pytest 缓存（保留目录与 .gitkeep）
python scripts/clean_reports.py
```

---

## 🔁 持续集成（GitHub Actions）

`.github/workflows/ci.yml` 定义了一个工作流，跑在 Ubuntu 上，矩阵为 Python 3.10 / 3.11 / 3.12（3 个并行 job）：

1. 检出代码 → 安装 Python（带 pip 缓存）→ 装依赖 + `playwright install --with-deps chromium`
2. 后台启动 Mock 服务，轮询 `/` 最多 30 秒，未就绪则打印服务日志并让该步失败
3. 先跑 `--level smoke` 做快速失败，再按级别跑全量
4. 失败时上传 `logs/mock_server.log`；无论成败都上传 `reports/allure/`（artifact 名带 Python 版本，避免矩阵覆盖）

**触发方式**

| 方式 | 说明 |
|---|---|
| push | 推送到 `main` / `master`（见 `on.push.branches`） |
| pull_request | 任意 PR |
| 手动 | 仓库 → **Actions** → 左侧 **CI** → 右侧 **Run workflow**，选分支后点运行 |

手动运行有两个参数（`workflow_dispatch.inputs`）：

| 参数 | 取值 | 默认 | 效果 |
|---|---|---|---|
| `level` | `smoke` / `p0` / `p1` / `p2` / `all` | `all` | 传给 `run.py --level`；选 `smoke` 时跳过预检、只跑一次 |
| `include_web` | `yes` / `no` | `yes` | `no` 时加 `--api`，只跑接口用例 |

push / PR 触发时这两个 `inputs` 为空，脚本通过 `${{ inputs.level || 'all' }}` 回落到默认值，行为与手动选 `all` + `yes` 一致。

> 工作流文件必须存在于**默认分支**，网页上的 Run workflow 按钮才会出现。下载 Allure artifact 后本地执行 `allure generate <目录> -o report --clean` 查看报告。

---

## ❗ 已知限制 / 注意事项

- 接口用例依赖 Mock 服务已启动；服务未起时所有请求报连接错误
- Web 用例依赖 Playwright 与 chromium（`python -m playwright install chromium`），且配置需 `web.headless: true`；只跑接口时加 `--api`
- `config/prod.yaml` 不在仓库中（被 `.gitignore` 忽略），需要时自行创建
- `testdata/user_data.yaml` 为预留数据，当前未接入用例
- `database.driver: "sqlite"` 时，`mock_server/vshop_mock.db` 可安全删除，服务下次启动会自动重建表结构
- `database.driver: "mysql"` 时需要本机 MySQL 已启动且账号有建库权限；Mock 与测试框架必须指向**同一个库**，否则 `db_consistency` 必然失败
- CI（Ubuntu runner）里没有 MySQL 服务，`dev.yaml` 改成 mysql 后 CI 上的 DB 校验用例会失败；要么在 workflow 里加 `services: mysql`，要么给 CI 单独一份 `driver: sqlite` 的配置

---

## 🐞 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 控制台看不到 INFO/DEBUG 日志 | loguru 不走 stdlib logging，`log_cli` 无效；`pytest.ini` 的 `-s` 不能去掉，控制台 handler 也不要用 `enqueue=True` |
| 报告条数少于执行条数（如 55→35） | Allure 按 `historyId = md5(fullName + parameters)` 识别用例；数据驱动用例需调用 `case_param(case)` 保证唯一 |
| 请求全部 401 | Mock 服务未启动，或 client 的 Token 被其他用例改写；按身份隔离 client |
| 登录返回 404 `用户不存在`，带 Token 请求返回 401 `用户不存在` | 用户已被删除（如注销用例），重新注册/登录即可 |
| 修改 YAML 配置后不生效 | `Config` 是单例，只在首次 import 时读盘；改完配置需重新启动 pytest |

更多排查过程（日志丢失、Allure 用例合并、fixture 注入、身份隔离、code 断言）见 [问题.md](doc/问题.md)。

---

## 📚 参考资料

- pytest：<https://docs.pytest.org/>
- Allure：<https://allurereport.org/docs/>
- FastAPI：<https://fastapi.tiangolo.com/>
- Playwright Python：<https://playwright.dev/python/>
