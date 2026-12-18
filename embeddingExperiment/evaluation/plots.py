"""静态检索对比图。全图使用统一色阶，橙框单独标记各列最高值。"""

from itertools import groupby
from pathlib import Path

import numpy as np
from matplotlib import font_manager, rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle


MODEL_ORDER = ("qwen8b", "qwen4b", "qwen06b", "m3", "m3-pro", "bge-zh", "embedding-3")
INK, MUTED, ORANGE = "#112338", "#42556b", "#f28a19"


def chinese_font():
    installed = {font.name for font in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "SimHei", "SimSun"):
        if name in installed:
            return name
    raise RuntimeError("未找到中文字体，请安装微软雅黑或 Noto Sans CJK SC。")


def _draw(table, keys, ks, metric, path):
    """用磅布置表格，确保维度分组、数字和列标题对齐。"""
    recall = metric == "mean_recall"
    sample = next(iter(table.values()))
    if recall:
        title = "平均召回率  Recall@K"
        subtitle = f"对 {sample['question_count']} 道题分别计算召回率，再取算术平均。"
        palette = ("#edf6ff", "#b8ddfb", "#77b4ed", "#306bbb", "#133e83")
    else:
        title = "召回的相关正文块数量"
        subtitle = (f"每格依次显示命中总数 / 每题平均命中数 / 命中占比。"
                    f"共 {sample['question_count']} 道题、{sample['relevant_pairs']} 组问题与正文块标注。")
        palette = ("#effaf5", "#b3ead5", "#62c8b6", "#087f7f", "#004856")

    values = np.array([[float(table[key, k][metric]) for k in ks] for key in keys])
    low, high = values.min(), values.max()
    cmap = LinearSegmentedColormap.from_list(metric, palette)
    scale = (values - low) / (high - low) if high > low else np.full_like(values, 0.5)
    # 同一召回率可能有浮点尾差。按原值判定并列，不按显示的百分数比较。
    best = np.isclose(values, values.max(axis=0), rtol=0, atol=1e-12)
    groups = [list(group) for _, group in groupby(keys, key=lambda key: key[0])]
    pad, model_w, dim_w = 24, 187, 63
    col_w, row_h, gap = (119 if recall else 151), 32, 3
    left, top = pad + model_w + dim_w, 112
    right = left + len(ks) * col_w
    bottom = top + len(keys) * row_h + (len(groups) - 1) * gap
    width, height = right + pad, bottom + 40
    fig = Figure(figsize=(width / 72, height / 72), dpi=165, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()

    def text(x, y, s, size=11, color=INK, align="center", bold=False, number=False):
        ax.text(x, y, s, va="center", ha=align, fontsize=size, color=color,
                weight="bold" if bold else "normal", **({"family": "DejaVu Sans"} if number else {}))

    def box(x, y, w, h, fill, edge="none", lw=0):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=edge, linewidth=lw))

    text(pad, 28, title, 21, align="left", bold=True)
    text(pad, 58, subtitle, 11, MUTED, "left")
    box(right - 145, 22, 17, 12, "white", ORANGE, 2)
    text(right - 120, 28, "每列最高值（含并列）", 10.5, MUTED, "left")
    if high > low:
        bar = right - 369
        ax.imshow(np.linspace(0, 1, 256)[None, :], cmap=cmap, vmin=0, vmax=1,
                  extent=(bar, bar + 90, 33, 23), aspect="auto", interpolation="bilinear")
        text(bar - 7, 28, f"{low:.2%}" if recall else str(int(low)), 10, MUTED, "right", number=True)
        text(bar + 97, 28, f"{high:.2%}" if recall else str(int(high)), 10, MUTED, "left", number=True)

    box(pad, top - row_h, right - pad, row_h - 1, "#e8eef5")
    text(pad + 10, top - row_h / 2, "嵌入模型", align="left", bold=True)
    text(left - dim_w / 2, top - row_h / 2, "维度", bold=True)
    for j, k in enumerate(ks):
        text(left + (j + 0.5) * col_w, top - row_h / 2, f"Top {k}", bold=True, number=True)

    i, y = 0, top
    for group in groups:
        name = table[group[0], ks[0]]["model"].removeprefix("Qwen/")
        block_h = len(group) * row_h
        box(pad, y, model_w - 1, block_h - 1, "#f2f5f9")
        text(pad + 10, y + block_h / 2, name, 11.5, align="left", bold=True)
        for key in group:
            box(left - dim_w, y, dim_w - 1, row_h - 1, "#f2f5f9")
            text(left - dim_w / 2, y + row_h / 2, str(key[1]), number=True)
            for j, k in enumerate(ks):
                x = left + j * col_w
                row = table[key, k]
                if recall:
                    label = f"{values[i, j]:.2%}"
                else:
                    label = f"{row['hit_count']} / {float(row['avg_hits']):.2f} / {float(row['hit_ratio']):.2%}"
                bg = cmap(scale[i, j])
                box(x, y, col_w - 1, row_h - 1, bg)
                if best[i, j]:
                    box(x + 1, y + 1, col_w - 3, row_h - 3, "none", ORANGE, 2)
                # 按背景的相对亮度切换文字颜色，使深色和浅色单元格都可读。
                rgb = np.asarray(bg[:3])
                linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
                fg = "white" if linear @ [0.2126, 0.7152, 0.0722] < 0.20 else "#071828"
                text(x + col_w / 2, y + row_h / 2, label, 12 if recall else 10.5, fg,
                     bold=best[i, j], number=True)
            i += 1
            y += row_h
        y += gap
    note = "同一个正文块被不同问题命中时，按问题分别计数。" if not recall else "每道题的召回率为该题命中的标注块数除以该题全部标注块数。"
    text(pad, bottom + 18, f"Top K 表示每题取回的正文块数。{note}", 10, MUTED, "left")
    fig.savefig(path, format="png")
    fig.clear()


def plot_results(rows, output):
    """输出两张模型 × Top K 热力图。支持原始记录及从汇总 CSV 读出的记录。"""
    table = {}
    for row in rows:
        key = ((row["alias"], int(row["dimensions"])), int(row["top_k"]))
        if key in table:
            raise ValueError(f"重复评测结果 {key}")
        table[key] = row
    ks = sorted({k for _, k in table})
    order = {name: i for i, name in enumerate(MODEL_ORDER)}
    keys = sorted({key for key, _ in table}, key=lambda x: (order.get(x[0], len(order)), *x))
    if not keys or len(table) != len(keys) * len(ks):
        raise ValueError("缺少评测结果，请检查各模型和维度的 Top K 记录。")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with rc_context({"font.family": chinese_font()}):
        _draw(table, keys, ks, "mean_recall", output / "01_mean_recall.png")
        _draw(table, keys, ks, "hit_count", output / "02_hit_count.png")
