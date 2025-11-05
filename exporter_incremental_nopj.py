from playwright.sync_api import sync_playwright
import os, time, re, base64

# === SETTINGS ===
BASE_URL = "https://chat.openai.com"
SAVE_DIR = "chatgpt_backup"
CHAT_DIR = os.path.join(SAVE_DIR, "chats")
PROJECT_DIR = os.path.join(SAVE_DIR, "projects")
os.makedirs(CHAT_DIR, exist_ok=True)
os.makedirs(PROJECT_DIR, exist_ok=True)


# ---------- Utilities ----------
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
    """Download all chats from within a GPT Project (/g/.../project)."""
    folder = os.path.join(PROJECT_DIR, safe_name(project_name))
    os.makedirs(folder, exist_ok=True)

    print(f"   🔍 Scanning chats inside project '{project_name}'...")

    # Wait a moment for project page to fully load
    page.wait_for_load_state("domcontentloaded")
    time.sleep(2)

    # Find all internal chats for this project
    chats = page.query_selector_all('a[href^="/g/"][href*="/c/"]')
    chat_links = []
    seen = set()
    for c in chats:
        href = c.get_attribute("href") or ""
        if href and href not in seen:
            seen.add(href)
            title = (c.inner_text() or "").strip() or href.rsplit("/", 1)[-1]
            chat_links.append({"href": href, "title": title})

    if not chat_links:
        print(f"   ⚠️ No chats found inside project '{project_name}'.")
        return

    print(f"   ✅ Found {len(chat_links)} chats in '{project_name}'.")

    # Loop through each chat inside the project and save as HTML
    for i, chat in enumerate(chat_links, 1):
        href, title = chat["href"], chat["title"]
        print(f"   ➡️ [{i}/{len(chat_links)}] Chat: {title}")
        try:
            page.goto(BASE_URL + href)
            page.wait_for_load_state("domcontentloaded")
            time.sleep(3)

            # Save chat HTML (reusing your save_chat_as_html)
            file_path = os.path.join(folder, f"{safe_name(title)}.html")
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(page.content())
            print(f"      💬 Saved chat: {file_path}")
        except Exception as e:
            print(f"      ⚠️ Failed to save chat {title}: {e}")
            continue


# ---------- Chat Processing ----------
def process_visible_chats(page, processed):
    """Process all currently visible chats (HTML export)."""
    # 1️⃣  Snapshot hrefs/titles first (no live handles)
    link_elements = page.query_selector_all('a[href^="/c/"]')
    items = []
    for link in link_elements:
        href = link.get_attribute("href")
        title = link.inner_text() or "untitled"
        if href:
            items.append({"href": href, "title": title})

    # 2️⃣  Now iterate through that static list
    new = 0
    for item in items:
        href, title = item["href"], item["title"]
        if href in processed:
            continue
        processed.add(href)
        new += 1
        try:
            page.goto(BASE_URL + href)
            page.wait_for_load_state("domcontentloaded")
            time.sleep(4)
            save_chat_as_html(page, title)
        except Exception as e:
            print(f"⚠️ Error processing chat {title}: {e}")
            continue
    print(f"✅ Processed {new} new chats (total {len(processed)})")



def incremental_scroll_and_save(page, processed, max_rounds=500):
    """Continuously scrolls sidebar up/down to load all chats incrementally."""
    no_new_count = 0
    last_total = 0

    for round_idx in range(1, max_rounds + 1):
        print(f"\n🔽 Scroll round {round_idx}")

        # Process visible chats first
        process_visible_chats(page, processed)
        total = len(processed)

        # Try to scroll down fully
        page.evaluate("""
            const sidebar = document.querySelector('nav');
            if (sidebar) sidebar.scrollTop = sidebar.scrollHeight;
        """)
        time.sleep(2)

        # Then scroll back to top to trigger lazy-load (ChatGPT's list loads previous batches this way)
        page.evaluate("""
            const sidebar = document.querySelector('nav');
            if (sidebar) sidebar.scrollTop = 0;
        """)
        time.sleep(2)

        # Count new visible links
        visible_links = [
            link.get_attribute("href")
            for link in page.query_selector_all('a[href^="/c/"]')
            if link.get_attribute("href")
        ]
        new_links = [h for h in visible_links if h not in processed]

        # Stop if no change in total chats for two consecutive rounds
        if total == last_total and not new_links:
            no_new_count += 1
            if no_new_count >= 2:
                print("✅ No new chats after multiple scroll cycles, stopping.")
                break
        else:
            no_new_count = 0

        last_total = total

    print(f"✅ Finished scrolling, total chats saved: {len(processed)}")
    

# ---------- Project Processing ----------
def process_all_projects(page):
    """Find and back up all GPT Projects under /g/…/project URLs."""
    print("🧩 Searching for GPT Projects...")

    seen = set()
    projects = []

    # Try to open the GPTs page (which lists all your custom GPTs)
    try:
        page.goto(BASE_URL + "/gpts", wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle")
        time.sleep(3)
    except Exception:
        pass

    print("🔎 Scanning for GPT Projects (scrolling)...")
    for i in range(1, 600):
        links = page.query_selector_all('a[href^="/g/"][href$="/project"]')
        new = 0
        for link in links:
            href = link.get_attribute("href") or ""
            title = (link.inner_text() or "").strip() or href.rsplit("/", 1)[-1]
            if href and href not in seen:
                seen.add(href)
                projects.append({"href": href, "title": title})
                new += 1

        # Scroll the main page down to load more GPTs
        page.evaluate("""
            const main = document.querySelector('main');
            if (main) main.scrollTop = main.scrollHeight;
        """)
        time.sleep(1.5)

        if new == 0:
            break

    print(f"✅ Found {len(projects)} GPT Projects")

    # Now download each one
    for idx, proj in enumerate(projects, 1):
        href, title = proj["href"], proj["title"]
        print(f"\n➡️ Project {idx}/{len(projects)}: {title}")
        try:
            page.goto(BASE_URL + href, wait_until="domcontentloaded")
            page.wait_for_load_state("networkidle")
            time.sleep(3)
            download_project_files(page, title)
        except Exception as e:
            print(f"⚠️ Error downloading project '{title}': {e}")
            continue


# ---------- Main ----------
def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(BASE_URL)

        print("🔐 Log into ChatGPT manually, then press ENTER once your chat list is visible.")
        input()

        # Wait until sidebar appears
        print("⏳ Waiting for sidebar to load...")
        page.wait_for_load_state("networkidle")
        page.wait_for_selector("nav", timeout=60000)
        time.sleep(3)

        # ✅ Step 1: Download all projects first
        #process_all_projects(page)

        # ✅ Step 2: Backup chats
        processed = set()
        incremental_scroll_and_save(page, processed)

        browser.close()
        print(f"\n✅ Backup complete! Files saved in:\n   {os.path.abspath(SAVE_DIR)}")


if __name__ == "__main__":
    main()
