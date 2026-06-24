# app.py — Streamlit UI 编排入口
import io
import json
from collections import Counter
from typing import Optional

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from config import ChartType, NgramMode
from fetcher import fetch_text, FetchResult
from analyzer import (
    tokenize,
    analyze_frequencies,
    compute_readability,
    compute_tfidf,
    top_tfidf,
    jaccard_similarity,
    shared_words,
    pos_tag,
    pos_distribution,
    update_custom_stopwords,
)
from charts import get_chart_builder, CHART_BUILDERS, build_bar, _get_bg_color, _fix_embed_width, inline_echarts_js
from cache import get_cache_key, load_from_cache, save_to_cache, clear_cache, get_cache_size
from storage import (
    load_history,
    add_to_history,
    clear_history,
    load_templates,
    load_custom_stopwords,
    save_custom_stopwords,
)

# ===================== 页面配置 =====================
st.set_page_config(
    page_title="在线文章词频分析",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ===================== Session State 初始化 =====================
DEFAULTS = {
    "analysis_done": False,
    "filtered": [],
    "top_pairs": [],
    "counter": Counter(),
    "text": "",
    "words": [],
    "result": None,
    "batch_results": [],
    "last_chart_type": None,
    "_theme_bg": "white",
    "url": None,
    "cache_hits": 0,
    "instructions_collapsed": False,
}
for key, val in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = val

# 加载自定义停用词
if "custom_stopwords" not in st.session_state:
    st.session_state.custom_stopwords = load_custom_stopwords()
    update_custom_stopwords(st.session_state.custom_stopwords)


# ===================== 共享 UI 函数 =====================

def _url_domain(url: str) -> str:
    """从 URL 提取域名作为短标签"""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.netloc or url[:30]
    except Exception:
        return url[:30]


def display_metrics(counter: Counter, filtered: list):
    """显示4列统计指标"""
    col1, col2, col3, col4 = st.columns(4)
    total = sum(counter.values()) if counter else 0
    with col1:
        st.metric("📖 总词数", total)
    with col2:
        st.metric("🔍 唯一词数", len(counter) if counter else 0)
    with col3:
        st.metric("🔝 最高频词", filtered[0][0] if filtered else "N/A")
    with col4:
        st.metric("🔢 最高频率", filtered[0][1] if filtered else 0)


def display_dataframe_table(data: list[tuple], key_prefix: str = "", page_size: int = 30):
    """使用 st.dataframe 显示可交互的词频表格（带分页）"""
    total = len(data)
    if total == 0:
        st.write("没有符合条件的数据")
        return

    # 分页控件
    total_pages = max(1, (total + page_size - 1) // page_size)
    if total_pages > 1:
        c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
        with c2:
            current_page = st.number_input(
                "页码", min_value=1, max_value=total_pages, value=1,
                key=f"{key_prefix}_page_num",
            )
        with c3:
            st.caption(f"共 {total} 条记录，第 {(current_page - 1) * page_size + 1}-{min(current_page * page_size, total)} 条")
    else:
        current_page = 1

    start = (current_page - 1) * page_size
    end = min(start + page_size, total)
    page_data = data[start:end]

    df = pd.DataFrame(page_data, columns=["词语", "频次"])
    df.index = range(start + 1, start + len(page_data) + 1)
    df.index.name = "排名"

    # 计算频率百分比用于进度条
    if total > 0:
        max_freq = max(f for _, f in data) if data else 1
        df["占比"] = (df["频次"] / sum(f for _, f in data) * 100).round(2)
        df["相对强度"] = (df["频次"] / max_freq * 100).round(1)

    st.dataframe(
        df,
        use_container_width=True,
        column_config={
            "排名": st.column_config.NumberColumn("排名", width="small"),
            "词语": st.column_config.TextColumn("词语", width="medium"),
            "频次": st.column_config.NumberColumn("频次", width="small"),
            "占比": st.column_config.ProgressColumn(
                "占比(%)", width="medium", format="%.2f%%", min_value=0, max_value=100,
            ),
            "相对强度": st.column_config.NumberColumn("相对强度(%)", width="small"),
        },
        hide_index=True,
        height=min(600, 35 * len(page_data) + 40),
    )


def render_chart(chart_type: ChartType, top_pairs: list, title_prefix: str = ""):
    """统一图表渲染"""
    if not top_pairs:
        st.warning("没有足够的数据来绘制图表")
        return

    chart_pairs = top_pairs
    title_suffix = f"（Top {len(chart_pairs)}）"

    if chart_type == ChartType.PIE:
        chart_pairs = top_pairs[:10]
        title_suffix = f"（Top {len(chart_pairs)}）"

    try:
        builder = get_chart_builder(chart_type)
        chart_title = f"{title_prefix}{chart_type.value}{title_suffix}"
        chart = builder(chart_pairs, title=chart_title)
        html = inline_echarts_js(_fix_embed_width(chart.render_embed()))
        components.html(html, height=520, scrolling=True)
    except Exception as e:
        st.error(f"图表渲染失败: {e}")


def process_url(url: str, top_n: int, min_freq: int, ngram_mode: NgramMode, min_word_len: int) -> Optional[dict]:
    """处理单个 URL：抓取 + 分词 + 统计（统一管道）"""
    cache_key = get_cache_key(url)
    cached = load_from_cache(cache_key)

    if cached:
        st.session_state.cache_hits += 1
        text = cached.get("text", "")
        words = cached.get("words", [])
    else:
        result: FetchResult = fetch_text(url)
        if not result.success:
            st.error(f"❌ {result.error}")
            return None
        text = result.text
        words = tokenize(text, min_word_len=min_word_len, ngram_mode=ngram_mode)
        # 缓存原始文本和分词结果（不含过滤参数）
        save_to_cache(cache_key, {"text": text, "words": words})

    if not words:
        st.warning("⚠️ 未能分词出任何词汇（可能内容太短或分词规则过滤过多）")
        return None

    counter, filtered, top_pairs = analyze_frequencies(words, min_freq=min_freq, top_n=top_n)
    add_to_history(url, sum(counter.values()), len(counter), filtered[:5])

    return {
        "url": url,
        "text": text,
        "words": words,
        "counter": counter,
        "filtered": filtered,
        "top_pairs": top_pairs,
        "from_cache": bool(cached),
    }


def show_analysis_result(result: dict, chart_type: ChartType, key_prefix: str = ""):
    """显示单个分析结果（指标 + 表格 + 图表 + 可读性）"""
    counter = result["counter"]
    filtered = result["filtered"]
    top_pairs = result["top_pairs"]
    text = result["text"]
    words = result["words"]

    if result.get("from_cache"):
        st.caption("ℹ️ 从缓存加载")

    # 指标
    display_metrics(counter, filtered)

    # Tab 切换视图
    tab1, tab2, tab3, tab4 = st.tabs(["📊 词频排名", "📈 可视化图表", "📄 原始文本", "📐 文本分析"])

    with tab1:
        display_dataframe_table(filtered, key_prefix=f"{key_prefix}_freq")

        # CSV/JSON 导出
        if filtered:
            c1, c2 = st.columns(2)
            with c1:
                csv_data = pd.DataFrame(filtered, columns=["词语", "频次"]).to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    "📥 导出 CSV",
                    data=csv_data,
                    file_name=f"词频分析_{_url_domain(result['url'])}_{len(filtered)}词.csv",
                    mime="text/csv",
                    key=f"{key_prefix}_csv",
                )
            with c2:
                export_json = {
                    "url": result["url"],
                    "total_unique_words": len(counter),
                    "total_words": sum(counter.values()),
                    "top_words": filtered[:100],
                }
                st.download_button(
                    "📥 导出 JSON",
                    data=json.dumps(export_json, ensure_ascii=False, indent=2).encode("utf-8"),
                    file_name=f"词频分析_{_url_domain(result['url'])}_{len(filtered)}词.json",
                    mime="application/json",
                    key=f"{key_prefix}_json",
                )

    with tab2:
        render_chart(chart_type, top_pairs)

    with tab3:
        if text:
            display_len = min(len(text), 5000)
            st.text_area(
                "抓取到的文本",
                value=text[:display_len] + ("..." if len(text) > display_len else ""),
                height=300,
                label_visibility="collapsed",
                key=f"{key_prefix}_raw_text",
            )
            st.caption(f"文本总长度: {len(text)} 字符")
        else:
            st.info("无文本可显示")

    with tab4:
        show_text_analysis(text, words)


def show_text_analysis(text: str, words: list):
    """显示文本可读性和词汇丰富度指标"""
    if not text or not words:
        st.info("无足够的文本数据进行深度分析")
        return

    readability = compute_readability(text, words)

    # 基本指标
    st.subheader("📐 文本指标")
    basic_keys = ["总词数", "唯一词数", "句子数", "中文字数", "平均句长(字)", "平均词长(字)", "最长词(字)"]
    basic = {k: v for k, v in readability.items() if k in basic_keys}
    if basic:
        cols = st.columns(len(basic))
        for col, (key, val) in zip(cols, basic.items()):
            col.metric(key, val)

    # 高级指标
    st.subheader("📈 词汇丰富度")
    richness_keys = ["TTR (词符比)", "Hapax Legomena", "Hapax 比例"]
    richness = {k: v for k, v in readability.items() if k in richness_keys}
    if richness:
        cols = st.columns(len(richness))
        for col, (key, val) in zip(cols, richness.items()):
            col.metric(key, val)

    # 英文可读性
    en_keys = ["Flesch Reading Ease", "Flesch-Kincaid Grade"]
    en_data = {k: v for k, v in readability.items() if k in en_keys}
    if en_data:
        st.subheader("🔤 英文可读性")
        cols = st.columns(len(en_data))
        for col, (key, val) in zip(cols, en_data.items()):
            col.metric(key, val)


# ===================== 侧边栏 =====================

def render_sidebar() -> tuple:
    """渲染侧边栏并返回用户输入参数"""
    with st.sidebar:
        st.header("⚙️ 分析配置")

        # ---- 模板选择 ----
        templates = load_templates()
        selected_template = None
        if templates:
            template_names = [t["name"] for t in templates]
            selected_name = st.selectbox(
                "📋 预设模板",
                ["自定义"] + template_names,
                key="template_select",
            )
            if selected_name != "自定义":
                selected_template = next(
                    t for t in templates if t["name"] == selected_name
                )
                with st.expander("📝 模板详情", expanded=True):
                    st.info(selected_template.get("description", ""))
                    st.caption(f"示例: {selected_template.get('url_example', '')}")

        # ---- 批量模式 ----
        batch_mode = st.checkbox("📦 批量分析模式", value=False)

        # ---- URL 输入区域 (form 防误触发) ----
        with st.form("url_form"):
            if batch_mode:
                urls_text = st.text_area(
                    "🌐 输入 URL（每行一个）",
                    value="",
                    placeholder="https://example.com/article1\nhttps://example.com/article2",
                    height=140,
                )
            else:
                default_url = ""
                if selected_template:
                    default_url = selected_template.get("url_example", "")
                url = st.text_input(
                    "🌐 文章 URL",
                    value=default_url,
                    placeholder="https://example.com/article",
                )
                urls_text = url

            st.subheader("📊 分析参数")

            c1, c2 = st.columns(2)
            with c1:
                top_n = st.slider(
                    "📈 前 N 个词",
                    min_value=5, max_value=150,
                    value=selected_template.get("recommended_top_n", 30) if selected_template else 30,
                )
            with c2:
                min_freq = st.slider(
                    "📉 最低词频",
                    min_value=1, max_value=50,
                    value=selected_template.get("recommended_min_freq", 2) if selected_template else 2,
                )

            min_word_len = st.slider(
                "🔤 最小词长（中文）",
                min_value=1, max_value=5, value=2,
                help="过滤短于该长度的词（仅在 unigram 模式下生效）。设为 1 可保留单字词",
            )

            submitted = st.form_submit_button("🚀 抓取并分析", type="primary", use_container_width=True)

        # ---- N-gram 和图表设置（折叠在高级选项中） ----
        with st.expander("🔧 高级选项", expanded=False):
            ngram_mode_str = st.selectbox(
                "🔗 N-gram 模式",
                ["unigram", "bigram", "trigram"],
                index=0,
            )
            ngram_mode = NgramMode(ngram_mode_str)

            chart_type = st.selectbox(
                "📊 图表类型",
                [ct.value for ct in ChartType],
                index=0,
                key="chart_type_select",
            )
            selected_chart_type = ChartType(chart_type)

        # ---- 停用词管理 ----
        with st.expander("🛑 停用词管理", expanded=False):
            current_sw = "\n".join(sorted(st.session_state.custom_stopwords)) if st.session_state.custom_stopwords else ""
            new_sw_text = st.text_area(
                "自定义停用词（一行一个）",
                value=current_sw,
                height=120,
                placeholder="输入要过滤的词，每行一个...",
                key="stopwords_editor",
            )
            c1, c2 = st.columns(2)
            with c1:
                if st.button("💾 保存停用词", use_container_width=True):
                    sw_set = {w.strip() for w in new_sw_text.split("\n") if w.strip()}
                    st.session_state.custom_stopwords = sw_set
                    update_custom_stopwords(sw_set)
                    save_custom_stopwords(sw_set)
                    st.success(f"已保存 {len(sw_set)} 个自定义停用词")
                    st.rerun()
            with c2:
                if st.button("🔄 恢复默认", use_container_width=True):
                    st.session_state.custom_stopwords = set()
                    update_custom_stopwords(set())
                    save_custom_stopwords(set())
                    st.success("已恢复默认停用词")
                    st.rerun()

            # 文件导入
            uploaded = st.file_uploader("从文件导入停用词（.txt）", type=["txt"], key="sw_upload")
            if uploaded:
                content = uploaded.read().decode("utf-8", errors="ignore")
                imported = {w.strip() for w in content.split("\n") if w.strip()}
                st.session_state.custom_stopwords |= imported
                update_custom_stopwords(st.session_state.custom_stopwords)
                save_custom_stopwords(st.session_state.custom_stopwords)
                st.success(f"导入了 {len(imported)} 个停用词")
                st.rerun()

        # ---- 缓存与历史 ----
        st.divider()
        st.subheader("💾 数据管理")
        cache_count = get_cache_size()
        st.caption(f"缓存文件: {cache_count} | 缓存命中: {st.session_state.cache_hits}")

        c1, c2 = st.columns(2)
        with c1:
            if st.button("🗑️ 清除缓存", use_container_width=True):
                clear_cache()
                st.rerun()
        with c2:
            if st.button("📜 清空历史", use_container_width=True):
                clear_history()
                st.rerun()

        # ---- 历史记录 ----
        history = load_history()
        if history:
            with st.expander(f"📜 最近 {len(history)} 条记录", expanded=False):
                for idx, record in enumerate(history):
                    st.markdown(f"**{idx + 1}**. [{record['url'][:40]}...]({record['url']})")
                    st.caption(f"分析时间: {record['analyzed_at'][:19]}")
                    if record.get("top_5_words"):
                        top_words_str = ", ".join(
                            w for w, _ in (record["top_5_words"] if isinstance(record["top_5_words"][0], (list, tuple)) else [(x,) for x in record["top_5_words"]])
                        )
                        st.caption(f"Top 5: {top_words_str}")
                    if st.button("🔄 重新分析", key=f"history_{idx}"):
                        st.session_state.url = record["url"]
                        st.rerun()

        return (
            submitted, urls_text, batch_mode, top_n, min_freq,
            min_word_len, ngram_mode, selected_chart_type,
        )


# ===================== 主函数 =====================

def main():
    st.title("📊 在线文章词频分析")
    st.caption("支持中文 / English 文本的词频统计、N-gram、TF-IDF 和可视化分析")

    # 使用说明（可折叠）
    with st.expander("📝 使用说明", expanded=not st.session_state.instructions_collapsed):
        st.markdown("""
        1. 在左侧边栏输入要分析的文章 URL（支持多个 URL 批量分析）
        2. 设置分析参数（词数量、最低词频、N-gram 模式等）
        3. 点击 **"抓取并分析"** 按钮开始分析
        4. 查看词频统计、可视化图表、文本可读性分析
        5. 可导出结果为 CSV 或 JSON 格式
        """)
        if st.button("知道了，收起", key="dismiss_instructions"):
            st.session_state.instructions_collapsed = True
            st.rerun()

    # 渲染侧边栏
    (
        submitted, urls_text, batch_mode, top_n, min_freq,
        min_word_len, ngram_mode, chart_type,
    ) = render_sidebar()

    # 从历史记录跳转
    if st.session_state.url:
        urls_text = st.session_state.url
        batch_mode = False
        st.session_state.url = None

    # 解析 URL 列表
    urls = [u.strip() for u in urls_text.split("\n") if u.strip()] if urls_text else []

    # 空状态
    if not urls:
        st.info("👈 请在侧边栏输入文章 URL 并点击「抓取并分析」开始", icon="ℹ️")
        return

    if not submitted:
        return

    # ========= 批量分析模式 =========
    if batch_mode and len(urls) > 1:
        st.info(f"📦 批量分析模式 — 共 {len(urls)} 个 URL")
        progress_bar = st.progress(0, text="准备分析...")

        batch_results = []
        failed_urls = []

        for idx, current_url in enumerate(urls):
            progress_bar.progress(
                (idx + 1) / len(urls),
                text=f"分析中 ({idx + 1}/{len(urls)}): {_url_domain(current_url)}",
            )
            result = process_url(current_url, top_n, min_freq, ngram_mode, min_word_len)
            if result:
                batch_results.append(result)
            else:
                failed_urls.append(current_url)

        progress_bar.empty()

        # 摘要
        if batch_results:
            st.success(f"✅ 成功: {len(batch_results)}/{len(urls)} | ❌ 失败: {len(failed_urls)}")

        if failed_urls:
            with st.expander(f"❌ 失败的 URL ({len(failed_urls)})"):
                for u in failed_urls:
                    st.write(f"- {u}")

        if not batch_results:
            st.error("所有 URL 分析均失败，请检查 URL 是否正确")
            return

        # TF-IDF 对比
        if len(batch_results) >= 2:
            st.subheader("🔬 跨文章对比分析")
            docs_words = [r["words"] for r in batch_results]
            tfidf_results = compute_tfidf(docs_words)

            # 相似度矩阵
            st.markdown("**文章相似度矩阵 (Jaccard)**")
            matrix_data = []
            for i, ra in enumerate(batch_results):
                row = {"文章": f"#{i + 1} {_url_domain(ra['url'])}"}
                for j, rb in enumerate(batch_results):
                    sim = jaccard_similarity(
                        list(ra["counter"].keys()),
                        list(rb["counter"].keys()),
                    )
                    row[f"#{j + 1}"] = round(sim, 3)
                matrix_data.append(row)
            st.dataframe(pd.DataFrame(matrix_data), use_container_width=True, hide_index=True)

            # 共有词
            shared = shared_words([list(r["counter"].keys()) for r in batch_results])
            if shared:
                st.metric("📎 共同关键词数", len(shared))
                st.caption(f"在所有 {len(batch_results)} 篇文章中都出现的词: {', '.join(sorted(list(shared))[:30])}{'...' if len(shared) > 30 else ''}")

        # 各文章结果 Tab
        tabs = st.tabs([
            f"#{i + 1} {_url_domain(r['url'])}" for i, r in enumerate(batch_results)
        ])

        for idx, (tab, result) in enumerate(zip(tabs, batch_results)):
            with tab:
                st.caption(f"🔗 {result['url']}")

                # TF-IDF Top 10（多文档时显示）
                if len(batch_results) >= 2:
                    with st.expander("🔑 TF-IDF 关键词（区别于纯词频）", expanded=False):
                        docs_words = [r["words"] for r in batch_results]
                        tfidf_results = compute_tfidf(docs_words)
                        top = top_tfidf(tfidf_results[idx], n=15)
                        tfidf_df = pd.DataFrame(top, columns=["词语", "TF-IDF"])
                        st.dataframe(tfidf_df, use_container_width=True, hide_index=True)

                show_analysis_result(result, chart_type, key_prefix=f"batch_{idx}")

    # ========= 单 URL 模式 =========
    else:
        url = urls[0]
        with st.status("⏳ 正在分析...", expanded=True) as status:
            st.write("抓取页面文本...")
            result = process_url(url, top_n, min_freq, ngram_mode, min_word_len)
            if result:
                st.write("分词与统计...")
                st.write("生成报告...")
                st.session_state.analysis_done = True
                st.session_state.filtered = result["filtered"]
                st.session_state.top_pairs = result["top_pairs"]
                st.session_state.counter = result["counter"]
                st.session_state.text = result["text"]
                st.session_state.words = result["words"]
                status.update(label="✅ 分析完成!", state="complete", expanded=False)

        if not result:
            st.stop()

        if result.get("from_cache"):
            st.success(f"✅ 从缓存加载")

        show_analysis_result(result, chart_type, key_prefix="single")


if __name__ == "__main__":
    main()
