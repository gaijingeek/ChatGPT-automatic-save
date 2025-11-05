# quick_offline_clean.py
from playwright.sync_api import sync_playwright
import os, re

SRC = "chatgpt_backup/chats_html"          # folder with the old .html
OUT = "chatgpt_backup/cleaned_from_saved"
os.makedirs(OUT, exist_ok=True)

def safe(s): return re.sub(r'[^A-Za-z0-9_.() \-]+','_',s)[:120] or "untitled"

def extract(page):
    nodes = page.query_selector_all('[data-message-author-role]')
    msgs = []
    for n in nodes:
        role = n.get_attribute('data-message-author-role') or 'assistant'
        msgs.append((role, n.inner_html(), n.inner_text()))
    if not msgs:
        for n in page.query_selector_all('.markdown, .prose, .whitespace-pre-wrap, article'):
            msgs.append(('assistant', n.inner_html(), n.inner_text()))
    return msgs

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    ctx = browser.new_context(java_script_enabled=False)
    page = ctx.new_page()
    for name in os.listdir(SRC):
        if not name.lower().endswith(".html"): continue
        fpath = os.path.join(SRC, name)
        page.goto("file:///" + os.path.abspath(fpath).replace("\\","/"), wait_until="domcontentloaded")
        msgs = extract(page)
        base = safe(os.path.splitext(name)[0])
        out = os.path.join(OUT, base + ".txt")
        with open(out, "w", encoding="utf-8") as f:
            for role, html, text in msgs:
                who = "User" if role == "user" else "Assistant"
                f.write(f"{who}:\n{text}\n\n")
        print("✅", out)
    ctx.close(); browser.close()
