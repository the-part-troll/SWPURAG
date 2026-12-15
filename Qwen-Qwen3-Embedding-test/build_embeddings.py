"""在 PyCharm 中选择 SWPU_RAG 解释器并运行本文件。"""

import sys
from pathlib import Path


if __name__ == "__main__":
    # 根据脚本位置定位项目，兼容 PyCharm 的不同工作目录设置。
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from swpurag.corpus_embeddings import EmbeddingSpec, main

    # 文档端直接输入正文。左侧填充后取最后一个有效 token 的向量。
    spec = EmbeddingSpec(
        model_id="Qwen/Qwen3-Embedding-0.6B",
        revision="97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3",
        dimensions=1024,
        pooling="last",
        padding_side="left",
        max_tokens=512,
        batch_size=4,
    )
    raise SystemExit(main(spec, __file__))

#(77503, 1024)
