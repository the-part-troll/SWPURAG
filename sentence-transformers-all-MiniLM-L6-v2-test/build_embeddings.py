"""在 PyCharm 中选择 SWPU_RAG 解释器并运行本文件。"""

import sys
from pathlib import Path


if __name__ == "__main__":
    # 根据脚本位置定位项目，兼容 PyCharm 的不同工作目录设置。
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from swpurag.corpus_embeddings import EmbeddingSpec, main

    # 按模型配置使用均值池化，平均值仅包含有效 token。
    spec = EmbeddingSpec(
        model_id="sentence-transformers/all-MiniLM-L6-v2",
        revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        dimensions=384,
        pooling="mean",
        padding_side="right",
        max_tokens=256,
        batch_size=16,
    )
    raise SystemExit(main(spec, __file__))

#(77503, 384)