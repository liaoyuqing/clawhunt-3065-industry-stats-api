# 会员空间平台 · 产业方向统计接口

对外只读接口：按最新的已发布快照给出产业结构统计，并按月给出历史趋势。统计对象是在籍会员企业，
只输出行业方向级的聚合数字，任何响应里都没有企业名称或企业标识；携带 `company_id`、`company_name`、`enterprise_id`、`member_id` 等企业维度参数一律返回 422（明确拒绝下钻），其余未声明参数（如 `page_size`）按 REST 惯例忽略、不影响结果。

- `GET /api/site/industry-stats`：最新一份 `published = true` 的快照；没有已发布快照时返回 200 且 `data` 为 `null`。
- `GET /api/site/industry-stats/history?months=12`：最近 `months` 个自然月，每月取该月最后一份已发布快照的方向计数；`months` 取值 1–24，越界或非整数返回 422。

技术栈：Python 3.11、FastAPI、SQLAlchemy 2、Alembic、PostgreSQL 16（SQLite 仅用于快速本地测试）。

## 一、接口契约

统一响应外壳：

```json
{ "code": 0, "message": "ok", "data": {} }
```

最新快照：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "snapshot_date": "2026-11-27",
    "total_member_companies": 107,
    "items": [
      { "industry_code": "C35", "industry_name": "装备制造", "member_company_count": 48, "share_bp": 4486, "is_merged": false },
      { "industry_code": "I65", "industry_name": "软件与信息服务", "member_company_count": 30, "share_bp": 2804, "is_merged": false },
      { "industry_code": "OTHER", "industry_name": "其他", "member_company_count": 9, "share_bp": 841, "is_merged": true }
    ],
    "methodology": "统计对象为在籍会员企业；每日更新；少于 5 家的方向合并为其他。"
  }
}
```

历史（`data` 是月份点数组，按月份升序）：

```json
{
  "code": 0,
  "message": "ok",
  "data": [
    { "month": "2026-10", "items": [ { "industry_code": "C35", "industry_name": "装备制造", "member_company_count": 44, "share_bp": 4489, "is_merged": false } ] },
    { "month": "2026-11", "items": [ { "industry_code": "C35", "industry_name": "装备制造", "member_company_count": 48, "share_bp": 4486, "is_merged": false } ] }
  ]
}
```

约束与错误：

| 场景 | 状态码 | `code` |
| --- | --- | --- |
| 正常 | 200 | 0 |
| `months` 不在 1–24、非整数 | 422 | 422 |
| 携带企业维度参数（`company_id`、`company_name`、`enterprise_id`、`member_id`、`org_id`、`credit_code` 等，大小写不敏感） | 422 | 422 |
| 携带其它未声明参数（如 `page_size`、`foo`） | 200 | 0 |
| 写方法（POST/PUT/PATCH/DELETE） | 405 | 405 |
| 未配置数据库连接 | 503 | 503 |

## 二、口径与实现要点

1. **合并口径在写入时物化。** 入库前把少于 5 家的方向并入 `OTHER`（`is_merged = true`），库里不保留这些小方向的原始行，因此读接口无论怎么拼参数都取不到它们。合并函数在 `app/services/merging.py`，阈值 `MERGE_THRESHOLD = 5`。
2. **`share_bp` 是万分比整数。** 用最大余数法分配，分母恒为明细合计（即快照企业总数），合计恰好 10000（普通四舍五入会漂 9998–10002）。详见 `apportion_share_bp`。
3. **`total_member_companies` 是合并前的总量**，与 `items` 之和相等，只增不减。
4. **历史按月取整月最后一份已发布快照。** 以最新已发布快照所在月为锚点往前推 `months` 个自然月；同一个月有多份时取 `snapshot_date` 最大的一份，再按 `created_at`、`id` 定序；没有快照的月份不造点，所以返回点数可能少于 `months`。
5. **软删除。** 所有业务表带 `deleted_at`，读路径统一过滤 `deleted_at IS NULL`。
6. **企业维度下钻显式拒绝。** `app/api/site.py` 的 `COMPANY_DIMENSION_PARAMS` 列出企业标识/名称类参数，命中即 422 并在 `message` 里点名，避免"忽略参数但照常返回"被误读为下钻生效；其余未知参数忽略。

## 三、本地运行

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt      # Windows；其它平台用 .venv/bin/pip

export DATABASE_URL="postgresql+psycopg://USER:PASSWORD@DB_HOST:5432/member_space"
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python scripts/seed_demo.py          # 可选：灌 13 个月虚构演示数据
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

OpenAPI：`/openapi.json` 与 `/docs`（应用启动后由 FastAPI 生成）。仓库内另存一份 `docs/openapi.json`，由 `.venv` 内锁定的 `fastapi==0.124.4`、`pydantic==2.14.4` 通过 `.venv/Scripts/python scripts/dump_openapi.py` 生成，测试会核对路径、查询参数边界、响应封装与各响应模型字段。框架自动生成的 `ValidationError`/`HTTPValidationError` 结构会随 FastAPI、pydantic 次要版本增删 `input`、`ctx` 字段，不属于本项目契约，不参与逐字比对。

配置只来自环境变量：`DATABASE_URL`（必填）、`SQL_ECHO`（可选，`1/true/yes/on` 打 SQL）。`.env.example` 只给键名与形态，不含任何真实凭据。

## 四、测试与证据

```bash
.venv/Scripts/python -m pytest -q                 # 默认 SQLite 内存库，秒级；版本按 requirements.txt 锁定
export TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@DB_HOST:5432/member_space_test"
.venv/Scripts/python -m pytest -q                 # 同一套用例跑真实 PostgreSQL 16
.venv/Scripts/python scripts/run_all_checks.py    # 迁移核对 + pytest + AC 证据 + HTTP 冒烟 + 清单
```

`scripts/run_all_checks.py` 把每一步的原始输出写进 `docs/checks/`：

| 文件 | 内容 |
| --- | --- |
| `openapi.log` | 生成 `docs/openapi.json` 的路径数、schema 数、字节数 |
| `alembic.log` | 在真实库上 `upgrade head`、表/列/索引/约束对比、`alembic check` 的差异检测 |
| `pytest.log` | 全量用例结果 |
| `ac-evidence.log` | 逐条验收项：期望值、实测值、PASS/FAIL |
| `http-smoke.log` | 两个接口的真实请求状态码与响应体摘要 |
| `manifest.sha256` | 仓库内每个文件的 sha256 与字节数 |
| `manifest-summary.log` | 文件数、总字节数、清单自身摘要 |

## 五、目录

```
app/
  api/site.py              两个只读路由（企业维度参数 422，其余未知参数忽略）
  services/merging.py      合并口径、万分比分配
  services/snapshot_writer.py  快照写入口（合并物化）
  services/industry_stats.py   最新快照、历史窗口
  models.py                industry_snapshot / industry_snapshot_item
  schemas.py               响应模型
  errors.py                统一响应与错误
  config.py, db.py         环境变量配置与引擎
alembic/versions/0001_industry_stats.py
tests/                     134 个用例，含 AC1/AC2/AC3 专项与纯函数用例
scripts/                   迁移核对、种子、AC 证据、冒烟、清单
docs/                      openapi.json 与 checks/ 证据日志
```
