"""人能读懂的目录名用于查找。真正的版本比对使用清单里的完整签名。"""

import json
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent


def available(parent, name):
    """同秒内创建多个批次时加序号，避免覆盖已有结果。"""
    path = parent / name
    i = 1
    while path.exists():
        i += 1
        path = parent / f"{name}-{i:02d}"
    return path


def dated_folder(parent, suffix=""):
    return available(parent, datetime.now().strftime("%Y%m%d-%H%M%S") + suffix)


def snapshots(experiment):
    for file in experiment.glob("*/corpus.json"):
        yield file.parent, json.loads(file.read_text(encoding="utf-8-sig"))


def corpus_folder(experiment, sha, limit, preferred=None):
    # 先按内容定位旧任务。日期变化、样本与全库行数恰好相等都不影响续跑。
    for folder, info in snapshots(experiment):
        if info["rows_sha256"] == sha and info["limit"] == limit:
            return folder
    # 获取写锁可能跨秒。预览位置仍然可用时沿用它。
    if preferred is not None and not preferred.exists():
        return preferred
    return dated_folder(experiment, "-full" if limit is None else f"-sample{limit}")


def resolve_snapshot(arg=None):
    """评测和绘图共用入口，默认选择 baseline 最新全库快照。"""
    if arg is not None:
        folder = (BASE / arg).resolve(strict=True)
    else:
        folders = [(info["created_at"], folder) for folder, info in snapshots(BASE / "outputs" / "baseline")
                   if info["limit"] is None]
        if not folders:
            raise FileNotFoundError("未找到 baseline 全库快照，请用 --snapshot 指定现有目录。")
        folder = max(folders)[1]
    if not (folder / "corpus.json").is_file():
        raise FileNotFoundError(f"快照缺少 corpus.json，请检查 {folder}")
    return folder
