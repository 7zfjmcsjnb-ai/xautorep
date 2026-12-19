"""XAutoRep desktop app. It prepares reports; the user reviews and submits them."""
from __future__ import annotations

import csv
import email
from email.header import decode_header
from email.utils import parsedate_to_datetime, parseaddr
import html
import imaplib
import json
import math
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import keyring
except ImportError:  # The app can still run without saving credentials.
    keyring = None

APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "XAutoRep"
DATA_FILE = APP_DIR / "workspace.json"
LEGACY_DATA_FILE = APP_DIR / "queue.json"
SETTINGS_FILE = APP_DIR / "settings.json"
CATEGORIES = ["Nefret dolu davranış", "Taciz", "Şiddet içeren konuşma", "Spam", "Diğer"]
PROVIDERS = {
    "Yerel Ollama (ücretsiz)": {"id": "ollama", "base": "http://localhost:11434", "model": "gemma3:1b"},
    "OpenAI": {"id": "openai", "base": "https://api.openai.com/v1", "model": ""},
    "Anthropic": {"id": "anthropic", "base": "https://api.anthropic.com", "model": ""},
    "Google Gemini": {"id": "gemini", "base": "https://generativelanguage.googleapis.com", "model": ""},
    "OpenRouter": {"id": "openai_compatible", "base": "https://openrouter.ai/api/v1", "model": ""},
    "xAI Grok": {"id": "openai_compatible", "base": "https://api.x.ai/v1", "model": ""},
    "Özel OpenAI uyumlu": {"id": "openai_compatible", "base": "", "model": ""},
}
KEYRING_SERVICE = "XAutoRep"


def provider_secret_key(provider_name: str) -> str:
    return "ai." + re.sub(r"[^a-z0-9]+", "_", provider_name.casefold()).strip("_")


def clean_url(raw: str) -> str:
    parts = urllib.parse.urlsplit(raw.strip())
    if parts.scheme not in ("https", "http") or (parts.hostname or "").lower() not in {
        "x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"
    }:
        raise ValueError("Geçerli bir x.com veya twitter.com bağlantısı girin.")
    match = re.search(r"/status/(\d+)", parts.path)
    if not match:
        raise ValueError("Gönderi bağlantısında /status/ ve gönderi numarası bulunmalı.")
    user = parts.path.strip("/").split("/")[0]
    return f"https://x.com/{user}/status/{match.group(1)}"


def target_from_url(url: str) -> str:
    try:
        return "@" + urllib.parse.urlsplit(url).path.strip("/").split("/")[0]
    except (IndexError, ValueError):
        return ""


def fetch_public_post(url: str) -> str:
    query = urllib.parse.urlencode({"url": url.replace("x.com", "twitter.com"), "omit_script": "true", "dnt": "true"})
    req = urllib.request.Request("https://publish.twitter.com/oembed?" + query,
                                 headers={"User-Agent": "XAutoRep/1.1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    paragraph = re.search(r"(?is)<p\b[^>]*>(.*?)</p>", payload.get("html", ""))
    if not paragraph:
        raise ValueError("Gönderi metni alınamadı; silinmiş, korumalı veya erişilemez olabilir.")
    text = re.sub(r"<br\s*/?>", "\n", paragraph.group(1), flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _request_json(url: str, body: dict, headers: dict | None = None, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"AI servisi HTTP {exc.code}: {detail}") from exc


def ai_complete(provider_name: str, model: str, base_url: str, api_key: str, prompt: str) -> str:
    provider = PROVIDERS[provider_name]["id"]
    base = base_url.strip().rstrip("/")
    if not model.strip():
        raise ValueError("Ayarlar sekmesinde model adını girin.")
    if provider != "ollama" and not api_key:
        raise ValueError("Seçili sağlayıcının API anahtarı eksik. Anahtar yalnızca Windows kimlik kasasında saklanır.")
    if provider == "ollama":
        data = _request_json(base + "/api/generate", {"model": model, "prompt": prompt, "stream": False})
        result = data.get("response", "")
    elif provider == "anthropic":
        data = _request_json(base + "/v1/messages", {
            "model": model, "max_tokens": 700, "messages": [{"role": "user", "content": prompt}]
        }, {"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        result = "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text")
    elif provider == "gemini":
        url = base + f"/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
        data = _request_json(url, {"contents": [{"parts": [{"text": prompt}]}]})
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        result = "".join(x.get("text", "") for x in parts)
    else:
        data = _request_json(base + "/chat/completions", {
            "model": model, "messages": [{"role": "user", "content": prompt}]
        }, {"Authorization": "Bearer " + api_key})
        result = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if not str(result).strip():
        raise RuntimeError("AI sağlayıcısından boş yanıt geldi.")
    return str(result).strip()


def draft_prompt(kind: str, target: str, category: str, content: str) -> str:
    return ("Bu içerik için yalnızca tarafsız ve olgusal bir rapor açıklama taslağı hazırla. İçeriğin gerçekten "
            "kural ihlali olup olmadığını kesin hüküm gibi sunma. İhlal görünmüyorsa bunu belirt ve rapor yazısı üretme. "
            "Kişiye saldırma, niyet uydurma, kabul edilme olasılığı veya moderasyon sonucunu etkilemeye çalışma. "
            "En fazla 250 karakter. Türkçe yanıtla.\n"
            f"Tür: {kind}\nHedef hesap: {target}\nKullanıcının seçtiği kategori: {category}\nİçerik:\n{content}")


def decode_header(value: str) -> str:
    pieces = []
    for part, charset in decode_header(value or ""):
        if isinstance(part, bytes):
            pieces.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            pieces.append(part)
    return "".join(pieces)


def message_text(msg) -> str:
    chunks = []
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_type() not in ("text/plain", "text/html"):
            continue
        data = part.get_payload(decode=True)
        if data is None:
            continue
        text = data.decode(part.get_content_charset() or "utf-8", errors="replace")
        if part.get_content_type() == "text/html":
            text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
            text = re.sub(r"<[^>]+>", " ", text)
        chunks.append(html.unescape(text))
    return "\n".join(chunks)


def detect_outcome(subject: str, body: str) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", (subject + " " + body).casefold())
    accepted = ["we took action", "we have taken action", "action was taken", "content has been removed",
                "account has been suspended", "işlem yaptık", "işlem uyguladık", "içerik kaldırıldı",
                "hesap askıya alındı", "hesabını askıya aldık"]
    rejected = ["we didn't find a violation", "we did not find a violation", "no violation was found",
                "does not violate our rules", "unable to take action", "ihlal bulmadık",
                "kurallarımızı ihlal etmiyor", "işlem yapamayacağız", "ihlal tespit edilmedi"]
    for phrase in accepted:
        if phrase in text:
            return "accepted", phrase
    for phrase in rejected:
        if phrase in text:
            return "rejected", phrase
    return "unknown", "Karar ifadesi tanınmadı"


def local_report_summary(items: list[dict]) -> dict:
    """Local-only Naive Bayes summary; never used to submit or optimize reports."""
    labeled = [x for x in items if x.get("outcome") in ("accepted", "rejected")]
    accepted = sum(x["outcome"] == "accepted" for x in labeled)
    rejected = len(labeled) - accepted
    token_counts = {"accepted": Counter(), "rejected": Counter()}
    for item in labeled:
        tokens = re.findall(r"[\wğüşöçıİĞÜŞÖÇ]{3,}", (item.get("text", "") + " " + item.get("content", "")).casefold())
        token_counts[item["outcome"]].update(set(tokens))
    return {"labeled": len(labeled), "accepted": accepted, "rejected": rejected,
            "signals": token_counts, "categories": Counter(x.get("category", "Diğer") for x in labeled)}


def local_prediction(items: list[dict], content: str, description: str, category: str) -> tuple[float, int] | None:
    """Small Laplace-smoothed Naive Bayes model over previous report descriptions."""
    labeled = [x for x in items if x.get("outcome") in ("accepted", "rejected") and x.get("text", "").strip()]
    groups = {label: [x for x in labeled if x.get("outcome") == label] for label in ("accepted", "rejected")}
    if min(map(len, groups.values())) < 2:
        return None
    vocab = set()
    tokenized = {}
    for label, records in groups.items():
        tokenized[label] = []
        for item in records:
            tokens = set(re.findall(r"[\wğüşöçıİĞÜŞÖÇ]{3,}", (item.get("text", "") + " " + item.get("category", "")).casefold()))
            vocab.update(tokens); tokenized[label].append(tokens)
    probe = set(re.findall(r"[\wğüşöçıİĞÜŞÖÇ]{3,}", (description + " " + category).casefold())) & vocab
    if not probe:
        return 0.5, len(labeled)
    log_scores = {}
    total = len(labeled)
    for label, records in groups.items():
        logp = math.log((len(records) + 1) / (total + 2))
        denominator = len(records) + 2
        for token in probe:
            frequency = sum(token in row for row in tokenized[label])
            logp += math.log((frequency + 1) / denominator)
        log_scores[label] = logp
    delta = max(min(log_scores["accepted"] - log_scores["rejected"], 20), -20)
    return 1 / (1 + math.exp(-delta)), total


class XAutoRepPC(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("XAutoRep · PC")
        self.geometry("1240x860")
        self.minsize(1000, 700)
        self.configure(bg="#f3f5f9")
        self.items: list[dict] = []
        self.mail_events: list[dict] = []
        self.settings: dict = {}
        self.busy = False
        self._style()
        self._load()
        self._build_ui()
        self._refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(900_000, self._auto_sync)

    def _style(self):
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TNotebook", background="#f3f5f9", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 10), font=("Segoe UI", 10, "bold"))
        style.configure("Treeview", rowheight=30, font=("Segoe UI", 9), background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), padding=(8, 7))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("TLabel", font=("Segoe UI", 9))
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#172554")
        style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#596579")
        style.configure("Card.TLabelframe", background="white", padding=12)

    def _load(self):
        try:
            source = DATA_FILE if DATA_FILE.exists() else LEGACY_DATA_FILE
            data = json.loads(source.read_text(encoding="utf-8"))
            if isinstance(data, list):
                self.items, self.mail_events = data, []
            else:
                self.items, self.mail_events = data.get("items", []), data.get("mail_events", [])
            for item in self.items:
                item.setdefault("kind", "post")
                item.setdefault("target", target_from_url(item.get("url", "")))
                item.setdefault("content", item.get("tweet", ""))
                item.setdefault("reference", item.get("url", ""))
                item.setdefault("outcome", "")
                item.setdefault("outcome_source", "")
                item.setdefault("done", False)
        except (OSError, json.JSONDecodeError, AttributeError):
            self.items, self.mail_events = [], []
        try:
            self.settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.settings = {}

    def _save(self):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps({"items": self.items, "mail_events": self.mail_events}, ensure_ascii=False, indent=2), encoding="utf-8")
        SETTINGS_FILE.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")

    def _on_close(self):
        self._save()
        self.destroy()

    def _build_ui(self):
        outer = ttk.Frame(self, padding=(20, 16))
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 14))
        ttk.Label(header, text="XAutoRep", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="İçeriği incele · rapor taslağı hazırla · sonuçları yerelde öğren", style="Sub.TLabel").pack(anchor="w", pady=(3, 0))
        self.status_var = tk.StringVar(value="Hazır · Veriler bu bilgisayarda saklanır")
        ttk.Label(header, textvariable=self.status_var, foreground="#2563eb").pack(anchor="e")

        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self.dashboard = ttk.Frame(self.tabs, padding=14)
        self.new_tab = ttk.Frame(self.tabs, padding=14)
        self.queue_tab = ttk.Frame(self.tabs, padding=14)
        self.learning_tab = ttk.Frame(self.tabs, padding=14)
        self.mail_tab = ttk.Frame(self.tabs, padding=14)
        self.settings_tab = ttk.Frame(self.tabs, padding=14)
        self.help_tab = ttk.Frame(self.tabs, padding=14)
        for frame, name in [(self.dashboard, "Genel bakış"), (self.new_tab, "Rapor hazırla"),
                             (self.queue_tab, "Kuyruk ve sonuçlar"), (self.learning_tab, "Yerel AI öğrenmesi"),
                             (self.mail_tab, "E-posta takibi"), (self.settings_tab, "AI ve ayarlar"), (self.help_tab, "Kılavuz ve SSS")]:
            self.tabs.add(frame, text=name)
        self._build_dashboard()
        self._build_new_report()
        self._build_queue()
        self._build_learning()
        self._build_mail()
        self._build_settings()
        self._build_help()
        ttk.Label(outer, text="Raporu X'e sen gönderirsin. Otomatik/toplu rapor gönderimi bu uygulamada yoktur.",
                  foreground="#9a3412").pack(anchor="w", pady=(10, 0))

    def _card(self, parent, title):
        return ttk.LabelFrame(parent, text=title, style="Card.TLabelframe")

    def _build_dashboard(self):
        ttk.Label(self.dashboard, text="Çalışma alanın", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.dashboard, text="Gönderileri ve özel mesajları ayrı tut; sonuçları istersen e-postadan eşleştir.", style="Sub.TLabel").pack(anchor="w", pady=(2, 14))
        cards = ttk.Frame(self.dashboard)
        cards.pack(fill="x")
        self.stat_vars = {key: tk.StringVar(value="0") for key in ("total", "pending", "done", "learned")}
        for key, title in [("total", "Toplam kayıt"), ("pending", "Bekleyen"), ("done", "Raporlandı"), ("learned", "Sonucu öğrenilen")]:
            card = self._card(cards, title); card.pack(side="left", fill="x", expand=True, padx=(0, 10))
            ttk.Label(card, textvariable=self.stat_vars[key], font=("Segoe UI", 24, "bold"), foreground="#1d4ed8").pack(anchor="w")
        recent = self._card(self.dashboard, "Son kayıtlar")
        recent.pack(fill="both", expand=True, pady=(16, 0))
        self.recent_tree = ttk.Treeview(recent, columns=("kind", "target", "category", "status"), show="headings", height=8)
        for col, title, width in [("kind", "Tür", 115), ("target", "Raporlanan hesap", 180), ("category", "Kategori", 250), ("status", "Sonuç", 220)]:
            self.recent_tree.heading(col, text=title); self.recent_tree.column(col, width=width)
        self.recent_tree.pack(fill="both", expand=True)
        shortcuts = ttk.Frame(self.dashboard); shortcuts.pack(fill="x", pady=12)
        ttk.Button(shortcuts, text="＋ Yeni rapor hazırla", style="Primary.TButton", command=lambda: self.tabs.select(self.new_tab)).pack(side="left")
        ttk.Button(shortcuts, text="Sıradaki kaydı aç", command=lambda: self.tabs.select(self.queue_tab)).pack(side="left", padx=8)

    def _build_new_report(self):
        ttk.Label(self.new_tab, text="Rapor taslağı", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.new_tab, text="İçeriği oku ve doğru kategoriyi kendin seç. DM ile gönderi kayıtları birbirinden ayrıdır.", style="Sub.TLabel").pack(anchor="w", pady=(2, 12))
        self.kind_tabs = ttk.Notebook(self.new_tab); self.kind_tabs.pack(fill="both", expand=True)
        self.post_form = ttk.Frame(self.kind_tabs, padding=12); self.dm_form = ttk.Frame(self.kind_tabs, padding=12)
        self.kind_tabs.add(self.post_form, text="Düz gönderi")
        self.kind_tabs.add(self.dm_form, text="DM / konuşma")
        self.post_url = tk.StringVar(); self.post_category = tk.StringVar(value=CATEGORIES[1])
        self.dm_target = tk.StringVar(); self.dm_reference = tk.StringVar(); self.dm_category = tk.StringVar(value=CATEGORIES[1])
        self.model_name_var = tk.StringVar(value=self.settings.get("ai_model", "gemma3:1b"))
        self._make_entry(self.post_form, "Gönderi bağlantısı", self.post_url)
        ttk.Button(self.post_form, text="Herkese açık metni çek", command=self.fetch_post).pack(anchor="e", pady=(0, 6))
        self.post_content = self._make_text(self.post_form, "Gönderi metni", height=7)
        self._make_combo(self.post_form, "Rapor kategorisi", self.post_category, CATEGORIES)
        self.post_draft = self._make_text(self.post_form, "Rapor açıklaması · 250 karakter", height=4)
        self._form_buttons(self.post_form, "post")

        self._make_entry(self.dm_form, "Raporlanan hesap (@kullanıcıadı)", self.dm_target)
        self._make_entry(self.dm_form, "Konuşma bağlantısı veya kendi kısa notun (isteğe bağlı)", self.dm_reference)
        self.dm_content = self._make_text(self.dm_form, "Raporlanacak DM / konuşmadan ilgili mesajlar", height=7)
        ttk.Label(self.dm_form, text="DM'yi X'te açıp ilgili mesajı veya konuşmayı kendi arayüzünden raporla.", foreground="#8a3b12").pack(anchor="w", pady=5)
        self._make_combo(self.dm_form, "Rapor kategorisi", self.dm_category, CATEGORIES)
        self.dm_draft = self._make_text(self.dm_form, "Ek açıklama (gerekiyorsa) · 250 karakter", height=4)
        self._form_buttons(self.dm_form, "dm")

    def _make_entry(self, parent, label, variable):
        box = ttk.Frame(parent); box.pack(fill="x", pady=5)
        ttk.Label(box, text=label).pack(anchor="w")
        entry = ttk.Entry(box, textvariable=variable); entry.pack(fill="x", pady=(3, 0))
        return entry

    def _make_text(self, parent, label, height=5):
        box = ttk.Frame(parent); box.pack(fill="x", pady=5)
        ttk.Label(box, text=label).pack(anchor="w")
        edit = tk.Text(box, height=height, wrap="word", font=("Segoe UI", 10), relief="solid", bd=1)
        edit.pack(fill="x", pady=(3, 0))
        return edit

    def _make_combo(self, parent, label, variable, values):
        box = ttk.Frame(parent); box.pack(fill="x", pady=5)
        ttk.Label(box, text=label).pack(anchor="w")
        ttk.Combobox(box, textvariable=variable, values=values, state="readonly", width=32).pack(anchor="w", pady=(3, 0))

    def _form_buttons(self, parent, kind):
        row = ttk.Frame(parent); row.pack(fill="x", pady=8)
        ttk.Button(row, text="AI ile açıklama taslağı", command=lambda: self.make_draft(kind)).pack(side="left")
        ttk.Button(row, text="Açıklamayı kopyala", command=lambda: self.copy_draft(kind)).pack(side="left", padx=7)
        ttk.Button(row, text="Rapor sırasına ekle", style="Primary.TButton", command=lambda: self.add_item(kind)).pack(side="right")

    def _build_queue(self):
        ttk.Label(self.queue_tab, text="Kuyruk ve sonuçlar", style="Title.TLabel").pack(anchor="w")
        bar = ttk.Frame(self.queue_tab); bar.pack(fill="x", pady=10)
        self.filter_var = tk.StringVar(value="Tümü")
        ttk.Label(bar, text="Göster:").pack(side="left")
        ttk.Combobox(bar, textvariable=self.filter_var, values=["Tümü", "Düz gönderi", "DM / konuşma", "Bekliyor", "Raporlandı"], state="readonly", width=18).pack(side="left", padx=6)
        self.filter_var.trace_add("write", lambda *_: self._refresh_queue())
        ttk.Button(bar, text="JSON dışa aktar", command=lambda: self.export("json")).pack(side="right", padx=5)
        ttk.Button(bar, text="CSV dışa aktar", command=lambda: self.export("csv")).pack(side="right")
        self.tree = ttk.Treeview(self.queue_tab, columns=("kind", "target", "category", "outcome", "date"), show="headings", height=12)
        for col, title, width in [("kind", "Tür", 120), ("target", "Raporlanan hesap", 170), ("category", "Kategori", 230), ("outcome", "Sonuç", 180), ("date", "Tarih", 150)]:
            self.tree.heading(col, text=title); self.tree.column(col, width=width)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select_item)
        detail = self._card(self.queue_tab, "Seçili kayıt")
        detail.pack(fill="x", pady=(10, 0))
        self.detail_var = tk.StringVar(value="Bir kayıt seç.")
        ttk.Label(detail, textvariable=self.detail_var, wraplength=1000).pack(anchor="w")
        controls = ttk.Frame(detail); controls.pack(fill="x", pady=(8, 0))
        ttk.Button(controls, text="İçeriği X'te aç", command=self.open_selected).pack(side="left")
        ttk.Button(controls, text="Açıklamayı kopyala", command=self.copy_selected_item).pack(side="left", padx=6)
        ttk.Button(controls, text="Raporladım", command=self.mark_done).pack(side="left")
        ttk.Button(controls, text="Kabul edildi olarak işaretle", command=lambda: self.set_outcome("accepted")).pack(side="left", padx=6)
        ttk.Button(controls, text="İşlem yok / reddedildi", command=lambda: self.set_outcome("rejected")).pack(side="left")
        ttk.Button(controls, text="Sil", command=self.delete_selected).pack(side="right")

    def _build_learning(self):
        ttk.Label(self.learning_tab, text="Yerel rapor öğrenmesi", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.learning_tab, text="Yalnızca bu bilgisayardaki etiketlerden öğrenir. Bir ifadenin gelecekte kabul edileceğini garanti etmez.", style="Sub.TLabel", wraplength=980).pack(anchor="w", pady=(2, 14))
        self.learning_stats = tk.StringVar(value="Henüz sonuç yok.")
        ttk.Label(self.learning_tab, textvariable=self.learning_stats, font=("Segoe UI", 13), wraplength=1000).pack(anchor="w", pady=10)
        self.signals = tk.Text(self.learning_tab, height=16, wrap="word", font=("Consolas", 10), state="disabled")
        self.signals.pack(fill="both", expand=True)
        prediction = ttk.Frame(self.learning_tab); prediction.pack(fill="x", pady=8)
        ttk.Button(prediction, text="Seçili kaydı yerel modelle incele", command=self.predict_selected).pack(side="left")
        self.prediction_var = tk.StringVar(value="Model için en az 2 kabul ve 2 ret sonucu gerekir.")
        ttk.Label(prediction, textvariable=self.prediction_var, wraplength=720).pack(side="left", padx=10)
        ttk.Button(self.learning_tab, text="Öğrenme sonuçlarını temizle", command=self.clear_outcomes).pack(anchor="e", pady=10)
        ttk.Label(self.learning_tab, text="Model metin oluşturmaz ve rapor göndermez. Eski kayıtların kabul/red etiketlerinden basit kelime istatistikleri çıkarır.", foreground="#8a3b12").pack(anchor="w")

    def _build_mail(self):
        ttk.Label(self.mail_tab, text="E-posta sonuç takibi", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.mail_tab, text="X bazen rapor sonrası e-posta göndermeyebilir. E-posta gelirse karar ve hedef hesap yerelde eşleştirilir.", style="Sub.TLabel", wraplength=1000).pack(anchor="w", pady=(2, 12))
        box = self._card(self.mail_tab, "IMAP posta kutusu")
        box.pack(fill="x")
        self.mail_host = tk.StringVar(value=self.settings.get("mail_host", "imap.gmail.com"))
        self.mail_port = tk.StringVar(value=self.settings.get("mail_port", "993"))
        self.mail_user = tk.StringVar(value=self.settings.get("mail_user", ""))
        self.mail_auto = tk.BooleanVar(value=self.settings.get("mail_auto", False))
        for label, var, width in [("IMAP sunucusu", self.mail_host, 28), ("Port", self.mail_port, 8), ("E-posta adresi", self.mail_user, 32)]:
            group = ttk.Frame(box); group.pack(side="left", padx=(0, 12), anchor="n")
            ttk.Label(group, text=label).pack(anchor="w")
            ttk.Entry(group, textvariable=var, width=width).pack(pady=(3, 0))
        ttk.Label(box, text="Uygulama parolası").pack(anchor="w", pady=(10, 2))
        secretrow = ttk.Frame(box); secretrow.pack(fill="x")
        self.mail_password = ttk.Entry(secretrow, show="•", width=44)
        self.mail_password.pack(side="left")
        ttk.Button(secretrow, text="Kasaya kaydet", command=self.save_mail_secret).pack(side="left", padx=7)
        ttk.Checkbutton(box, text="Uygulama açıkken 15 dakikada bir kontrol et", variable=self.mail_auto,
                        command=self.save_mail_settings).pack(anchor="w", pady=(8, 0))
        ttk.Label(box, text="Uygulama parolası kullan; normal e-posta parolanı buraya yazma. Parola Windows kimlik kasasına kaydedilir. IMAP destekleyen sağlayıcı gerekir.",
                  foreground="#8a3b12", wraplength=1000).pack(anchor="w", pady=(8, 0))
        actions = ttk.Frame(self.mail_tab); actions.pack(fill="x", pady=10)
        ttk.Button(actions, text="Şimdi gelen kutusunu tara", style="Primary.TButton", command=self.sync_mail).pack(side="left")
        ttk.Button(actions, text="Bağlantıyı unut", command=self.forget_mail).pack(side="left", padx=8)
        ttk.Button(actions, text="Seçili e-posta sonucunu kayda uygula", command=self.apply_selected_mail).pack(side="left", padx=8)
        self.mail_status = tk.StringVar(value="E-posta bağlantısı kurulmadı.")
        ttk.Label(actions, textvariable=self.mail_status).pack(side="left", padx=12)
        self.mail_tree = ttk.Treeview(self.mail_tab, columns=("date", "sender", "subject", "result", "target"), show="headings", height=12)
        for col, title, width in [("date", "Tarih", 150), ("sender", "Gönderen", 200), ("subject", "Konu", 260), ("result", "Algılanan sonuç", 180), ("target", "Eşleşen hesap", 190)]:
            self.mail_tree.heading(col, text=title); self.mail_tree.column(col, width=width)
        self.mail_tree.pack(fill="both", expand=True)
        ttk.Label(self.mail_tab, text="Yalnızca X/Twitter göndereniyle eşleşen son 60 e-posta taranır; e-posta silinmez veya gönderilmez. Algılanan karar yerel öğrenmeye eklenmeden önce sen doğrularsın.", foreground="#596579", wraplength=1000).pack(anchor="w", pady=8)

    def _build_settings(self):
        ttk.Label(self.settings_tab, text="AI sağlayıcıları ve anahtarlar", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.settings_tab, text="Yerel Ollama ücretsiz ve anahtarsızdır. Harici servislerde anahtar/ücret/limit sağlayıcıya aittir.", style="Sub.TLabel", wraplength=980).pack(anchor="w", pady=(2, 12))
        box = self._card(self.settings_tab, "Taslak için AI")
        box.pack(fill="x")
        self.provider_var = tk.StringVar(value=self.settings.get("provider", "Yerel Ollama (ücretsiz)"))
        self.ai_base_var = tk.StringVar(value=self.settings.get("ai_base", ""))
        self.ai_model_var = tk.StringVar(value=self.settings.get("ai_model", "gemma3:1b"))
        row = ttk.Frame(box); row.pack(fill="x")
        ttk.Label(row, text="Sağlayıcı").pack(side="left")
        providers = list(PROVIDERS)
        selector = ttk.Combobox(row, textvariable=self.provider_var, values=providers, state="readonly", width=28)
        selector.pack(side="left", padx=8)
        selector.bind("<<ComboboxSelected>>", self.provider_changed)
        ttk.Label(row, text="Model").pack(side="left", padx=(12, 0))
        ttk.Entry(row, textvariable=self.ai_model_var, width=32).pack(side="left", padx=8)
        ttk.Label(box, text="Base URL (özel uyumlu servis için düzenle)").pack(anchor="w", pady=(10, 2))
        ttk.Entry(box, textvariable=self.ai_base_var).pack(fill="x")
        ttk.Label(box, text="API token / anahtar (Ollama için boş bırak)").pack(anchor="w", pady=(10, 2))
        self.ai_token = ttk.Entry(box, show="•", width=64); self.ai_token.pack(anchor="w")
        buttons = ttk.Frame(box); buttons.pack(fill="x", pady=10)
        ttk.Button(buttons, text="AI ayarlarını kasaya kaydet", style="Primary.TButton", command=self.save_ai).pack(side="left")
        ttk.Button(buttons, text="Bağlantıyı test et", command=self.test_ai).pack(side="left", padx=8)
        ttk.Label(box, text="Anahtarlar Windows Kimlik Bilgisi Kasası'nda tutulur; workspace.json içine yazılmaz. Harici AI'ye gönderilen metin o sağlayıcıya gider.",
                  foreground="#596579", wraplength=1000).pack(anchor="w")
        ttk.Label(self.settings_tab, text="Kullanılabilir seçenekler: Ollama, OpenAI, Anthropic, Gemini, OpenRouter, Grok ve özel OpenAI uyumlu uç nokta.", wraplength=980).pack(anchor="w", pady=14)
        self.provider_changed()

    def _build_help(self):
        ttk.Label(self.help_tab, text="Kullanım kılavuzu ve SSS", style="Title.TLabel").pack(anchor="w")
        guide = tk.Text(self.help_tab, wrap="word", font=("Segoe UI", 10), padx=14, pady=12)
        guide.pack(fill="both", expand=True, pady=(10, 0))
        content = """BAŞLANGIÇ

1. Rapor hazırla sekmesinde Düz gönderi veya DM / konuşma seç.
2. Düz gönderide X bağlantısını ekle. Herkese açık gönderi metni alınamazsa kendin yapıştır.
3. DM için raporlanan hesabı ve raporlamak istediğin mesajı ekle. DM metni otomatik çekilmez.
4. Gerçekten ihlal olup olmadığını kontrol et. Kategori seç; istersen AI'dan tarafsız taslak iste.
5. Sıraya ekle. Kuyruk ekranında içeriği X'te aç, X'in kendi adımlarını tamamla ve sonucu elle işaretle.

E-POSTA BAĞLAMA

IMAP sunucusu, adres ve sağlayıcının uygulama parolasını gir. Google için IMAP'i açıp Google hesabında uygulama parolası üretmen gerekebilir. Normal hesap parolanı kullanma. Kaydettiğin parola Windows Kimlik Bilgisi Kasası'nda tutulur. Gelen kutusundan yalnızca X/Twitter kaynaklı son 60 mesaj okunur; mesaj silinmez veya başka bir yere yüklenmez. Karar metni ve hesap eşleşmesi bulunursa sonuç kayda bağlanır. X her rapor için e-posta sonucu göndermeyebilir. Belirsiz sonuçları elle doğrula.

YEREL AI ÖĞRENMESİ

Kuyrukta X'in verdiği sonucu doğru kayıt için Kabul edildi veya İşlem yok / reddedildi diye etiketle. Yerel AI yalnızca bu etiketlerden ve rapor açıklamalarından kelime istatistiği çıkarır. Model verisi internete gönderilmez; etiketleri silerek öğrenme verisini sıfırlayabilirsin. Küçük örnekler güvenilir tahmin oluşturmaz. Bu ekran sonuçları analiz eder, gelecekteki kararları garanti etmez ve ihlali senin yerine belirlemez.

AI ANAHTARLARI

Yerel Ollama seçeneği için Ollama'yı kur, `ollama pull gemma3:1b` çalıştır ve sağlayıcıyı Yerel Ollama olarak bırak. Diğer sağlayıcılarda model adı ve API token'ı gerekir. Token Windows kasasında saklanır. Bazı servisler ücretli olabilir; kullanım ve faturalandırma koşullarını sağlayıcından kontrol et.

SSS

S: Uygulama raporu otomatik gönderiyor mu?
C: Hayır. X hesabına giriş yapmaz ve X adına işlem yapmaz. Son gönderim ve kategori seçimi sende kalır.

S: Raporumun sonucu neden e-postada yok?
C: X, rapor türüne göre sonuç göndermeyebilir. Kuyruk ekranında sonucu elle kaydedebilirsin.

S: E-posta başka hesaplarıma gider mi?
C: Hayır. Uygulama yalnızca ayarladığın IMAP gelen kutusunu salt okunur biçimde tarar; içeriği sağlayıcıya ait sunucudan çeker.

S: DM için bağlantı yoksa ne girmeliyim?
C: Raporlanan hesabı ve ilgili mesajı ekle; bağlantı alanı isteğe bağlıdır. X'te DM'yi kendin aç.

S: AI niçin emin görünmüyor?
C: Sonuç az olabilir ve X'in karar ölçütleri uygulamanın erişiminde değildir. Yerel istatistikleri tavsiye olarak değil, geçmiş kayıtların özeti olarak gör.

SORUN GİDERME

• Gönderi çekilmiyorsa hesabın herkese açık olup olmadığını kontrol et veya metni elle yapıştır.
• Ollama bağlantısı yoksa Ollama uygulamasını çalıştır ve modelin indirildiğini doğrula.
• E-posta bağlantısı reddedilirse sağlayıcının IMAP ve uygulama parolası ayarlarını kontrol et.
• API hatasında token, model adı, servis adresi ve sağlayıcı kullanım limitini denetle.

Gizlilik: kayıtlar `%APPDATA%/XAutoRep/` içinde; AI ve IMAP sırları Windows kimlik kasasında tutulur. E-postalar ve rapor metinleri geliştiriciye gönderilmez.
"""
        guide.insert("1.0", content); guide.configure(state="disabled")

    def provider_changed(self, _event=None):
        name = self.provider_var.get()
        provider = PROVIDERS.get(name, PROVIDERS["Yerel Ollama (ücretsiz)"])
        if not self.ai_base_var.get() or self.ai_base_var.get() in {x["base"] for x in PROVIDERS.values()}:
            self.ai_base_var.set(provider["base"])
        if not self.ai_model_var.get() or self.ai_model_var.get() == "gemma3:1b":
            self.ai_model_var.set(provider["model"])
        if keyring:
            try:
                self.ai_token.delete(0, "end")
                self.ai_token.insert(0, keyring.get_password(KEYRING_SERVICE, provider_secret_key(self.provider_var.get())) or "")
            except Exception:
                pass

    def save_ai(self):
        provider = PROVIDERS[self.provider_var.get()]
        self.settings.update({"provider": self.provider_var.get(), "ai_model": self.ai_model_var.get().strip(), "ai_base": self.ai_base_var.get().strip()})
        token = self.ai_token.get().strip()
        if token:
            try:
                self._store_secret(provider_secret_key(self.provider_var.get()), token)
            except Exception as exc:
                messagebox.showerror("AI anahtarı", str(exc)); return False
            self.ai_token.delete(0, "end")
        elif provider["id"] != "ollama" and keyring:
            try: keyring.delete_password(KEYRING_SERVICE, provider_secret_key(self.provider_var.get()))
            except keyring.errors.PasswordDeleteError: pass
        self._save(); self.status_var.set("AI ayarları kaydedildi")
        return True

    def test_ai(self):
        if not self.save_ai(): return
        try:
            provider = PROVIDERS[self.settings["provider"]]
            token = self._get_secret(provider_secret_key(self.settings["provider"])) or ""
            self._async(lambda: ai_complete(self.settings["provider"], self.settings["ai_model"], self.settings["ai_base"], token, "Sadece TAMAM yaz."),
                        lambda value: messagebox.showinfo("AI bağlantısı", "Bağlantı başarılı: " + value[:100]), "AI bağlantı hatası")
        except Exception as exc:
            messagebox.showerror("AI ayarları", str(exc))

    def _store_secret(self, key, value):
        if keyring is None:
            raise RuntimeError("Güvenli Windows kasa desteği bulunamadı. Güncel uygulama sürümünü kullan.")
        keyring.set_password(KEYRING_SERVICE, key, value)

    def _get_secret(self, key):
        return keyring.get_password(KEYRING_SERVICE, key) if keyring else None

    def save_mail_settings(self):
        self.settings.update({"mail_host": self.mail_host.get().strip(), "mail_port": self.mail_port.get().strip(),
                              "mail_user": self.mail_user.get().strip(), "mail_auto": self.mail_auto.get()})
        self._save()

    def save_mail_secret(self):
        if not self.mail_user.get().strip():
            messagebox.showerror("E-posta", "Önce e-posta adresini gir."); return
        if not self.mail_password.get():
            messagebox.showerror("E-posta", "Sağlayıcının uygulama parolasını gir."); return
        try:
            self._store_secret("mail." + self.mail_user.get().strip().casefold(), self.mail_password.get())
            self.mail_password.delete(0, "end"); self.save_mail_settings()
            self.mail_status.set("Parola Windows kimlik kasasına kaydedildi.")
        except Exception as exc:
            messagebox.showerror("E-posta kasası", str(exc))

    def forget_mail(self):
        address = self.mail_user.get().strip().casefold()
        try:
            if keyring and address:
                keyring.delete_password(KEYRING_SERVICE, "mail." + address)
        except keyring.errors.PasswordDeleteError:
            pass
        self.mail_password.delete(0, "end"); self.mail_user.set("")
        self.settings["mail_user"] = ""; self._save()
        self.mail_status.set("E-posta bağlantı bilgisi silindi.")

    def _sync_mail_worker(self, host, address, port, password):
        if not host or not address or not password:
            raise ValueError("IMAP sunucusu, e-posta adresi ve kasaya kayıtlı uygulama parolası gerekli.")
        connection = imaplib.IMAP4_SSL(host, port, timeout=25)
        try:
            connection.login(address, password)
            connection.select("INBOX", readonly=True)
            result, data = connection.search(None, "OR", "FROM", '"x.com"', "FROM", '"twitter.com"')
            if result != "OK":
                raise RuntimeError("Gelen kutusu listelenemedi.")
            if not data or not data[0]:
                return []
            ids = data[0].split()[-60:]
            existing = {x.get("message_id") for x in self.mail_events}
            added = []
            known_senders = ("x.com", "twitter.com")
            for uid in reversed(ids):
                result, payload = connection.fetch(uid, "(RFC822)")
                if result != "OK" or not payload or not isinstance(payload[0], tuple):
                    continue
                msg = email.message_from_bytes(payload[0][1])
                sender_text = decode_header(msg.get("From", "")).casefold()
                sender_addr = parseaddr(msg.get("From", ""))[1].casefold()
                sender_domain = sender_addr.rpartition("@")[2]
                if not any(sender_domain == domain or sender_domain.endswith("." + domain) for domain in known_senders):
                    continue
                message_id = (msg.get("Message-ID") or str(uid.decode("ascii", errors="ignore")))[:300]
                if message_id in existing:
                    continue
                subject = decode_header(msg.get("Subject", ""))
                subject_text = " ".join(x.decode("utf-8", errors="replace") if isinstance(x, bytes) else x for x, _ in subject)
                body = message_text(msg)
                outcome, evidence = detect_outcome(subject_text, body)
                status_ids = list(dict.fromkeys(re.findall(r"(?:/status/|status(?:\s+id)?\s*[:#]?\s*)(\d{8,22})", subject_text + " " + body, flags=re.I)))
                handles = list(dict.fromkeys("@" + x.casefold() for x in re.findall(r"(?<![\w])@([a-z0-9_]{1,15})", subject_text + " " + body, flags=re.I)))
                sent_at = msg.get("Date", "")
                try:
                    sent_at = parsedate_to_datetime(sent_at).isoformat()
                except Exception:
                    sent_at = datetime.now(timezone.utc).isoformat()
                added.append({"message_id": message_id, "sender": sender_text[:240], "subject": subject_text[:300],
                              "date": sent_at, "outcome": outcome, "evidence": evidence, "target": "", "matched_id": "",
                              "status_ids": status_ids, "handles": handles})
            return added
        finally:
            try: connection.logout()
            except Exception: pass

    def sync_mail(self):
        self.save_mail_settings()
        host, address = self.mail_host.get().strip(), self.mail_user.get().strip()
        try:
            password = self._get_secret("mail." + address.casefold()) if address else None
            port = int(self.mail_port.get().strip() or "993")
        except Exception as exc:
            messagebox.showerror("E-posta", str(exc)); return
        self.mail_status.set("Salt okunur gelen kutusu taranıyor…")
        self._async(lambda: self._sync_mail_worker(host, address, port, password), self._apply_mail_events, "E-posta eşitleme hatası")

    def _apply_mail_events(self, added):
        for event in added:
            ids, handles = event.get("status_ids", []), set(event.get("handles", []))
            candidates = [item for item in self.items if (item.get("kind") == "post" and any(i in item.get("reference", "") for i in ids))
                          or (item.get("target", "").casefold() in handles and item.get("target"))]
            if len(candidates) == 1:
                event["matched_id"] = candidates[0]["id"]
                event["target"] = candidates[0].get("target", "")
                event["evidence"] += "; tek olası kayıt, uygulamadan önce doğrula"
            elif len(candidates) > 1:
                event["evidence"] = "Birden fazla kayda uyuyor; otomatik eşleştirilmedi"
            else:
                event["evidence"] += "; hesap/link bulunamadı, elle eşleştir"
            self.mail_events.insert(0, event)
        self.mail_events = self.mail_events[:100]
        self._save(); self._refresh_all()
        self.mail_status.set(f"Tarama tamamlandı · {len(added)} yeni X e-postası · {sum(bool(x.get('matched_id')) for x in added)} kayıt eşleşti")

    def _auto_sync(self):
        try:
            should_sync = self.settings.get("mail_auto") and self.settings.get("mail_user") and self._get_secret("mail." + self.settings["mail_user"].casefold())
        except Exception:
            should_sync = False
        if should_sync: self.sync_mail()
        self.after(900_000, self._auto_sync)

    def _async(self, work, success, label):
        if self.busy:
            self.status_var.set("Başka bir işlem sürüyor; biraz bekle."); return
        self.busy = True; self.status_var.set(label + "…")
        def run():
            try:
                result = work()
                self.after(0, lambda value=result: finish(value))
            except Exception as exc:
                self.after(0, lambda error=str(exc): fail(error))
        def finish(result):
            self.busy = False; self.status_var.set("Hazır")
            success(result)
        def fail(error):
            self.busy = False; self.status_var.set("İşlem tamamlanamadı")
            messagebox.showerror(label, error)
        threading.Thread(target=run, daemon=True).start()

    def fetch_post(self):
        try: url = clean_url(self.post_url.get())
        except ValueError as exc: messagebox.showerror("Bağlantı", str(exc)); return
        self.post_url.set(url)
        self._async(lambda: fetch_public_post(url), lambda text: (self._set_text(self.post_content, text), self.status_var.set("Gönderi metni alındı")), "Gönderi alınıyor")

    def make_draft(self, kind):
        provider_name = self.settings.get("provider", "Yerel Ollama (ücretsiz)")
        provider = PROVIDERS.get(provider_name, PROVIDERS["Yerel Ollama (ücretsiz)"])
        model = self.settings.get("ai_model", "gemma3:1b")
        base = self.settings.get("ai_base", provider["base"])
        token = self._get_secret("ai." + provider["id"]) or ""
        if kind == "post":
            content = self.post_content.get("1.0", "end").strip(); target = target_from_url(self.post_url.get())
            category = self.post_category.get(); widget = self.post_draft
        else:
            content = self.dm_content.get("1.0", "end").strip(); target = self.dm_target.get().strip()
            category = self.dm_category.get(); widget = self.dm_draft
        if not content:
            messagebox.showinfo("İçerik gerekli", "Önce raporlanacak içeriği ekle."); return
        prompt = draft_prompt("DM" if kind == "dm" else "Düz gönderi", target, category, content)
        self._async(lambda: ai_complete(provider_name, model, base, token, prompt), lambda text: (self._set_text(widget, text), self.status_var.set("AI taslağı hazır · göndermeden önce gözden geçir")), "AI taslağı hazırlanıyor")

    def copy_draft(self, kind):
        widget = self.post_draft if kind == "post" else self.dm_draft
        text = widget.get("1.0", "end").strip()
        if text: self.clipboard_clear(); self.clipboard_append(text); self.status_var.set("Açıklama panoya kopyalandı")

    def add_item(self, kind):
        if kind == "post":
            try: reference = clean_url(self.post_url.get())
            except ValueError as exc: messagebox.showerror("Gönderi bağlantısı", str(exc)); return
            target = target_from_url(reference); content = self.post_content.get("1.0", "end").strip()
            text = self.post_draft.get("1.0", "end").strip(); category = self.post_category.get()
        else:
            target = self.dm_target.get().strip()
            if target and not target.startswith("@"): target = "@" + target
            reference = self.dm_reference.get().strip(); content = self.dm_content.get("1.0", "end").strip()
            text = self.dm_draft.get("1.0", "end").strip(); category = self.dm_category.get()
            if not target: messagebox.showerror("Raporlanan hesap", "DM akışında hedef hesabı belirt."); return
        if not content: messagebox.showinfo("İçerik gerekli", "Raporlanacak içeriği ekle."); return
        if len(text) > 250: messagebox.showerror("Karakter sınırı", "Açıklamayı 250 karakter veya altına kısalt."); return
        if kind == "post" and any(x.get("reference") == reference for x in self.items):
            messagebox.showinfo("Kuyruk", "Bu gönderi zaten sırada."); return
        item = {"id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"), "kind": kind, "target": target,
                "reference": reference, "url": reference if kind == "post" else "", "category": category,
                "content": content, "tweet": content if kind == "post" else "", "text": text,
                "date": datetime.now(timezone.utc).isoformat(), "done": False, "outcome": "", "outcome_source": ""}
        self.items.insert(0, item); self._save(); self._refresh_all(); self.tabs.select(self.queue_tab)
        self.status_var.set("Rapor sırasına eklendi")

    def _set_text(self, widget, text):
        widget.delete("1.0", "end"); widget.insert("1.0", text)

    def _refresh_all(self):
        self._refresh_queue(); self._refresh_dashboard(); self._refresh_learning(); self._refresh_mail()

    @staticmethod
    def _kind_label(item): return "DM / konuşma" if item.get("kind") == "dm" else "Düz gönderi"

    @staticmethod
    def _outcome_label(item):
        return {"accepted": "İşlem yapıldı / kabul", "rejected": "İşlem yok / reddedildi"}.get(item.get("outcome"), "Sonuç bekleniyor" if item.get("done") else "Sırada")

    def _refresh_dashboard(self):
        self.stat_vars["total"].set(str(len(self.items)))
        self.stat_vars["pending"].set(str(sum(not x.get("done") for x in self.items)))
        self.stat_vars["done"].set(str(sum(bool(x.get("done")) for x in self.items)))
        self.stat_vars["learned"].set(str(sum(x.get("outcome") in ("accepted", "rejected") for x in self.items)))
        self.recent_tree.delete(*self.recent_tree.get_children())
        for i, item in enumerate(self.items[:8]):
            self.recent_tree.insert("", "end", iid="recent" + str(i), values=(self._kind_label(item), item.get("target", ""), item.get("category", ""), self._outcome_label(item)))

    def _refresh_queue(self):
        if not hasattr(self, "tree"): return
        self.tree.delete(*self.tree.get_children())
        filter_value = self.filter_var.get()
        for item in self.items:
            if filter_value == "Düz gönderi" and item.get("kind") != "post": continue
            if filter_value == "DM / konuşma" and item.get("kind") != "dm": continue
            if filter_value == "Bekliyor" and item.get("done"): continue
            if filter_value == "Raporlandı" and not item.get("done"): continue
            self.tree.insert("", "end", iid=item["id"], values=(self._kind_label(item), item.get("target", ""), item.get("category", ""), self._outcome_label(item), item.get("date", "")[:10]))
        self._refresh_dashboard_if_ready()

    def _refresh_dashboard_if_ready(self):
        if hasattr(self, "recent_tree"): self._refresh_dashboard()

    def _selected_item(self):
        selected = self.tree.selection() if hasattr(self, "tree") else ()
        return next((x for x in self.items if selected and x["id"] == selected[0]), None)

    def _select_item(self, _event=None):
        item = self._selected_item()
        if item:
            target = item.get("target", "Hedef yok")
            source = "\nSonuç kaynağı: " + item.get("outcome_source", "elle işaretlenmedi") if item.get("outcome") else ""
            self.detail_var.set(f"{self._kind_label(item)} · {target} · {item.get('category','')} · {self._outcome_label(item)}\n{item.get('reference') or 'X DM ekranını açıp ilgili mesajı bul.'}\n{item.get('text') or '(Ek açıklama yok)'}{source}")

    def open_selected(self):
        item = self._selected_item()
        if item and item.get("reference", "").startswith("https://"): webbrowser.open(item["reference"])
        elif item: messagebox.showinfo("DM kaydı", "Bu kayıtta doğrudan bağlantı yok. X'te DM gelen kutunu açıp ilgili konuşmayı bul.")

    def copy_selected_item(self):
        item = self._selected_item()
        if item and item.get("text"):
            self.clipboard_clear(); self.clipboard_append(item["text"]); self.status_var.set("Açıklama panoya kopyalandı")

    def mark_done(self):
        item = self._selected_item()
        if item: item["done"] = True; self._save(); self._refresh_all()

    def set_outcome(self, outcome):
        item = self._selected_item()
        if item:
            item["outcome"] = outcome; item["outcome_source"] = "Kullanıcı tarafından kaydedildi"; item["done"] = True
            self._save(); self._refresh_all(); self._refresh_learning()

    def delete_selected(self):
        item = self._selected_item()
        if item and messagebox.askyesno("Kaydı sil", f"{item.get('target','')} kaydı silinsin mi?"):
            self.items.remove(item); self._save(); self._refresh_all(); self.detail_var.set("Kayıt silindi.")

    def _refresh_learning(self):
        if not hasattr(self, "signals"): return
        summary = local_report_summary(self.items)
        self.learning_stats.set(f"Etiketli kayıt: {summary['labeled']}   ·   Kabul/işlem: {summary['accepted']}   ·   Ret/işlem yok: {summary['rejected']}\nBu istatistikler yalnızca geçmişini özetler; gelecek kararları tahmin etmez.")
        lines = ["KATEGORİ SONUÇ ÖZETİ"]
        for category, count in summary["categories"].most_common(): lines.append(f"• {category}: {count} etiketli kayıt")
        lines += ["", "KELİME GÖRÜNÜRLÜĞÜ (her grupta en az 2 kayıt olanlarda)"]
        if summary["accepted"] >= 2 and summary["rejected"] >= 2:
            for label in ("accepted", "rejected"):
                totals = [x for x in self.items if x.get("outcome") == label]
                top = [(word, n) for word, n in summary["signals"][label].most_common(18) if n >= 2]
                lines.append(("Kabul/işlem" if label == "accepted" else "İşlem yok/ret") + f" ({len(totals)} kayıt): " + (", ".join(f"{w} ({n})" for w, n in top) if top else "Tekrarlanan kelime yok"))
            lines.append("\nNot: kelime birlikte görülmesi nedensellik göstermez ve X'in kararını açıklamaz.")
        else:
            lines.append("Anlamlı karşılaştırma için her iki sonuç grubunda en az 2 kayıt gerekli. Etiketleri yalnızca gerçek X bildirimlerinden gir.")
        self.signals.configure(state="normal"); self.signals.delete("1.0", "end"); self.signals.insert("1.0", "\n".join(lines)); self.signals.configure(state="disabled")

    def predict_selected(self):
        item = self._selected_item()
        if not item:
            self.prediction_var.set("Önce Kuyruk sekmesinde bir kaydı seç."); return
        result = local_prediction(self.items, item.get("content", ""), item.get("text", ""), item.get("category", "Diğer"))
        if result is None:
            self.prediction_var.set("Model için en az 2 kabul ve 2 ret sonucu gerekir."); return
        probability, count = result
        label = "kabul etiketli örneklere daha yakın" if probability >= .6 else "ret etiketli örneklere daha yakın" if probability <= .4 else "iki gruba da benzer"
        self.prediction_var.set(f"Geçmişteki {count} rapora göre: %{round(probability * 100)} kabul benzerliği · {label}. Bu yalnızca yerel metin örüntüsüdür; ihlal veya gelecek kararı değildir.")

    def clear_outcomes(self):
        if messagebox.askyesno("Öğrenme verisi", "Kayıtların sonuç etiketleri temizlensin mi? Kayıtlar ve açıklamalar kalır."):
            for item in self.items: item["outcome"] = ""; item["outcome_source"] = ""
            self._save(); self._refresh_all()

    def _refresh_mail(self):
        if not hasattr(self, "mail_tree"): return
        self.mail_tree.delete(*self.mail_tree.get_children())
        for i, event in enumerate(self.mail_events[:100]):
            label = {"accepted": "İşlem yapıldı", "rejected": "İşlem yok / ret", "unknown": "Karar tanınmadı"}.get(event.get("outcome"), "Bilinmiyor")
            self.mail_tree.insert("", "end", iid="mail" + str(i), values=(event.get("date", "")[:16], event.get("sender", ""), event.get("subject", ""), label, event.get("target") or event.get("evidence", "")))

    def apply_selected_mail(self):
        selection = self.mail_tree.selection()
        if not selection:
            messagebox.showinfo("E-posta sonucu", "Önce bir e-posta sonucu seç."); return
        try: index = int(selection[0].removeprefix("mail"))
        except ValueError: return
        if not 0 <= index < len(self.mail_events): return
        event = self.mail_events[index]
        item = next((x for x in self.items if x.get("id") == event.get("matched_id")), None)
        if not item or event.get("outcome") not in ("accepted", "rejected"):
            messagebox.showinfo("E-posta sonucu", "Bu e-posta için tek bir kayıt eşleşmedi veya karar tanınmadı. Sonucu kuyruktan elle gir."); return
        answer = "X'in işlem yaptığını" if event["outcome"] == "accepted" else "X'in işlem yapmadığını/ihlal bulmadığını"
        if messagebox.askyesno("Sonucu doğrula", f"{event.get('target') or item.get('target')} için e-postada {answer} anlaşılıyor. Bu sonucu yerel öğrenmeye ekleyeyim mi?"):
            item["outcome"] = event["outcome"]
            item["outcome_source"] = "Kullanıcının doğruladığı e-posta: " + event.get("subject", "")[:120]
            item["done"] = True
            self._save(); self._refresh_all()
            self.status_var.set("E-posta sonucu doğrulandı ve yerel öğrenmeye eklendi")

    def export(self, kind):
        path = filedialog.asksaveasfilename(defaultextension="." + kind, filetypes=[("JSON", "*.json")] if kind == "json" else [("CSV", "*.csv")])
        if not path: return
        if kind == "json":
            Path(path).write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                fields = ["kind", "target", "reference", "category", "content", "text", "date", "done", "outcome", "outcome_source"]
                writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
                for item in self.items: writer.writerow({key: item.get(key, "") for key in fields})
        messagebox.showinfo("Dışa aktarıldı", "Rapor kayıtları dosyaya kaydedildi.")


if __name__ == "__main__":
    XAutoRepPC().mainloop()
