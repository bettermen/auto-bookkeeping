#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
auto-bookkeeping NLP解析引擎
解析自然语言记账指令，提取时间、金额、分类、备注
"""

import re
import json
import sys
from datetime import datetime, timedelta
from typing import Optional

# ─────────────────────────────────────────
# 分类规则（关键词 → 分类名）
# ─────────────────────────────────────────
CATEGORY_RULES = {
    "餐饮": ["饭", "餐", "早餐", "午饭", "晚饭", "宵夜", "奶茶", "咖啡", "外卖", "小吃",
             "火锅", "烧烤", "拉面", "米饭", "包子", "饺子", "烤肉", "寿司", "披萨", "汉堡"],
    "交通": ["打车", "滴滴", "公交", "地铁", "油费", "加油", "停车", "高铁", "火车", "机票",
             "出租", "共享单车", "骑行", "快车", "专车"],
    "购物": ["买", "购", "超市", "网购", "淘宝", "京东", "拼多多", "商场", "服装", "衣服",
             "鞋子", "包包", "电器", "数码", "化妆品", "日用品"],
    "娱乐": ["电影", "游戏", "ktv", "KTV", "唱歌", "健身", "游乐", "演唱会", "话剧",
             "体育", "运动", "旅游", "景区", "门票"],
    "住房": ["房租", "水费", "电费", "燃气", "物业", "宽带", "网费", "维修"],
    "医疗": ["医院", "药", "体检", "看病", "挂号", "药店", "医药", "治疗"],
    "教育": ["学费", "培训", "书", "课程", "教材", "辅导", "学习", "考试"],
    "通讯": ["话费", "流量", "手机费", "充值", "电话"],
    "工资": ["工资", "薪资", "薪水", "月薪", "奖金", "提成", "年终", "绩效"],
    "副业": ["兼职", "稿费", "版权", "佣金", "分成", "收益"],
    "理财": ["利息", "分红", "股票", "基金", "投资", "理财"],
    "转账": ["转账", "红包", "收款", "还款", "借款"],
    "其他支出": [],
    "其他收入": [],
}

# 收入类分类
INCOME_CATEGORIES = {"工资", "副业", "理财", "转账", "其他收入"}

# 收入关键词（即使没有分类匹配，也判定为收入）
INCOME_KEYWORDS = ["收到", "收款", "入账", "到账", "赚了", "挣了", "发工资"]

# ─────────────────────────────────────────
# 时间解析
# ─────────────────────────────────────────
def parse_time(text: str, now: datetime = None) -> tuple[datetime, str]:
    """
    从文本中提取时间信息
    返回 (datetime对象, 剩余文本)
    """
    if now is None:
        now = datetime.now()

    # 绝对时间模式
    patterns_abs = [
        (r'(\d{4})年(\d{1,2})月(\d{1,2})日', lambda m: datetime(int(m[1]), int(m[2]), int(m[3]))),
        (r'(\d{1,2})月(\d{1,2})日', lambda m: datetime(now.year, int(m[1]), int(m[2]))),
        (r'(\d{4})-(\d{1,2})-(\d{1,2})', lambda m: datetime(int(m[1]), int(m[2]), int(m[3]))),
        (r'(\d{1,2})/(\d{1,2})', lambda m: datetime(now.year, int(m[1]), int(m[2]))),
    ]

    # 相对时间模式
    patterns_rel = [
        (r'前天', lambda: now - timedelta(days=2)),
        (r'昨天', lambda: now - timedelta(days=1)),
        (r'今天|今日', lambda: now),
        (r'上周一', lambda: now - timedelta(days=now.weekday() + 7)),
        (r'上周二', lambda: now - timedelta(days=now.weekday() + 6)),
        (r'上周三', lambda: now - timedelta(days=now.weekday() + 5)),
        (r'上周四', lambda: now - timedelta(days=now.weekday() + 4)),
        (r'上周五', lambda: now - timedelta(days=now.weekday() + 3)),
        (r'上周六', lambda: now - timedelta(days=now.weekday() + 2)),
        (r'上周日|上周天', lambda: now - timedelta(days=now.weekday() + 1)),
        (r'周一|星期一', lambda: now - timedelta(days=now.weekday())),
        (r'周二|星期二', lambda: now - timedelta(days=now.weekday() - 1)),
        (r'周三|星期三', lambda: now - timedelta(days=now.weekday() - 2)),
        (r'周四|星期四', lambda: now - timedelta(days=now.weekday() - 3)),
        (r'周五|星期五', lambda: now - timedelta(days=now.weekday() - 4)),
        (r'周六|星期六', lambda: now - timedelta(days=now.weekday() - 5)),
        (r'周日|周天|星期日|星期天', lambda: now - timedelta(days=now.weekday() - 6)),
        (r'(\d+)天前', lambda m: now - timedelta(days=int(m.group(1)))),
        (r'(\d+)天后', lambda m: now + timedelta(days=int(m.group(1)))),
    ]

    remaining = text

    # 先尝试绝对时间
    for pattern, factory in patterns_abs:
        m = re.search(pattern, remaining)
        if m:
            try:
                dt = factory(m.groups())
                remaining = remaining[:m.start()] + remaining[m.end():]
                return dt, remaining.strip()
            except ValueError:
                pass

    # 再尝试相对时间
    for pattern, factory in patterns_rel:
        m = re.search(pattern, remaining)
        if m:
            try:
                dt = factory() if r'(\d' not in pattern else factory(m)
                remaining = remaining[:m.start()] + remaining[m.end():]
                return dt, remaining.strip()
            except Exception:
                pass

    # 默认今天
    return now, remaining


# ─────────────────────────────────────────
# 金额解析
# ─────────────────────────────────────────
def parse_amount(text: str) -> tuple[Optional[float], str]:
    """
    从文本中提取金额
    支持: 30, 30元, 30块, 30.5, ¥30, 三十块
    返回 (金额, 剩余文本)
    """
    # 数字金额模式（优先带单位）
    patterns = [
        r'[¥￥](\d+(?:\.\d{1,2})?)',          # ¥30 ￥30.50
        r'(\d+(?:\.\d{1,2})?)(?:元|块钱?|毛)',  # 30元 30块钱
        r'(\d+(?:\.\d{1,2})?)',                 # 纯数字 30
    ]

    remaining = text
    for p in patterns:
        m = re.search(p, remaining)
        if m:
            amount = float(m.group(1))
            remaining = remaining[:m.start()] + remaining[m.end():]
            return amount, remaining.strip()

    # 中文数字（简单支持）
    cn_map = {'零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
              '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
              '百': 100, '千': 1000}
    cn_pattern = r'([零一二三四五六七八九十百千]+)[元块]'
    m = re.search(cn_pattern, remaining)
    if m:
        cn_str = m.group(1)
        amount = cn_to_number(cn_str, cn_map)
        if amount is not None:
            remaining = remaining[:m.start()] + remaining[m.end():]
            return float(amount), remaining.strip()

    return None, remaining


def cn_to_number(s: str, cn_map: dict) -> Optional[int]:
    """简单中文数字转换，支持十位以内"""
    result = 0
    temp = 0
    for ch in s:
        if ch not in cn_map:
            return None
        val = cn_map[ch]
        if val >= 10:
            if temp == 0:
                temp = 1
            result += temp * val
            temp = 0
        else:
            temp = val
    result += temp
    return result


# ─────────────────────────────────────────
# 分类识别
# ─────────────────────────────────────────
def detect_category(text: str, is_income: bool = False) -> tuple[str, float]:
    """
    从文本识别消费分类
    返回 (分类名, 置信度0-1)
    """
    text_lower = text.lower()
    best_category = None
    best_score = 0

    for category, keywords in CATEGORY_RULES.items():
        score = 0
        for kw in keywords:
            if kw in text:
                # 精确匹配得分更高
                score += 2 if text == kw else 1
        if score > best_score:
            best_score = score
            best_category = category

    if best_category:
        confidence = min(best_score / 3, 1.0)
        return best_category, confidence

    # 默认分类
    return "其他收入" if is_income else "其他支出", 0.3


# ─────────────────────────────────────────
# 收入/支出判定
# ─────────────────────────────────────────
def detect_income(text: str) -> bool:
    """判断是否为收入"""
    for kw in INCOME_KEYWORDS:
        if kw in text:
            return True
    return False


# ─────────────────────────────────────────
# 主解析函数
# ─────────────────────────────────────────
def parse_entry(raw: str, now: datetime = None) -> dict:
    """
    解析自然语言记账指令
    输入: "昨天午饭兰州拉面30元"
    输出: {
        "date": "2026-06-13",
        "time": "2026-06-13 15:30:00",
        "amount": 30.0,
        "category": "餐饮",
        "note": "午饭兰州拉面",
        "type": "expense",
        "confidence": 0.85,
        "raw": "昨天午饭兰州拉面30元"
    }
    """
    if now is None:
        now = datetime.now()

    original = raw.strip()
    # 去掉前缀触发词
    text = re.sub(r'^/?(记账|支出|收入|花了|花|买|付|收到|入账)\s*', '', original).strip()

    # 1. 提取时间
    dt, text = parse_time(text, now)

    # 2. 判断收入/支出
    is_income = detect_income(original)
    if not is_income and re.search(r'^(收到|收款|入账|到账|工资|薪资)', original):
        is_income = True

    # 3. 提取金额
    amount, note = parse_amount(text)

    # 4. 识别分类
    category, confidence = detect_category(original, is_income)

    # 5. 如果分类是收入类，重置为收入模式
    if category in INCOME_CATEGORIES:
        is_income = True

    # 6. 清理备注
    note = re.sub(r'\s+', ' ', note).strip()
    note = note if note else original

    return {
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%Y-%m-%d %H:%M:%S"),
        "amount": amount,
        "category": category,
        "note": note or original,
        "type": "income" if is_income else "expense",
        "confidence": round(confidence, 2),
        "raw": original,
        "parsed_ok": amount is not None,
    }


# ─────────────────────────────────────────
# CLI 入口（用于测试）
# ─────────────────────────────────────────
if __name__ == "__main__":
    test_cases = [
        "午饭兰州拉面30元",
        "昨天打车45块",
        "买了件衣服299",
        "收到工资8500元",
        "前天奶茶15.5元",
        "今天下午咖啡32块",
        "6月10日电影票75元",
        "上周五超市买菜158元",
    ]

    if len(sys.argv) > 1:
        test_cases = [" ".join(sys.argv[1:])]

    for tc in test_cases:
        result = parse_entry(tc)
        print(f"\n输入: {tc}")
        print(f"  日期: {result['date']}")
        print(f"  金额: {result['amount']}")
        print(f"  分类: {result['category']}")
        print(f"  备注: {result['note']}")
        print(f"  类型: {'收入' if result['type'] == 'income' else '支出'}")
        print(f"  置信: {result['confidence']}")
        print(f"  解析: {'✓' if result['parsed_ok'] else '✗ 未识别到金额'}")
