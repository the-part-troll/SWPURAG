"""按实际导出的 CSV 表头生成中文说明。每个快照的请求明细共用一份说明。"""

from pathlib import Path

FIELDS = {
    "provider": "云端服务商。siliconflow 为硅基流动，zhipu 为智谱。",
    "model": "这组实验实际请求的模型 ID。",
    "alias": "命令行 --model 使用的模型简称，也是问句缓存的文件名前缀。",
    "dimensions": "每条向量包含的数值个数。",
    "rows": "最终矩阵行数。不同 chunk_id 各占一行，即便正文相同。",
    "unique_texts": "按正文字符串精确去重后的文本数，尚未切分。",
    "encoded_parts": "已成功编码的不同片段数。长文拆分后按片段再次去重。",
    "split_rows": "最终由多个片段合成向量的原始正文行数。",
    "split_ratio": "分段行占比，等于 split_rows 除以 rows，取值 0 到 1。",
    "minutes": "本组累计运行分钟数，等于 elapsed_seconds 除以 60。",
    "mib": "矩阵数值区大小，单位 MiB。按行数乘维度乘 4 字节再除以 1,048,576 计算。",
    "requests": "实际请求次数，含失败、重试及拆批后的各次请求。",
    "successful_requests": "通过返回值校验并保存了向量的请求次数。",
    "retryable_errors": "遇到网络错误、限流或暂时性服务异常等可重试状态的次数。",
    "size_errors": "因输入过长或批量超限而需要拆分的次数。",
    "observed_tokens": "已记录的计费用量。逐次优先取 prompt_tokens，缺失时用 total_tokens。",
    "missing_usage": "成功但缺少有效 token 统计的请求数。大于零时，已知用量可能不完整。",
    "yuan_per_million": "首次启动该组时保存的单价，单位为元 / 百万输入 token。",
    "estimated_cost_cny": "按已知用量和参考单价估算的人民币金额，免费组为零。实际扣费以平台为准。",
    "started_at": "任务首次启动的本地时间，含时区。",
    "updated_at": "最近一次更新记录的时间。完成后对应任务结束时间。",
    "rows_sha256": "共享 rows.jsonl 的完整 SHA-256，用来核验正文及行号对应关系。",
    "directory": "以语料快照为起点的结果目录相对路径。",
    "id": "本组内按执行顺序递增的请求编号，续跑后延续编号。",
    "at": "记录该次请求结果的本地时间，含时区。",
    "inputs": "本次提交给接口的文本片段数。",
    "chars": "这些片段的字符数之和，计量单位与 token 不同。",
    "detail": "HTTP 状态、服务商错误码或程序记录的简短异常说明。",
    "prompt_tokens": "服务商返回的输入 token 数。在汇总表中为已知值之和。",
    "total_tokens": "服务商返回的总 token 数。在汇总表中为已知值之和，不能与 prompt_tokens 相加。",
    "question_count": "本轮参与评测的题目数。",
    "top_k": "从每题有序候选中取前 K 个正文块进行计分。",
    "mean_recall": "逐题计算召回率后取算术平均，每题等权。",
    "avg_hits": "命中总数除以题数，单位为个 / 题。",
    "hit_ratio": "命中总数除以 relevant_pairs，按问题与正文块的配对计分。",
    "relevant_pairs": "各题正例数之和。同一块被不同问题标注时分别计数。",
    "unique_hits": "本组在本档 K 下命中的正例 ID 跨题去重后的数量。",
    "unique_relevant": "所有标注正例 ID 跨题去重后的数量。",
    "unique_hit_ratio": "unique_hits 除以 unique_relevant。",
    "qid": "题目编号，可在 questions.jsonl 中定位。",
    "question": "原始问句，不含模型专用提示。",
    "relevant_count": "该题标注正例去重后的数量。",
    "recall": "本题命中数除以本题正例数，取值 0 到 1。",
    "gold_ids": "该题标注的全部正例 chunk_id，按 ID 升序。",
    "hit_ids": "前 K 个结果中的命中 ID，按检索排名排列。",
    "missed_ids": "本题正例中未在前 K 个结果出现的 ID，按 ID 升序。",
    "ranked_chunk_ids": "本题前 K 个结果的 ID，按相似度降序，同分按 ID 升序。",
    "max_k": "只检索一次的最大 K，其余档位截取同一排名的前缀。",
    "cached": "True 表示本轮从本地读取问句向量，False 表示本轮调用了接口。",
    "query_hash": "问句矩阵数值区的 SHA-256，读取缓存时验证内容。",
    "query_api_seconds": "首次取得这一批问句向量的接口耗时，单位秒，包括重试等待。",
    "api_attempts": "取得该批问句向量时发起的请求次数，含重试。",
    "query_tokens": "取得该批问句向量时成功响应中的输入 token 数，缺失时取总 token 数。",
    "reference_cost_cny": "首次取得该批问句向量的参考费用，单位元。",
    "search_seconds": "本次本地批量打分、数值检查和取前 max_k 名的耗时，单位秒。",
    "api_plus_search_seconds": "本轮实际问句接口与本地检索合计秒数。命中缓存时仅计 search_seconds。",
}

JOB = {
    "status": "任务状态。running 为运行中，incomplete 为中断待续，completed 为完成。",
    "elapsed_seconds": "本组累计运行秒数，包含接口、重试等待、写盘和矩阵合成，不含中断后的停机时间。",
    "request_seconds": "本组所有请求从发起到返回值校验的累计秒数，已计入 elapsed_seconds。",
}
CALL = {
    "status": "ok 成功，retry 暂时性错误，too_large 输入超限，error 请求或返回值校验失败。",
    "elapsed_seconds": "截至该次请求结束时本组的累计运行秒数，不能对这列求和。",
    "request_seconds": "仅本次请求从发起到返回值校验的秒数，含网络开销。",
}


def write_help(path: Path, fields, help_dir=None):
    """同名的两种 summary.csv 通过实际表头区分。"""
    if path.stem == "requests":
        intro = "本快照下各模型、维度的 requests.csv 共用此表。每行是一次接口尝试，失败的请求也保留。"
        special = CALL
    elif "top_k" in fields and "qid" in fields:
        intro = "每行对应一个模型、一个维度、一道题和一档 K。列表中的编号是 chunk_id。"
        special = {"hit_count": "该题前 K 个结果中命中的不同正例数。"}
    elif "mean_recall" in fields:
        intro = "每行对应一个模型、一个维度和一档 K。比例按 0 到 1 保存，乘 100 后为百分数。"
        special = {"hit_count": "所有题的正例命中数之和。同一 ID 被不同题命中时分别计数。"}
    elif path.stem == "timing":
        intro = "每组记录一批问句的用时。缓存命中时仍保留首次调用的用量和耗时，本轮没有重复计费。"
        special = {}
    else:
        intro = "每行对应一个正文向量化组合。并行任务的耗时可能重叠，不能相加当作实际经过时间。"
        special = JOB
    meanings = FIELDS | special
    lines = [f"# {path.name} 字段说明", "", intro, "空白表示没有可用记录，金额估算不含优惠。", "",
             "| 字段 | 含义 |", "| --- | --- |"]
    lines.extend(f"| `{field}` | {meanings[field]} |" for field in fields)
    dest = (help_dir or path.parent) / f"{path.stem}-help.md"
    text = "\n".join(lines) + "\n"
    if not dest.exists() or dest.read_text(encoding="utf-8") != text:
        dest.write_text(text, encoding="utf-8")
