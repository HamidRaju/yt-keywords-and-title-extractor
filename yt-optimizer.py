import requests
import re
from bs4 import BeautifulSoup
import tkinter as tk
from tkinter import ttk, scrolledtext, Toplevel
import threading
import time
from datetime import datetime
import json
import zipfile
import os
from collections import Counter
from PIL import Image, ImageTk
# START OF ADDED CODE (for icon path resolution and taskbar icon)
import sys
import ctypes  # For setting the taskbar icon on Windows

def get_resource_path(relative_path):
    """Get the correct path for bundled resources (e.g., logo.png) when running as an EXE."""
    if getattr(sys, 'frozen', False):  # If running as an EXE (PyInstaller)
        base_path = sys._MEIPASS  # Temporary directory where PyInstaller extracts files
    else:
        base_path = os.path.abspath(".")  # Current directory when running as a script
    return os.path.join(base_path, relative_path)
# END OF ADDED CODE

# Backend functions
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/91.0.4472.124 Safari/537.36"
}

YOUTUBE_AUTOCOMPLETE_URL = "http://suggestqueries.google.com/complete/search?client=youtube&ds=yt&q="
YOUTUBE_SEARCH_URL = "https://www.youtube.com/results?search_query="

def is_relevant_keyword(keyword, base_keyword):
    """Check if a keyword is relevant to the base keyword."""
    base_terms = base_keyword.lower().split()
    keyword_lower = keyword.lower()
    return any(term in keyword_lower for term in base_terms)

def is_english(text):
    """Check if the text contains mostly English characters."""
    try:
        text.encode('ascii')
        return True
    except UnicodeEncodeError:
        return False

def get_youtube_keywords(base_keyword, log_widget, progress_var, progress_label):
    """Scrape suggested and most searched keywords from YouTube."""
    log_widget.insert(tk.END, f"[YouTube] Scraping keywords for '{base_keyword}'...\n")
    progress_label.config(text=f"Scraping YouTube keywords for '{base_keyword}'...")
    progress_var.set(0)
    log_widget.update()
    
    # Autocomplete suggestions
    url = YOUTUBE_AUTOCOMPLETE_URL + base_keyword.replace(" ", "+")
    response = requests.get(url, headers=HEADERS)
    keywords = set()
    if response.status_code == 200:
        suggestions = re.findall(r'"([^"]*)"', response.text)
        keywords.update(s for s in suggestions if is_relevant_keyword(s, base_keyword) and is_english(s))
    progress_var.set(50)

    # Related searches from YouTube search results
    search_url = YOUTUBE_SEARCH_URL + base_keyword.replace(" ", "+")
    search_response = requests.get(search_url, headers=HEADERS)
    if search_response.status_code == 200:
        soup = BeautifulSoup(search_response.text, "html.parser")
        related_searches = soup.find_all("a", href=True)
        for related in related_searches:
            if "search_query" in related["href"]:
                related_text = related.text.strip()
                if related_text and is_relevant_keyword(related_text, base_keyword) and is_english(related_text):
                    keywords.add(related_text)
    progress_var.set(100)

    keywords = sorted(list(keywords), key=len, reverse=True)
    log_widget.insert(tk.END, f"[YouTube] Found {len(keywords)} keywords for '{base_keyword}'.\n")
    progress_label.config(text="YouTube keyword scraping completed.")
    return keywords

def get_youtube_titles_and_tags(keyword, log_widget, progress_var, progress_label):
    """Scrape titles of top 20 videos and tags from their pages."""
    log_widget.insert(tk.END, f"[YouTube] Scraping titles and tags for '{keyword}'...\n")
    progress_label.config(text=f"Scraping YouTube titles and tags for '{keyword}'...")
    progress_var.set(0)
    log_widget.update()
    
    # Step 1: Get titles and video IDs from search results
    url = YOUTUBE_SEARCH_URL + keyword.replace(" ", "+") + "&hl=en"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        log_widget.insert(tk.END, f"[YouTube] Error fetching search results: {response.status_code}\n")
        return [], [], []

    soup = BeautifulSoup(response.text, "html.parser")
    titles = []
    video_ids = []
    all_tags = set()

    script_tags = soup.find_all("script")
    for script in script_tags:
        if "ytInitialData" in str(script):
            script_text = str(script)
            break
    else:
        log_widget.insert(tk.END, "[YouTube] Could not find ytInitialData.\n")
        return [], [], []

    try:
        start = script_text.find("ytInitialData = ") + len("ytInitialData = ")
        end = script_text.rfind("};") + 1
        json_str = script_text[start:end]
        data = json.loads(json_str)

        contents = data.get("contents", {}).get("twoColumnSearchResultsRenderer", {}).get("primaryContents", {}).get("sectionListRenderer", {}).get("contents", [])
        for content in contents:
            item_section = content.get("itemSectionRenderer", {}).get("contents", [])
            for item in item_section:
                video = item.get("videoRenderer", {})
                if not video:
                    continue
                title = video.get("title", {}).get("runs", [{}])[0].get("text", "No title available")
                video_id = video.get("videoId", "")
                titles.append(title)
                video_ids.append(video_id)
                if len(titles) >= 20:
                    break
            if len(titles) >= 20:
                break
    except Exception as e:
        log_widget.insert(tk.END, f"[YouTube] Error parsing ytInitialData: {str(e)}\n")
        return [], [], []
    progress_var.set(50)

    # Step 2: Get tags from the top 5 videos
    for i, video_id in enumerate(video_ids[:5]):
        video_url = f"https://www.youtube.com/watch?v={video_id}&hl=en"
        video_response = requests.get(video_url, headers=HEADERS)
        if video_response.status_code != 200:
            log_widget.insert(tk.END, f"[YouTube] Failed to fetch video page {video_url}: Status {video_response.status_code}\n")
            continue

        video_soup = BeautifulSoup(video_response.text, "html.parser")
        keywords_meta = video_soup.find("meta", attrs={"name": "keywords"})
        if keywords_meta:
            tags = keywords_meta.get("content", "").split(",")
            for tag in tags:
                tag = tag.strip()
                if tag and is_english(tag) and tag.lower() != keyword.lower():
                    all_tags.add(tag)
        progress_var.set(50 + (i + 1) * (50 / 5))

    log_widget.insert(tk.END, f"[YouTube] Scraped {len(titles)} titles and {len(all_tags)} tags for '{keyword}'.\n")
    progress_label.config(text="YouTube titles and tags scraping completed.")
    return titles, list(all_tags), video_ids

def generate_optimized_titles(titles, keywords, log_widget):
    """Generate SEO-optimized titles to improve ranking and CTR."""
    log_widget.insert(tk.END, "[Optimizer] Generating optimized titles...\n")
    
    # Analyze keywords in titles and scraped keywords
    all_text = " ".join(titles + keywords).lower()
    words = re.findall(r'\b\w+\b', all_text)
    stop_words = {"to", "the", "and", "for", "in", "on", "with", "a", "an", "of", "is", "are", "how", "buy", "here"}
    keywords_list = [word for word in words if word not in stop_words and len(word) > 3]
    keyword_counts = Counter(keywords_list)
    top_keywords = [keyword for keyword, count in keyword_counts.most_common(3)]
    
    if not top_keywords:
        log_widget.insert(tk.END, "[Optimizer] No significant keywords found to generate titles.\n")
        return []

    # Generate titles with proven structures for ranking and CTR
    optimized_titles = []
    year = datetime.now().year
    for i in range(5):
        if i == 0:
            title = f"{top_keywords[0].title()} Guide {year}: Skyrocket Your WhatsApp Marketing!"
        elif i == 1 and len(top_keywords) > 1:
            title = f"Best {top_keywords[0].title()} Tools for WhatsApp – Boost Your CTR Now!"
        elif i == 2 and len(top_keywords) > 2:
            title = f"{top_keywords[0].title()} vs {top_keywords[2].title()}: Which Wins in {year}?"
        elif i == 3 and len(top_keywords) > 1:
            title = f"How to Use {top_keywords[1].title()} for WhatsApp Success (Step-by-Step)"
        else:
            title = f"Top {top_keywords[0].title()} Tips to Rank #1 on YouTube!"
        optimized_titles.append(title)
    
    log_widget.insert(tk.END, f"[Optimizer] Generated {len(optimized_titles)} optimized titles.\n")
    return optimized_titles

def suggest_thumbnails(titles, log_widget):
    """Suggest thumbnail ideas to improve CTR based on competitor titles."""
    log_widget.insert(tk.END, "[Optimizer] Generating thumbnail suggestions...\n")
    
    suggestions = []
    for title in titles[:5]:  # Analyze top 5 titles
        title_lower = title.lower()
        suggestion = {"title": title, "text": "", "style": ""}
        
        if "filter" in title_lower and "whatsapp" in title_lower:
            suggestion["text"] = "Filter WhatsApp Numbers FAST!"
            suggestion["style"] = "Bold red text on a green background, with a phone icon and an arrow pointing up."
        elif "bulk" in title_lower:
            suggestion["text"] = "Bulk Send Like a Pro!"
            suggestion["style"] = "Yellow text with a black outline on a blue background, with a megaphone icon."
        elif "checker" in title_lower:
            suggestion["text"] = "Check WhatsApp Numbers Now!"
            suggestion["style"] = "White text on a purple background, with a checkmark and a surprised emoji."
        else:
            suggestion["text"] = "Boost Your WhatsApp Game!"
            suggestion["style"] = "Orange text on a dark background, with a rocket emoji and sparkles."
        
        suggestions.append(suggestion)
    
    log_widget.insert(tk.END, f"[Optimizer] Generated {len(suggestions)} thumbnail suggestions.\n")
    return suggestions

# Custom dialog class
class CustomDialog(Toplevel):
    def __init__(self, parent, title, message):
        super().__init__(parent)
        self.transient(parent)
        self.title(title)
        self.configure(bg="#FFFFFF")
        try:
            self.attributes("-alpha", 1.0)
        except:
            pass

        frame = tk.Frame(self, bg="#FFFFFF")
        frame.pack(padx=20, pady=10, fill="both", expand=True)

        label = tk.Label(frame, text=message, font=("Segoe UI", 12), bg="#FFFFFF", fg="#333333")
        label.pack(pady=10)

        ok_button = tk.Button(frame, text="OK", command=self.destroy, 
                             bg="#663399", fg="#FFFFFF", font=("Segoe UI", 10, "bold"),
                             bd=0, relief="flat", activebackground="#9966CC")
        ok_button.pack(pady=5)

        self.update()
        parent_x = parent.winfo_rootx()
        parent_y = parent.winfo_rooty()
        parent_width = parent.winfo_width()
        parent_height = parent.winfo_height()
        dialog_width = self.winfo_width()
        dialog_height = self.winfo_height()
        x = parent_x + (parent_width - dialog_width) // 2
        y = parent_y + (parent_height - dialog_height) // 2
        self.geometry(f"{dialog_width}x{dialog_height}+{x}+{y}")
        self.grab_set()

# GUI setup
class YouTubeOptimizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Optimizer Pro")
        self.root.geometry("800x600")
        self.root.configure(bg="#FFFFFF")
        try:
            self.root.attributes("-alpha", 1.0)
        except:
            pass

        # Set window icon
        try:
            # START OF MODIFIED CODE (use get_resource_path to load logo.png)
            img = Image.open(get_resource_path("logo.png"))  # Updated to use get_resource_path
            # END OF MODIFIED CODE
            img = img.resize((32, 32), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self.root.iconphoto(True, photo)
            self.icon_image = photo  # Keep a reference
        except Exception as e:
            print(f"Failed to load logo.png for window icon: {e}")

        # START OF ADDED CODE (set taskbar icon on Windows)
        if sys.platform == "win32":  # Only on Windows
            try:
                # Get the window handle (hwnd) of the Tkinter window
                hwnd = self.root.winfo_id()
                # Load the icon from the EXE's resources (or from logo.ico if bundled)
                icon_path = get_resource_path("logo.ico")
                hicon = ctypes.windll.user32.LoadImageW(0, icon_path, 1, 0, 0, 0x00000010)  # LR_LOADFROMFILE
                if hicon:
                    # Set the icon for both small and large icons (taskbar and title bar)
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 0, hicon)  # WM_SETICON, ICON_SMALL
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 1, hicon)  # WM_SETICON, ICON_BIG
            except Exception as e:
                print(f"Failed to set taskbar icon: {e}")
        # END OF ADDED CODE

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("PurpleWhite.TButton", 
                        background="#663399",
                        foreground="#FFFFFF",
                        borderwidth=0, 
                        font=("Segoe UI", 12, "bold"),
                        padding=10,
                        relief="flat")
        style.map("PurpleWhite.TButton", 
                  background=[("active", "#9966CC")],
                  foreground=[("active", "#FFFFFF")])
        style.configure("PurpleWhite.Treeview", 
                        background="#F5F5F5",
                        foreground="#333333",
                        fieldbackground="#F5F5F5",
                        font=("Segoe UI", 10))
        style.configure("PurpleWhite.Treeview.Heading", 
                        background="#663399",
                        foreground="#FFFFFF",
                        font=("Segoe UI", 11, "bold"))
        style.configure("TProgressbar",
                        background="#663399",
                        troughcolor="#E8E8E8")

        main_frame = tk.Frame(root, bg="#FFFFFF", bd=0)
        main_frame.pack(pady=15, padx=15, fill="both", expand=True)

        header_frame = tk.Frame(main_frame, bg="#663399", bd=0)
        header_frame.pack(fill="x", pady=(0, 10))
        header_inner_frame = tk.Frame(header_frame, bg="#663399")
        header_inner_frame.pack(pady=10)
        title_label = tk.Label(header_inner_frame, 
                              text="YouTube Optimizer Pro", 
                              font=("Segoe UI", 22, "bold"), 
                              bg="#663399", 
                              fg="#FFFFFF")
        title_label.pack(pady=5)

        control_frame = tk.Frame(main_frame, bg="#FFFFFF", bd=0)
        control_frame.pack(fill="x", pady=10)

        input_frame = tk.Frame(control_frame, bg="#FFFFFF", bd=0)
        input_frame.pack(fill="x", padx=15, pady=5)
        tk.Label(input_frame, 
                 text="Enter Keywords (one per line):", 
                 bg="#FFFFFF", 
                 fg="#333333", 
                 font=("Segoe UI", 12)).pack(anchor="w", padx=10)
        self.keyword_text = scrolledtext.ScrolledText(input_frame, 
                                                     width=50, 
                                                     height=4, 
                                                     bg="#E8E8E8",
                                                     fg="#333333", 
                                                     insertbackground="#333333",
                                                     font=("Segoe UI", 12),
                                                     bd=0,
                                                     relief="flat")
        self.keyword_text.pack(fill="x", padx=10, pady=5)

        button_frame = tk.Frame(control_frame, bg="#FFFFFF")
        button_frame.pack(fill="x", pady=5)
        self.scrape_btn = ttk.Button(button_frame, 
                                    text="Extract Keywords", 
                                    command=self.start_scraping,
                                    style="PurpleWhite.TButton")
        self.scrape_btn.pack(side="left", padx=10)

        self.extract_btn = ttk.Button(button_frame, 
                                     text="Extract Titles/Tags", 
                                     command=self.extract_content, 
                                     state="disabled",
                                     style="PurpleWhite.TButton")
        self.extract_btn.pack(side="left", padx=10)

        self.optimize_btn = ttk.Button(button_frame, 
                                      text="Optimize Titles/Thumbnails", 
                                      command=self.optimize_content, 
                                      state="disabled",
                                      style="PurpleWhite.TButton")
        self.optimize_btn.pack(side="left", padx=10)

        self.export_btn = ttk.Button(button_frame, 
                                    text="Export Results", 
                                    command=self.export_to_zip, 
                                    state="disabled",
                                    style="PurpleWhite.TButton")
        self.export_btn.pack(side="left", padx=10)

        status_frame = tk.Frame(main_frame, bg="#FFFFFF", bd=0)
        status_frame.pack(fill="x", pady=10)
        self.progress_label = tk.Label(status_frame, 
                                      text="Ready to start...",
                                      bg="#FFFFFF", 
                                      fg="#333333", 
                                      font=("Segoe UI", 10))
        self.progress_label.pack(anchor="w", padx=10, pady=2)
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(status_frame, 
                                           orient="horizontal",
                                           variable=self.progress_var, 
                                           maximum=100, 
                                           style="TProgressbar")
        self.progress_bar.pack(fill="x", padx=10, pady=2)
        self.log_text = tk.Text(status_frame, 
                               height=4, 
                               width=100, 
                               bg="#E8E8E8",
                               fg="#333333", 
                               font=("Segoe UI", 9),
                               bd=0,
                               relief="flat")
        self.log_text.pack(fill="x", padx=10, pady=5)

        table_frame = tk.Frame(main_frame, bg="#FFFFFF", bd=0)
        table_frame.pack(fill="both", expand=True, pady=10)
        self.tree = ttk.Treeview(table_frame, 
                                columns=("Source", "Keyword", "Title", "Suggestion"), 
                                show="headings", 
                                height=15,
                                style="PurpleWhite.Treeview")
        self.tree.heading("Source", text="Source")
        self.tree.heading("Keyword", text="Keyword")
        self.tree.heading("Title", text="Title")
        self.tree.heading("Suggestion", text="Suggestion")
        self.tree.column("Source", width=100)
        self.tree.column("Keyword", width=200)
        self.tree.column("Title", width=300)
        self.tree.column("Suggestion", width=400)
        self.tree.pack(fill="both", expand=True, padx=10, pady=5)

        self.all_keywords = {}
        self.all_titles = []
        self.all_tags = {}
        self.all_sources = []
        self.input_keywords = []
        self.titles_by_keyword = {}
        self.tags_by_keyword = {}
        self.optimized_titles = {}
        self.thumbnail_suggestions = {}

    def show_custom_message(self, title, message):
        """Show a custom dialog that matches the UI."""
        dialog = CustomDialog(self.root, title, message)
        self.root.wait_window(dialog)

    def start_scraping(self):
        self.log_text.delete(1.0, tk.END)
        self.tree.delete(*self.tree.get_children())
        input_text = self.keyword_text.get(1.0, tk.END).strip()
        if not input_text:
            self.show_custom_message("Error", "Please enter valid keywords.")
            return
        self.input_keywords = [kw.strip() for kw in input_text.split("\n") if kw.strip()]
        self.scrape_btn.config(state="disabled")
        threading.Thread(target=self.scrape_keywords_thread, daemon=True).start()

    def scrape_keywords_thread(self):
        self.all_keywords = {}
        for keyword in self.input_keywords:
            keywords = get_youtube_keywords(keyword, self.log_text, self.progress_var, self.progress_label)
            self.all_keywords[keyword] = keywords
        self.extract_btn.config(state="normal")
        self.scrape_btn.config(state="normal")
        self.log_text.insert(tk.END, "All keywords extracted.\n")
        self.show_custom_message("Success", "Keyword extraction completed!\nClick 'Extract Titles/Tags' to proceed.")

    def extract_content(self):
        self.tree.delete(*self.tree.get_children())
        self.all_titles = []
        self.all_tags = {}
        self.all_sources = []
        self.titles_by_keyword = {}
        self.tags_by_keyword = {}

        for keyword in self.input_keywords:
            titles, tags, video_ids = get_youtube_titles_and_tags(keyword, self.log_text, self.progress_var, self.progress_label)
            self.titles_by_keyword[keyword] = titles
            self.tags_by_keyword[keyword] = tags
            self.all_titles.extend(titles)
            self.all_sources.extend(["YouTube"] * len(titles))
            self.all_tags[keyword] = tags

            for title in titles:
                self.tree.insert("", "end", values=("YouTube", keyword, title, "N/A"))

        self.optimize_btn.config(state="normal")
        self.export_btn.config(state="normal")
        self.log_text.insert(tk.END, "All titles and tags extracted.\n")
        self.show_custom_message("Success", "Titles and tags extracted!\nClick 'Optimize Titles/Thumbnails' to proceed.")

    def optimize_content(self):
        self.tree.delete(*self.tree.get_children())
        self.optimized_titles = {}
        self.thumbnail_suggestions = {}

        for keyword in self.input_keywords:
            titles = self.titles_by_keyword.get(keyword, [])
            keywords = self.all_keywords.get(keyword, [])
            tags = self.tags_by_keyword.get(keyword, [])

            # Generate optimized titles
            optimized_titles = generate_optimized_titles(titles, keywords, self.log_text)
            self.optimized_titles[keyword] = optimized_titles

            # Generate thumbnail suggestions
            thumbnail_suggestions = suggest_thumbnails(titles, self.log_text)
            self.thumbnail_suggestions[keyword] = thumbnail_suggestions

            # Display in the table
            for title in titles:
                self.tree.insert("", "end", values=("YouTube", keyword, title, "N/A"))
            for opt_title in optimized_titles:
                self.tree.insert("", "end", values=("Optimized Title", keyword, opt_title, "Use this title to improve ranking and CTR"))
            for suggestion in thumbnail_suggestions:
                suggestion_text = f"Text: {suggestion['text']} | Style: {suggestion['style']}"
                self.tree.insert("", "end", values=("Thumbnail Suggestion", keyword, suggestion['title'], suggestion_text))

        self.log_text.insert(tk.END, "Optimization completed.\n")
        self.show_custom_message("Success", "Optimized titles and thumbnail suggestions generated!\nClick 'Export Results' to save the data.")

    def export_to_zip(self):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        keyword_for_filename = self.input_keywords[0] if self.input_keywords else "results"
        keyword_cleaned = "".join(c for c in keyword_for_filename if c.isalnum() or c in (" ", "_")).replace(" ", "_")
        zip_filename = f"{keyword_cleaned}_results_{timestamp}.zip"
        temp_dir = "temp_export"
        os.makedirs(temp_dir, exist_ok=True)

        for keyword in self.input_keywords:
            keyword_cleaned = "".join(c for c in keyword if c.isalnum() or c in (" ", "_")).replace(" ", "_")
            filename = f"{keyword_cleaned}_results_{timestamp}.txt"
            filepath = os.path.join(temp_dir, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(f"Keywords for '{keyword}':\n")
                for kw in self.all_keywords.get(keyword, []):
                    f.write(f"- {kw}\n")
                f.write("\nTitles:\n")
                for title in self.titles_by_keyword.get(keyword, []):
                    f.write(f"[YouTube] {title}\n")
                f.write("\nTags:\n")
                for tag in self.tags_by_keyword.get(keyword, []):
                    f.write(f"- {tag}\n")
                f.write("\nOptimized Titles:\n")
                for title in self.optimized_titles.get(keyword, []):
                    f.write(f"- {title}\n")
                f.write("\nThumbnail Suggestions:\n")
                for suggestion in self.thumbnail_suggestions.get(keyword, []):
                    f.write(f"For Title: {suggestion['title']}\n")
                    f.write(f"Text: {suggestion['text']}\n")
                    f.write(f"Style: {suggestion['style']}\n\n")

        with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            for filename in os.listdir(temp_dir):
                zipf.write(os.path.join(temp_dir, filename), filename)
        os.system(f"rmdir /S /Q {temp_dir}" if os.name == "nt" else f"rm -rf {temp_dir}")
        self.show_custom_message("Success", f"Exported to {zip_filename}")

if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubeOptimizerApp(root)
    root.mainloop()