import os
import re
import time
from urllib.parse import urlparse

from conftest import count_pages_with_title
from playwright.sync_api import Page, Request, Route, expect

PARENT_ID = int(os.environ.get("PARENT_PAGE_ID", 60))
CREATE_PATH = f"/admin/pages/add/base/standardpage/{PARENT_ID}/"
LATENCY_MS = int(os.environ.get("LATENCY_MS", 400))

def _is_create_post(req: Request) -> bool:
    return req.method == "POST" and urlparse(req.url).path == CREATE_PATH

def is_autosave_request(req: Request) -> bool:
    return _is_create_post(req) and "application/json" in req.headers.get("accept", "")

def is_native_request(req: Request) -> bool:
    return _is_create_post(req) and "application/json" not in req.headers.get("accept", "")

def open_create_form(page: Page) -> None:
    page.goto(CREATE_PATH)
    expect(page.locator("form#page-edit-form")).to_have_attribute(
        "data-controller", re.compile("w-autosave")
    )
    # wait for autosave controller to snapshot form baseline
    page.wait_for_timeout(2_500)

def type_title(page: Page, title: str) -> None:
    page.locator("#id_title").press_sequentially(title, delay=10)

    expect(page.locator("#id_slug")).not_to_have_value("")

def click_save_draft(page: Page) -> Request:
    with page.expect_request(is_native_request) as req_info:
        with page.expect_event("load"):
            page.get_by_role("button", name="Save draft").click()

    print(f"[repro] Save draft posted to: {req_info.value.url}")

    return req_info.value

def expect_no_slug_collision(page: Page, title: str) -> None:
    slug_error = page.get_by_text(re.compile("is already in use within the parent page", re.IGNORECASE))
    form_error = page.get_by_text(re.compile("The page could not be created due to validation errors", re.IGNORECASE))

    if form_error.count() > 0:
        field_errors = [
            t.strip()
            for t in page.locator(".error-message, .w-field__errors").all_inner_texts()
            if t.strip()
        ]
        print(f"[repro] Save draft failed validation")
        print(f"[repro] Field errors: {field_errors}")
        if slug_error.count() > 0:
            print(f"[repro] Race condition detected: slug collision for title '{title}'")
            print(f"[repro] pages with this title: {count_pages_with_title(title)}")

    expect(form_error).to_have_count(0)
    expect(slug_error).to_have_count(0)
    expect(page).to_have_url(re.compile(r"/admin/pages/\d+/edit/"))
    assert count_pages_with_title(title) == 1

def test_control_save_draft_without_autosave_succeeds(admin_page: Page) -> None:
    page = admin_page
    title = f"autosave control {time.time_ns()}"

    def handler(route: Route) -> None:
        if is_autosave_request(route.request):
            route.abort()
        else:
            route.continue_()

    page.route(f"**{CREATE_PATH}", handler)
    open_create_form(page)
    type_title(page, title)
    click_save_draft(page)
    expect_no_slug_collision(page, title)

def test_save_draft_while_autosave_in_flight(admin_page: Page) -> None:
    page = admin_page
    title = f"autosave race {time.time_ns()}"

    held: dict = {}

    def handler(route: Route) -> None:
        if "route" not in held and is_autosave_request(route.request):
            response = route.fetch()
            print(f"[repro] autosave hit server: {response.status} {response.text()}")
            if not response.ok:
                route.fulfill(response=response)
                return
            held["route"], held["response"] = route, response
            return
        route.continue_()

    page.route(f"**{CREATE_PATH}", handler)
    open_create_form(page)
    type_title(page, title)

    deadline = time.monotonic() + 15
    while "route" not in held:
        assert time.monotonic() < deadline
        page.wait_for_timeout(50)

    assert count_pages_with_title(title) == 1
    assert page.locator("form#page-edit-form").get_attribute("action") == CREATE_PATH
    click_save_draft(page)

    try:
        held['route'].fulfill(response=held['response'])
    except Exception:
        pass


    expect_no_slug_collision(page, title)

def test_save_draft_on_slow_connection(admin_page: Page) -> None:
    page = admin_page
    title = f"autosave slow {time.time_ns()}"

    cdp = page.context.new_cdp_session(page)
    cdp.send("Network.enable")

    open_create_form(page)

    def set_latency(ms: int) -> None:
        cdp.send("Network.emulateNetworkConditions", {
            "offline": False,
            "latency": ms,
            "downloadThroughput": -1,
            "uploadThroughput": -1,
        })

    set_latency(LATENCY_MS)
    with page.expect_request(is_autosave_request):
        type_title(page, title)

    click_save_draft(page)
    set_latency(0)
    expect_no_slug_collision(page, title)

