#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
auto-bookkeeping HTML报告生成器
生成月度收支可视化报告
"""

import json
import sys
import os
import tempfile
import subprocess
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent


def generate_report(summary: dict, entries: list, output_path: str = None) -> str:
    """生成 HTML 报告，返回文件路径"""

    year = summary.get("year", datetime.now().year)
    month = summary.get("month", datetime.now().month)
    total_income = summary.get("total_income", 0)
    total_expense = summary.get("total_expense", 0)
    balance = summary.get("balance", 0)
    count = summary.get("count", 0)
    categories = summary.get("categories", [])
    daily = summary.get("daily", [])

    # 分类饼图数据
    pie_labels = json.dumps([c["category"] for c in categories], ensure_ascii=False)
    pie_data = json.dumps([round(c["total"], 2) for c in categories])

    # 日趋势数据
    daily_dates = json.dumps([d["date"] for d in daily])
    daily_expense = json.dumps([round(d["expense"], 2) for d in daily])
    daily_income = json.dumps([round(d["income"], 2) for d in daily])

    # 最近记录表格
    table_rows = ""
    for e in entries[:30]:
        type_badge = (
            '<span style="color:#52c41a;font-weight:bold">收入</span>'
            if e["type"] == "income"
            else '<span style="color:#ff4d4f;font-weight:bold">支出</span>'
        )
        amount_style = "color:#52c41a" if e["type"] == "income" else "color:#ff4d4f"
        sign = "+" if e["type"] == "income" else "-"
        table_rows += f"""
        <tr>
            <td>{e['date']}</td>
            <td>{e['category']}</td>
            <td>{e.get('note', '')}</td>
            <td style="{amount_style};font-weight:bold">{sign}¥{e['amount']:.2f}</td>
            <td>{type_badge}</td>
        </tr>"""

    balance_color = "#52c41a" if balance >= 0 else "#ff4d4f"
    balance_sign = "+" if balance >= 0 else ""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{year}年{month}月 记账报告</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
         background: #f0f2f5; color: #1a1a1a; padding: 20px; }}
  .container {{ max-width: 900px; margin: 0 auto; }}
  h1 {{ text-align: center; font-size: 24px; margin-bottom: 24px; color: #1a1a1a; }}
  .cards {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }}
  .card {{ background: #fff; border-radius: 12px; padding: 20px; text-align: center;
           box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .card .label {{ font-size: 13px; color: #888; margin-bottom: 8px; }}
  .card .value {{ font-size: 26px; font-weight: bold; }}
  .income {{ color: #52c41a; }}
  .expense {{ color: #ff4d4f; }}
  .charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 24px; }}
  .chart-box {{ background: #fff; border-radius: 12px; padding: 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .chart-box h3 {{ font-size: 15px; margin-bottom: 16px; color: #555; }}
  .chart-full {{ background: #fff; border-radius: 12px; padding: 20px; margin-bottom: 24px;
                 box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .chart-full h3 {{ font-size: 15px; margin-bottom: 16px; color: #555; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff;
           border-radius: 12px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  th {{ background: #fafafa; padding: 12px 16px; text-align: left;
        font-size: 13px; color: #888; font-weight: 500; }}
  td {{ padding: 12px 16px; border-top: 1px solid #f0f0f0; font-size: 14px; }}
  tr:hover td {{ background: #fafafa; }}
  .footer {{ text-align: center; color: #ccc; font-size: 12px; margin-top: 24px; padding-bottom: 20px; }}
  @media (max-width: 600px) {{
    .cards {{ grid-template-columns: 1fr; }}
    .charts {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="container">
  <h1>📊 {year}年{month}月 记账报告</h1>

  <div class="cards">
    <div class="card">
      <div class="label">总收入</div>
      <div class="value income">¥{total_income:,.2f}</div>
    </div>
    <div class="card">
      <div class="label">总支出</div>
      <div class="value expense">¥{total_expense:,.2f}</div>
    </div>
    <div class="card">
      <div class="label">结余</div>
      <div class="value" style="color:{balance_color}">{balance_sign}¥{abs(balance):,.2f}</div>
    </div>
  </div>

  <div class="charts">
    <div class="chart-box">
      <h3>💰 支出分类占比</h3>
      <canvas id="pieChart" height="200"></canvas>
    </div>
    <div class="chart-box">
      <h3>📅 本月概览</h3>
      <div style="padding:20px 0">
        <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #f0f0f0">
          <span style="color:#888">记账笔数</span>
          <strong>{count} 笔</strong>
        </div>
        <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #f0f0f0">
          <span style="color:#888">日均支出</span>
          <strong style="color:#ff4d4f">¥{total_expense/30:.1f}</strong>
        </div>
        <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #f0f0f0">
          <span style="color:#888">储蓄率</span>
          <strong style="color:#52c41a">{"%.1f" % (balance/total_income*100 if total_income > 0 else 0)}%</strong>
        </div>
        {"".join([
            f'<div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #f0f0f0"><span style="color:#888">{c["category"]}</span><strong style="color:#ff4d4f">¥{c["total"]:.0f}</strong></div>'
            for c in categories[:3]
        ])}
      </div>
    </div>
  </div>

  <div class="chart-full">
    <h3>📈 每日收支趋势</h3>
    <canvas id="lineChart" height="120"></canvas>
  </div>

  <table>
    <thead>
      <tr>
        <th>日期</th><th>分类</th><th>备注</th><th>金额</th><th>类型</th>
      </tr>
    </thead>
    <tbody>
      {table_rows if table_rows else '<tr><td colspan="5" style="text-align:center;color:#ccc;padding:40px">暂无记录</td></tr>'}
    </tbody>
  </table>

  <div class="footer">由 WorkBuddy auto-bookkeeping 技能生成 · {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
</div>

<script>
const COLORS = ['#5470c6','#91cc75','#fac858','#ee6666','#73c0de','#3ba272','#fc8452','#9a60b4','#ea7ccc'];

// 饼图
const pieCtx = document.getElementById('pieChart').getContext('2d');
new Chart(pieCtx, {{
  type: 'doughnut',
  data: {{
    labels: {pie_labels},
    datasets: [{{ data: {pie_data}, backgroundColor: COLORS, borderWidth: 0 }}]
  }},
  options: {{
    responsive: true,
    plugins: {{
      legend: {{ position: 'bottom', labels: {{ boxWidth: 12, font: {{ size: 12 }} }} }}
    }}
  }}
}});

// 折线图
const lineCtx = document.getElementById('lineChart').getContext('2d');
new Chart(lineCtx, {{
  type: 'bar',
  data: {{
    labels: {daily_dates},
    datasets: [
      {{ label: '支出', data: {daily_expense}, backgroundColor: 'rgba(255,77,79,0.7)', borderRadius: 4 }},
      {{ label: '收入', data: {daily_income}, backgroundColor: 'rgba(82,196,26,0.7)', borderRadius: 4 }}
    ]
  }},
  options: {{
    responsive: true,
    scales: {{
      x: {{ grid: {{ display: false }}, ticks: {{ font: {{ size: 11 }} }} }},
      y: {{ grid: {{ color: '#f0f0f0' }}, ticks: {{ callback: v => '¥' + v }} }}
    }},
    plugins: {{ legend: {{ position: 'top' }} }}
  }}
}});
</script>
</body>
</html>"""

    if output_path is None:
        output_path = str(SKILL_DIR / "data" / f"report_{year}_{month:02d}.html")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    return output_path


def main():
    if len(sys.argv) < 2:
        # 默认生成本月报告
        from bookkeeper import get_summary, list_entries
        from datetime import datetime
        now = datetime.now()
        summary = get_summary(now.year, now.month)
        entries = list_entries(now.year, now.month, limit=100)
    else:
        summary_json = sys.argv[1]
        entries_json = sys.argv[2] if len(sys.argv) > 2 else "[]"
        summary = json.loads(summary_json)
        entries = json.loads(entries_json)

    output_path = sys.argv[3] if len(sys.argv) > 3 else None
    path = generate_report(summary, entries, output_path)
    print(json.dumps({"ok": True, "path": path}))


if __name__ == "__main__":
    main()
