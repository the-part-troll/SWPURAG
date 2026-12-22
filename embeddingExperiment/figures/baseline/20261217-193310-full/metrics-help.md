# metrics.csv 字段说明

每行对应一个正文向量化组合。并行任务的耗时可能重叠，不能相加当作实际经过时间。
空白表示没有可用记录，金额估算不含优惠。

| 字段 | 含义 |
| --- | --- |
| `provider` | 云端服务商。siliconflow 为硅基流动，zhipu 为智谱。 |
| `model` | 这组实验实际请求的模型 ID。 |
| `dimensions` | 每条向量包含的数值个数。 |
| `rows` | 最终矩阵行数。不同 chunk_id 各占一行，即便正文相同。 |
| `unique_texts` | 按正文字符串精确去重后的文本数，尚未切分。 |
| `split_rows` | 最终由多个片段合成向量的原始正文行数。 |
| `split_ratio` | 分段行占比，等于 split_rows 除以 rows，取值 0 到 1。 |
| `encoded_parts` | 已成功编码的不同片段数。长文拆分后按片段再次去重。 |
| `requests` | 实际请求次数，含失败、重试及拆批后的各次请求。 |
| `successful_requests` | 通过返回值校验并保存了向量的请求次数。 |
| `observed_tokens` | 已记录的计费用量。逐次优先取 prompt_tokens，缺失时用 total_tokens。 |
| `missing_usage` | 成功但缺少有效 token 统计的请求数。大于零时，已知用量可能不完整。 |
| `yuan_per_million` | 首次启动该组时保存的单价，单位为元 / 百万输入 token。 |
| `estimated_cost_cny` | 按已知用量和参考单价估算的人民币金额，免费组为零。实际扣费以平台为准。 |
| `elapsed_seconds` | 本组累计运行秒数，包含接口、重试等待、写盘和矩阵合成，不含中断后的停机时间。 |
| `request_seconds` | 本组所有请求从发起到返回值校验的累计秒数，已计入 elapsed_seconds。 |
| `minutes` | 本组累计运行分钟数，等于 elapsed_seconds 除以 60。 |
| `mib` | 矩阵数值区大小，单位 MiB。按行数乘维度乘 4 字节再除以 1,048,576 计算。 |
| `started_at` | 任务首次启动的本地时间，含时区。 |
| `updated_at` | 最近一次更新记录的时间。完成后对应任务结束时间。 |
