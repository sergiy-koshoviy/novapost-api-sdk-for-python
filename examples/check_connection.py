"""Check a real Nova Poshta key by hand (this calls the real API; it is not a test).

    NOVAPOST_MODE=sandbox NOVAPOST_SANDBOX_API_KEY=... python examples/check_connection.py
"""

import sys

from novapost import NovaPostClient, NovaPostError


def main() -> int:
    try:
        with NovaPostClient.from_env() as client:
            result = client.list_divisions(country_codes=["UA"], limit=1)
    except NovaPostError as exc:
        print(f"Failed: {type(exc).__name__}: {exc}")
        return 1
    items = result.get("items", result) if isinstance(result, dict) else result
    print(f"OK ({client.mode}, {client.base_url}): {len(items)} division(s) returned")
    return 0


if __name__ == "__main__":
    sys.exit(main())
