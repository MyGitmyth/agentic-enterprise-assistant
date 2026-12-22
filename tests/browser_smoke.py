"""Real browser integration test; captures the completed scenario when requested."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:8765"
def main():
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,"WORKFLOW_DB":str(Path(tmp)/"demo.sqlite3"),"ENABLE_OLLAMA":"0"}
        server=subprocess.Popen([sys.executable,"-m","uvicorn","agentic_assistant.api:app","--host","127.0.0.1","--port","8765"],cwd=ROOT,env=env)
        try:
            for _ in range(100):
                try:
                    with urlopen(URL+"/health",timeout=1) as r:
                        if r.status==200:break
                except OSError:
                    if server.poll() is not None:raise RuntimeError("Demo server exited")
                    time.sleep(.1)
            else:raise RuntimeError("Demo server not healthy")
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"),args=["--no-sandbox"])
                page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
                errors=[]
                page.on("pageerror",lambda exc:errors.append(str(exc)))
                page.goto(URL)
                page.get_by_role("button",name="Analyze request").click()
                expect(page.locator("#workflow")).to_have_text("confirmation required")
                expect(page.locator("#result")).to_contain_text("3 business days")
                page.get_by_role("button",name="Confirm exact dates").click()
                expect(page.locator("#workflow")).to_have_text("pending approval")
                page.locator("#manager").select_option("manager-2")
                page.get_by_role("button",name="Approve request").click()
                expect(page.locator("#status")).to_contain_text("cannot decide")
                page.locator("#manager").select_option("manager-1")
                page.get_by_role("button",name="Approve request").click()
                expect(page.locator("#workflow")).to_have_text("approved")
                expect(page.locator("#balance")).to_have_text("9 days")
                expect(page.locator("#auditcount")).to_have_text("4")
                page.get_by_role("button",name="Replay submission").click()
                expect(page.locator("#status")).to_contain_text("no duplicate debit")
                expect(page.locator("#balance")).to_have_text("9 days")
                if os.getenv("BROWSER_SCREENSHOT"):
                    page.screenshot(path=os.environ["BROWSER_SCREENSHOT"],full_page=True,animations="disabled")
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"mobile overflow"
                assert not errors,errors
                browser.close()
            print("Browser scenario, screenshot, mobile overflow, and page-error checks passed.")
        finally:
            server.terminate();server.wait(timeout=10)
if __name__=="__main__":main()
