# fu-run.py (L9): #84332 browser run on the worker_a dev stack (head 8f91bc48), headless Chrome 1400x900.
import sys, time; sys.path.insert(0, "/var/tmp/lane-fleet")
from playwright.sync_api import sync_playwright
import importlib; L = importlib.import_module("fu-lib")
D = "/var/tmp/l9-fu-data"
ONLY = sys.argv[1:]  # e.g. c1 c2

def open_library(page):
    L.click(page, "My Libraries"); page.wait_for_timeout(3000); L.skip_tours(page)
    page.mouse.click(468, 195); page.wait_for_timeout(4000); L.skip_tours(page)

def pick_folder(page, path):
    L.click(page, "Create or upload"); page.wait_for_timeout(1200)
    with page.expect_file_chooser(timeout=15000) as fc:
        L.click(page, "Upload folder", role="menuitem")
    fc.value.set_files(path)

def open_item(page, name):
    try:
        x, y = L.click(page, name, role="button", prefix=True)
    except RuntimeError:
        hits = page.evaluate("""(n) => [...document.querySelectorAll('flt-semantics')].filter(e => (e.getAttribute('aria-label')||e.textContent||'').trim().startsWith(n))
            .map(e => { const r = e.getBoundingClientRect(); return [r.x + Math.min(r.width/2, 200), r.y + r.height/2, r.width, r.height]; }).filter(b => b[2] > 0)""", name)
        if not hits: print("open_item: not found", name); return False
        x, y = hits[-1][0], hits[-1][1]
    page.mouse.dblclick(x, y); page.wait_for_timeout(3000); return True

def case(page, tag, path, wait_s, folder_shown):
    print("==", tag, path)
    L.shot(page, f"{tag}-1-before")
    t0 = time.time(); pick_folder(page, path)
    page.wait_for_timeout(800); L.shot(page, f"{tag}-2-during")
    page.wait_for_timeout(wait_s * 1000); L.shot(page, f"{tag}-3-after-root")
    if open_item(page, folder_shown):
        L.shot(page, f"{tag}-4-after-inside")
    print(tag, "elapsed", round(time.time() - t0, 1))
    open_library(page)

with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1400, "height": 900})
    page.on("console", lambda m: m.type in ("error",) and print("console", m.type, m.text[:200]))
    L.login(page); L.skip_tours(page); open_library(page)
    if not ONLY or "c1" in ONLY: case(page, "c1-subfolders", f"{D}/c1/Styrelse", 8, "Styrelse")
    if not ONLY or "c2" in ONLY: case(page, "c2-swedish-name", f"{D}/c2/Årsmöte Väster", 8, "Årsmöte Väster")
    if not ONLY or "c3" in ONLY: case(page, "c3-multichunk", f"{D}/c3/Stor fil", 20, "Stor fil")
    if not ONLY or "c4" in ONLY: case(page, "c4-same-name", f"{D}/c1/Styrelse", 8, "Styrelse (2)")
    if not ONLY or "c5" in ONLY:
        tag = "c5b-cancel"; print("==", tag)
        L.shot(page, f"{tag}-1-before"); pick_folder(page, f"{D}/c5/Avbryt")
        page.wait_for_timeout(2500); L.shot(page, f"{tag}-2-during-collapsed")
        page.mouse.click(1375, 840); page.wait_for_timeout(1200); L.shot(page, f"{tag}-2b-during-panel-open")
        print("buttons", [l for l in L.labels(page, 200) if "Cancel" in l or "%" in l][:10])
        try:
            print("cancel at", L.click(page, "Cancel")); page.wait_for_timeout(1500); L.shot(page, f"{tag}-3-just-cancelled")
        except RuntimeError as e:
            print("CANCEL NOT FOUND", e); L.shot(page, f"{tag}-3-no-cancel")
        page.wait_for_timeout(8000); L.shot(page, f"{tag}-4-after-root")
        if open_item(page, "Avbryt (2)"): L.shot(page, f"{tag}-5-after-inside")
    b.close()
