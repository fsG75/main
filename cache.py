# cache.py — 缓存 CRUD（JSON 文件 + SQLite 兼容）
import json
import os
import hashlib
import time
from datetime import datetime
from typing import Optional

from config import CACHE_DIR, CACHE_TTL_SECONDS


# 确保缓存目录存在
def _ensure_cache_dir():
    if not os.path.exists(CACHE_DIR):
        os.makedirs(CACHE_DIR, exist_ok=True)


def get_cache_key(url: str) -> str:
    """生成缓存键（仅基于 URL）"""
    return hashlib.md5(url.encode()).hexdigest()


def load_from_cache(cache_key: str) -> Optional[dict]:
    """从缓存加载数据，过期自动返回 None"""
    _ensure_cache_dir()
    cache_file = os.path.join(CACHE_DIR, f"{cache_key}.json")
    if not os.path.exists(cache_file):
        return None
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        # 损坏的缓存文件 — 删除
        try:
            os.remove(cache_file)
        except OSError:
            pass
        return None

    # 检查缓存时效
    cached_at = data.get("cached_at", "")
    if cached_at:
        try:
            cached_time = datetime.fromisoformat(cached_at)
            age = (datetime.now() - cached_time).total_seconds()
            if age > CACHE_TTL_SECONDS:
                try:
                    os.remove(cache_file)
                except OSError:
                    pass
                return None
        except (ValueError, OSError):
            pass

    return data


def save_to_cache(cache_key: str, data: dict):
    """保存数据到缓存"""
    _ensure_cache_dir()
    cache_file = os.path.join(CACHE_DIR, f"{cache_key}.json")
    data["cached_at"] = datetime.now().isoformat()
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass  # 磁盘满等极端情况，静默失败


def clear_cache():
    """清除所有缓存"""
    _ensure_cache_dir()
    for file in os.listdir(CACHE_DIR):
        if file.endswith(".json"):
            try:
                os.remove(os.path.join(CACHE_DIR, file))
            except OSError:
                pass


def get_cache_size() -> int:
    """获取缓存文件数量"""
    try:
        _ensure_cache_dir()
        return len([f for f in os.listdir(CACHE_DIR) if f.endswith(".json")])
    except OSError:
        return 0
