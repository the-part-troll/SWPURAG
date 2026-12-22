"""从已完成的正文向量化快照生成资源对比、同维度用量和执行时间线，全程离线。"""

import argparse
import csv
import json
import math
from collections import Counter
from datetime import datetime
from itertools import groupby
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

if __package__:
    from .csv_help import write_help
    from .evaluation.plots import MODEL_ORDER, chinese_font
    from .layout import BASE, resolve_snapshot
    from .providers import MODELS
else:
    from csv_help import write_help
    from evaluation.plots import MODEL_ORDER, chinese_font
    from layout import BASE, resolve_snapshot
    from providers import MODELS


INK, MUTED, RULE = "#12283f", "#445c72", "#dbe4ec"
BLUE, TEAL, VIOLET, AMBER = "#2467bd", "#087d71", "#7354ae", "#c96518"
WIDTH, PAD, NAME, DIM = 1110, 26, 190, 57
LEFT, RIGHT = PAD + NAME + DIM, WIDTH - PAD


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def active_intervals(folder, meta):
    """第一次从任务开始计时。续跑前一段以该段最后一条请求的时间为近似终点。"""
    start = datetime.fromisoformat(meta["started_at"])
    end = datetime.fromisoformat(meta["updated_at"])
    restarts = [datetime.fromisoformat(r["started_at"]) for r in meta["runs"][1:]]
    if not restarts:
        return [(start, end)]
    with (folder / "requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        stamps = [datetime.fromisoformat(r["at"]) for r in csv.DictReader(stream)]
    intervals = []
    for restart in restarts:
        # 失败请求也占用时间。只取这次启动后、下次启动前的记录。
        last = max((t for t in stamps if start <= t < restart), default=start)
        intervals.append((start, last))
        start = restart
    return intervals + [(start, end)]


def load_snapshot(folder):
    corpus = read_json(folder / "corpus.json")
    jobs = []
    for path in folder.glob("*/*/*/metadata.json"):
        job = read_json(path)
        if job["status"] != "completed":
            raise ValueError(f"存在尚未完成的任务，请完成后再绘图。{path}")
        if any(job[k] != corpus[k] for k in ("rows_sha256", "corpus_sha256", "rows", "unique_texts")):
            raise ValueError(f"语料快照不匹配。{path}")
        if job["dtype"] != "float32":
            raise ValueError(f"矩阵类型不符合当前的 float32 统计口径。{path}")
        job["alias"] = next((a for a, m in MODELS.items() if m.model_id == job["model"]), job["model"])
        job["minutes"] = job["elapsed_seconds"] / 60
        # 只按矩阵形状统计数值区，不读向量文件，也不把 .npy 文件头算入存储。
        job["mib"] = job["rows"] * job["dimensions"] * 4 / 2**20
        job["split_ratio"] = job["split_rows"] / job["rows"]
        job["intervals"] = active_intervals(path.parent, job)
        jobs.append(job)
    if not jobs:
        raise ValueError(f"{folder} 中没有正文向量化任务。")
    # 单个目录遗漏时也不要让少算的金额/用量覆盖完整快照的图。
    totals = folder / "totals.json"
    if totals.exists() and read_json(totals)["jobs"] != len(jobs):
        raise ValueError("任务数和 totals.json 不符，请检查快照是否完整。")
    if len({(j["provider"], j["model"], j["dimensions"]) for j in jobs}) != len(jobs):
        raise ValueError("快照包含重复的模型与维度组合。")
    order = {alias: i for i, alias in enumerate(MODEL_ORDER)}
    jobs.sort(key=lambda j: (order.get(j["alias"], len(order)), j["model"], j["dimensions"]))
    return jobs


class Chart:
    """三张图共用以磅为单位的画布、字体和模型分组。"""

    def __init__(self, height, title, subtitle):
        self.fig = Figure(figsize=(WIDTH / 72, height / 72), dpi=156, facecolor="white")
        FigureCanvasAgg(self.fig)
        self.ax = self.fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(height, 0))
        self.ax.set_axis_off()
        self.text(PAD, 30, title, 21, bold=True)
        self.text(PAD, 60, subtitle, 11.5, MUTED)

    def text(self, x, y, label, size=11, color=INK, align="left", bold=False, numeric=False):
        self.ax.text(x, y, label, fontsize=size, color=color, va="center", ha=align,
                     weight="bold" if bold else "normal", family="DejaVu Sans" if numeric else None)

    def box(self, x, y, w, h, color):
        self.ax.add_patch(Rectangle((x, y), w, h, facecolor=color, linewidth=0))

    def line(self, x1, y1, x2, y2, color=RULE, width=0.7, style="-"):
        self.ax.plot([x1, x2], [y1, y2], color=color, lw=width, ls=style,
                     zorder=0 if color == RULE else 2, solid_capstyle="butt")

    def labels(self, jobs, top, row_h):
        self.text(PAD + 9, top - 18, "嵌入模型", bold=True)
        self.text(LEFT - DIM / 2, top - 18, "维度", align="center", bold=True)
        y = top
        for model, group in groupby(jobs, key=lambda j: j["model"]):
            group = list(group)
            height = len(group) * row_h
            self.box(PAD, y, NAME - 1, height - 1, "#eef3f8")
            self.text(PAD + 9, y + height / 2, model.removeprefix("Qwen/"), 11, bold=True)
            self.line(LEFT, y, RIGHT, y)
            for j in group:
                self.box(LEFT - DIM, y, DIM - 1, row_h - 1, "#f4f7fa")
                self.text(LEFT - DIM / 2, y + row_h / 2, j["dimensions"], align="center", numeric=True)
                y += row_h
        self.line(PAD, y, RIGHT, y)

    def save(self, path):
        self.fig.savefig(path, format="png")
        self.fig.clear()


def resources(jobs, out):
    top, row_h = 120, 31
    bottom = top + row_h * len(jobs)
    costs = [j["estimated_cost_cny"] for j in jobs]
    cost = f"估算费用合计 {sum(costs):.2f} 元" if None not in costs else "部分费用未知"
    storage = sum(j["mib"] for j in jobs) / 1024
    chart = Chart(bottom + 55, "全库向量化的时间、费用与存储",
                  f"每组写回 {jobs[0]['rows']:,} 行   ·   {len(jobs)} 组配置   ·   "
                  f"{cost}   ·   矩阵合计 {storage:.2f} GiB")
    chart.labels(jobs, top, row_h)
    columns = [
        ("minutes", "任务用时（分钟）", BLUE, 2),
        ("estimated_cost_cny", "估算费用（元）", TEAL, 2),
        ("mib", "矩阵大小（MiB）", VIOLET, 1),
    ]
    col_w = (RIGHT - LEFT) / len(columns)
    for col, (field, label, color, precision) in enumerate(columns):
        x = LEFT + col_w * col + 14
        max_w = col_w - 76
        peak = max((j[field] or 0 for j in jobs))
        chart.text(x, top - 18, label, 11.5, color, bold=True)
        for i, job in enumerate(jobs):
            y = top + (i + 0.5) * row_h
            chart.box(x, y - 5, max_w, 10, "#eff3f7")
            value = job[field]
            if value is not None and peak > 0:
                chart.box(x, y - 5, max_w * value / peak, 10, color)
            text = f"{value:.{precision}f}" if value is not None else "—"
            chart.text(x + max_w + 53, y, text, 11.5, align="right", numeric=True)
    chart.text(PAD, bottom + 17, "每列独立从零起算。用时含请求、重试、写盘与矩阵合成，扣除中断后等待续跑的时间。", 10, MUTED)
    chart.text(PAD, bottom + 35, "费用按本轮记录的 token 用量和参考单价估算，缺失时显示横线。矩阵大小按 float32 计算，不含文件头和共享语料。", 10, MUTED)
    chart.save(out / "01_resources.png")


def inputs(jobs, out):
    # 选择模型覆盖最广的单一维度，避免用测试维度数量给某个模型额外加权。
    counts = Counter(j["dimensions"] for j in jobs)
    dim = max(counts, key=lambda d: (counts[d], d == 1024, -d))
    selected = [j for j in jobs if j["dimensions"] == dim]
    rows, unique = jobs[0]["rows"], jobs[0]["unique_texts"]
    top, row_h = 125, 45
    bottom = top + row_h * len(selected)
    chart = Chart(bottom + 65, f"{dim} 维下各模型的正文处理量与估算费用",
                  f"{rows:,} 行正文精确去重后有 {unique:,} 种文本，重复行占 {1 - unique / rows:.2%}。"
                  f"以下 {len(selected)} 个模型各取一组全库任务。")
    cols = [
        ("split_rows", "分段行数", "原文行", ",d"),
        ("encoded_parts", "实际编码", "不同片段数", ",d"),
        ("successful_requests", "成功请求", "批次", ",d"),
        ("observed_tokens", "用量", "token", ",d"),
        ("yuan_per_million", "参考单价", "元 / 百万 token", ".2f"),
        ("estimated_cost_cny", "估算费用", "元", ".4f"),
    ]
    x0 = PAD + NAME
    col_w = (RIGHT - x0) / len(cols)
    chart.box(PAD, top - 44, RIGHT - PAD, 43, "#eaf0f6")
    chart.text(PAD + 9, top - 22, "嵌入模型", bold=True)
    for i, job in enumerate(selected):
        y = top + i * row_h
        chart.box(PAD, y, NAME - 1, row_h - 1, "#f2f6f9")
        chart.text(PAD + 9, y + row_h / 2, job["model"].removeprefix("Qwen/"), 11, bold=True)
    blue = LinearSegmentedColormap.from_list("work", ["#edf5ff", "#8ebbf0", "#184f9b"])
    green = LinearSegmentedColormap.from_list("price", ["#e7f7f3", "#6acabc", "#006456"])
    for col, (field, label, unit, fmt) in enumerate(cols):
        x = x0 + col * col_w
        chart.text(x + col_w / 2, top - 30, label, 11.5, align="center", bold=True)
        chart.text(x + col_w / 2, top - 13, unit, 9.5, MUTED, "center")
        values = [j[field] for j in selected if j[field] is not None]
        lo, hi = (min(values), max(values)) if values else (0, 0)
        for i, job in enumerate(selected):
            y, value = top + i * row_h, job[field]
            scale = (value - lo) / (hi - lo) if value is not None and hi > lo else 0
            bg = (blue if col < 4 else green)(float(scale)) if value is not None else "#f4f5f7"
            chart.box(x, y, col_w - 1, row_h - 1, bg)
            chart.text(x + col_w / 2, y + row_h / 2, format(value, fmt) if value is not None else "—",
                       12.5, "white" if scale > 0.78 else INK, "center", numeric=True)
    chart.text(PAD, bottom + 21, "各列按本列最小值到最大值着色，颜色越深表示数值越大。蓝色表示处理量，绿色表示计费。", 10.5, MUTED)
    chart.text(PAD, bottom + 41, "分段行数统计需要合并多段向量的原始行。实际编码按拆分后的片段去重，同一片段可回填多个原始行。", 10.5, MUTED)
    chart.save(out / "02_inputs.png")


def duration(seconds):
    hours, remainder = divmod(round(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours} 小时 {minutes:02d} 分 {seconds:02d} 秒"


def timeline(jobs, out):
    """用请求记录分开各次运行，暂停期间不计入并行组数。"""
    changes = Counter()
    for job in jobs:
        for start, end in job["intervals"]:
            changes[start] += 1
            changes[end] -= 1
    stamps = sorted(changes)
    first, last = stamps[0], stamps[-1]
    wall = (last - first).total_seconds()
    cumulative = sum(j["elapsed_seconds"] for j in jobs)
    top, row_h = 196, 26
    bottom = top + row_h * len(jobs)
    chart = Chart(bottom + 49, "并行任务与断点续跑",
                  f"首组启动至全部结束用时 {duration(wall)}    ·    各组运行时间之和 {duration(cumulative)}")
    chart.labels(jobs, top, row_h)
    for x, label, color in [(752, "硅基流动", BLUE), (859, "智谱", AMBER)]:
        chart.box(x, 26, 16, 9, color)
        chart.text(x + 22, 30, label, 10.5, MUTED)
    chart.line(951, 30, 975, 30, MUTED, 1.2, "--")
    chart.text(982, 30, "等待续跑", 10.5, MUTED)

    left, right = LEFT + 12, RIGHT - 18
    span = max(wall, 1)

    def position(t):
        return left + (right - left) * (t - first).total_seconds() / span

    # 上下两部分共享时间轴。自适应刻度兼容短样本和跨小时的全库任务。
    unit = 60 if span >= 600 else 1
    step = 10 ** math.floor(math.log10(span / unit / 9))
    step *= next(m for m in (1, 2, 5, 10) if step * m >= span / unit / 12)
    for i in range(math.floor(span / unit / step) + 1):
        x = left + i * step * unit * (right - left) / span
        chart.line(x, 90, x, 154)
        chart.line(x, top, x, bottom)
        chart.text(x, top - 18, f"{i * step:g}", 10, MUTED, "center", numeric=True)

    active, levels = 0, []
    for t in stamps:
        active += changes[t]
        levels.append(active)
    peak = max(levels)
    chart.text(PAD + 9, 109, f"峰值同时运行 {peak} 组", 13, BLUE, bold=True)
    chart.text(PAD + 9, 133, "横轴为启动后的" + ("分钟数" if unit == 60 else "秒数"), 10.5, MUTED)
    for level in sorted({0, peak // 2, peak}):
        ref_y = 154 - 60 * level / max(1, peak)
        chart.line(left, ref_y, right, ref_y, style="--" if level else "-")
        chart.text(right + 6, ref_y, level, 9, MUTED, numeric=True)
    last_y = 154
    for i, (a, b) in enumerate(zip(stamps, stamps[1:])):
        x0, x1 = position(a), position(b)
        y = 154 - 60 * levels[i] / max(1, peak)
        chart.box(x0, y, x1 - x0, 154 - y, "#daebfc")
        chart.line(x0, last_y, x0, y, BLUE, 1.3)
        chart.line(x0, y, x1, y, BLUE, 1.3)
        last_y = y
    chart.line(right, last_y, right, 154, BLUE, 1.3)
    for i, job in enumerate(jobs):
        y = top + (i + 0.5) * row_h
        color = BLUE if job["provider"] == "siliconflow" else AMBER
        previous = None
        for start, end in job["intervals"]:
            x0, x1 = position(start), position(end)
            if previous is not None:
                chart.line(previous, y, x0, y, MUTED, 1.1, "--")
            chart.box(x0, y - 5.5, max(1, x1 - x0), 11, color)
            previous = x1
    chart.text(PAD, bottom + 21, f"{first:%Y-%m-%d %H:%M:%S} 至 {last:%Y-%m-%d %H:%M:%S}    "
               "按任务及请求的时间戳还原，暂停前的终点近似取该段最后一次请求时间。", 10, MUTED)
    chart.save(out / "03_timeline.png")


def export_metrics(jobs, out):
    fields = ("provider", "model", "dimensions", "rows", "unique_texts", "split_rows", "split_ratio",
              "encoded_parts", "requests", "successful_requests", "observed_tokens", "missing_usage",
              "yuan_per_million", "estimated_cost_cny", "elapsed_seconds", "request_seconds",
              "minutes", "mib", "started_at", "updated_at")
    with (out / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(jobs)
    write_help(out / "metrics.csv", fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="快照目录，相对 embeddingExperiment 解析，默认用 baseline 最新全库")
    args = parser.parse_args()
    folder = resolve_snapshot(args.snapshot)
    jobs = load_snapshot(folder)
    out = BASE / "figures" / folder.parent.name / folder.name
    out.mkdir(parents=True, exist_ok=True)
    with rc_context({"font.family": chinese_font()}):
        resources(jobs, out)
        inputs(jobs, out)
        timeline(jobs, out)
    export_metrics(jobs, out)
    print(f"已为 {len(jobs)} 组正文向量生成三张图及 metrics.csv，保存在 {out}")


if __name__ == "__main__":
    main()
