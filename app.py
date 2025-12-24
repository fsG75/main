# app.py
import re
import requests
from collections import Counter
from bs4 import BeautifulSoup
import jieba
import streamlit as st
import streamlit.components.v1 as components

from pyecharts.charts import WordCloud, Bar, Pie, Line, Scatter, Funnel, TreeMap
from pyecharts import options as opts


st.set_page_config(page_title="在线文章词频分析", layout="wide")


def fetch_text(url: str) -> str:
    """从 URL 抓取页面并提取主要文本（简单策略：提取所有 <p> 标签文本）。"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        resp = requests.get(url, timeout=10, headers=headers)
        resp.encoding = resp.apparent_encoding
    except Exception as e:
        st.error(f"请求页面失败: {e}")
        return ""

    soup = BeautifulSoup(resp.text, "html.parser")
    # 尝试提取 <article> 或大量 <p>
    texts = []
    # 优先 article
    article = soup.find("article")
    if article:
        for p in article.find_all("p"):
            texts.append(p.get_text(strip=True))
    else:
        for p in soup.find_all("p"):
            texts.append(p.get_text(strip=True))

    # 如果没有 p 标签，则提取主体文本
    if not texts:
        texts = [soup.get_text(separator=" ", strip=True)]

    return "\n".join([t for t in texts if t])


def is_cjk(text: str) -> bool:
    """简单判断文本是否包含中文字符。"""
    return bool(re.search(r"[\u4e00-\u9fff]", text))


EN_STOPWORDS = set(
    "the a an and is are was were in on of to for with as by at from that this it be or".split()
)

CN_STOPWORDS = set([
    "的", "了", "和", "是", "在", "就", "都", "而", "及", "与", "也", "很", "有",
    "我", "我们", "你", "他", "她", "它", "你们", "他们", "这个", "一个", "什么",
    "时候", "因为", "所以", "但是", "然后", "已经", "现在", "只是", "一些", "这些",
    "那些", "这样", "那样", "这里", "那里", "怎么", "为什么", "哪里", "哪个", "多少",
    "谁", "什么", "哪", "吗", "呢", "吧", "啊", "哦", "嗯", "呃", "啦", "呀", "呗",
    "的话", "如果说", "如果", "虽然", "即使", "尽管", "不但", "不仅", "而且", "或者",
    "还是", "或者", "或是", "或是说", "或者说", "也就是说", "比如说", "例如", "比如"
])


def tokenize(text: str) -> list:
    text = text.strip()
    if not text:
        return []

    if is_cjk(text):
        words = jieba.lcut(text)
        # 过滤空白
        words = [w for w in words if w.strip()]
        # 默认去掉长度为1的单字（可保留短词的用户可调整）
        words = [w for w in words if len(w) >= 2]
        words = [w for w in words if w not in CN_STOPWORDS]
        return words
    else:
        # 英文简单分词
        words = re.findall(r"\b[a-zA-Z]{2,}\b", text.lower())
        words = [w for w in words if w not in EN_STOPWORDS]
        return words


def build_wordcloud(pairs, title="词云", width="100%", height="450px"):
    w = WordCloud(init_opts=opts.InitOpts(width=width, height=height))
    data = [(w, f) for w, f in pairs]
    w.add("", data, word_size_range=[20, 100])
    w.set_global_opts(title_opts=opts.TitleOpts(title=title))
    return w


def build_bar(pairs, title="柱状图"):
    c = Bar(init_opts=opts.InitOpts(width="100%", height="450px"))
    words = [t for t, _ in pairs]
    freqs = [f for _, f in pairs]
    c.add_xaxis(words)
    c.add_yaxis("频次", freqs)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=30)),
        datazoom_opts=[opts.DataZoomOpts(), opts.DataZoomOpts(type_="inside")]
    )
    return c


def build_pie(pairs, title="饼图"):
    c = Pie(init_opts=opts.InitOpts(width="100%", height="450px"))
    data = [(t, f) for t, f in pairs]
    c.add("", data)
    c.set_global_opts(title_opts=opts.TitleOpts(title=title))
    c.set_series_opts(label_opts=opts.LabelOpts(formatter="{b}: {c}"))
    return c


def build_line(pairs, title="折线图"):
    c = Line(init_opts=opts.InitOpts(width="100%", height="450px"))
    words = [t for t, _ in pairs]
    freqs = [f for _, f in pairs]
    c.add_xaxis(words)
    c.add_yaxis("频次", freqs, is_smooth=True)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=30)),
        yaxis_opts=opts.AxisOpts(type_="value")
    )
    return c


def build_scatter(pairs, title="散点图"):
    c = Scatter(init_opts=opts.InitOpts(width="100%", height="450px"))
    words = list(range(len(pairs)))  # 使用索引作为x轴
    freqs = [f for _, f in pairs]
    c.add_xaxis(words)
    c.add_yaxis("频次", freqs)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(name="词语排名"),
        yaxis_opts=opts.AxisOpts(name="频次")
    )
    return c


def build_funnel(pairs, title="漏斗图"):
    c = Funnel(init_opts=opts.InitOpts(width="100%", height="450px"))
    data = [(t, int(f)) for t, f in pairs]
    c.add("", data)
    c.set_global_opts(title_opts=opts.TitleOpts(title=title))
    return c


def build_treemap(pairs, title="树图"):
    data = [
        {"name": t, "value": int(f)} for t, f in pairs
    ]
    c = TreeMap(init_opts=opts.InitOpts(width="100%", height="450px"))
    c.add("", data)
    c.set_global_opts(title_opts=opts.TitleOpts(title=title))
    return c


def main():
    st.title("📊 在线文章词频分析（支持中文/英文）")
    
    # 添加说明文字
    st.markdown("""
    ### 📝 使用说明
    1. 在左侧边栏输入要分析的文章URL
    2. 设置分析参数（词数量、最低词频等）
    3. 点击"抓取并分析"按钮开始分析
    4. 查看词频统计结果和可视化图表
    """)
    
    with st.sidebar:
        st.header("⚙️ 分析配置")
        url = st.text_input("🌐 文章 URL", value="", placeholder="https://example.com/article")
        
        st.subheader("📊 图表设置")
        top_n = st.slider("📈 取前 N 个词（用于图表）", min_value=5, max_value=100, value=30)
        min_freq = st.slider("📉 最低词频阈值（>=）", min_value=1, max_value=50, value=2)
        
        chart_type = st.selectbox(
            "📊 选择可视化类型",
            [
                "词云",
                "柱状图",
                "饼图",
                "折线图",
                "散点图",
                "漏斗图",
                "树图",
            ],
        )
        show_raw = st.checkbox("📄 显示抓取到的原始文本", value=False)
        run = st.button("🚀 抓取并分析", type="primary")

    if not url:
        st.info("ℹ️ 请输入一个文章 URL 并点击 '抓取并分析' 开始分析。")

    if run and url:
        with st.spinner("⏳ 正在抓取页面并进行分词分析，请稍候..."):
            text = fetch_text(url)
            if not text:
                st.error("❌ 未能抓取到文本，请检查 URL 是否正确或网络连接是否正常。")
                return

            words = tokenize(text)
            if not words:
                st.warning("⚠️ 未能分词出任何词汇（可能内容太短或分词规则过滤过多）。")
                return

            counter = Counter(words)
            # 交互式过滤低频词
            filtered = [(w, c) for w, c in counter.items() if c >= min_freq]
            filtered.sort(key=lambda x: x[1], reverse=True)
            top_pairs = filtered[:top_n]

        # 显示统计信息
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("📖 总词数", len(counter))
        with col2:
            st.metric("🔍 唯一词数", len(filtered))
        with col3:
            st.metric("🔝 最高频词", filtered[0][0] if filtered else "N/A")
        with col4:
            st.metric("🔢 最高频率", filtered[0][1] if filtered else 0)

        # 左侧显示表格（前20）
        st.subheader("🏆 词频排名（前 20）")
        top20 = filtered[:20]
        if top20:
            import pandas as pd

            df = pd.DataFrame(top20, columns=["词语", "频次"])
            df.index = range(1, len(df) + 1)
            st.table(df)
        else:
            st.write("❌ 没有符合最低频次阈值的词。")

        # 可视化
        st.subheader(f"📊 可视化：{chart_type}")
        if not top_pairs:
            st.write("❌ 没有符合当前筛选条件的词，无法绘图。")
        else:
            chart = None
            if chart_type == "词云":
                chart = build_wordcloud(top_pairs, title=f"词云图（Top {len(top_pairs)}）")
            elif chart_type == "柱状图":
                chart = build_bar(top_pairs, title=f"柱状图（Top {len(top_pairs)}）")
            elif chart_type == "饼图":
                # 饼图只显示前10个，避免过于拥挤
                chart_pairs = top_pairs[:10]
                chart = build_pie(chart_pairs, title=f"饼图（Top {len(chart_pairs)}）")
            elif chart_type == "折线图":
                chart = build_line(top_pairs, title=f"折线图（Top {len(top_pairs)}）")
            elif chart_type == "散点图":
                chart = build_scatter(top_pairs, title=f"散点图（Top {len(top_pairs)}）")
            elif chart_type == "漏斗图":
                chart = build_funnel(top_pairs, title=f"漏斗图（Top {len(top_pairs)}）")
            elif chart_type == "树图":
                chart = build_treemap(top_pairs, title=f"树图（Top {len(top_pairs)}）")
            else:
                st.write("未知图表类型")

            if chart:
                # 将 pyecharts 图表作为 HTML 嵌入
                html = chart.render_embed()
                components.html(html, height=500, scrolling=True)

        if show_raw:
            st.subheader("📄 抓取到的原始文本（前2000字符）")
            display_text = text[:2000] + ("..." if len(text) > 2000 else "")
            st.text_area("", value=display_text, height=300, label_visibility="collapsed")


if __name__ == "__main__":
    main()