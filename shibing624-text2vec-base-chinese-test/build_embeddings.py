"""在 PyCharm 中选择 SWPU_RAG 解释器并运行本文件。"""

import sys
from pathlib import Path


if __name__ == "__main__":
    # 根据脚本位置定位项目，兼容 PyCharm 的不同工作目录设置。
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from swpurag.corpus_embeddings import EmbeddingSpec, main

    # 沿用项目历史实验的 128 token 上限及有效 token 均值池化。
    spec = EmbeddingSpec(
        model_id="shibing624/text2vec-base-chinese",
        revision="183bb99aa7af74355fb58d16edf8c13ae7c5433e",
        dimensions=768,
        pooling="mean",
        padding_side="right",
        max_tokens=128,
        batch_size=8,
    )
    raise SystemExit(main(spec, __file__))

#(77503, 768)