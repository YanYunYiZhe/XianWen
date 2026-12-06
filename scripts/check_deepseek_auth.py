"""Check official authentication without printing credentials or generating text."""

import os

import httpx


def main() -> int:
    raw = os.environ.get("XIANWEN_MODEL_API_KEY", "")
    key = raw.strip()
    print("Endpoint: https://api.deepseek.com/models")
    print("Key configured:", bool(key))
    print("Outer whitespace removed:", raw != key)
    print("Contains whitespace:", any(c.isspace() for c in key))
    print("Contains non-ASCII characters:", not key.isascii())
    print("Includes Bearer prefix:", key.lower().startswith("bearer "))
    print("Wrapped in quotes:", key.startswith(('"', "'")))
    if not key or not key.isascii() or any(c.isspace() for c in key):
        print("Result: missing key or invalid header characters; request not sent.")
        return 2
    try:
        with httpx.Client(
            trust_env=False, timeout=20, follow_redirects=False
        ) as client:
            response = client.get(
                "https://api.deepseek.com/models",
                headers={"Authorization": f"Bearer {key}"},
            )
    except httpx.RequestError:
        print("Result: connection failed; no response body or credentials printed.")
        return 2
    print("HTTP status:", response.status_code)
    if response.status_code == 200:
        print("Result: official model-list authentication succeeded.")
        return 0
    if response.status_code == 401:
        print("Result: official endpoint rejected this environment credential.")
    else:
        print("Result: inspect this HTTP status; raw response intentionally omitted.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
