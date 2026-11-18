# VShop-AutoTest — 企业级电商自动化测试框架

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![Pytest](https://img.shields.io/badge/Pytest-8.0+-orange.svg)](https://docs.pytest.org/)
[![Playwright](https://img.shields.io/badge/Playwright-1.42+-green.svg)](https://playwright.dev/)
[![Allure](https://img.shields.io/badge/Allure-2.13+-yellow.svg)](https://docs.qameta.io/allure/)

一个面向测试开发实习岗位的**企业级自动化测试框架**，覆盖接口自动化 + Web 自动化 + 数据库校验 + 日志 + 报告。


---

## 📋 项目概况

| 维度 | 说明 |
|------|------|
| **被测系统** | VShop Mock 电商平台（FastAPI + SQLite 持久化） |
| **接口测试** | 36 条，覆盖 Auth/User/Product/Order/File 5 大业务域 |
| **Web 测试** | 14 条，POM 模式，覆盖登录/搜索/购物车 |
| **测试分级** | smoke(11) / P0(13) / P1(24) / P2(13)，其中 Web(14) |
| **执行耗时** | API: 0.5s / Web: 32s / 全量: ~35s |
| **技术栈** | Python3 + Pytest + Requests + Playwright + PyMySQL + Loguru + Allure + PyYAML |

---

## 🚀 快速开始

### 环境要求

- Python 3.9+
- 数据库校验默认使用 SQLite（Python 内置，开箱即用）
- （可选）MySQL 5.7+：切换 config 中 database.driver 即可
- （可选）Allure CLI（HTML 报告生成）
### 说明
- vshop_mock.db 可删除（mock会自动生成新的）
### 安装

```bash
# 1. 克隆项目
cd VShop-AutoTest

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装 Playwright 浏览器
python -m playwright install chromium
```

### 启动 Mock 服务

```bash
python -m uvicorn mock_server.app:app --host 127.0.0.1 --port 8000
# Swagger 文档: http://127.0.0.1:8000/docs
```

### 执行测试

```bash
# 全量测试
python run.py --level all

# 仅冒烟测试（提测必跑）
python run.py --level smoke

# 仅接口测试 + 生成 HTML 报告
python run.py --api --level all --html

# 仅 Web 测试 + 清理历史数据
python run.py --web --level p0 --clean
```

### 环境切换

```bash
# 开发环境（默认）
set TEST_ENV=dev && python run.py --api

# 测试环境
set TEST_ENV=test && python run.py --api

# 生产环境（只读账号）
set TEST_ENV=prod && python run.py --api --level smoke
```

---

## 📁 目录结构

```
VShop-AutoTest/
│
├── run.py                       # 一键执行入口
├── conftest.py                  # 全局 Pytest 配置 + Allure Hook
├── pytest.ini                   # Pytest 配置（标记/重跑/Allure）
├── requirements.txt             # 依赖清单
├── .gitignore
├── README.md
│
├── config/                      # 🔧 配置层（YAML 驱动）
│   ├── settings.py              #   单例配置加载器
│   ├── dev.yaml                 #   开发环境
│   ├── test.yaml                #   测试环境
│   └── prod.yaml                #   生产环境（不进 Git）
│
├── common/                      # 🧱 基础设施层
│   ├── http_client.py           #   统一 HTTP 客户端（Session + 重试）
│   ├── db_utils.py              #   MySQL 数据库工具（连接池 + CRUD）
│   ├── assertion.py             #   断言引擎（六层断言体系）
│   ├── retry.py                 #   通用重试装饰器
│   └── logger.py                #   Loguru 日志系统
│
├── utils/                       # 🔨 工具层
│   ├── jwt_parser.py            #   JWT 解析
│   ├── encrypt_utils.py         #   MD5 / Base64
│   ├── data_generator.py        #   随机测试数据
│   ├── time_utils.py            #   时间工具
│   └── file_utils.py            #   文件读写
│
├── apis/                        # 📡 接口封装层
│   ├── base_api.py              #   抽象基类
│   ├── login_api.py             #   认证 API
│   ├── user_api.py              #   用户 API
│   ├── product_api.py           #   商品 API
│   ├── order_api.py             #   订单 API
│   ├── upload_api.py            #   文件 API
│   └── cart_api.py              #   购物车 API（占位）
│
├── pages/                       # 🖥️ POM 页面对象层
│   ├── base_page.py             #   页面基类
│   ├── login_page.py            #   登录页
│   ├── home_page.py             #   首页
│   └── cart_page.py             #   购物车页
│
├── testcases/                   # 🧪 测试用例层
│   ├── conftest.py              #   fixture 工厂
│   ├── api/                     #   接口测试（36 条）
│   │   ├── test_login.py
│   │   ├── test_product.py
│   │   ├── test_order.py
│   │   ├── test_upload.py
│   │   └── test_user.py
│   └── web/                     #   Web 测试（14 条）
│       ├── conftest.py          #   Playwright fixture
│       ├── test_login_ui.py
│       ├── test_search_ui.py
│       └── test_cart_ui.py
│
├── mock_server/                 # 🎭 Mock 被测服务（FastAPI + SQLite 持久化）
│   ├── app.py
│   ├── models.py
│   ├── routers/
│   └── templates/
│
├── data/                        # 📦 测试数据
├── logs/                        # 📋 日志输出
├── reports/                     # 📊 测试报告
│   ├── allure/                  #   Allure JSON 数据
│   └── screenshots/             #   失败截图
└── scripts/                     # 🛠️ 运维脚本
    └── clean_reports.py
```

---

## 🏗️ 架构分层

```
用例层 (testcases) → 接口层 (apis) / 页面层 (pages)
                         ↓
                   基础设施层 (common)
                    HTTP / DB / 断言 / 重试 / 日志
                         ↓
                   工具层 (utils) ← 配置层 (config)
```

**依赖方向：上层依赖下层，下层不知道上层存在。**

---

## 📊 测试统计

| 模块 | 用例数 | 标记 | 覆盖场景 |
|------|--------|------|---------|
| test_login | 7 | smoke, P0, P1 | 注册/登录/异常/Token过期 |
| test_product | 12 | smoke, P0, P1, P2 | CRUD/搜索/边界值(价格0/库存0/Unicode) |
| test_order | 8 | smoke, P0, P1, P2 | 创建(单品/多品/库存不足)/取消/库存扣减 |
| test_upload | 5 | P1 | 上传(文本/JSON)/下载/不存在文件 |
| test_user | 4 | P2 | 列表/更新/删除 |
| test_login_ui | 8 | P0, P1, P2, web | 登录页/模式切换/登录成功+失败/注册 |
| test_search_ui | 3 | P1, web | 商品列表/搜索/无结果 |
| test_cart_ui | 3 | P2, web | 购物车加载/空状态/有商品展示 |
| **合计** | **50** | | **API 36 + Web 14 = 50 条** |

---

## 🔑 项目亮点

1. **六层断言体系**：HTTP状态码 → 业务code → 字段结构 → 列表 → Schema → DB一致性，层层递进
2. **双层重试机制**：HTTPAdapter（urllib3 级别 5xx 重试）+ 装饰器（应用级兜底），指数退避
3. **POM 模式 Web 自动化**：Playwright 三层 fixture（browser/context/page），失败自动截图附加 Allure
4. **四级测试标记**：smoke/P0/P1/P2，支持 CI 流水线分级执行
5. **配置驱动**：YAML 三环境（dev/test/prod），环境变量一键切换
6. **真实 Mock 服务**：FastAPI 电商后端 + SQLite 持久化，重启不丢数据，非 Demo 级假数据

---

## 🛠️ 技术栈

| 类别 | 技术 | 用途 |
|------|------|------|
| 语言 | Python 3.9+ | 开发语言 |
| 测试框架 | Pytest 8.0+ | 用例管理 + fixture + 参数化 |
| 接口测试 | Requests 2.31+ | HTTP 客户端 |
| Web 测试 | Playwright 1.42+ | 浏览器自动化 |
| 数据库 | PyMySQL 1.1+ / SQLite | MySQL/SQLite 双驱动，默认 SQLite 开箱即用 |
| 日志 | Loguru 0.7+ | 日志分级 + 切割 |
| 报告 | Allure 2.13+ | HTML 报告 + 失败截图 |
| 配置 | PyYAML 6.0+ | 环境配置管理 |
| Mock | FastAPI 0.110+ | 被测服务 |
