"""
Run this locally (on your Windows machine - it needs real internet access
to daft.ie, which the environment that wrote this script doesn't have).

Daft.ie sits behind Cloudflare bot protection, which blocks plain headless
Playwright (you'll see a "Just a moment..." page instead of real content).
This uses Patchright (a stealth-patched Playwright fork) with a real,
locally installed Chrome in headed mode - a visible Chrome window will pop
up and load the page. Don't interact with/close it manually; let the
script close it.

It loads the Daft.ie Dublin rental search page and dumps whatever
structured data it can find to daft_debug_output.json, next to this file.
That output is what scraper.py's parsing logic needs to be built against.

First-time setup (from the dublin-rent-bot folder, with the venv active):
    ..\\venv\\Scripts\\pip.exe install -r requirements.txt
    ..\\venv\\Scripts\\patchright.exe install chrome

Usage:
    ..\\venv\\Scripts\\python.exe debug_daft_structure.py
"""
import asyncio
import json
from pathlib import Path

from patchright.async_api import async_playwright

SEARCH_URL = "https://www.daft.ie/property-for-rent/dublin-city"
OUTPUT_FILE = Path(__file__).parent / "daft_debug_output.json"
USER_DATA_DIR = Path(__file__).parent / "chrome_profile"


async def main() -> None:
    async with async_playwright() as p:
        # Patchright's documented stealth setup: real Chrome, headed, a
        # persistent profile (so Cloudflare's clearance cookie can be
        # reused next run), and no custom user agent / headers - those are
        # themselves a detection signal.
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            channel="chrome",
            headless=False,
            no_viewport=True,
        )
        page = await context.new_page()

        print(f"Loading {SEARCH_URL} ...")
        await page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=30000)

        # Give Cloudflare's JS challenge a moment to resolve if one appears.
        await page.wait_for_timeout(5000)

        result = {"url": SEARCH_URL}
        title = await page.title()
        result["page_title"] = title

        next_data_script = await page.query_selector("script#__NEXT_DATA__")
        if next_data_script:
            raw = await next_data_script.inner_text()
            data = json.loads(raw)
            result["source"] = "__NEXT_DATA__"
            result["top_level_keys"] = list(data.keys())
            result["data"] = data
        else:
            # __NEXT_DATA__ wasn't found - modern Next.js (App Router) ships
            # data via inline `self.__next_f.push(...)` script calls instead
            # of one clean JSON blob. Capture those plus general page
            # context so we can figure out where the listing data lives.
            script_ids = await page.eval_on_selector_all(
                "script[id]", "els => els.map(e => e.id)"
            )
            next_f_chunks = await page.eval_on_selector_all(
                "script:not([src])",
                "els => els.map(e => e.textContent).filter(t => t && t.includes('self.__next_f'))",
            )
            html = await page.content()
            result["source"] = "not_found"
            result["script_ids_found"] = script_ids
            result["next_f_chunk_count"] = len(next_f_chunks)
            result["next_f_chunks"] = next_f_chunks[:20]
            result["html_snippet"] = html[:5000]

        await context.close()

    OUTPUT_FILE.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Saved debug output to {OUTPUT_FILE}")
    print("Page title was:", result["page_title"])

    if result["source"] == "__NEXT_DATA__":
        print("Found __NEXT_DATA__. Top-level keys:", result["top_level_keys"])
    elif result["next_f_chunk_count"]:
        print(f"Found {result['next_f_chunk_count']} self.__next_f chunks (App Router data).")
    else:
        print("Could not find __NEXT_DATA__ or __next_f chunks. Script ids:", result["script_ids_found"])


if __name__ == "__main__":
    asyncio.run(main())
