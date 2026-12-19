"""XAutoRep desktop helper. Reporting is always reviewed and submitted by the user."""
from __future__ import annotations

import csv
import html
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "XAutoRep"
DATA_FILE = APP_DIR / "queue.json"
CATEGORIES = ["Nefret dolu davranış", "Taciz", "Şiddet içeren konuşma", "Spam", "Diğer"]


def clean_url(raw: str) -> str:
    parts = urllib.parse.urlsplit(raw.strip())
    if parts.scheme not in ("https", "http") or (parts.hostname or "").lower() not in {
        "x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"
    }:
        raise ValueError("Geçerli bir x.com veya twitter.com bağlantısı girin.")
    match = re.search(r"/status/(\d+)", parts.path)
    if not match:
        raise ValueError("Bağlantıda /status/ ve gönderi numarası bulunmalı.")
    user = parts.path.strip("/").split("/")[0]
    return f"https://x.com/{user}/status/{match.group(1)}"


def fetch_public_tweet(url: str) -> str:
    query = urllib.parse.urlencode({"url": url.replace("x.com", "twitter.com"), "omit_script": "true", "dnt": "true"})
    req = urllib.request.Request("https://publish.twitter.com/oembed?" + query,
                                 headers={"User-Agent": "XAutoRep/1.0"})
    with urllib.request.urlopen(req, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    paragraph = re.search(r"(?is)<p\b[^>]*>(.*?)</p>", payload.get("html", ""))
    if not paragraph:
        raise ValueError("Gönderi metni okunamadı; silinmiş, korumalı veya erişilemez olabilir.")
    text = re.sub(r"<br\s*/?>", "\n", paragraph.group(1), flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def ollama_draft(tweet: str, category: str, model: str) -> str:
    prompt = ("Aşağıdaki X gönderisini tarafsız ve dikkatli değerlendir. Yalnızca seçilen kategori gerçekten "
             "uygunsa, 250 karakteri aşmayan, olgusal bir Türkçe bildirim açıklaması yaz. İhlal yoksa bunu açıkça "
             "belirt ve rapor açıklaması üretme. Hakaret ekleme, iddia uydurma.\n"
             f"Kategori: {category}\nGönderi: {tweet}")
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request("http://localhost:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read().decode()).get("response", "").strip()


class XAutoRepPC(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("XAutoRep · PC")
        self.geometry("960x760")
        self.minsize(760, 620)
        self.items: list[dict] = []
        self._build_ui()
        self._load()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="XAutoRep · PC", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(root, text="Gönderiyi incele, taslak hazırla ve rapor sırasını yerel olarak yönet.",
                  foreground="#555").pack(anchor="w", pady=(2, 12))

        form = ttk.LabelFrame(root, text="Yeni taslak", padding=12)
        form.pack(fill="x")
        ttk.Label(form, text="Gönderi bağlantısı").grid(row=0, column=0, sticky="w")
        self.url_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.url_var).grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(4, 8))
        ttk.Button(form, text="Gönderiyi çek", command=self.fetch).grid(row=1, column=1, pady=(4, 8))
        ttk.Label(form, text="Kategori").grid(row=2, column=0, sticky="w")
        self.category = tk.StringVar(value=CATEGORIES[1])
        ttk.Combobox(form, textvariable=self.category, values=CATEGORIES, state="readonly", width=28).grid(row=3, column=0, sticky="w", pady=(4, 8))
        ttk.Label(form, text="Gönderi metni (gerekirse elle yapıştırın)").grid(row=4, column=0, sticky="w")
        self.tweet = tk.Text(form, height=5, wrap="word")
        self.tweet.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        ttk.Label(form, text="Açıklama · en fazla 250 karakter").grid(row=6, column=0, sticky="w")
        self.draft = tk.Text(form, height=4, wrap="word")
        self.draft.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(4, 6))
        controls = ttk.Frame(form)
        controls.grid(row=8, column=0, columnspan=2, sticky="ew")
        self.model_var = tk.StringVar(value="gemma3:1b")
        ttk.Label(controls, text="Ücretsiz yerel AI (Ollama model adı):").pack(side="left")
        ttk.Entry(controls, textvariable=self.model_var, width=18).pack(side="left", padx=6)
        ttk.Button(controls, text="Taslak hazırla", command=self.make_draft).pack(side="left", padx=4)
        ttk.Button(controls, text="Sıraya ekle", command=self.add).pack(side="right")
        form.columnconfigure(0, weight=1)

        actions = ttk.Frame(root)
        actions.pack(fill="x", pady=(12, 6))
        ttk.Label(actions, text="Rapor sırası", font=("Segoe UI", 13, "bold")).pack(side="left")
        ttk.Button(actions, text="JSON dışa aktar", command=lambda: self.export("json")).pack(side="right", padx=(6, 0))
        ttk.Button(actions, text="CSV dışa aktar", command=lambda: self.export("csv")).pack(side="right")
        self.queue = ttk.Treeview(root, columns=("category", "status", "url"), show="headings", height=9)
        self.queue.heading("category", text="Kategori")
        self.queue.heading("status", text="Durum")
        self.queue.heading("url", text="Gönderi bağlantısı")
        self.queue.column("category", width=190)
        self.queue.column("status", width=120)
        self.queue.column("url", width=400)
        self.queue.pack(fill="both", expand=True)
        self.queue.bind("<<TreeviewSelect>>", self.select_item)
        bottom = ttk.Frame(root)
        bottom.pack(fill="x", pady=(8, 0))
        ttk.Button(bottom, text="Gönderiyi X'te aç", command=self.open_selected).pack(side="left")
        ttk.Button(bottom, text="Açıklamayı kopyala", command=self.copy_selected).pack(side="left", padx=6)
        ttk.Button(bottom, text="Raporladım olarak işaretle", command=self.mark_done).pack(side="left")
        ttk.Button(bottom, text="Seçileni sil", command=self.delete_selected).pack(side="right")
        ttk.Label(root, text="Güvenli kullanım: karar ve X'te gönderme adımı daima sizde; toplu veya otomatik rapor gönderimi yoktur.",
                  foreground="#8a3b12", wraplength=900).pack(anchor="w", pady=(10, 0))

    def _load(self):
        try:
            self.items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.items = []
        self._refresh()

    def _save(self):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")

    def _on_close(self):
        self._save()
        self.destroy()

    def _refresh(self):
        self.queue.delete(*self.queue.get_children())
        for item in self.items:
            self.queue.insert("", "end", iid=item["id"], values=(item["category"], "Tamamlandı" if item["done"] else "Bekliyor", item["url"]))

    def _thread(self, work, success, label):
        def run():
            try:
                result = work()
                self.after(0, lambda: success(result))
            except Exception as exc:
                self.after(0, lambda error=str(exc): messagebox.showerror(label, error))
        threading.Thread(target=run, daemon=True).start()

    def fetch(self):
        try:
            url = clean_url(self.url_var.get())
        except ValueError as exc:
            messagebox.showerror("Bağlantı", str(exc)); return
        self.url_var.set(url)
        self._thread(lambda: fetch_public_tweet(url), lambda text: (self.tweet.delete("1.0", "end"), self.tweet.insert("1.0", text)), "Gönderi alınamadı")

    def make_draft(self):
        text = self.tweet.get("1.0", "end").strip()
        model = self.model_var.get().strip()
        if not text or not model:
            messagebox.showinfo("Yerel AI", "Önce gönderi metnini ekleyin ve Ollama model adı girin."); return
        self._thread(lambda: ollama_draft(text, self.category.get(), model),
                     lambda result: (self.draft.delete("1.0", "end"), self.draft.insert("1.0", result)),
                     "Yerel AI kullanılamadı")

    def add(self):
        try:
            url = clean_url(self.url_var.get())
        except ValueError as exc:
            messagebox.showerror("Bağlantı", str(exc)); return
        text = self.draft.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Açıklama", "Sıraya eklemeden önce açıklama taslağı yazın."); return
        if len(text) > 250:
            messagebox.showerror("Karakter sınırı", f"Açıklama {len(text)} karakter. 250 veya altına kısaltın."); return
        if any(item["url"] == url for item in self.items):
            messagebox.showinfo("Rapor sırası", "Bu gönderi zaten sırada."); return
        self.items.insert(0, {"id": datetime.now(timezone.utc).isoformat(), "url": url,
                              "category": self.category.get(), "tweet": self.tweet.get("1.0", "end").strip(),
                              "text": text, "date": datetime.now(timezone.utc).isoformat(), "done": False})
        self._save(); self._refresh()

    def _selected(self):
        selection = self.queue.selection()
        return next((x for x in self.items if selection and x["id"] == selection[0]), None)

    def select_item(self, _event=None):
        item = self._selected()
        if item:
            self.url_var.set(item["url"]); self.category.set(item["category"])
            self.tweet.delete("1.0", "end"); self.tweet.insert("1.0", item.get("tweet", ""))
            self.draft.delete("1.0", "end"); self.draft.insert("1.0", item["text"])

    def open_selected(self):
        item = self._selected()
        if item: webbrowser.open(item["url"])

    def copy_selected(self):
        item = self._selected()
        if item:
            self.clipboard_clear(); self.clipboard_append(item["text"]); self.update()

    def mark_done(self):
        item = self._selected()
        if item:
            item["done"] = True; self._save(); self._refresh()

    def delete_selected(self):
        item = self._selected()
        if item:
            self.items.remove(item); self._save(); self._refresh()

    def export(self, kind):
        path = filedialog.asksaveasfilename(defaultextension="." + kind,
              filetypes=[("JSON", "*.json")] if kind == "json" else [("CSV", "*.csv")])
        if not path: return
        if kind == "json":
            Path(path).write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=["url", "category", "tweet", "text", "date", "done"])
                writer.writeheader()
                for item in self.items: writer.writerow({key: item.get(key, "") for key in writer.fieldnames})
        messagebox.showinfo("Dışa aktarıldı", f"Dosya kaydedildi:\n{path}")


if __name__ == "__main__":
    XAutoRepPC().mainloop()
