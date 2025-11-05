from playwright.sync_api import sync_playwright
import os, time, re, base64

# === SETTINGS ===
BASE_URL = "https://chat.openai.com"
SAVE_DIR = "chatgpt_backup"
CHAT_DIR = os.path.join(SAVE_DIR, "chats")
PROJECT_DIR = os.path.join(SAVE_DIR, "projects")
os.makedirs(CHAT_DIR, exist_ok=True)
os.makedirs(PROJECT_DIR, exist_ok=True)


def safe_name(name: str) -> str:
    """Make a filename safe for saving."""
    return re.sub(r"[^A-Za-z0-9_.() -]+", "_", name.strip())[:100] or "untitled"


def save_chat_as_pdf(page, title):
    """Export current chat as PDF."""
    file_path = os.path.join(CHAT_DIR, f"{safe_name(title)}.pdf")
    if os.path.exists(file_path):
        print(f"⏭️ Skipping existing chat: {file_path}")
        return
    page.pdf(path=file_path, format="A4")
    print(f"💬 Saved chat: {file_path}")




def save_chat_as_html(page, title):
    """Save full visible chat as HTML."""
    file_path = os.path.join(CHAT_DIR, f"{safe_name(title)}.html")
    if os.path.exists(file_path):
        print(f"⏭️ Skipping existing chat: {file_path}")
        return

    # Scroll chat container to load all messages
    print("   ↳ Scrolling chat to top for full content...")
    for _ in range(200):  # increase if chats are very long
        page.evaluate("""
            const chat = document.querySelector('[data-testid="conversation-turns"]');
            if (chat) chat.scrollTop = 0;
        """)
        time.sleep(0.05)

    html_content = page.content()
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"💬 Saved chat as HTML: {file_path}")



def download_project_files(page, project_name):
    """Download files listed in a ChatGPT Project."""
    folder = os.path.join(PROJECT_DIR, safe_name(project_name))
    os.makedirs(folder, exist_ok=True)
    time.sleep(3)

    files = page.query_selector_all('a[download]')
    if not files:
        print(f"⚠️ No downloadable files found in project: {project_name}")
        return

    for link in files:
        url = link.get_attribute("href")
        filename = link.get_attribute("download") or "file"
        path = os.path.join(folder, safe_name(filename))
        if os.path.exists(path):
            print(f"⏭️ Skipping existing file: {path}")
            continue

        try:
            # Fetch file as base64 via JavaScript
            js_fetch = """
                url => fetch(url)
                    .then(r => r.blob())
                    .then(b => new Promise(res => {
                        const reader = new FileReader();
                        reader.onload = () => res(reader.result.split(',')[1]);
                        reader.readAsDataURL(b);
                    }))
            """
            content_b64 = page.evaluate(js_fetch, url)
            with open(path, "wb") as f:
                f.write(base64.b64decode(content_b64))
            print(f"📁 Saved file: {path}")
        except Exception as e:
            print(f"❌ Failed to download {filename}: {e}")


def scroll_sidebar_to_load_all(page, pause=2, max_scrolls=200):
    """Scroll the chat sidebar to load all available chats."""
    print("🔽 Scrolling sidebar to load all chats...")
    previous_height = 0
    for i in range(max_scrolls):
        # Scroll the sidebar element
        page.evaluate("""
            const sidebar = document.querySelector('nav');
            if (sidebar) sidebar.scrollTop = sidebar.scrollHeight;
        """)
        time.sleep(pause)
        # Check how many chat links are now visible
        links = page.query_selector_all('a[href^="/c/"]')
        print(f"   Scroll {i+1}: {len(links)} chats loaded so far", end="\r")
        # If no more chats appear, stop
        height = page.evaluate("document.querySelector('nav')?.scrollHeight || 0")
        if height == previous_height:
            print(f"\n✅ Sidebar fully loaded after {i+1} scrolls.")
            break
        previous_height = height

def main():
    with sync_playwright() as p:
        # Use installed Chrome
        browser = p.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(BASE_URL)

        print("🔐 Log into ChatGPT manually, then press ENTER here once your chat list is visible.")
        input()

        # Wait until page and sidebar fully loaded
        print("⏳ Waiting for sidebar to load...")
        page.wait_for_load_state("networkidle")
        page.wait_for_selector("nav", timeout=60000)
        time.sleep(3)
        scroll_sidebar_to_load_all(page)

        # === Collect chat + project links ===
        link_elements = page.query_selector_all('a[href^="/c/"], a[href^="/projects/"]')
        items = []
        for link in link_elements:
            href = link.get_attribute("href")
            title = link.inner_text() or "untitled"
            if href:
                items.append({"href": href, "title": title})

        print(f"✅ Found {len(items)} total items (chats + projects)\n")

        # === Process each item ===
        for i, item in enumerate(items):
            href = item["href"]
            title = item["title"]
            print(f"\n➡️ [{i+1}/{len(items)}] Processing: {title} ({href})")

            try:
                page.goto(BASE_URL + href)
                page.wait_for_load_state("domcontentloaded")
                time.sleep(5)

                if href.startswith("/c/"):
                    save_chat_as_pdf(page, title)
                elif href.startswith("/projects/"):
                    download_project_files(page, title)

            except Exception as e:
                print(f"⚠️ Skipped due to error on {title}: {e}")
                continue

        browser.close()
        print(f"\n✅ Backup complete! Files saved in:\n   {os.path.abspath(SAVE_DIR)}")


if __name__ == "__main__":
    main()
