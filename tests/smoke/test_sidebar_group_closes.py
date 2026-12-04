"""A sidebar group that a person closes takes its links off the screen.

Before this was fixed, a closed group's list carried the hidden attribute and still drew every link, because the
list's own display class won over the attribute; the sidebar only ever grew until the next page was opened.
Goal of the person: fold a group away and get the short sidebar back.
As the platform administrator on the overview, with every group closed at the start, for every group in turn:
 1. it is opened by a press, and its links are expected on screen;
 2. it is closed by a press on the same control;
 3. none of that group's links may have a box on screen, and the sidebar's count of links on screen is back at
    the closed count;
 4. on the next page every group is drawn closed, with none of its links on screen.
Judged by what is drawn (a link with a box on screen), never by an attribute alone.
"""
import pytest

from .conftest import PAGE_TIMEOUT
from .test_sidebar_open_groups import _open_sidebar, _set_group, _state

pytestmark = [pytest.mark.smoke, pytest.mark.journey]


def _group(page, key):
    return [g for g in _state(page)["groups"] if g["key"] == key][0]


# requirement WR-22 (the product registers no requirement marker, so the id is a comment)
def test_a_closed_group_shows_none_of_its_links(live_server, seeded, browser):
    ctx, page, keys, layers, closed_links = _open_sidebar(live_server, seeded, browser)
    try:
        others = [k for k in keys if not k.startswith("layer_")]
        assert others and layers, "expected a group of each kind, found %s" % keys
        problems = []
        for key in keys:                                   # every group the sidebar has, one at a time
            _set_group(page, key, True)
            opened = _group(page, key)
            assert opened["open"] and opened["links"] > 0, "the harness did not open %s: %s" % (key, opened)
            _set_group(page, key, False)
            closed = _group(page, key)
            total = _state(page)["visibleLinks"]
            print("SIDEBAR CLOSE | %s | links on screen when open %d | after the closing press %d | marked open %s | "
                  "sidebar links %d, closed count %d" % (key, opened["links"], closed["links"], closed["open"], total, closed_links))
            if closed["links"] != 0:
                problems.append("%s still draws %d of its links after the closing press" % (key, closed["links"]))
            if total != closed_links:
                problems.append("after closing %s the sidebar draws %d links; with every group closed it drew %d" % (
                    key, total, closed_links))
        assert not problems, "; ".join(problems)

        # the next page: every group is drawn closed, with nothing of its own drawn
        page.goto(live_server + "/dashboard/overview", wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
        page.wait_for_timeout(1200)
        for key in keys:
            again = _group(page, key)
            assert not again["open"] and again["links"] == 0, "on the next page %s is drawn as %s" % (key, again)
    finally:
        ctx.close()
