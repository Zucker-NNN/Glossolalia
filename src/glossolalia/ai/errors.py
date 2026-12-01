"""Typed AI errors shared by providers, service and UI."""

from __future__ import annotations

from enum import Enum


class AiErrorKind(str, Enum):
    CONFIG = "config"
    AUTH = "auth"
    QUOTA = "quota"
    RATE_LIMIT = "rate_limit"
    NETWORK = "network"
    TIMEOUT = "timeout"
    MODEL_NOT_FOUND = "model_not_found"
    SERVICE_UNAVAILABLE = "service_unavailable"
    BAD_RESPONSE = "bad_response"
    CANCELLED = "cancelled"
    DUPLICATE = "duplicate"
    UNKNOWN = "unknown"


_USER_MESSAGES = {
    AiErrorKind.CONFIG: "AI 配置不完整，请检查服务地址、模型与 API Key",
    AiErrorKind.AUTH: "API Key 无效或已过期",
    AiErrorKind.QUOTA: "账户额度不足",
    AiErrorKind.RATE_LIMIT: "请求过于频繁，请稍后重试",
    AiErrorKind.NETWORK: "网络连接失败，请检查网络或本地服务",
    AiErrorKind.TIMEOUT: "请求超时，请稍后重试或增大超时时间",
    AiErrorKind.MODEL_NOT_FOUND: "模型不存在，请检查模型名称或先拉取模型",
    AiErrorKind.SERVICE_UNAVAILABLE: "AI 服务不可用，请确认服务已启动",
    AiErrorKind.BAD_RESPONSE: "模型返回内容不符合预期",
    AiErrorKind.CANCELLED: "已取消生成",
    AiErrorKind.DUPLICATE: "相同请求正在生成中",
    AiErrorKind.UNKNOWN: "AI 请求失败",
}


class AiError(Exception):
    def __init__(
        self, kind: AiErrorKind, detail: str = "", *, retryable: bool = False
    ) -> None:
        self.kind = kind
        self.detail = detail
        self.retryable = retryable or kind in {
            AiErrorKind.NETWORK,
            AiErrorKind.TIMEOUT,
            AiErrorKind.SERVICE_UNAVAILABLE,
            AiErrorKind.RATE_LIMIT,
        }
        super().__init__(f"{kind.value}: {detail}" if detail else kind.value)

    @property
    def user_message(self) -> str:
        base = _USER_MESSAGES.get(self.kind, _USER_MESSAGES[AiErrorKind.UNKNOWN])
        return f"{base}（{self.detail}）" if self.detail else base

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind.value,
            "detail": self.detail,
            "retryable": self.retryable,
        }
