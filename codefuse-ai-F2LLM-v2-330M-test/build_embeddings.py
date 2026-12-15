"""在 PyCharm 中选择 SWPU_RAG 解释器并运行本文件。"""

import sys
from pathlib import Path


if __name__ == "__main__":
    # 根据脚本位置定位项目，兼容 PyCharm 的不同工作目录设置。
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from swpurag.corpus_embeddings import EmbeddingSpec, main

    # 右侧填充时依据 attention mask 找到最后一个有效 token。
    spec = EmbeddingSpec(
        model_id="codefuse-ai/F2LLM-v2-330M",
        revision="de3ccdfa5c7cd698e70f3161b8c211323ed41c15",
        dimensions=896,
        pooling="last",
        padding_side="right",
        max_tokens=512,
        batch_size=4,
    )
    raise SystemExit(main(spec, __file__))

#2400,5300,9h,10h
#(77503, 896)