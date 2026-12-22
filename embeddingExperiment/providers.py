"""两家云端嵌入接口。仅发送正文和模型参数，错误记录不包含密钥、正文或原始响应。"""

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests


ENDPOINTS = {
    "siliconflow": "https://api.siliconflow.cn/v1/embeddings",
    "zhipu": "https://open.bigmodel.cn/api/paas/v4/embeddings",
}
KEY_NAMES = {"siliconflow": "SILICONFLOW_API_KEY", "zhipu": "ZHIPU_API_KEY"}
DIMENSIONS = (768, 1024, 1536, 2048)


@dataclass(frozen=True)
class Model:
    provider: str
    model_id: str
    dims: tuple[int, ...]      # 用户希望尝试的维度与接口支持范围的交集
    part_chars: int            # 保守的预切分字符数，不将字符数当作 token 数
    yuan_per_million: float    # 在线价估算，开始新实验前可按自己的控制台调整

    @property
    def batch_chars(self) -> int:
        return 2800 if self.provider == "zhipu" else 16000

    @property
    def directory(self) -> str:
        """保留命令行简称，磁盘目录使用模型名。"""
        return self.model_id.rsplit("/", 1)[-1]


# 价格来源、口径和日期见 README。
MODELS = {
    "qwen8b": Model("siliconflow", "Qwen/Qwen3-Embedding-8B", DIMENSIONS, 30000, 0.28),
    "qwen4b": Model("siliconflow", "Qwen/Qwen3-Embedding-4B", DIMENSIONS, 30000, 0.14),
    "qwen06b": Model("siliconflow", "Qwen/Qwen3-Embedding-0.6B", (768, 1024), 30000, 0.07),
    "m3": Model("siliconflow", "BAAI/bge-m3", (1024,), 7600, 0.0),
    "bge-zh": Model("siliconflow", "BAAI/bge-large-zh-v1.5", (1024,), 480, 0.0),
    "embedding-3": Model("zhipu", "embedding-3", (1024, 2048), 2800, 0.50),
}


def load_keys(path: Path, providers: set[str]) -> dict[str, str]:
    """仅解析需要的两项，系统环境变量优先。兼容 Windows UTF-8 BOM 和成对引号。"""
    settings = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and name.strip() in KEY_NAMES.values():
                value = value.partition(" #")[0].strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                settings[name.strip()] = value
    keys = {}
    for provider in providers:
        name = KEY_NAMES[provider]
        value = (os.environ.get(name) or settings.get(name, "")).strip()
        if not value or not value.isascii() or not value.isprintable() or " " in value:
            raise ValueError(f"请检查 {path} 或环境变量中的 {name}。")
        keys[provider] = value
    return keys


@dataclass
class Result:
    status: str               # ok / retry / too_large / error
    detail: str
    vectors: np.ndarray | None = None
    prompt_tokens: int | None = None
    total_tokens: int | None = None
    retry_after: float = 0.0


def normalize(vector: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("向量包含非有限值或长度为零")
    return (vector / norm).astype("<f4")


def parse_vectors(data, count: int, dim: int) -> np.ndarray:
    if not isinstance(data, list) or len(data) != count:
        raise ValueError("向量条数与输入条数不一致")
    matrix = np.empty((count, dim), dtype="<f4")
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("向量条目格式异常")
        idx = item.get("index")
        if type(idx) is not int or not 0 <= idx < count or idx in seen:
            raise ValueError("向量 index 缺失、越界或重复")
        seen.add(idx)
        values = item.get("embedding")
        if not isinstance(values, list) or len(values) != dim:
            raise ValueError(f"接口未返回要求的 {dim} 维向量")
        try:
            vector = np.asarray(values, dtype=np.float64)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("向量数值格式异常") from None
        if vector.shape != (dim,):
            raise ValueError("向量形状异常")
        matrix[idx] = normalize(vector)
    return matrix


def error_result(response, payload: dict) -> Result:
    status = response.status_code
    err = payload.get("error", payload)
    code = str(err.get("code", "")) if isinstance(err, dict) else ""
    # 仅记录 HTTP 状态码与数字业务码。服务商的 message 可能回显原文或凭据。
    label = f"HTTP {status}" + (f" / {code}" if code.isdecimal() and len(code) < 10 else "")
    message = str(err).lower()
    if status in (401, 403) or code in ("1001", "1002", "1003"):
        return Result("error", label + "，请核对密钥和模型权限")
    if status == 402 or code == "1113" or any(
        s in message for s in ("insufficient balance", "insufficient_quota", "余额不足", "欠费")
    ):
        return Result("error", label + "，请核对余额与额度")
    if status == 413 or (status in (400, 422) and any(s in message for s in (
        "too long", "too many inputs", "too many tokens", "max length", "maximum length",
        "input length", "context length", "context_length", "max_tokens", "token limit",
        "batch size", "exceeds the maximum", "过长", "长度超", "超出最大", "不得超过", "最多支持",
        "最大输入长度", "token数超过", "超出长度", "数量超过",
    ))):
        return Result("too_large", label)
    if status in (408, 429) or 500 <= status < 600:
        delay = response.headers.get("Retry-After", "")
        return Result("retry", label, retry_after=float(delay) if delay.isdecimal() else 0)
    return Result("error", label + "，请核对模型可用性、参数和账户状态")


def request_once(session, key: str, model: Model, dim: int, texts: list[str]) -> Result:
    """一次同步请求，不在底层自动重试，方便上层逐次记录时间和用量。"""
    if dim not in model.dims:
        raise ValueError(f"{model.model_id} 未配置 {dim} 维。")
    body = {"model": model.model_id, "input": texts}
    if model.provider == "siliconflow":
        body["encoding_format"] = "float"
    # BGE 是固定维度模型，不能传 dimensions。其余组合均直接向云端请求目标维度。
    if model.provider == "zhipu" or model.model_id.startswith("Qwen/"):
        body["dimensions"] = dim
    try:
        response = session.post(
            ENDPOINTS[model.provider], headers={"Authorization": f"Bearer {key}"},
            json=body, timeout=(10, 120), allow_redirects=False,
        )
    except requests.exceptions.SSLError:
        return Result("error", "TLS 证书校验失败")
    except requests.RequestException as exc:
        return Result("retry", type(exc).__name__)

    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    if response.status_code != 200 or payload.get("error"):
        return error_result(response, payload)

    usage = payload.get("usage")

    def tokens(field):
        n = usage.get(field) if isinstance(usage, dict) else None
        return n if type(n) is int and n > 0 else None

    result = Result("ok", "HTTP 200", prompt_tokens=tokens("prompt_tokens"),
                    total_tokens=tokens("total_tokens"))
    try:
        result.vectors = parse_vectors(payload.get("data"), len(texts), dim)
    except ValueError as exc:
        result.status, result.detail = "error", str(exc)
    return result
