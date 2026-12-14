import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

BAKERY_DIR = Path(__file__).resolve().parent.parent
BAKERY_PYTHON = BAKERY_DIR / ".venv" / "bin" / "python"
PORT = int(os.environ.get("PORT", "8000"))

USERNAME = os.environ.get("WAGTAIL_USERNAME", "admin")
PASSWORD = os.environ.get("WAGTAIL_PASSWORD", "changeme")


def _server_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


@pytest.fixture(scope="session")
def base_url():
    url = f"http://127.0.0.1:{PORT}"
    return url


@pytest.fixture()
def admin_page(page: Page) -> Page:
    page.goto("/admin/login/")
    page.get_by_label(re.compile("username", re.IGNORECASE)).fill(USERNAME)
    page.get_by_label(re.compile("password", re.IGNORECASE)).fill(PASSWORD)
    page.get_by_role("button", name=re.compile("sign in", re.IGNORECASE)).click()
    expect(page).to_have_url(re.compile("/admin/$"))
    return page


def count_pages_with_title(title: str) -> int:
    out = subprocess.run([
        str(BAKERY_PYTHON),
        "manage.py",
        "shell",
        "-v",
        "1",
        "-c",
        f"from wagtail.models import Page; print(Page.objects.filter(title={title!r}).count())"
    ],
        cwd=BAKERY_DIR,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return int(out.strip().splitlines()[-1])
