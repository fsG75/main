# CLAUDE.md

## 项目简介
在线文章词频分析工具 — Python Streamlit 应用，支持中英文文本的词频统计、N-gram 分析、TF-IDF、可读性评分和多种可视化图表。

## 技术栈
- Python 3.10+
- Streamlit 1.30+
- jieba（中文分词）
- pyecharts（数据可视化）
- BeautifulSoup4 + lxml（网页文本提取）
- pandas（数据处理）

## 项目结构
```
e:\python\app\
├── app.py                  # UI 编排入口（~400 行）
├── config.py               # 常量、ChartType/NgramMode 枚举、停用词表
├── fetcher.py              # URL 文本抓取与 HTML 解析
├── analyzer.py             # 分词、N-gram、TF-IDF、可读性分析
├── charts.py               # pyecharts 图表构建（7 种图表）
├── cache.py                # JSON 文件缓存 CRUD（含 TTL）
├── storage.py              # 历史记录、模板、停用词持久化
├── .streamlit/
│   └── config.toml         # Streamlit 主题与服务器配置
├── templates.json          # 预设平台模板
├── cache/                  # 缓存文件目录（自动创建）
└── requirements.txt        # Python 依赖清单
```

## 常用命令
- 运行应用：`streamlit run app.py`
- 安装依赖：`pip install -r requirements.txt`

## 功能特性
- **文本抓取**：智能 HTML 内容提取（lxml 解析器 + 候选元素评分）
- **分词分析**：jieba 中文分词 / 英文正则分词，支持 N-gram (unigram/bigram/trigram)
- **停用词管理**：内置扩展停用词表（CN 284 词 / EN 111 词）+ 用户自定义停用词导入
- **词频统计**：可配置前 N 词、最低词频阈值、最小词长
- **可视化**：7 种图表（词云、柱状图、饼图、折线图、散点图、漏斗图、树图）+ 图片导出
- **批量分析**：多 URL 并行处理，TF-IDF 计算，文章相似度矩阵，共享词分析
- **深度分析**：TTR 词符比、Hapax Legomena、Flesch-Kincaid 可读性、词性标注
- **数据导出**：CSV/JSON 下载，图表工具箱保存为图片
- **缓存系统**：基于 URL 哈希的 JSON 缓存，7 天 TTL 自动清理
- **历史记录**：最近 10 条分析记录，支持一键重新分析
- **预设模板**：知乎、CSDN、掘金、Medium 等 8 个平台适配

## 模块依赖方向
```
config  →  fetcher / analyzer / charts / cache / storage
fetcher →  (requests, bs4, lxml)
analyzer → config
charts  →  config (ChartType enum)
cache   →  config (CACHE_DIR)
storage →  config (paths)
app     →  all modules above + streamlit
```

## 注意事项
- 入口文件是 app.py，所有 Streamlit UI 逻辑集中在此
- 不直接修改 app.py 中的数据处理逻辑，应在对应模块中修改
- lxml 若安装失败会自动回退到 html.parser
- 缓存目录和 JSON 文件会自动创建
- 自定义停用词保存在 custom_stopwords.json
