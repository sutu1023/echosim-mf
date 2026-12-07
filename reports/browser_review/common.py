"""Small helpers shared by the independent browser checks."""
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def get_json(page, path):
    response = page.request.get(path)
    require(response.ok, f"GET {urlsplit(path).path} returned {response.status}")
    return response.json()


def verify_source(page, section, project, citation):
    source = section.get_by_label("材料证据")
    target = f"{urlsplit(project).path}/documents/{citation['document_id']}/pdf#page={citation['page']}"
    expect(source.get_by_role("link")).to_have_attribute("href", target)
    recorded = get_json(page, project + "/evidence/chunks/" + citation["id"])
    expect(source.locator("p")).to_have_text(recorded["text"])


def login_demo(page, base, role="复核员"):
    page.goto(base)
    return enter_demo(page, base, role)


def enter_demo(page, base, role="复核员"):
    with page.expect_response(lambda r: r.url.endswith("/api/v1/auth/demo") and r.request.method == "POST") as registration:
        page.get_by_role("button", name="以" + role + "体验").click()
    response = registration.value
    require(response.ok, f"体验登录 HTTP {response.status}")
    data = response.json()
    run_route = f"/projects/{data['project_id']}/runs/{data['run_id']}"
    expect(page).to_have_url(base.rstrip("/") + "/#" + run_route)
    return base.rstrip("/") + "/api/v1" + run_route


def stage(page, label):
    page.get_by_role("navigation", name="项目流程").get_by_role("button", name=label, exact=True).click()


def event_number(number):
    return re.compile(r"(?:#|E)\s*" + str(number) + r"(?!\d)")


def in_view(page, locator):
    box = locator.bounding_box()
    require(box is not None, "元素未渲染")
    size = page.viewport_size
    require(0 <= box["y"] < size["height"] and 0 <= box["x"] < size["width"],
            f"内容在视口外：x={box['x']:.0f}, y={box['y']:.0f}, 视口={size['width']}×{size['height']}")
    return box
