# analyzer.py — 分词、词频统计、N-gram、TF-IDF、可读性
import re
import math
from collections import Counter
from typing import Optional

import jieba
import jieba.posseg as pseg

from config import EN_STOPWORDS, CN_STOPWORDS, NgramMode


# —— 可合并的自定义停用词 ——
_custom_stopwords: set[str] = set()


def get_stopwords() -> tuple[set[str], set[str]]:
    """获取合并后的停用词集合（英文，中文）"""
    en = EN_STOPWORDS | _custom_stopwords
    cn = CN_STOPWORDS | _custom_stopwords
    return en, cn


def update_custom_stopwords(words: set[str]):
    """更新自定义停用词"""
    global _custom_stopwords
    _custom_stopwords = words


def is_cjk(text: str) -> bool:
    """判断文本是否包含中文字符"""
    return bool(re.search(r"[一-鿿]", text))


def _generate_ngrams(words: list[str], n: int) -> list[str]:
    """生成 n-gram"""
    if n <= 1:
        return words
    return ["+".join(words[i : i + n]) for i in range(len(words) - n + 1)]


def tokenize(
    text: str,
    min_word_len: int = 2,
    ngram_mode: NgramMode = NgramMode.UNIGRAM,
) -> list[str]:
    """对文本进行分词处理。

    参数：
        text: 输入文本
        min_word_len: 最小词长（仅在 unigram 模式下过滤中文单字）
        ngram_mode: N-gram 模式

    返回：
        分词后的词语列表
    """
    text = text.strip()
    if not text:
        return []

    en_stop, cn_stop = get_stopwords()

    if is_cjk(text):
        words = jieba.lcut(text)
        words = [w for w in words if w.strip()]
        if ngram_mode == NgramMode.UNIGRAM:
            words = [w for w in words if len(w) >= min_word_len]
        words = [w for w in words if w not in cn_stop]
    else:
        words = re.findall(r"\b[a-zA-Z]{2,}\b", text.lower())
        words = [w for w in words if w not in en_stop]

    if ngram_mode != NgramMode.UNIGRAM:
        n = 2 if ngram_mode == NgramMode.BIGRAM else 3
        words = _generate_ngrams(words, n)

    return words


def analyze_frequencies(
    words: list[str], min_freq: int = 1, top_n: int = 30
) -> tuple[Counter, list[tuple[str, int]], list[tuple[str, int]]]:
    """分析词频。

    返回：
        (counter, filtered_pairs, top_pairs)
    """
    counter = Counter(words)
    filtered = [(w, c) for w, c in counter.items() if c >= min_freq]
    filtered.sort(key=lambda x: x[1], reverse=True)
    top_pairs = filtered[:top_n]
    return counter, filtered, top_pairs


def pos_tag(text: str) -> list[tuple[str, str]]:
    """词性标注（仅中文）"""
    if not is_cjk(text):
        return []
    words = pseg.lcut(text)
    en_stop, cn_stop = get_stopwords()
    return [
        (w.word, w.flag)
        for w in words
        if w.word.strip() and len(w.word) >= 2 and w.word not in cn_stop
    ]


def pos_distribution(tagged: list[tuple[str, str]]) -> Counter:
    """词性分布统计"""
    return Counter(flag for _, flag in tagged)


# —— TF-IDF ——
def compute_tfidf(docs_words: list[list[str]]) -> list[dict[str, float]]:
    """为多篇文档计算 TF-IDF。

    参数：
        docs_words: 每篇文档的词列表

    返回：
        每篇文档的 {词: tfidf值} 字典列表
    """
    if len(docs_words) < 2:
        # 单文档：返回归一化 TF
        result = []
        for words in docs_words:
            counter = Counter(words)
            max_count = max(counter.values()) if counter else 1
            tf = {w: c / max_count for w, c in counter.items()}
            result.append(tf)
        return result

    N = len(docs_words)
    counters = [Counter(words) for words in docs_words]

    # 计算 DF（包含该词的文档数）
    all_words = set()
    for c in counters:
        all_words.update(c.keys())
    df = {w: sum(1 for c in counters if w in c) for w in all_words}

    # 计算 TF-IDF
    results = []
    for i, counter in enumerate(counters):
        max_count = max(counter.values()) if counter else 1
        tfidf = {}
        for w, c in counter.items():
            tf = c / max_count
            idf = math.log((N + 1) / (df[w] + 1)) + 1  # 平滑
            tfidf[w] = round(tf * idf, 6)
        results.append(tfidf)
    return results


def top_tfidf(tfidf: dict[str, float], n: int = 10) -> list[tuple[str, float]]:
    """取出 TF-IDF 最高的 n 个词"""
    return sorted(tfidf.items(), key=lambda x: x[1], reverse=True)[:n]


# —— 可读性与词汇丰富度 ——
def compute_readability(text: str, words: list[str]) -> dict:
    """计算文本可读性指标和词汇丰富度"""
    result: dict = {}

    # 句数统计
    sentences = re.split(r"[。！？；!?;\n]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    total_sentences = len(sentences)
    result["句子数"] = total_sentences

    # 平均句长
    if total_sentences > 0:
        # 中文字数
        chinese_chars = len(re.findall(r"[一-鿿]", text))
        result["中文字数"] = chinese_chars
        result["平均句长(字)"] = round(chinese_chars / total_sentences, 1)

    # 词汇统计
    total_words = len(words)
    unique_words = len(set(words))
    result["总词数"] = total_words
    result["唯一词数"] = unique_words

    # TTR（词符比）
    if total_words > 0:
        result["TTR (词符比)"] = round(unique_words / total_words, 4)

    # Hapax Legomena（仅出现1次的词）
    counter = Counter(words)
    hapax = sum(1 for c in counter.values() if c == 1)
    result["Hapax Legomena"] = hapax
    if total_words > 0:
        result["Hapax 比例"] = round(hapax / total_words, 4)

    # 词长统计
    if is_cjk(text):
        word_lengths = [len(w) for w in words]
        if word_lengths:
            result["平均词长(字)"] = round(sum(word_lengths) / len(word_lengths), 2)
            result["最长词(字)"] = max(word_lengths)

    # 英文可读性（仅当检测到足够英文内容时）
    english_words = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    if len(english_words) > 50:
        total_syllables = sum(_count_syllables(w) for w in english_words)
        total_en_sentences = len(re.split(r"[.!?]+", text))
        if total_en_sentences > 0 and len(english_words) > 0:
            # Flesch Reading Ease
            asl = len(english_words) / total_en_sentences
            asw = total_syllables / len(english_words)
            flesch = 206.835 - 1.015 * asl - 84.6 * asw
            result["Flesch Reading Ease"] = round(flesch, 1)
            # Flesch-Kincaid Grade Level
            fkgl = 0.39 * asl + 11.8 * asw - 15.59
            result["Flesch-Kincaid Grade"] = round(fkgl, 1)

    return result


def _count_syllables(word: str) -> int:
    """简易英文音节计数"""
    word = word.lower()
    if len(word) <= 3:
        return 1
    count = 0
    vowels = "aeiouy"
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    if word.endswith("e"):
        count = max(1, count - 1)
    return max(1, count)


# —— 文章对比 ——
def jaccard_similarity(words_a: list[str], words_b: list[str]) -> float:
    """计算两个词集合的 Jaccard 相似度"""
    set_a, set_b = set(words_a), set(words_b)
    if not set_a and not set_b:
        return 1.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0


def shared_words(words_list: list[list[str]]) -> set[str]:
    """找出所有文档的共有词"""
    if not words_list:
        return set()
    result = set(words_list[0])
    for wl in words_list[1:]:
        result &= set(wl)
    return result
