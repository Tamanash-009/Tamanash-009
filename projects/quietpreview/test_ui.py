from pathlib import Path
from playwright.sync_api import sync_playwright
import json,shutil
with sync_playwright() as playwright:
    browser=playwright.chromium.launch()
    for width in (320,390,1280):
        page=browser.new_page(viewport={"width":width,"height":900},offline=True)
        errors=[]
        page.on('pageerror',lambda error: errors.append(str(error)))
        page.goto(Path(__file__).with_name("index.html").resolve().as_uri())
        for sample in ("Health","Banking","School","Delivery"):
            page.get_by_role("button",name=sample,exact=True).click()
            assert page.locator("#flags li").count()>=1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.click("#after")
            assert page.inner_text("#message")=="Open the app to view your update."
        page.click("#clear")
        assert not page.is_visible("#card")
        page.fill("#body","<img src=x> example@example.invalid")
        assert page.locator("#message img").count()==0
        assert "Contact details" in page.inner_text("#flags")
        with page.expect_download() as download:
            page.click("#save")
        assert json.loads(download.value.path().read_text())=={"title":"New update","body":"Open the app to view your update."}
        page.click("#copy")
        page.wait_for_function("document.getElementById('feedback').textContent.includes('copied') || !document.getElementById('manual').hidden")
        assert not errors,errors
        print(width,'passed')
        page.close()
    browser.close()
