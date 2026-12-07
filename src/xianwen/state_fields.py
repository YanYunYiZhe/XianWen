"""核心提交与存档共用的凭据字段限制。"""

import re

_CREDENTIAL_FRAGMENTS = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "authorization",
    "credential",
)
_COUNTER_NAME = re.compile(r"(^|[._])(?:tokens?_count|total_tokens|tokens?)(?=$|[._])")


def is_credential_field(key: str, value: object) -> bool:
    """允许非负整数 token 计数，其余凭据名称继续拒绝。"""
    normalized = key.lower().replace("-", "_")
    if type(value) is int and value >= 0:
        normalized = _COUNTER_NAME.sub(r"\1", normalized)
    return any(fragment in normalized for fragment in _CREDENTIAL_FRAGMENTS)
