# fetcher.py — URL 文本抓取与解析
import re
from dataclasses import dataclass, field
from typing import Optional

import requests
from bs4 import BeautifulSoup


@dataclass
class FetchResult:
    """结构化抓取结果"""
    text: str = ""
    title: str = ""
    author: str = ""
    publish_date: str = ""
    error: Optional[str] = None
    error_type: str = ""  # "network", "timeout", "http_error", "parse_error"

    @property
    def success(self) -> bool:
        return self.error is None and bool(self.text)


# 内容提取候选选择器（按优先级）
_CONTENT_SELECTORS = [
    "article",
    "main",
    '[role="main"]',
    ".post-content",
    ".article-content",
    ".entry-content",
    ".post-body",
    "#content",
    "#article",
    ".content",
    ".post",
    ".article",
]


def _score_element(el) -> float:
    """对候选元素评分：p 标签密度 vs 总标签数（过滤导航/侧边栏噪音）"""
    text_len = len(el.get_text(strip=True))
    if text_len == 0:
        return 0.0
    p_count = len(el.find_all("p"))
    total_tags = len(el.find_all())
    # p 密度越高越好，文本长度越大越好
    p_density = p_count / max(total_tags, 1)
    return text_len * (0.3 + 0.7 * p_density)


def is_cjk(text: str) -> bool:
    """判断文本是否包含中文字符"""
    return bool(re.search(r"[一-鿿]", text))


def fetch_text(url: str, timeout: int = 15, max_retries: int = 2) -> FetchResult:
    """从 URL 抓取页面并提取主要文本内容。

    返回值：
        FetchResult — 包含提取的文本、元数据和可能的错误信息。
    """
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/91.0.4472.124 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })

    last_error = None
    resp = None
    try:
        for attempt in range(max_retries + 1):
            try:
                resp = session.get(url, timeout=timeout)
                resp.encoding = resp.apparent_encoding

                if resp.status_code == 404:
                    return FetchResult(
                        error=f"页面不存在 (404): {url}",
                        error_type="http_error",
                    )
                if resp.status_code >= 500:
                    last_error = f"服务器错误 ({resp.status_code})"
                    if attempt < max_retries:
                        continue
                    return FetchResult(error=last_error, error_type="http_error")
                if resp.status_code != 200:
                    return FetchResult(
                        error=f"HTTP {resp.status_code}",
                        error_type="http_error",
                    )
                break  # 成功，退出重试循环

            except requests.exceptions.Timeout:
                last_error = "请求超时，请检查网络连接或 URL 是否可访问"
                if attempt < max_retries:
                    continue
                return FetchResult(error=last_error, error_type="timeout")
            except requests.exceptions.ConnectionError:
                last_error = "网络连接失败，请检查网络或 URL 是否正确"
                return FetchResult(error=last_error, error_type="network")
            except requests.exceptions.RequestException as e:
                last_error = f"请求失败: {e}"
                return FetchResult(error=last_error, error_type="network")
    finally:
        session.close()

    # 解析 HTML
    try:
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception:
        soup = BeautifulSoup(resp.text, "html.parser")

    # 提取元数据
    title = ""
    if soup.title:
        title = soup.title.get_text(strip=True)
    elif soup.find("meta", property="og:title"):
        title = soup.find("meta", property="og:title").get("content", "")

    author = ""
    author_tag = soup.find("meta", {"name": "author"}) or soup.find("meta", property="article:author")
    if author_tag:
        author = author_tag.get("content", "")

    publish_date = ""
    date_tag = (
        soup.find("meta", property="article:published_time")
        or soup.find("meta", {"name": "date"})
        or soup.find("time")
    )
    if date_tag:
        publish_date = date_tag.get("content", "") or date_tag.get("datetime", "") or date_tag.get_text(strip=True)

    # 内容提取 — 按优先级尝试选择器
    texts: list[str] = []
    best_element = None
    best_score = 0.0

    for selector in _CONTENT_SELECTORS:
        elements = soup.select(selector)
        for el in elements:
            score = _score_element(el)
            if score > best_score:
                best_score = score
                best_element = el

    if best_element and best_score > 50:
        for p in best_element.find_all("p"):
            t = p.get_text(strip=True)
            if t:
                texts.append(t)
    else:
        # 回退：所有 <p> 标签
        for p in soup.find_all("p"):
            t = p.get_text(strip=True)
            if t:
                texts.append(t)

    # 最终回退：整个页面文本
    if not texts:
        texts = [soup.get_text(separator=" ", strip=True)]

    text = "\n".join(texts)
    if not text.strip():
        return FetchResult(
            error="未能从页面提取到有效文本，可能是动态加载页面或内容被保护",
            error_type="parse_error",
        )

    return FetchResult(
        text=text,
        title=title,
        author=author,
        publish_date=publish_date,
    )
