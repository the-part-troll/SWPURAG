"""四模型对照图。用无窗口的 Agg 后端输出 PNG，PyCharm 无需手动关闭图窗。"""
#本文件为evaluate_embeddings 服务
from collections import defaultdict

from matplotlib import font_manager, rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter
from matplotlib.transforms import ScaledTranslation


# 三张图共用同一图例，线条始终是黑色实线，点形、填色和数值颜色区分模型。
STYLES = {
    "Qwen/Qwen3-Embedding-0.6B": ("Qwen3-Embedding-0.6B", "o", "#1464C0"),
    "codefuse-ai/F2LLM-v2-330M": ("F2LLM-v2-330M", "s", "#BD4808"),
    "sentence-transformers/all-MiniLM-L6-v2": ("all-MiniLM-L6-v2", "^", "#08785C"),
    "shibing624/text2vec-base-chinese": ("text2vec-base-chinese", "D", "#8040AE"),
}


def chinese_font():
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "SimSun", "PingFang SC", "Noto Sans CJK SC", "WenQuanYi Zen Hei"):
        if name in installed:
            return name
    raise RuntimeError("未找到中文字体，请安装微软雅黑、黑体或 Noto Sans CJK SC 后重试。")


def point_offsets(positions, height):
    """同一 K 下给标记和备注留空。坐标、偏移和字号都用磅。"""
    order = sorted(range(len(positions)), key=positions.__getitem__)
    # 相邻点不足一个标记宽度时，围绕同一 K 并排显示，保留两条折线的真实坐标。
    groups = []
    for i in order:
        if not groups or positions[i] - positions[groups[-1][-1]] >= 11:
            groups.append([])
        groups[-1].append(i)
    dx = {i: (j - (len(group) - 1) / 2) * 11 for group in groups for j, i in enumerate(group)}

    slots = []
    for rank, i in enumerate(order):
        # 将相邻两条曲线的备注尽量放在外侧，避免盖住连线。
        direction = -1 if rank < len(order) / 2 and positions[i] > 48 else 1
        for delta in (19, -19, 37, -37, 55, -55, 73, -73):
            y = positions[i] + direction * delta
            if (9 < y < height - 9 and all(abs(y - p) >= 12 for p in positions)
                    and all(abs(y - p) >= 17 for p in slots)):
                slots.append(y)
                break
        else:
            # 多点挤在边缘时改用剩余空间最大的空位。
            slots.append(max(range(10, int(height) - 9),
                             key=lambda y: min(abs(y - p) for p in positions + slots)))
    # 数值的上下顺序始终与各点一致。
    return {i: (dx[i], y - positions[i]) for i, y in zip(order, sorted(slots), strict=True)}


def annotation(metric, row):
    if metric == "mean_recall":
        return f"{row['mean_recall']:.2%}"
    if metric == "hit_count":
        return f"{row['hit_count']} / {row['avg_hits']:.2f} / {row['hit_ratio']:.2%}"
    return f"{row['total_seconds']:.3f} s"


def draw_chart(data, ks, metric, title, subtitle, y_label, destination):
    fig = Figure(figsize=(16, 8.5), dpi=160, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0.077, 0.12, 0.9, 0.715])
    fig.text(0.077, 0.922, title, fontsize=21, weight="bold", color="#152438")
    fig.text(0.077, 0.87, subtitle, fontsize=12, color="#43556A")

    handles = []
    for model, (name, marker, color) in STYLES.items():
        values = [data[k][model][metric] for k in ks]
        ax.plot(ks, values, color="black", linestyle="-", linewidth=1.25, zorder=2)
        handles.append(Line2D([], [], label=name, color="black", linestyle="-", linewidth=1.25,
                              marker=marker, markersize=9, markerfacecolor=color, markeredgecolor="white"))
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.983, 0.977),
               frameon=False, ncols=4, fontsize=10.5, columnspacing=1.35, handlelength=2.0)

    ax.set_xlabel("Top K", fontsize=13, labelpad=10)
    ax.set_ylabel(y_label, fontsize=12, labelpad=12)
    ax.set_xticks(ks)
    # 横坐标按实际 K 值画，35 到 50 的跨度是 15 到 20 的三倍。
    ax.set_xlim(ks[0] - 3, ks[-1] + 3)
    peak = max(r[metric] for series in data.values() for r in series.values())
    ax.set_ylim(0, peak * 1.13 if peak else 1)
    if metric == "mean_recall":
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=9, integer=metric == "hit_count"))
    ax.grid(axis="y", linewidth=0.75, color="#DDE3EA")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color("#A8B4C2")
    ax.tick_params(axis="both", labelsize=11, colors="#34465C", length=0, pad=8)

    low, high = ax.get_ylim()
    height = ax.get_position().height * fig.get_figheight() * 72
    for k in ks:
        points = [data[k][model] for model in STYLES]
        ys = [r[metric] for r in points]
        offsets = point_offsets([(y - low) * height / (high - low) for y in ys], height)
        for i, row in enumerate(points):
            y = ys[i]
            _, marker, color = STYLES[row["model"]]
            dx, dy = offsets[i]
            transform = ax.transData + ScaledTranslation(dx / 72, 0, fig.dpi_scale_trans)
            ax.plot(k, y, marker=marker, markersize=9, color=color, markeredgecolor="white",
                    markeredgewidth=0.9, linestyle="none", transform=transform, zorder=4)
            ax.annotate(annotation(metric, row), xy=(k, y), xytext=(dx, dy),
                        textcoords="offset points", ha="center", va="center", fontsize=10.5,
                        color=color, weight="bold", zorder=5,
                        bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    fig.savefig(destination, dpi=fig.dpi)
    fig.clear()


def plot_results(summaries, output):
    data = defaultdict(dict)
    for row in summaries:
        data[row["top_k"]][row["model"]] = row
    ks = sorted(data)
    n = summaries[0]["question_count"]
    pairs = summaries[0]["relevant_pairs"]
    charts = [
        ("mean_recall", "平均召回率", f"逐题计算 Recall@K，再对 {n} 道问题取算术平均。",
         "平均召回率", "01_mean_recall.png"),
        ("hit_count", "正确召回的正文块数量",
         f"标注依次为  命中总数 / 平均每题命中数 / 命中占比    ·    共 {n} 道题、{pairs} 组相关标注，跨题分别计数。",
         "命中总数（个）", "02_hit_count.png"),
        ("total_seconds", f"{n} 道问题的检索总耗时",
         "每档 K 独立运行，包含问句编码、全库向量检索和返回正文块 ID。模型加载、预热与文件读写不计时。",
         "总耗时（秒）", "03_elapsed_time.png"),
    ]
    with rc_context({"font.family": chinese_font(), "axes.unicode_minus": False}):
        for metric, title, subtitle, y_label, name in charts:
            draw_chart(data, ks, metric, title, subtitle, y_label, output / name)
