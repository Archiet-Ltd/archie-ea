"""The sidebar stays scannable when groups are open.

Goal of the person: with several groups open, get the short sidebar back in one press, and never read two model
layers' element types at once.
As the platform administrator (the user type with the longest sidebar), with every group opened:
 1. two model layers are opened one after the other, and the first is expected to have closed;
 2. the one "Collapse all" control is pressed, and every group is expected closed, the count of links on screen
    back at the closed count, and the closed state remembered on the next page.
Judged by what is drawn on screen.
"""
import re

import pytest

from .conftest import PAGE_TIMEOUT, PASSWORD

pytestmark = [pytest.mark.smoke, pytest.mark.journey]

STATE = """
() => {
  const bars = [...document.querySelectorAll('[data-slot="sidebar"]')].filter(b => b.getClientRects().length);
  const bar = bars.sort((a, b) => b.querySelectorAll('a').length - a.querySelectorAll('a').length)[0];
  if (!bar) return null;
  const shown = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const groups = [...bar.querySelectorAll('[data-nav-key][aria-expanded]')];
  return {
    groups: groups.map(g => { const sub = document.getElementById(g.getAttribute('aria-controls') || '');
      return {key: g.getAttribute('data-nav-key'), open: g.getAttribute('aria-expanded') === 'true',
              links: sub ? [...sub.querySelectorAll('a[href]')].filter(shown).length : 0}; }),
    visibleLinks: [...bar.querySelectorAll('a[href]')].filter(shown).length,
    controls: [...bar.querySelectorAll('button, a, [role="button"]')].filter(shown).map(
      e => (e.innerText.trim() || e.getAttribute('aria-label') || e.getAttribute('title') || '').replace(/\\s+/g, ' ')),
  };
}
"""
CLOSE_ALL = re.compile(r"\b(?:collapse|close|fold|hide|minimi[sz]e)\b.*\ball\b", re.I)


def _state(page):
    state = page.evaluate(STATE)
    assert state is not None, "no sidebar element is shown; the harness cannot judge"
    return state


def _set_group(page, key, want_open):
    toggle = page.locator('[data-slot="sidebar"] [data-nav-key="%s"][aria-expanded]' % key).first
    if (toggle.get_attribute("aria-expanded") == "true") != want_open:
        toggle.click()
        page.wait_for_timeout(250)


def _open_sidebar(live_server, seeded, browser):
    """Signed in as the platform administrator on the overview, every group closed. Returns (ctx, page, keys, layers, closed link count)."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    ctx.set_default_timeout(PAGE_TIMEOUT)
    page = ctx.new_page()
    page.goto(live_server + "/account/login", wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
    page.fill("#email", seeded["emails"]["platform_admin"])
    page.fill("#password", PASSWORD)
    page.locator("#submit").dispatch_event("click")
    page.wait_for_url(lambda url: "/account/login" not in url, timeout=PAGE_TIMEOUT)
    page.goto(live_server + "/dashboard/overview", wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
    page.wait_for_timeout(1200)
    keys = [g["key"] for g in _state(page)["groups"]]
    layers = [k for k in keys if k.startswith("layer_")]
    assert len(keys) >= 5 and len(layers) >= 2, "expected the sidebar's groups and model layers, found %s" % keys
    for key in keys:                                       # a known start: every group closed
        _set_group(page, key, False)
    closed = _state(page)
    assert not [g for g in closed["groups"] if g["open"]], "groups would not close one by one: %s" % closed["groups"]
    return ctx, page, keys, layers, closed["visibleLinks"]


# requirement WR-15, second clause (the product registers no requirement marker, so the id is a comment)
def test_only_one_model_layer_is_open_at_a_time(live_server, seeded, browser):
    ctx, page, keys, layers, closed_links = _open_sidebar(live_server, seeded, browser)
    try:
        _set_group(page, layers[0], True)
        _set_group(page, layers[1], True)
        after_two = _state(page)["groups"]
        two = {g["key"]: g["open"] for g in after_two}
        shown_links = {g["key"]: g["links"] for g in after_two}
        showing = [k for k in layers if shown_links[k] > 0]     # judged by the links a person can see, not by the attribute alone
        print("SIDEBAR LAYERS | opened %s then %s | open now %s | layers showing links %s" % (
            layers[0], layers[1], [k for k in layers if two[k]], showing))
        assert shown_links[layers[1]] > 0, "the harness did not open %s: it shows no links" % layers[1]
        assert showing == [layers[1]], "after opening %s these layers show element types at once: %s" % (layers[1], showing)
        assert two[layers[1]] and not two[layers[0]], (
            "opening %s left %s open: more than one model layer's element types are shown at a time" % (layers[1], layers[0]))
    finally:
        for key in keys:
            _set_group(page, key, False)
        ctx.close()


# requirement WR-15, first clause
def test_open_sidebar_can_be_closed_in_one_press(live_server, seeded, browser):
    ctx, page, keys, layers, closed_links = _open_sidebar(live_server, seeded, browser)
    try:
        for key in keys:                                   # open every group the product lets be open
            _set_group(page, key, True)
        opened = _state(page)
        print("SIDEBAR OPEN | groups open %d of %d | visible links %d | closed count %d" % (
            len([g for g in opened["groups"] if g["open"]]), len(keys), opened["visibleLinks"], closed_links))
        assert opened["visibleLinks"] > closed_links, "opening groups showed no more links; the harness is not opening them"
        named = [c for c in opened["controls"] if CLOSE_ALL.search(c)]
        assert len(named) == 1, "expected one close-all control in the sidebar, found %d among %s" % (len(named), opened["controls"])
        page.locator('[data-slot="sidebar"]').get_by_role("button", name=CLOSE_ALL).first.click()
        page.wait_for_timeout(400)
        after = _state(page)
        assert not [g for g in after["groups"] if g["open"]], "after close-all these stayed open: %s" % [
            g["key"] for g in after["groups"] if g["open"]]
        assert after["visibleLinks"] == closed_links, "after close-all %d links show, the closed count is %d" % (
            after["visibleLinks"], closed_links)
        # the choice is remembered on the next page
        page.goto(live_server + "/risks/", wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
        page.wait_for_timeout(1200)
        own = {"risks", "impact", "compliance"}            # the group holding the page just opened may open itself
        still = [g["key"] for g in _state(page)["groups"] if g["open"] and g["key"] not in own]
        assert not still, "after a reload these groups were open again: %s" % still
    finally:
        try:
            for key in keys:
                _set_group(page, key, False)
        finally:
            ctx.close()
