#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
auto-bookkeeping 数据库操作模块
SQLite 本地存储，支持增删查统计
"""

import sqlite3
import json
import sys
import os
from datetime import datetime, date
from typing import Optional
from pathlib import Path

# 数据库路径（存储在技能 data 目录）
SKILL_DIR = Path(__file__).parent.parent
DB_PATH = SKILL_DIR / "data" / "bookkeeping.db"


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            date        TEXT NOT NULL,
            time        TEXT NOT NULL,
            amount      REAL NOT NULL,
            category    TEXT NOT NULL,
            note        TEXT,
            type        TEXT NOT NULL DEFAULT 'expense',
            raw         TEXT,
            confidence  REAL,
            created_at  TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_date ON entries(date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_type ON entries(type)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_category ON entries(category)")
    conn.commit()
    conn.close()


def add_entry(entry: dict) -> int:
    """添加一条记账记录，返回 id"""
    init_db()
    conn = get_conn()
    cur = conn.execute("""
        INSERT INTO entries (date, time, amount, category, note, type, raw, confidence)
        VALUES (:date, :time, :amount, :category, :note, :type, :raw, :confidence)
    """, entry)
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def delete_entry(entry_id: int) -> bool:
    """删除记录"""
    init_db()
    conn = get_conn()
    cur = conn.execute("DELETE FROM entries WHERE id=?", (entry_id,))
    conn.commit()
    ok = cur.rowcount > 0
    conn.close()
    return ok


def list_entries(
    year: int = None,
    month: int = None,
    category: str = None,
    entry_type: str = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """查询记账记录"""
    init_db()
    conn = get_conn()
    conditions = []
    params = []

    if year and month:
        conditions.append("date LIKE ?")
        params.append(f"{year:04d}-{month:02d}-%")
    elif year:
        conditions.append("date LIKE ?")
        params.append(f"{year:04d}-%")

    if category:
        conditions.append("category = ?")
        params.append(category)
    if entry_type:
        conditions.append("type = ?")
        params.append(entry_type)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    sql = f"SELECT * FROM entries {where} ORDER BY date DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_summary(year: int = None, month: int = None) -> dict:
    """获取统计摘要：总收入、总支出、结余、分类占比"""
    init_db()
    conn = get_conn()

    if year is None:
        now = datetime.now()
        year, month = now.year, now.month

    date_filter = f"{year:04d}-{month:02d}-%" if month else f"{year:04d}-%"

    # 总收支
    row = conn.execute("""
        SELECT
            SUM(CASE WHEN type='income'  THEN amount ELSE 0 END) as total_income,
            SUM(CASE WHEN type='expense' THEN amount ELSE 0 END) as total_expense,
            COUNT(*) as count
        FROM entries WHERE date LIKE ?
    """, (date_filter,)).fetchone()

    total_income = row["total_income"] or 0
    total_expense = row["total_expense"] or 0

    # 分类统计（支出）
    cats = conn.execute("""
        SELECT category, SUM(amount) as total, COUNT(*) as cnt
        FROM entries
        WHERE date LIKE ? AND type='expense'
        GROUP BY category
        ORDER BY total DESC
    """, (date_filter,)).fetchall()
    categories = [dict(c) for c in cats]

    # 每日支出（最近30天）
    daily = conn.execute("""
        SELECT date, 
               SUM(CASE WHEN type='expense' THEN amount ELSE 0 END) as expense,
               SUM(CASE WHEN type='income'  THEN amount ELSE 0 END) as income
        FROM entries WHERE date LIKE ?
        GROUP BY date
        ORDER BY date ASC
    """, (date_filter,)).fetchall()
    daily_data = [dict(d) for d in daily]

    conn.close()

    return {
        "year": year,
        "month": month,
        "total_income": round(total_income, 2),
        "total_expense": round(total_expense, 2),
        "balance": round(total_income - total_expense, 2),
        "count": row["count"] or 0,
        "categories": categories,
        "daily": daily_data,
    }


def search_entries(keyword: str, limit: int = 20) -> list[dict]:
    """关键词搜索"""
    init_db()
    conn = get_conn()
    rows = conn.execute("""
        SELECT * FROM entries
        WHERE note LIKE ? OR category LIKE ? OR raw LIKE ?
        ORDER BY date DESC LIMIT ?
    """, (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ─────────────────────────────────────────
# CLI 接口（供 SKILL.md 调用）
# ─────────────────────────────────────────
def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Usage: bookkeeper.py <command> [args...]"}))
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "add":
        # bookkeeper.py add '<json>'
        entry = json.loads(sys.argv[2])
        row_id = add_entry(entry)
        print(json.dumps({"ok": True, "id": row_id, "message": f"✅ 已记录 #{row_id}"}))

    elif cmd == "list":
        year = int(sys.argv[2]) if len(sys.argv) > 2 else None
        month = int(sys.argv[3]) if len(sys.argv) > 3 else None
        rows = list_entries(year=year, month=month)
        print(json.dumps(rows, ensure_ascii=False))

    elif cmd == "summary":
        year = int(sys.argv[2]) if len(sys.argv) > 2 else None
        month = int(sys.argv[3]) if len(sys.argv) > 3 else None
        result = get_summary(year=year, month=month)
        print(json.dumps(result, ensure_ascii=False))

    elif cmd == "delete":
        row_id = int(sys.argv[2])
        ok = delete_entry(row_id)
        print(json.dumps({"ok": ok}))

    elif cmd == "search":
        kw = sys.argv[2]
        rows = search_entries(kw)
        print(json.dumps(rows, ensure_ascii=False))

    elif cmd == "init":
        init_db()
        print(json.dumps({"ok": True, "db": str(DB_PATH)}))

    else:
        print(json.dumps({"error": f"Unknown command: {cmd}"}))
        sys.exit(1)


if __name__ == "__main__":
    main()
