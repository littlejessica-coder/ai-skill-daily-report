# CLAUDE.md — AI Skill Daily Report Project

## 项目概述

本项目是一个自动化数据管道，每日抓取 6 个 AI Agent Skill 聚合平台的数据，
计算关键指标，生成可视化日报。

目标平台：
- ClawHub: https://clawhub.ai
- SkillsMP: https://skillsmp.com
- LobeHub Skills: https://lobehub.com/skills
- agentskill.sh: https://agentskill.sh
- skills.sh: https://skills.sh
- AI Skill Market: https://aiskill.market

---

## 项目结构

```
skill-daily-report/
├── CLAUDE.md                  # 本文件
├── .env                       # 环境变量（不提交 git）
├── .env.example               # 环境变量模板
├── requirements.txt           # Python 依赖
├── docker-compose.yml         # 本地开发环境
│
├── scrapers/                  # 爬虫模块（每平台一个文件）
│   ├── base.py                # 基类：统一接口、重试、限速
│   ├── clawhub.py
│   ├── skillsmp.py
│   ├── lobehub.py
│   ├── agentskill.py
│   ├── skills_sh.py
│   └── aiskill_market.py
│
├── db/                        # 数据库层
│   ├── models.py              # SQLAlchemy 模型定义
│   ├── migrations/            # Alembic 迁移文件
│   └── queries.py             # 常用查询函数
│
├── pipeline/                  # 数据处理层
│   ├── dedup.py               # 跨平台去重逻辑
│   ├── normalize.py           # 字段标准化
│   ├── metrics.py             # 指标计算（新增数、热度、趋势）
│   └── scheduler.py           # cron 调度入口
│
├── report/                    # 报告生成层
│   ├── generator.py           # 日报数据聚合
│   └── templates/             # HTML 模板（Jinja2）
│       └── daily.html
│
├── frontend/                  # 可视化前端
│   ├── index.html             # 日报主页
│   ├── skill_detail.html      # 单个 skill 详情页
│   └── assets/
│       ├── charts.js          # ECharts 图表逻辑
│       └── style.css
│
└── tests/
    ├── test_scrapers.py
    ├── test_dedup.py
    └── test_metrics.py
```

---

## 数据库设计

使用 **PostgreSQL**（生产）或 **SQLite**（本地开发）。

### 核心表结构

```sql
-- 平台表
platforms (
  id, name, url, is_active, scrape_interval_hours
)

-- Skill 主表（去重后的唯一 skill）
skills (
  id UUID PRIMARY KEY,
  canonical_name TEXT,        -- 标准化后的名称
  fingerprint TEXT UNIQUE,    -- 用于去重的指纹（基于 github_url 或名称 hash）
  github_url TEXT,
  author TEXT,
  category TEXT,
  description TEXT,
  first_seen_at TIMESTAMP,
  created_at TIMESTAMP
)

-- Skill 在各平台的上架记录
skill_platform_listings (
  id, skill_id UUID FK, platform_id INT FK,
  platform_skill_id TEXT,     -- 平台内部 ID
  platform_name TEXT,         -- 平台上显示的名称（可能与 canonical 不同）
  listed_at TIMESTAMP,        -- 在该平台首次发现时间
  is_active BOOL
)

-- 每日统计快照
daily_stats (
  id, skill_id UUID FK, platform_id INT FK,
  stat_date DATE,
  downloads INT,
  installs INT,
  stars INT,
  rank INT,                   -- 当日在该平台的排名
  raw_score FLOAT,            -- 平台原始热度分
  normalized_score FLOAT,     -- 标准化后（0-100）便于跨平台比较
  UNIQUE(skill_id, platform_id, stat_date)
)

-- 每日汇总（报告用）
daily_summary (
  id, summary_date DATE UNIQUE,
  total_new_skills INT,       -- 所有平台当日新增总和
  platform_breakdown JSONB,   -- 各平台新增数量 {"clawhub": 12, ...}
  top50_skills JSONB,         -- 当日热度前50
  category_growth JSONB,      -- 分类增长 {"coding": 15, ...}
  cross_platform_dup_rate FLOAT
)
```

---

## 爬虫规范

### 每个爬虫必须实现的接口（继承 BaseScraper）

```python
class BaseScraper:
    def fetch_all_skills(self) -> list[RawSkill]
        """全量抓取，返回标准化的 RawSkill 列表"""

    def fetch_skill_detail(self, skill_id: str) -> RawSkillDetail
        """抓取单个 skill 的详情（下载数、安装数等）"""

    def fetch_trending(self) -> list[RawSkill]
        """抓取当前热门/排行榜列表"""
```

### RawSkill 标准字段

```python
@dataclass
class RawSkill:
    platform: str
    platform_skill_id: str
    name: str
    author: str
    category: str
    description: str
    github_url: str | None
    downloads: int | None       # 若平台不提供则为 None，不要填 0
    installs: int | None
    stars: int | None
    listed_at: datetime | None
    raw_data: dict              # 保留原始响应，便于 debug
```

### 限速规则（必须遵守）

- 每个请求之间最少间隔 **2 秒**
- 每个平台单次运行最多并发 **1 个请求**（串行）
- 遇到 429 / 503 时，指数退避：等待 30s → 60s → 120s，最多重试 3 次
- 每个平台的完整抓取窗口不超过 **30 分钟**
- 6 个平台错开运行，总运行时间控制在 **3 小时内**

### User-Agent 设置

```python
headers = {
    "User-Agent": "SkillReportBot/1.0 (daily aggregator; contact: your@email.com)"
}
```

---

## 去重策略（dedup.py）

三层去重，优先级从高到低：

1. **GitHub URL 精确匹配**（最可靠）
   - 提取仓库 owner/repo，忽略 branch 和路径差异
   
2. **名称精确匹配**（标准化后）
   - lowercase + 去除连字符/下划线差异
   - 例：`my-skill` == `my_skill` == `MySkill`

3. **描述语义相似度**（可选，成本高）
   - 仅在前两层都未命中时启用
   - 使用本地模型（sentence-transformers），阈值 0.92

去重后生成 `fingerprint`：优先用 `github:{owner}/{repo}`，否则用 `name:{normalized_name}`。

---

## 指标计算规则

### 热度标准化分（normalized_score）

各平台口径不同，统一映射到 0-100：

```
normalized_score = min(100, log10(raw_metric + 1) / log10(max_metric + 1) * 100)
```

跨平台综合热度 = 各平台 normalized_score 的加权平均，权重：
- ClawHub: 0.25（元数据最丰富）
- skills.sh: 0.25（有排行榜，数据可信）
- LobeHub: 0.20
- SkillsMP: 0.15
- agentskill.sh: 0.10
- AI Skill Market: 0.05（精选库，数量少）

### 新增 skill 计算

```
新增 = 今日全量抓取的 skill_id 集合  -  昨日全量抓取的 skill_id 集合
```

第一次运行的数据仅作为基线，**不计入新增数**，在日报中标注"基线日"。

---

## 日报内容规范

每日日报包含以下 5 个模块：

| # | 模块 | 数据来源 | 图表类型 |
|---|------|---------|---------|
| 1 | 各平台今日新增 skill 数量 | daily_summary.platform_breakdown | 柱状图 |
| 2 | 跨平台热度前 50 skill | daily_stats + normalized_score | 横向条形图，可点击查看详情 |
| 3 | Skill 分类增长分布 | skills.category + 环比 | 树形图 / 热力图 |
| 4 | 跨平台重复率 | skill_platform_listings | 桑基图 |
| 5 | 活跃作者 Top 10 增长趋势 | 按 author 聚合 | 折线图 |

---

## 环境变量（.env.example）

```
DATABASE_URL=postgresql://user:pass@localhost:5432/skillreport
# 或本地开发用：
DATABASE_URL=sqlite:///./skillreport.db

SCRAPE_INTERVAL_HOURS=24
SCRAPE_START_HOUR=2        # 每天凌晨2点开始
REQUEST_DELAY_SECONDS=2
MAX_RETRIES=3

# 可选：日报推送
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
REPORT_OUTPUT_DIR=./reports
```

---

## 开发顺序（推荐）

```
Phase 1 — 数据管道 MVP（第1-2周）
  ✅ 数据库 schema + Alembic 迁移
  ✅ BaseScraper 基类
  ✅ ClawHub 爬虫（数据最规范）
  ✅ skills.sh 爬虫（有公开排行榜）
  ✅ 去重模块（前两层）
  ✅ 基础日报生成（指标1 + 指标2）

Phase 2 — 扩展平台 + 完善指标（第3-4周）
  ⬜ 剩余4个平台爬虫
  ⬜ 指标3：分类增长分布
  ⬜ 指标4：跨平台重复率
  ⬜ 指标5：作者增长趋势

Phase 3 — 前端可视化（第5周）
  ⬜ ECharts 日报页面
  ⬜ 单个 skill 详情页
  ⬜ 历史趋势查询

Phase 4 — 自动化 + 部署（第6周）
  ⬜ cron 调度
  ⬜ Docker 部署
  ⬜ 可选：Telegram 推送
```

---

## 代码规范

- Python 3.11+，使用 `httpx`（异步）+ `BeautifulSoup4` + `SQLAlchemy 2.0`
- 所有爬虫函数必须有 **日志记录**（logger.info/warning/error）
- 数据库操作使用 **事务**，抓取失败不写入
- 每个爬虫模块有对应的单元测试，mock 网络请求
- 提交前运行 `ruff check .` + `pytest tests/`

---

## 注意事项

1. **法律合规**：首次运行前检查各平台 ToS，确认允许爬取
2. **数据归属**：日报中标注数据来源平台
3. **第一天是基线**：不生成新增数，日报标注"数据初始化日"
4. **缺失字段用 None**：不要用 0 填充不存在的数据，会影响排名计算
5. **保留原始数据**：`raw_data` 字段存原始 JSON，便于后续重新解析
