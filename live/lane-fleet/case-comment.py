# case-comment.py (L9, XO ruling 04:3xZ): add one comment to AWS Support case 179608800200258 in member account
# 000000000000 through the console, headless, with a one-hour STS federation sign-in (no IAM/Orgs change).
# The sign-in URL and credentials live only in this process's memory: never printed, logged, written or put on argv.
# Errors are reported by exception CLASS only (messages can carry the URL).
#   pw/bin/python -I case-comment.py discover     -> open the case, screenshot, list buttons/textareas (posts nothing)
#   pw/bin/python -I case-comment.py post         -> reply with TEXT, submit, reload, confirm the text shows
import json, os, sys, urllib.parse, urllib.request
import boto3
from playwright.sync_api import sync_playwright

MODE = sys.argv[1] if len(sys.argv) > 1 else "discover"
CASE = "179608800200258"
TEXT = ("Please expedite: two c7i.24xlarge build hosts are waiting on this increase "
        "(L-1216C47A, ap-southeast-2, 5 -> 256).")
OUT = "/var/tmp/lane-fleet/case-shots"; os.makedirs(OUT, mode=0o700, exist_ok=True); os.umask(0o077)
SEND_RE = os.environ.get("L9_SEND_RE", "^send")
DEST = f"https://support.console.aws.amazon.com/support/home?region=us-east-1#/case/?displayId={CASE}&language=en"

def signin_url():
    c = boto3.Session(profile_name="ExampleOrg-devbuild").get_credentials().get_frozen_credentials()
    sess = json.dumps({"sessionId": c.access_key, "sessionKey": c.secret_key, "sessionToken": c.token})
    q = urllib.parse.urlencode({"Action": "getSigninToken", "Session": sess})
    with urllib.request.urlopen("https://signin.aws.amazon.com/federation?" + q, timeout=30) as r:
        tok = json.load(r)["SigninToken"]
    return "https://signin.aws.amazon.com/federation?" + urllib.parse.urlencode(
        {"Action": "login", "Issuer": "nostromo-l9", "Destination": DEST, "SigninToken": tok})

def shot(page, name):
    p = f"{OUT}/{name}.png"; page.screenshot(path=p, full_page=True); os.chmod(p, 0o600); print("shot", p)

def main():
    try:
        url = signin_url()
    except Exception as e:
        print("STOP: federation failed:", type(e).__name__); return 2
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        try:
            page = b.new_page(viewport={"width": 1400, "height": 1000})
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print("STOP: sign-in navigation failed:", type(e).__name__); return 2
            del url
            page.wait_for_timeout(15000)
            print("title:", page.title()); shot(page, f"{MODE}-1-case")
            if CASE not in page.content():
                print("NOTE: case id not in page yet; waiting"); page.wait_for_timeout(15000); shot(page, f"{MODE}-1b-case")
            btns = [t.strip() for t in page.locator("button").all_inner_texts() if t.strip()]
            print("buttons:", btns[:40]); print("textareas:", page.locator("textarea").count())
            labels = page.eval_on_selector_all("button", "els => els.map(e => (e.getAttribute('aria-label')||'') + '|' + (e.getAttribute('data-testid')||'') + '|' + (e.disabled?'dis':'')).filter(x => x !== '||')")
            print("button labels tail:", labels[-25:])
            if MODE != "post":
                return 0
            before = page.content().count("Please expedite: two c7i.24xlarge")
            import re
            page.locator("textarea").first.fill(TEXT); page.wait_for_timeout(1500); shot(page, "post-3-filled")
            page.get_by_role("button", name=re.compile(SEND_RE, re.I)).first.click(); page.wait_for_timeout(10000); shot(page, "post-4-submitted")
            page.reload(wait_until="domcontentloaded"); page.wait_for_timeout(15000); shot(page, "post-5-readback")
            after = page.content().count("Please expedite: two c7i.24xlarge")
            print(f"READBACK comment occurrences before={before} after={after}")
            return 0 if after > before else 1
        except Exception as e:
            print("STOP: browser step failed:", type(e).__name__); return 2
        finally:
            b.close(); print("browser closed")

sys.exit(main())
