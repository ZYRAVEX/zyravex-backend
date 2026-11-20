from pathlib import Path

from fastapi import FastAPI

API_LIST_PATH = Path(__file__).resolve().parent.parent / "api.txt"

HTTP_METHODS = {
    "get", "post", "put", "patch", "delete", "options", "head", "trace"
}


def update_api_inventory(app: FastAPI) -> None:
    paths = app.openapi().get("paths", {})
    lines = [
        f"{method.upper()} {path}"
        for path, operations in sorted(paths.items())
        for method in sorted(operations)
        if method in HTTP_METHODS
    ]
    content = "".join(f"{line}\n" for line in lines)

    try:
        if API_LIST_PATH.read_text(encoding="utf-8") == content:
            return
    except FileNotFoundError:
        pass

    API_LIST_PATH.write_text(content, encoding="utf-8")