# storage.py — 历史记录、模板、停用词持久化
import json
import os
from datetime import datetime
from typing import Optional

from config import HISTORY_FILE, TEMPLATES_FILE


# === 历史记录 ===

def load_history() -> list[dict]:
    """加载历史记录"""
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_history(history: list[dict]):
    """保存历史记录"""
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def add_to_history(url: str, total_words: int, unique_words: int, top_words: list[tuple[str, int]]):
    """添加分析记录到历史"""
    history = load_history()
    record = {
        "url": url,
        "total_words": total_words,
        "unique_words": unique_words,
        "top_5_words": [(w, c) for w, c in top_words[:5]],
        "analyzed_at": datetime.now().isoformat(),
    }
    history.insert(0, record)
    history = history[:10]
    save_history(history)


def clear_history():
    """清除历史记录"""
    if os.path.exists(HISTORY_FILE):
        try:
            os.remove(HISTORY_FILE)
        except OSError:
            pass


# === 模板 ===

def load_templates() -> list[dict]:
    """加载预设模板"""
    if not os.path.exists(TEMPLATES_FILE):
        return []
    try:
        with open(TEMPLATES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("templates", [])
    except (json.JSONDecodeError, OSError):
        return []


# === 自定义停用词 ===

_STOPWORDS_FILE = os.path.join(os.path.dirname(__file__), "custom_stopwords.json")


def load_custom_stopwords() -> set[str]:
    """加载自定义停用词"""
    if not os.path.exists(_STOPWORDS_FILE):
        return set()
    try:
        with open(_STOPWORDS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(data.get("stopwords", []))
    except (json.JSONDecodeError, OSError):
        return set()


def save_custom_stopwords(stopwords: set[str]):
    """保存自定义停用词"""
    try:
        with open(_STOPWORDS_FILE, "w", encoding="utf-8") as f:
            json.dump({"stopwords": sorted(list(stopwords))}, f, ensure_ascii=False, indent=2)
    except OSError:
        pass
