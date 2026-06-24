# charts.py — pyecharts 图表构建函数
from typing import Callable

# ⚠️ 必须在导入 pyecharts.charts 之前设置 CDN（占位用，实际会被内联覆盖）
from pyecharts.globals import CurrentConfig
CurrentConfig.ONLINE_HOST = "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/"

from pyecharts.charts import Bar, Funnel, Line, Pie, Scatter, TreeMap, WordCloud
from pyecharts import options as opts

from config import ChartType

# — 本地 JS 文件缓存（内联到 HTML，彻底摆脱外网 CDN） —
import os
_JS_CACHE: dict[str, str] = {}
_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static", "assets", "v6")


def _get_bg_color() -> str:
    """获取 Streamlit 主题背景色，支持暗黑模式"""
    try:
        import streamlit as st
        theme_base = st.get_option("theme.base")
        if theme_base == "dark":
            return "#1E1E1E"
    except Exception:
        pass
    return "white"


def _fix_embed_width(html: str) -> str:
    """将 render_embed 的固定宽度替换为 100% 自适应"""
    return html.replace(
        'style="width:900px;', 'style="width:100%;'
    ).replace(
        'style="width:900px"', 'style="width:100%"'
    )


def _load_js(filename: str) -> str:
    """读取本地 JS 文件内容"""
    if filename in _JS_CACHE:
        return _JS_CACHE[filename]
    path = os.path.join(_STATIC_DIR, filename)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        _JS_CACHE[filename] = content
        return content
    return ""


def inline_echarts_js(html: str) -> str:
    """将 CDN 外链 <script src=...> 替换为内联 JS，彻底解决国内网络问题"""
    import re

    for filename in ["echarts.min.js", "echarts-wordcloud.min.js"]:
        js_content = _load_js(filename)
        if not js_content:
            continue
        # 匹配 <script ... src="任何包含该文件名的URL"></script>
        pattern = re.compile(
            r'<script[^>]*src="[^"]*' + re.escape(filename) + r'"[^>]*></script>',
            re.IGNORECASE,
        )
        # 用 lambda 避免 re.sub 将 JS 内容中的 \d \s 等误解析为反向引用
        html = pattern.sub(lambda m: f"<script>{js_content}</script>", html)
    return html


def build_wordcloud(pairs: list[tuple[str, int]], title: str = "词云") -> WordCloud:
    wc = WordCloud(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    data = [(w, f) for w, f in pairs]
    wc.add("", data, word_size_range=[20, 100])
    wc.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return wc


def build_bar(pairs: list[tuple[str, int]], title: str = "柱状图") -> Bar:
    c = Bar(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    words = [t for t, _ in pairs]
    freqs = [f for _, f in pairs]
    c.add_xaxis(words)
    c.add_yaxis("频次", freqs)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=30)),
        datazoom_opts=[opts.DataZoomOpts(), opts.DataZoomOpts(type_="inside")],
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return c


def build_pie(pairs: list[tuple[str, int]], title: str = "饼图") -> Pie:
    c = Pie(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    data = [(t, f) for t, f in pairs]
    c.add("", data)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    c.set_series_opts(label_opts=opts.LabelOpts(formatter="{b}: {c}"))
    return c


def build_line(pairs: list[tuple[str, int]], title: str = "折线图") -> Line:
    c = Line(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    words = [t for t, _ in pairs]
    freqs = [f for _, f in pairs]
    c.add_xaxis(words)
    c.add_yaxis("频次", freqs, is_smooth=True)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=30)),
        yaxis_opts=opts.AxisOpts(type_="value"),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return c


def build_scatter(pairs: list[tuple[str, int]], title: str = "散点图") -> Scatter:
    c = Scatter(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    indices = list(range(len(pairs)))
    freqs = [f for _, f in pairs]
    c.add_xaxis(indices)
    c.add_yaxis("频次", freqs)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        xaxis_opts=opts.AxisOpts(name="词语排名"),
        yaxis_opts=opts.AxisOpts(name="频次"),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return c


def build_funnel(pairs: list[tuple[str, int]], title: str = "漏斗图") -> Funnel:
    c = Funnel(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    data = [(t, int(f)) for t, f in pairs]
    c.add("", data)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return c


def build_treemap(pairs: list[tuple[str, int]], title: str = "树图") -> TreeMap:
    data = [{"name": t, "value": int(f)} for t, f in pairs]
    c = TreeMap(init_opts=opts.InitOpts(
        width="100%", height="450px", bg_color=_get_bg_color(),
    ))
    c.add("", data)
    c.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        toolbox_opts=opts.ToolboxOpts(is_show=True, feature={"saveAsImage": {}}),
    )
    return c


# —— 调度字典 ——
def get_chart_builder(chart_type: ChartType) -> Callable:
    """根据类型返回图表构建函数"""
    return CHART_BUILDERS[chart_type]


CHART_BUILDERS: dict[ChartType, Callable] = {
    ChartType.WORD_CLOUD: build_wordcloud,
    ChartType.BAR: build_bar,
    ChartType.PIE: build_pie,
    ChartType.LINE: build_line,
    ChartType.SCATTER: build_scatter,
    ChartType.FUNNEL: build_funnel,
    ChartType.TREE_MAP: build_treemap,
}
