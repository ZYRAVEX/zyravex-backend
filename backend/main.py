import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI
from backend.api.login_security import router as login_security_router
from backend.api.request_limits import RequestBodyLimits
from fastapi.responses import FileResponse
from fastapi import FastAPI, HTTPException

from backend.api import device_workflow
from backend.api.auth import router as auth_router
from backend.api.onboarding import router as onboarding_router
from backend.api.password_reset import router as password_reset_router
from backend.api.roles import router as roles_router
from backend.api.support import router as support_router
from backend.api_inventory import update_api_inventory
from backend.api.admin_management import router as admin_management_router
from backend.api.consumer_dashboard import router as consumer_dashboard_router
from backend.api.webapp import install as install_webapp


TEST_DIR = Path(__file__).resolve().parent / "test"
TEST_BASE_URL = os.getenv(
    "ZYRAVEX_TEST_BASE_URL", "http://127.0.0.1:8000"
).rstrip("/")

# The frontend is mounted at /app by backend/api/webapp.py.
# ZYRAVEX_FRONTEND_BASE_URL lets you override the host (e.g. a LAN IP or domain);
# it falls back to the same base URL used for the test pages.
FRONTEND_BASE_URL = os.getenv(
    "ZYRAVEX_FRONTEND_BASE_URL", TEST_BASE_URL
).rstrip("/")
FRONTEND_ROUTES = {
    "Home": "/app/",
    "Products": "/app/#products",
    "Subscription": "/app/#pricing",
    "Sign in": "/app/#signin",
    "Sign up": "/app/#signup",
}


def print_frontend_links() -> None:
    print("\nZyravex frontend", flush=True)
    for name, route in FRONTEND_ROUTES.items():
        print(f"  {name:<13}{FRONTEND_BASE_URL}{route}", flush=True)


def print_test_page_links() -> None:
    pages = sorted(path for path in TEST_DIR.glob("*.html") if path.is_file())

    if not pages:
        print(f"No test HTML pages found in {TEST_DIR}", flush=True)
        return

    print("\nZyravex test pages", flush=True)
    for page in pages:
        if page.name == "device_workflow_test.html":
            route = "/test/device-workflow"
        else:
            route = f"/test/{quote(page.name)}"

        print(f"  {page.name}  {TEST_BASE_URL}{route}", flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    update_api_inventory(app)
    print_frontend_links()
    print_test_page_links()
    yield


app = FastAPI(title="Zyravex API", lifespan=lifespan)

app.add_middleware(RequestBodyLimits)
app.include_router(login_security_router)

app.include_router(auth_router)
app.include_router(roles_router)
app.include_router(onboarding_router)
app.include_router(password_reset_router)
app.include_router(support_router)
app.include_router(device_workflow.router)
app.include_router(admin_management_router)
app.include_router(consumer_dashboard_router)
install_webapp(app)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def serve_test_html(filename: str) -> FileResponse:
    path = (TEST_DIR / filename).resolve()

    if (
        path.parent != TEST_DIR.resolve()
        or path.suffix.lower() != ".html"
        or not path.is_file()
    ):
        raise HTTPException(status_code=404, detail="Test page not found")

    return FileResponse(path, media_type="text/html")


@app.get("/test/device-workflow", include_in_schema=False)
def device_workflow_test() -> FileResponse:
    return serve_test_html("device_workflow_test.html")


@app.get("/test/{filename}", include_in_schema=False)
def test_html_page(filename: str) -> FileResponse:
    return serve_test_html(filename)