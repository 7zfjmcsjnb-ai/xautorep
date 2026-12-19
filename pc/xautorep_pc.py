"""XAutoRep masaüstü uygulaması (Windows odaklı, tkinter).

Raporları HAZIRLAR; X'e giriş yapmaz ve otomatik/toplu gönderim yapmaz.
Raporu X'te sen gönderirsin. Çekirdek mantık xcore.py içindedir.
"""
from __future__ import annotations

import imaplib
import json
import os
import queue
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import xcore as core
from xcore import (CATEGORIES, KEYRING_SERVICE, MAX_DESC, PROVIDERS, DEFAULT_PROVIDER)

BG = "#f3f5f9"
FG = "#111827"
ACCENT = "#2563eb"


# ------------------------------------------------------------------ keyring
def init_keyring():
    """Windows kimlik kasasını güvenli şekilde hazırlar; yoksa None döner."""
    try:
        import keyring
        import keyring.errors  # noqa: F401  (PyInstaller bunu paketlesin diye açık import)
    except ImportError:
        return None
    if sys.platform == "win32":
        try:
            from keyring.backends.Windows import WinVaultKeyring
            keyring.set_keyring(WinVaultKeyring())
        except Exception:
            pass  # varsayılan backend ile devam
    return keyring


KEYRING = init_keyring()


def get_secret(key: str) -> str:
    if KEYRING is None:
        return ""
    try:
        return KEYRING.get_password(KEYRING_SERVICE, key) or ""
    except Exception:
        return ""


def set_secret(key: str, value: str) -> None:
    if KEYRING is None:
        raise RuntimeError("Güvenli anahtar deposu (keyring) bulunamadı. Uygulamanın güncel sürümünü kullan.")
    KEYRING.set_password(KEYRING_SERVICE, key, value)


def delete_secret(key: str) -> None:
    if KEYRING is None:
        return
    try:
        KEYRING.delete_password(KEYRING_SERVICE, key)
    except Exception:
        pass  # zaten yok


def log_exception(text: str) -> None:
    try:
        core.APP_DIR.mkdir(parents=True, exist_ok=True)
        with open(core.LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(f"[{datetime.now().isoformat(timespec='seconds')}] {text}\n")
    except OSError:
        pass


# --------------------------------------------------------------- kaydırma
class ScrollFrame(ttk.Frame):
    """Dikey kaydırılabilir çerçeve; içerik `.inner` içine konur."""

    def __init__(self, parent, padding=0):
        super().__init__(parent)
        self.is_scrollframe = True
        self.canvas = tk.Canvas(self, highlightthickness=0, bg=BG, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, padding=padding)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))

    def scroll(self, steps: int) -> None:
        bbox = self.canvas.bbox("all")
        if bbox and bbox[3] - bbox[1] > self.canvas.winfo_height():
            self.canvas.yview_scroll(steps, "units")


# ------------------------------------------------------------------ yardım
HELP_TEXT = """BAŞLANGIÇ

1. "Rapor hazırla" sekmesinde Düz gönderi, DM / konuşma ya da Toplu içe aktar seç.
2. Düz gönderide bağlantıyı yapıştır (veya "Panodan yapıştır"). "Herkese açık metni çek" gönderiyi X'in resmî herkese açık oEmbed servisinden alır — X API anahtarı ya da kredi GEREKMEZ. Silinmiş/korumalı gönderiler alınamaz; metni elle yapıştırabilirsin.
3. Kategoriyi KENDİN seç, gerçekten ihlal olup olmadığını kendin kontrol et. İstersen AI'dan tarafsız bir açıklama taslağı iste. Açıklama en fazla 250 karakterdir; sayaç ve "Kısalt" düğmesi vardır.
4. "Kuyruğa ekle" de. Kuyruk sekmesinde "Aç + açıklamayı kopyala" gönderiyi tarayıcıda açar ve açıklamayı panoya koyar. Raporu X'in kendi ekranında SEN gönderirsin; sonra "Raporladım" de.

TOPLU İÇE AKTAR

Çok sayıda bağlantıyı (WhatsApp/not defteri/liste, karışık metin olabilir) yapıştır; uygulama içindeki tüm gönderi bağlantılarını bulur, herkese açık metinlerini çeker ve KUYRUĞA ekler. İstersen her biri için AI taslağı da hazırlar. Hiçbir şey X'e gönderilmez; her kaydı tek tek gözden geçirip sen raporlarsın.

KUYRUK
• Arama kutusu hesap, kategori, içerik ve açıklamada arar.
• Çift tıklama ya da "Düzenle": açıklamayı/kategoriyi/hesabı değiştir, kısalt, AI ile yeniden yaz.
• "JSON içe aktar" eski dışa aktarımları birleştirir (aynı bağlantı iki kez eklenmez).

E-POSTA BAĞLAMA
IMAP sunucusu, adres ve sağlayıcının UYGULAMA PAROLASINI gir (normal parolanı değil). Parola Windows Kimlik Bilgisi Kasası'nda tutulur. Gelen kutusundan yalnızca X/Twitter göndericili son 60 mesaj SALT OKUNUR taranır; e-posta silinmez/gönderilmez. Eşleşme bulunursa sonucu onaylayarak kayda uygularsın. X her rapor için e-posta göndermeyebilir.

YEREL AI ÖĞRENMESİ
Kuyrukta X'in verdiği sonucu "Kabul edildi" veya "İşlem yok / reddedildi" diye işaretle. Yerel model (Naive Bayes, yalnızca bu bilgisayarda) bu etiketlerden kelime istatistiği çıkarır; en az 2 kabul + 2 ret gerekir. İstersen kabul edilmiş açıklamaların üslubu AI taslak isteğine örnek olarak eklenir (Ayarlar). Hiçbir veri dışarı gönderilmez; gelecekteki kararı garanti etmez.

AI SAĞLAYICILARI
Her sağlayıcının modeli ve adresi ayrı hatırlanır. Ücretsiz seçenekler: Yerel Ollama, Google Gemini, Groq, Cerebras, OpenRouter (:free modeller). "Başarısız olursa sıradaki sağlayıcıyı dene" açıksa anahtarı kayıtlı diğer sağlayıcılar sırayla denenir. Anahtarlar yalnızca Windows kasasındadır; workspace.json içine yazılmaz. Harici AI'ye gönderilen metin o sağlayıcıya gider.

SSS
S: Otomatik rapor gönderiyor mu?
C: Hayır; X'e giriş yapmaz, X adına işlem yapmaz.

S: Windows "bilinmeyen yayıncı / SmartScreen" uyarısı veriyor.
C: Uygulama imzasızdır. "Ek bilgi → Yine de çalıştır" ile açılır. Kaynak kodu GitHub'da açıktır.

S: Bir şey bozulursa?
C: Veriler %APPDATA%\\XAutoRep içindedir. Her gün otomatik yedek alınır (backups klasörü); hata günlüğü error.log dosyasındadır. Bozuk kayıt dosyası silinmez, .corrupt kopyası alınır.

S: Gemini "model bulunamadı (404)" diyor.
C: Ayarlar'da modeli güncelle (örn. gemini-3.8-flash). Model adları zamanla değişir.

SORUN GİDERME
• Gönderi çekilmiyorsa hesap herkese açık mı kontrol et veya metni elle yapıştır.
• Ollama bağlantısı yoksa Ollama'yı çalıştır ve `ollama pull gemma3:1b` yap.
• IMAP reddedilirse sağlayıcıda IMAP'i aç ve uygulama parolası üret.
"""


class XAutoRepPC(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"XAutoRep · PC {core.APP_VERSION}")
        self.geometry("1240x820")
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.items: list[dict] = []
        self.mail_events: list[dict] = []
        self.settings: dict = {}
        self.busy = False
        self._q: queue.Queue = queue.Queue()
        self._cur_provider = DEFAULT_PROVIDER
        self._save_warned = False
        self.report_callback_exception = self._on_tk_error
        self._style()
        warning = self._load()
        self._build_ui()
        self._refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.after(100, self._poll)
        self.after(900_000, self._auto_sync)
        if warning:
            self.after(300, lambda: messagebox.showwarning("Kayıt dosyası", warning))

    # ------------------------------------------------------------ altyapı
    def _style(self):
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        bold = ("Segoe UI", 9, "bold")
        style.configure(".", background=BG, foreground=FG, font=("Segoe UI", 9))
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG)
        style.configure("TCheckbutton", background=BG)
        style.configure("TLabelframe", background=BG, padding=10)
        style.configure("TLabelframe.Label", background=BG, foreground="#172554", font=bold)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 8), font=bold, background="#dde3ee")
        style.map("TNotebook.Tab", background=[("selected", "#ffffff")])
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 9), background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=bold, padding=(8, 6))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 7),
                        background=ACCENT, foreground="white")
        style.map("Primary.TButton", background=[("active", "#1d4ed8"), ("disabled", "#93a3c4")],
                  foreground=[("disabled", "#e5e7eb")])
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"), foreground="#172554")
        style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#596579")
        style.configure("Warn.TLabel", foreground="#9a3412")
        style.configure("Ok.TLabel", foreground="#15803d")
        style.configure("Bad.TLabel", foreground="#b91c1c")
        style.configure("Stat.TLabel", font=("Segoe UI", 24, "bold"), foreground="#1d4ed8")

    def _on_tk_error(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        log_exception(text)
        self.busy = False
        try:
            messagebox.showerror("Beklenmeyen hata",
                                 f"{val}\n\nAyrıntılar şu dosyaya yazıldı:\n{core.LOG_FILE}")
        except Exception:
            pass

    def _on_wheel(self, event):
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return  # açılır liste (combobox 'popdown') gibi kayıtsız pencereler
        if widget is None or widget.winfo_class() in ("Text", "Treeview", "TCombobox", "Listbox"):
            return
        node = widget
        while node is not None:
            if getattr(node, "is_scrollframe", False):
                node.scroll(-1 if event.delta > 0 else 1)
                return
            node = node.master

    def _poll(self):
        self.after(100, self._poll)
        try:
            while True:
                message = self._q.get_nowait()
                kind = message[0]
                if kind == "progress":
                    self.status_var.set(message[1])
                elif kind == "done":
                    self.busy = False
                    self.status_var.set("Hazır")
                    message[1](message[2])
                elif kind == "fail":
                    self.busy = False
                    self.status_var.set("İşlem tamamlanamadı")
                    messagebox.showerror(message[1], message[2])
        except queue.Empty:
            pass

    def _async(self, work, success, label):
        """work(progress) arka planda çalışır; success(sonuç) ana iş parçacığında çağrılır."""
        if self.busy:
            self.status_var.set("Başka bir işlem sürüyor; biraz bekle.")
            return
        self.busy = True
        self.status_var.set(label + "…")

        def progress(msg):
            self._q.put(("progress", msg))

        def run():
            try:
                result = work(progress)
            except Exception as exc:  # noqa: BLE001 - kullanıcıya gösterilecek
                log_exception(f"{label}: {exc!r}")
                self._q.put(("fail", label, str(exc) or exc.__class__.__name__))
            else:
                self._q.put(("done", success, result))

        threading.Thread(target=run, daemon=True).start()

    # -------------------------------------------------------------- veri
    def _load(self) -> str:
        items, events, warning = core.load_workspace()
        self.items, self.mail_events = items, events
        try:
            self.settings = json.loads(core.SETTINGS_FILE.read_text(encoding="utf-8"))
            if not isinstance(self.settings, dict):
                self.settings = {}
        except (OSError, ValueError):
            self.settings = {}
        try:
            core.daily_backup()
        except OSError:
            pass
        return warning

    def _save(self):
        try:
            core.save_json_atomic(core.DATA_FILE, {"items": self.items, "mail_events": self.mail_events})
            core.save_json_atomic(core.SETTINGS_FILE, self.settings)
        except OSError as exc:
            log_exception(f"save: {exc!r}")
            if not self._save_warned:
                self._save_warned = True
                messagebox.showerror("Kaydedilemedi", f"Veriler yazılamadı: {exc}\nDisk dolu veya klasör izni olmayabilir.")

    def _on_close(self):
        self._collect_ai_settings()
        self._save()
        self.destroy()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        outer = ttk.Frame(self, padding=(18, 14))
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="XAutoRep", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="İçeriği incele · rapor taslağı hazırla · sonuçları yerelde öğren",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
        self.status_var = tk.StringVar(value="Hazır · Veriler bu bilgisayarda saklanır")
        ttk.Label(header, textvariable=self.status_var, foreground=ACCENT).pack(anchor="e")

        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        self.dashboard = ttk.Frame(self.tabs, padding=12)
        self.new_tab = ttk.Frame(self.tabs, padding=12)
        self.queue_tab = ttk.Frame(self.tabs, padding=12)
        self.learning_tab = ttk.Frame(self.tabs, padding=12)
        mail_scroll = ScrollFrame(self.tabs, padding=12)
        settings_scroll = ScrollFrame(self.tabs, padding=12)
        self.mail_tab, self.settings_tab = mail_scroll.inner, settings_scroll.inner
        self.help_tab = ttk.Frame(self.tabs, padding=12)
        for frame, name in [(self.dashboard, "Genel bakış"), (self.new_tab, "Rapor hazırla"),
                            (self.queue_tab, "Kuyruk ve sonuçlar"), (self.learning_tab, "Yerel AI öğrenmesi"),
                            (mail_scroll, "E-posta takibi"), (settings_scroll, "AI ve ayarlar"),
                            (self.help_tab, "Kılavuz ve SSS")]:
            self.tabs.add(frame, text=name)
        self._build_dashboard()
        self._build_new_report()
        self._build_queue()
        self._build_learning()
        self._build_mail()
        self._build_settings()
        self._build_help()
        ttk.Label(outer, text="Raporu X'e sen gönderirsin. Otomatik/toplu rapor gönderimi bu uygulamada yoktur.",
                  style="Warn.TLabel").pack(anchor="w", pady=(8, 0))

    def _card(self, parent, title):
        return ttk.LabelFrame(parent, text=title)

    def _tree(self, parent, columns, height=10):
        """Dikey kaydırma çubuklu Treeview. columns: [(id, başlık, genişlik)]"""
        holder = ttk.Frame(parent)
        tree = ttk.Treeview(holder, columns=[c[0] for c in columns], show="headings", height=height,
                            selectmode="browse")
        for col, title, width in columns:
            tree.heading(col, text=title)
            tree.column(col, width=width, minwidth=60)
        bar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        return holder, tree

    # ----------------------------------------------------------- panolar
    def _build_dashboard(self):
        ttk.Label(self.dashboard, text="Çalışma alanın", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.dashboard, text="Gönderileri ve özel mesajları ayrı tut; sonuçları istersen e-postadan eşleştir.",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 12))
        cards = ttk.Frame(self.dashboard)
        cards.pack(fill="x")
        self.stat_vars = {key: tk.StringVar(value="0") for key in ("total", "pending", "done", "learned")}
        for key, title in [("total", "Toplam kayıt"), ("pending", "Bekleyen"), ("done", "Raporlandı"),
                           ("learned", "Sonucu öğrenilen")]:
            card = self._card(cards, title)
            card.pack(side="left", fill="x", expand=True, padx=(0, 10))
            ttk.Label(card, textvariable=self.stat_vars[key], style="Stat.TLabel").pack(anchor="w")
        recent = self._card(self.dashboard, "Son kayıtlar")
        recent.pack(fill="both", expand=True, pady=(14, 0))
        holder, self.recent_tree = self._tree(recent, [("kind", "Tür", 115), ("target", "Raporlanan hesap", 180),
                                                       ("category", "Kategori", 250), ("status", "Sonuç", 220)], 8)
        holder.pack(fill="both", expand=True)
        shortcuts = ttk.Frame(self.dashboard)
        shortcuts.pack(fill="x", pady=10)
        ttk.Button(shortcuts, text="＋ Yeni rapor hazırla", style="Primary.TButton",
                   command=lambda: self.tabs.select(self.new_tab)).pack(side="left")
        ttk.Button(shortcuts, text="Sıradakini aç + açıklamayı kopyala", command=self.open_next).pack(side="left", padx=8)
        ttk.Button(shortcuts, text="Kuyruğa git", command=lambda: self.tabs.select(self.queue_tab)).pack(side="left")

    def _build_new_report(self):
        ttk.Label(self.new_tab, text="Rapor taslağı", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.new_tab, text="İçeriği oku ve doğru kategoriyi kendin seç. DM ile gönderi kayıtları ayrıdır.",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 8))
        self.kind_tabs = ttk.Notebook(self.new_tab)
        self.kind_tabs.pack(fill="both", expand=True)
        post_scroll = ScrollFrame(self.kind_tabs, padding=10)
        dm_scroll = ScrollFrame(self.kind_tabs, padding=10)
        bulk_scroll = ScrollFrame(self.kind_tabs, padding=10)
        self.post_form, self.dm_form, self.bulk_form = post_scroll.inner, dm_scroll.inner, bulk_scroll.inner
        self.kind_tabs.add(post_scroll, text="Düz gönderi")
        self.kind_tabs.add(dm_scroll, text="DM / konuşma")
        self.kind_tabs.add(bulk_scroll, text="Toplu içe aktar")

        self.post_url = tk.StringVar()
        self.post_target = tk.StringVar()
        self.post_category = tk.StringVar(value=CATEGORIES[1])
        self.dm_target = tk.StringVar()
        self.dm_reference = tk.StringVar()
        self.dm_category = tk.StringVar(value=CATEGORIES[1])

        self._make_entry(self.post_form, "Gönderi bağlantısı", self.post_url)
        row = ttk.Frame(self.post_form)
        row.pack(fill="x", pady=(0, 4))
        ttk.Button(row, text="Panodan yapıştır", command=self.paste_post_url).pack(side="left")
        ttk.Button(row, text="Herkese açık metni çek", command=self.fetch_post).pack(side="right")
        self._make_entry(self.post_form, "Raporlanan hesap (bağlantıdan otomatik, düzeltebilirsin)", self.post_target)
        self.post_content = self._make_text(self.post_form, "Gönderi metni", height=7)
        self._make_combo(self.post_form, "Rapor kategorisi", self.post_category, CATEGORIES)
        self.post_draft, self.post_counter = self._make_desc(self.post_form, "Rapor açıklaması")
        self._form_buttons(self.post_form, "post")

        self._make_entry(self.dm_form, "Raporlanan hesap (@kullanıcıadı)", self.dm_target)
        self._make_entry(self.dm_form, "Konuşma bağlantısı veya kendi kısa notun (isteğe bağlı)", self.dm_reference)
        self.dm_content = self._make_text(self.dm_form, "Raporlanacak DM / konuşmadan ilgili mesajlar", height=7)
        ttk.Label(self.dm_form, text="DM'yi X'te açıp ilgili mesajı veya konuşmayı kendi arayüzünden raporla.",
                  style="Warn.TLabel").pack(anchor="w", pady=4)
        self._make_combo(self.dm_form, "Rapor kategorisi", self.dm_category, CATEGORIES)
        self.dm_draft, self.dm_counter = self._make_desc(self.dm_form, "Ek açıklama (gerekiyorsa)")
        self._form_buttons(self.dm_form, "dm")

        self._build_bulk()

    def _build_bulk(self):
        form = self.bulk_form
        ttk.Label(form, text="Birçok bağlantıyı tek seferde kuyruğa al. İçlerinde başka yazılar olabilir; "
                              "x.com / twitter.com gönderi bağlantıları otomatik bulunur. Hiçbir şey X'e gönderilmez.",
                  style="Sub.TLabel", wraplength=900).pack(anchor="w", pady=(0, 6))
        self.bulk_text = self._make_text(form, "Bağlantılar", height=10)
        ttk.Button(form, text="Panodan yapıştır", command=self.paste_bulk).pack(anchor="w", pady=(0, 6))
        self.bulk_category = tk.StringVar(value=CATEGORIES[1])
        self._make_combo(form, "Hepsi için başlangıç kategorisi (sonra tek tek değiştirebilirsin)", self.bulk_category, CATEGORIES)
        self.bulk_ai = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="Her gönderi için AI ile açıklama taslağı da hazırla (ayarlı sağlayıcı)",
                        variable=self.bulk_ai).pack(anchor="w", pady=4)
        ttk.Button(form, text="Bul, metinleri çek ve kuyruğa ekle", style="Primary.TButton",
                   command=self.bulk_import).pack(anchor="e", pady=8)

    def _make_entry(self, parent, label, variable):
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=4)
        ttk.Label(box, text=label).pack(anchor="w")
        entry = ttk.Entry(box, textvariable=variable)
        entry.pack(fill="x", pady=(3, 0))
        return entry

    def _make_text(self, parent, label, height=5):
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=4)
        ttk.Label(box, text=label).pack(anchor="w")
        edit = tk.Text(box, height=height, wrap="word", font=("Segoe UI", 10), relief="solid", bd=1, undo=True)
        edit.pack(fill="x", pady=(3, 0))
        return edit

    def _make_desc(self, parent, label):
        """Açıklama kutusu + canlı karakter sayacı."""
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=4)
        head = ttk.Frame(box)
        head.pack(fill="x")
        ttk.Label(head, text=label).pack(side="left")
        counter = ttk.Label(head, text=f"0 / {MAX_DESC}")
        counter.pack(side="right")
        edit = tk.Text(box, height=4, wrap="word", font=("Segoe UI", 10), relief="solid", bd=1, undo=True)
        edit.pack(fill="x", pady=(3, 0))
        edit.bind("<KeyRelease>", lambda _e: self._update_counter(edit, counter))
        edit._counter = counter  # set_text sonrası güncellemek için
        return edit, counter

    def _update_counter(self, widget, counter):
        n = len(widget.get("1.0", "end").strip())
        counter.configure(text=f"{n} / {MAX_DESC}", style="Bad.TLabel" if n > MAX_DESC else "TLabel")

    def _make_combo(self, parent, label, variable, values):
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=4)
        ttk.Label(box, text=label).pack(anchor="w")
        ttk.Combobox(box, textvariable=variable, values=values, state="readonly", width=34).pack(anchor="w", pady=(3, 0))

    def _form_buttons(self, parent, kind):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="AI ile açıklama taslağı", command=lambda: self.make_draft(kind)).pack(side="left")
        ttk.Button(row, text="250'ye kısalt", command=lambda: self.trim_form(kind)).pack(side="left", padx=6)
        ttk.Button(row, text="Açıklamayı kopyala", command=lambda: self.copy_draft(kind)).pack(side="left")
        ttk.Button(row, text="Kuyruğa ekle", style="Primary.TButton", command=lambda: self.add_item(kind)).pack(side="right")

    def _build_queue(self):
        ttk.Label(self.queue_tab, text="Kuyruk ve sonuçlar", style="Title.TLabel").pack(anchor="w")
        bar = ttk.Frame(self.queue_tab)
        bar.pack(fill="x", pady=8)
        self.filter_var = tk.StringVar(value="Tümü")
        self.search_var = tk.StringVar()
        ttk.Label(bar, text="Ara:").pack(side="left")
        ttk.Entry(bar, textvariable=self.search_var, width=26).pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Göster:").pack(side="left")
        ttk.Combobox(bar, textvariable=self.filter_var, state="readonly", width=16,
                     values=["Tümü", "Düz gönderi", "DM / konuşma", "Bekliyor", "Raporlandı", "Sonucu girilmemiş"]
                     ).pack(side="left", padx=6)
        self.filter_var.trace_add("write", lambda *_: self._refresh_queue())
        self.search_var.trace_add("write", lambda *_: self._refresh_queue())
        ttk.Button(bar, text="JSON dışa aktar", command=lambda: self.export("json")).pack(side="right", padx=4)
        ttk.Button(bar, text="CSV dışa aktar", command=lambda: self.export("csv")).pack(side="right")
        ttk.Button(bar, text="JSON içe aktar", command=self.import_json).pack(side="right", padx=4)
        holder, self.tree = self._tree(self.queue_tab, [("kind", "Tür", 120), ("target", "Raporlanan hesap", 170),
                                                        ("category", "Kategori", 230), ("outcome", "Sonuç", 180),
                                                        ("date", "Tarih", 110)], 12)
        holder.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select_item)
        self.tree.bind("<Double-1>", lambda _e: self.edit_selected())
        detail = self._card(self.queue_tab, "Seçili kayıt")
        detail.pack(fill="x", pady=(8, 0))
        self.detail_var = tk.StringVar(value="Bir kayıt seç.")
        ttk.Label(detail, textvariable=self.detail_var, wraplength=1000, justify="left").pack(anchor="w")
        controls = ttk.Frame(detail)
        controls.pack(fill="x", pady=(8, 0))
        ttk.Button(controls, text="Aç + açıklamayı kopyala", style="Primary.TButton",
                   command=self.open_and_copy).pack(side="left")
        ttk.Button(controls, text="Açıklamayı kopyala", command=self.copy_selected_item).pack(side="left", padx=6)
        ttk.Button(controls, text="Düzenle", command=self.edit_selected).pack(side="left")
        ttk.Button(controls, text="Raporladım", command=self.mark_done).pack(side="left", padx=6)
        ttk.Button(controls, text="Kabul edildi", command=lambda: self.set_outcome("accepted")).pack(side="left")
        ttk.Button(controls, text="İşlem yok / ret", command=lambda: self.set_outcome("rejected")).pack(side="left", padx=6)
        ttk.Button(controls, text="Sil", command=self.delete_selected).pack(side="right")

    def _build_learning(self):
        ttk.Label(self.learning_tab, text="Yerel rapor öğrenmesi", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.learning_tab, text="Yalnızca bu bilgisayardaki etiketlerden öğrenir. Bir ifadenin gelecekte "
                                          "kabul edileceğini garanti etmez.", style="Sub.TLabel",
                  wraplength=980).pack(anchor="w", pady=(2, 10))
        self.learning_stats = tk.StringVar(value="Henüz sonuç yok.")
        ttk.Label(self.learning_tab, textvariable=self.learning_stats, font=("Segoe UI", 12),
                  wraplength=1000).pack(anchor="w", pady=8)
        self.signals = tk.Text(self.learning_tab, height=14, wrap="word", font=("Consolas", 10), state="disabled")
        self.signals.pack(fill="both", expand=True)
        prediction = ttk.Frame(self.learning_tab)
        prediction.pack(fill="x", pady=8)
        ttk.Button(prediction, text="Seçili kaydı yerel modelle incele", command=self.predict_selected).pack(side="left")
        self.prediction_var = tk.StringVar(value="Model için en az 2 kabul ve 2 ret sonucu gerekir.")
        ttk.Label(prediction, textvariable=self.prediction_var, wraplength=720).pack(side="left", padx=10)
        ttk.Button(self.learning_tab, text="Öğrenme sonuçlarını temizle", command=self.clear_outcomes).pack(anchor="e", pady=8)
        ttk.Label(self.learning_tab, text="Model metin oluşturmaz ve rapor göndermez; kabul/ret etiketlerinden basit "
                                          "kelime istatistikleri çıkarır.", style="Warn.TLabel").pack(anchor="w")

    def _build_mail(self):
        ttk.Label(self.mail_tab, text="E-posta sonuç takibi", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.mail_tab, text="X bazen rapor sonrası e-posta göndermeyebilir. E-posta gelirse karar ve hedef "
                                      "hesap yerelde eşleştirilir.", style="Sub.TLabel",
                  wraplength=1000).pack(anchor="w", pady=(2, 10))
        box = self._card(self.mail_tab, "IMAP posta kutusu")
        box.pack(fill="x")
        self.mail_host = tk.StringVar(value=self.settings.get("mail_host", "imap.gmail.com"))
        self.mail_port = tk.StringVar(value=str(self.settings.get("mail_port", "993")))
        self.mail_user = tk.StringVar(value=self.settings.get("mail_user", ""))
        self.mail_auto = tk.BooleanVar(value=self.settings.get("mail_auto", False))
        top = ttk.Frame(box)
        top.pack(fill="x")
        for label, var, width in [("IMAP sunucusu", self.mail_host, 28), ("Port", self.mail_port, 8),
                                  ("E-posta adresi", self.mail_user, 32)]:
            group = ttk.Frame(top)
            group.pack(side="left", padx=(0, 12), anchor="n")
            ttk.Label(group, text=label).pack(anchor="w")
            ttk.Entry(group, textvariable=var, width=width).pack(pady=(3, 0))
        ttk.Label(box, text="Uygulama parolası").pack(anchor="w", pady=(10, 2))
        secretrow = ttk.Frame(box)
        secretrow.pack(fill="x")
        self.mail_password = ttk.Entry(secretrow, show="•", width=44)
        self.mail_password.pack(side="left")
        ttk.Button(secretrow, text="Kasaya kaydet", command=self.save_mail_secret).pack(side="left", padx=7)
        ttk.Checkbutton(box, text="Uygulama açıkken 15 dakikada bir kontrol et", variable=self.mail_auto,
                        command=self.save_mail_settings).pack(anchor="w", pady=(8, 0))
        ttk.Label(box, text="Uygulama parolası kullan; normal e-posta parolanı yazma. Parola Windows kimlik "
                            "kasasına kaydedilir. IMAP destekleyen sağlayıcı gerekir.",
                  style="Warn.TLabel", wraplength=1000).pack(anchor="w", pady=(8, 0))
        actions = ttk.Frame(self.mail_tab)
        actions.pack(fill="x", pady=10)
        ttk.Button(actions, text="Şimdi gelen kutusunu tara", style="Primary.TButton", command=self.sync_mail).pack(side="left")
        ttk.Button(actions, text="Bağlantıyı unut", command=self.forget_mail).pack(side="left", padx=8)
        ttk.Button(actions, text="Seçili e-posta sonucunu kayda uygula", command=self.apply_selected_mail).pack(side="left")
        self.mail_status = tk.StringVar(value="E-posta bağlantısı kurulmadı.")
        ttk.Label(self.mail_tab, textvariable=self.mail_status).pack(anchor="w")
        holder, self.mail_tree = self._tree(self.mail_tab, [("date", "Tarih", 140), ("sender", "Gönderen", 200),
                                                            ("subject", "Konu", 260), ("result", "Algılanan sonuç", 160),
                                                            ("target", "Eşleşme / not", 240)], 10)
        holder.pack(fill="x", pady=6)
        ttk.Label(self.mail_tab, text="Yalnızca X/Twitter göndericili son 60 e-posta taranır; e-posta silinmez veya "
                                      "gönderilmez. Algılanan karar yerel öğrenmeye eklenmeden önce sen doğrularsın.",
                  style="Sub.TLabel", wraplength=1000).pack(anchor="w", pady=6)

    def _build_settings(self):
        ttk.Label(self.settings_tab, text="AI sağlayıcıları ve anahtarlar", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.settings_tab, text="Yerel Ollama, Gemini, Groq, Cerebras ve OpenRouter(:free) ücretsiz "
                                          "kullanılabilir. Anahtar/ücret/limit sağlayıcıya aittir.",
                  style="Sub.TLabel", wraplength=980).pack(anchor="w", pady=(2, 10))
        box = self._card(self.settings_tab, "Taslak için AI")
        box.pack(fill="x")
        saved = self.settings.get("provider", DEFAULT_PROVIDER)
        if saved not in PROVIDERS:
            saved = DEFAULT_PROVIDER
        self.provider_var = tk.StringVar(value=saved)
        self._cur_provider = saved
        self.ai_base_var = tk.StringVar()
        self.ai_model_var = tk.StringVar()
        self.fallback_var = tk.BooleanVar(value=self.settings.get("fallback", False))
        self.fewshot_var = tk.BooleanVar(value=self.settings.get("fewshot", True))
        self.lang_var = tk.StringVar(value=self.settings.get("draft_lang", "tr"))
        self.show_token = tk.BooleanVar(value=False)
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text="Sağlayıcı").pack(side="left")
        selector = ttk.Combobox(row, textvariable=self.provider_var, values=list(PROVIDERS), state="readonly", width=26)
        selector.pack(side="left", padx=8)
        selector.bind("<<ComboboxSelected>>", self.provider_changed)
        ttk.Label(row, text="Model").pack(side="left", padx=(12, 0))
        ttk.Entry(row, textvariable=self.ai_model_var, width=36).pack(side="left", padx=8)
        self.provider_note = ttk.Label(box, text="", style="Sub.TLabel", wraplength=980)
        self.provider_note.pack(anchor="w", pady=(6, 0))
        ttk.Label(box, text="Base URL").pack(anchor="w", pady=(8, 2))
        ttk.Entry(box, textvariable=self.ai_base_var).pack(fill="x")
        ttk.Label(box, text="API anahtarı (boş bırakırsan kayıtlı anahtar korunur; Ollama için gerekmez)").pack(anchor="w", pady=(8, 2))
        tokenrow = ttk.Frame(box)
        tokenrow.pack(fill="x")
        self.ai_token = ttk.Entry(tokenrow, show="•", width=60)
        self.ai_token.pack(side="left")
        ttk.Checkbutton(tokenrow, text="Göster", variable=self.show_token,
                        command=lambda: self.ai_token.configure(show="" if self.show_token.get() else "•")
                        ).pack(side="left", padx=8)
        self.key_status = ttk.Label(box, text="")
        self.key_status.pack(anchor="w", pady=(4, 0))
        buttons = ttk.Frame(box)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Kaydet", style="Primary.TButton", command=self.save_ai).pack(side="left")
        ttk.Button(buttons, text="Bağlantıyı test et", command=self.test_ai).pack(side="left", padx=8)
        ttk.Button(buttons, text="Bu sağlayıcının anahtarını sil", command=self.delete_ai_key).pack(side="left")
        opts = self._card(self.settings_tab, "Davranış")
        opts.pack(fill="x", pady=10)
        ttk.Checkbutton(opts, text="Başarısız olursa anahtarı kayıtlı diğer sağlayıcıları sırayla dene",
                        variable=self.fallback_var, command=self._collect_ai_settings).pack(anchor="w")
        ttk.Checkbutton(opts, text="Kabul edilen eski açıklamaları üslup örneği olarak taslak isteğine ekle (yerel öğrenme)",
                        variable=self.fewshot_var, command=self._collect_ai_settings).pack(anchor="w", pady=2)
        langrow = ttk.Frame(opts)
        langrow.pack(anchor="w", pady=4)
        ttk.Label(langrow, text="Taslak dili").pack(side="left")
        lang = ttk.Combobox(langrow, textvariable=self.lang_var, values=["tr", "en"], state="readonly", width=6)
        lang.pack(side="left", padx=8)
        lang.bind("<<ComboboxSelected>>", lambda _e: self._collect_ai_settings())
        data = self._card(self.settings_tab, "Veri")
        data.pack(fill="x")
        ttk.Label(data, text=f"Klasör: {core.APP_DIR}\nHer gün otomatik yedek alınır (son 7).", wraplength=980).pack(anchor="w")
        drow = ttk.Frame(data)
        drow.pack(anchor="w", pady=6)
        ttk.Button(drow, text="Veri klasörünü aç", command=self.open_data_dir).pack(side="left")
        ttk.Button(drow, text="Şimdi yedekle", command=self.backup_now).pack(side="left", padx=8)
        ttk.Label(self.settings_tab, text="Anahtarlar Windows Kimlik Bilgisi Kasası'nda tutulur; workspace.json "
                                          "içine yazılmaz. Harici AI'ye gönderilen metin o sağlayıcıya gider.",
                  style="Sub.TLabel", wraplength=980).pack(anchor="w", pady=10)
        self._load_provider_cfg(saved)

    def _build_help(self):
        ttk.Label(self.help_tab, text="Kullanım kılavuzu ve SSS", style="Title.TLabel").pack(anchor="w")
        holder = ttk.Frame(self.help_tab)
        holder.pack(fill="both", expand=True, pady=(8, 0))
        guide = tk.Text(holder, wrap="word", font=("Segoe UI", 10), padx=14, pady=12)
        bar = ttk.Scrollbar(holder, orient="vertical", command=guide.yview)
        guide.configure(yscrollcommand=bar.set)
        guide.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        guide.insert("1.0", HELP_TEXT)
        guide.configure(state="disabled")

    # --------------------------------------------------- AI sağlayıcı ayarı
    def _store_provider_cfg(self, name):
        if name in PROVIDERS and hasattr(self, "ai_model_var"):
            cfgs = self.settings.setdefault("providers", {})
            cfgs[name] = {"model": self.ai_model_var.get().strip(), "base": self.ai_base_var.get().strip()}

    def _load_provider_cfg(self, name):
        spec = PROVIDERS[name]
        cfg = self.settings.get("providers", {}).get(name, {})
        self.ai_model_var.set(cfg.get("model") or spec["model"])
        self.ai_base_var.set(cfg.get("base") or spec["base"])
        self.provider_note.configure(text=spec.get("note", ""))
        self.ai_token.delete(0, "end")
        self._refresh_key_status()

    def _refresh_key_status(self):
        name = self.provider_var.get()
        if PROVIDERS[name]["kind"] == "ollama":
            self.key_status.configure(text="Anahtar gerekmez.", style="TLabel")
        elif KEYRING is None:
            self.key_status.configure(text="Anahtar deposu (keyring) yok — anahtar kaydedilemez.", style="Bad.TLabel")
        elif get_secret(core.provider_secret_key(name)):
            self.key_status.configure(text="✓ Anahtar kasada kayıtlı.", style="Ok.TLabel")
        else:
            self.key_status.configure(text="Anahtar kayıtlı değil.", style="Bad.TLabel")

    def provider_changed(self, _event=None):
        self._store_provider_cfg(self._cur_provider)
        self._cur_provider = self.provider_var.get()
        self._load_provider_cfg(self._cur_provider)

    def _collect_ai_settings(self):
        """Arayüzdeki (kaydedilmemiş) değerleri settings'e yansıtır; sır içermez."""
        if not hasattr(self, "provider_var"):
            return
        name = self.provider_var.get()
        self._store_provider_cfg(name)
        self.settings.update({"provider": name, "fallback": self.fallback_var.get(),
                              "fewshot": self.fewshot_var.get(), "draft_lang": self.lang_var.get()})

    def save_ai(self):
        self._collect_ai_settings()
        name = self.provider_var.get()
        token = self.ai_token.get().strip()
        if token:
            try:
                set_secret(core.provider_secret_key(name), token)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("AI anahtarı", str(exc))
                return False
            self.ai_token.delete(0, "end")
        self._save()
        self._refresh_key_status()
        self.status_var.set("AI ayarları kaydedildi")
        return True

    def delete_ai_key(self):
        name = self.provider_var.get()
        if messagebox.askyesno("Anahtarı sil", f"{name} için kayıtlı anahtar silinsin mi?"):
            delete_secret(core.provider_secret_key(name))
            self._refresh_key_status()

    def _entry_for(self, name):
        cfg = self.settings.get("providers", {}).get(name, {})
        spec = PROVIDERS[name]
        return {"name": name, "model": cfg.get("model") or spec["model"], "base": cfg.get("base") or spec["base"],
                "key": get_secret(core.provider_secret_key(name)) if spec["kind"] != "ollama" else ""}

    def _chain(self):
        self._collect_ai_settings()
        primary = self.settings.get("provider", DEFAULT_PROVIDER)
        chain = [self._entry_for(primary)]
        if self.settings.get("fallback"):
            for name, spec in PROVIDERS.items():
                if name == primary or spec["kind"] == "ollama":
                    continue
                entry = self._entry_for(name)
                if entry["key"] and entry["model"] and entry["base"]:
                    chain.append(entry)
        return chain

    def test_ai(self):
        if not self.save_ai():
            return
        entry = self._entry_for(self.provider_var.get())
        self._async(lambda p: core.ai_complete_chain([entry], "Sadece TAMAM yaz.", p)[0],
                    lambda value: messagebox.showinfo("AI bağlantısı", "Bağlantı başarılı: " + value[:100]),
                    "AI bağlantısı test ediliyor")

    def open_data_dir(self):
        core.APP_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(core.APP_DIR))  # type: ignore[attr-defined]
            else:
                webbrowser.open(core.APP_DIR.as_uri())
        except Exception as exc:  # noqa: BLE001
            messagebox.showinfo("Veri klasörü", f"{core.APP_DIR}\n({exc})")

    def backup_now(self):
        self._save()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = core.BACKUP_DIR / f"workspace-manual-{stamp}.json"
        try:
            core.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            core.save_json_atomic(target, {"items": self.items, "mail_events": self.mail_events})
            messagebox.showinfo("Yedek", f"Yedek alındı:\n{target}")
        except OSError as exc:
            messagebox.showerror("Yedek", str(exc))

    # --------------------------------------------------------------- e-posta
    def save_mail_settings(self):
        self.settings.update({"mail_host": self.mail_host.get().strip(), "mail_port": self.mail_port.get().strip(),
                              "mail_user": self.mail_user.get().strip(), "mail_auto": self.mail_auto.get()})
        self._save()

    def save_mail_secret(self):
        address = self.mail_user.get().strip()
        if not address:
            messagebox.showerror("E-posta", "Önce e-posta adresini gir.")
            return
        if not self.mail_password.get():
            messagebox.showerror("E-posta", "Sağlayıcının uygulama parolasını gir.")
            return
        try:
            set_secret("mail." + address.casefold(), self.mail_password.get())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("E-posta kasası", str(exc))
            return
        self.mail_password.delete(0, "end")
        self.save_mail_settings()
        self.mail_status.set("Parola Windows kimlik kasasına kaydedildi.")

    def forget_mail(self):
        address = self.mail_user.get().strip().casefold()
        if address:
            delete_secret("mail." + address)
        self.mail_password.delete(0, "end")
        self.mail_user.set("")
        self.settings["mail_user"] = ""
        self._save()
        self.mail_status.set("E-posta bağlantı bilgisi silindi.")

    @staticmethod
    def _sync_mail_worker(host, address, port, password, existing, progress):
        if not host or not address or not password:
            raise ValueError("IMAP sunucusu, e-posta adresi ve kasaya kayıtlı uygulama parolası gerekli.")
        try:
            connection = imaplib.IMAP4_SSL(host, port, timeout=25)
        except OSError as exc:
            raise RuntimeError(f"IMAP sunucusuna bağlanılamadı ({host}:{port}): {exc}") from exc
        try:
            try:
                connection.login(address, password)
            except imaplib.IMAP4.error as exc:
                raise RuntimeError("E-posta girişi reddedildi. IMAP açık mı ve UYGULAMA parolası mı kullanıldı? "
                                   f"({exc})") from exc
            connection.select("INBOX", readonly=True)
            result, data = connection.search(None, "OR", "FROM", '"x.com"', "FROM", '"twitter.com"')
            if result != "OK":
                raise RuntimeError("Gelen kutusu listelenemedi.")
            if not data or not data[0]:
                return []
            ids = data[0].split()[-60:]
            added = []
            import email
            for n, uid in enumerate(reversed(ids), 1):
                progress(f"E-postalar okunuyor… {n}/{len(ids)}")
                result, payload = connection.fetch(uid, "(BODY.PEEK[])")
                if result != "OK" or not payload or not isinstance(payload[0], tuple):
                    continue
                msg = email.message_from_bytes(payload[0][1])
                event = core.parse_x_message(msg, uid.decode("ascii", errors="ignore"))
                if event is None or event["message_id"] in existing:
                    continue
                existing.add(event["message_id"])
                added.append(event)
            return added
        finally:
            try:
                connection.logout()
            except Exception:  # noqa: BLE001
                pass

    def sync_mail(self):
        self.save_mail_settings()
        host, address = self.mail_host.get().strip(), self.mail_user.get().strip()
        try:
            port = int(self.mail_port.get().strip() or "993")
        except ValueError:
            messagebox.showerror("E-posta", "Port sayı olmalı (genelde 993).")
            return
        password = get_secret("mail." + address.casefold()) if address else ""
        existing = {x.get("message_id") for x in self.mail_events}
        self.mail_status.set("Salt okunur gelen kutusu taranıyor…")
        self._async(lambda p: self._sync_mail_worker(host, address, port, password, existing, p),
                    self._apply_mail_events, "E-posta eşitleniyor")

    def _apply_mail_events(self, added):
        for event in added:
            candidates = core.match_event(event, self.items)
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
        self._save()
        self._refresh_all()
        matched = sum(bool(x.get("matched_id")) for x in added)
        self.mail_status.set(f"Tarama tamamlandı · {len(added)} yeni X e-postası · {matched} kayıt eşleşti")

    def _auto_sync(self):
        try:
            user = self.settings.get("mail_user", "")
            if self.settings.get("mail_auto") and user and get_secret("mail." + user.casefold()) and not self.busy:
                self.sync_mail()
        except Exception as exc:  # noqa: BLE001
            log_exception(f"auto_sync: {exc!r}")
        self.after(900_000, self._auto_sync)

    def _refresh_mail(self):
        if not hasattr(self, "mail_tree"):
            return
        self.mail_tree.delete(*self.mail_tree.get_children())
        labels = {"accepted": "İşlem yapıldı", "rejected": "İşlem yok / ret", "unknown": "Karar tanınmadı"}
        for i, event in enumerate(self.mail_events[:100]):
            self.mail_tree.insert("", "end", iid="mail" + str(i), values=(
                event.get("date", "")[:16], event.get("sender", ""), event.get("subject", ""),
                labels.get(event.get("outcome"), "Bilinmiyor"), event.get("target") or event.get("evidence", "")))

    def apply_selected_mail(self):
        selection = self.mail_tree.selection()
        if not selection:
            messagebox.showinfo("E-posta sonucu", "Önce bir e-posta sonucu seç.")
            return
        try:
            index = int(selection[0].removeprefix("mail"))
        except ValueError:
            return
        if not 0 <= index < len(self.mail_events):
            return
        event = self.mail_events[index]
        if event.get("outcome") not in ("accepted", "rejected"):
            messagebox.showinfo("E-posta sonucu", "Bu e-postadaki karar tanınmadı. Sonucu kuyruktan elle gir.")
            return
        item = next((x for x in self.items if x.get("id") == event.get("matched_id")), None)
        if item is None:
            chosen = self._selected_item()
            if chosen and messagebox.askyesno(
                    "Elle eşleştir", f"Otomatik eşleşme yok. Bu e-posta sonucu Kuyruk'ta seçili "
                                     f"'{chosen.get('target', '')}' kaydına uygulansın mı?"):
                item = chosen
            else:
                messagebox.showinfo("E-posta sonucu", "Eşleşen kayıt yok. Kuyruk sekmesinde bir kayıt seçip tekrar dene.")
                return
        answer = "X'in işlem yaptığını" if event["outcome"] == "accepted" else "X'in işlem yapmadığını/ihlal bulmadığını"
        if messagebox.askyesno("Sonucu doğrula", f"{item.get('target', '')} için e-postada {answer} anlaşılıyor. "
                                                 "Bu sonucu yerel öğrenmeye ekleyeyim mi?"):
            item["outcome"] = event["outcome"]
            item["outcome_source"] = "Kullanıcının doğruladığı e-posta: " + event.get("subject", "")[:120]
            item["done"] = True
            event["matched_id"] = item["id"]
            self._save()
            self._refresh_all()
            self.status_var.set("E-posta sonucu doğrulandı ve yerel öğrenmeye eklendi")

    # ------------------------------------------------------- rapor hazırlama
    def _widgets(self, kind):
        if kind == "post":
            return self.post_content, self.post_draft, self.post_category
        return self.dm_content, self.dm_draft, self.dm_category

    def _set_text(self, widget, text):
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        counter = getattr(widget, "_counter", None)
        if counter is not None:
            self._update_counter(widget, counter)

    def paste_post_url(self):
        try:
            links = core.extract_links(self.clipboard_get())
        except tk.TclError:
            links = []
        if not links:
            messagebox.showinfo("Pano", "Panoda bir x.com / twitter.com gönderi bağlantısı bulunamadı.")
            return
        self.post_url.set(links[0])
        self.post_target.set(core.target_from_url(links[0]))

    def paste_bulk(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            messagebox.showinfo("Pano", "Pano boş.")
            return
        self.bulk_text.insert("end", ("\n" if self.bulk_text.get("1.0", "end").strip() else "") + text)

    def fetch_post(self):
        try:
            url = core.clean_url(self.post_url.get())
        except ValueError as exc:
            messagebox.showerror("Bağlantı", str(exc))
            return
        self.post_url.set(url)

        def done(result):
            text, handle = result
            self._set_text(self.post_content, text)
            if handle:
                self.post_target.set(handle)
            elif not self.post_target.get():
                self.post_target.set(core.target_from_url(url))
            self.status_var.set("Gönderi metni alındı")

        self._async(lambda p: core.fetch_public_post(url), done, "Gönderi alınıyor")

    def make_draft(self, kind):
        content_w, draft_w, cat_var = self._widgets(kind)
        content = content_w.get("1.0", "end").strip()
        if not content:
            messagebox.showinfo("İçerik gerekli", "Önce raporlanacak içeriği ekle.")
            return
        target = (self.post_target.get().strip() or core.target_from_url(self.post_url.get())) if kind == "post" \
            else self.dm_target.get().strip()
        self._draft_async(kind, target, cat_var.get(), content, lambda text: self._set_text(draft_w, text))

    def _draft_async(self, kind, target, category, content, on_text):
        chain = self._chain()
        prompt = core.draft_prompt("DM" if kind == "dm" else "Düz gönderi", target, category, content,
                                   self.settings.get("draft_lang", "tr"))
        if self.settings.get("fewshot", True):
            prompt += core.few_shot_block(self.items)

        def done(result):
            answer, used = result
            draft, note = core.parse_draft(answer)
            if draft is None:
                messagebox.showinfo("AI ihlal görmedi", note + "\n\nBu yalnızca bir model görüşüdür; "
                                                           "içeriği kendin değerlendir. Açıklama kutusu değiştirilmedi.")
                return
            on_text(draft)
            self.status_var.set(f"AI taslağı hazır ({used}). {note} Göndermeden önce gözden geçir.".replace("  ", " "))

        self._async(lambda p: core.ai_complete_chain(chain, prompt, p), done, "AI taslağı hazırlanıyor")

    def trim_form(self, kind):
        _c, draft_w, _cat = self._widgets(kind)
        text = draft_w.get("1.0", "end").strip()
        self._set_text(draft_w, core.trim_desc(text))

    def copy_draft(self, kind):
        _c, draft_w, _cat = self._widgets(kind)
        text = draft_w.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status_var.set("Açıklama panoya kopyalandı")

    def add_item(self, kind):
        content_w, draft_w, cat_var = self._widgets(kind)
        if kind == "post":
            try:
                reference = core.clean_url(self.post_url.get())
            except ValueError as exc:
                messagebox.showerror("Gönderi bağlantısı", str(exc))
                return
            target = self.post_target.get().strip() or core.target_from_url(reference)
        else:
            target = self.dm_target.get().strip()
            reference = self.dm_reference.get().strip()
            if not target:
                messagebox.showerror("Raporlanan hesap", "DM akışında hedef hesabı belirt.")
                return
        if target and not target.startswith("@"):
            target = "@" + target
        content = content_w.get("1.0", "end").strip()
        text = draft_w.get("1.0", "end").strip()
        if not content:
            messagebox.showinfo("İçerik gerekli", "Raporlanacak içeriği ekle.")
            return
        if len(text) > MAX_DESC:
            if messagebox.askyesno("Karakter sınırı", f"Açıklama {len(text)} karakter (sınır {MAX_DESC}). "
                                                      "Otomatik kısaltayım mı?"):
                text = core.trim_desc(text)
                self._set_text(draft_w, text)
            else:
                return
        if kind == "post" and any(x.get("reference") == reference for x in self.items):
            messagebox.showinfo("Kuyruk", "Bu gönderi zaten sırada.")
            return
        self.items.insert(0, core.make_item(kind, target, reference, cat_var.get(), content, text))
        self._save()
        self._refresh_all()
        self.tabs.select(self.queue_tab)
        self.status_var.set("Rapor sırasına eklendi")

    def bulk_import(self):
        raw = self.bulk_text.get("1.0", "end")
        links = core.extract_links(raw)
        if not links:
            messagebox.showinfo("Toplu içe aktar", "Metinde x.com / twitter.com gönderi bağlantısı bulunamadı.")
            return
        if len(links) > 60 and not messagebox.askyesno(
                "Çok bağlantı", f"{len(links)} bağlantı bulundu; çekmek birkaç dakika sürebilir. Devam edilsin mi?"):
            return
        category = self.bulk_category.get()
        use_ai = self.bulk_ai.get()
        chain = self._chain() if use_ai else []
        lang = self.settings.get("draft_lang", "tr")
        few = core.few_shot_block(self.items) if (use_ai and self.settings.get("fewshot", True)) else ""
        known = {x.get("reference") for x in self.items}

        def work(progress):
            added, skipped, failed, no_violation = [], 0, [], 0
            for i, url in enumerate(links, 1):
                progress(f"Toplu içe aktarma {i}/{len(links)}…")
                if url in known:
                    skipped += 1
                    continue
                try:
                    content, handle = core.fetch_public_post(url)
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{url} — {exc}")
                    continue
                target = handle or core.target_from_url(url)
                text = ""
                if use_ai:
                    try:
                        answer, _used = core.ai_complete_chain(chain, core.draft_prompt(
                            "Düz gönderi", target, category, content, lang) + few)
                        draft, _note = core.parse_draft(answer)
                        if draft is None:
                            no_violation += 1
                        else:
                            text = draft
                    except Exception as exc:  # noqa: BLE001
                        failed.append(f"{url} — AI taslağı alınamadı: {exc}")
                added.append(core.make_item("post", target, url, category, content, text))
                known.add(url)
                time.sleep(0.4)  # nazik ol: oEmbed servisini yorma
            return added, skipped, failed, no_violation

        def done(result):
            added, skipped, failed, no_violation = result
            self.items[0:0] = list(reversed(added))
            self._save()
            self._refresh_all()
            lines = [f"{len(added)} gönderi kuyruğa eklendi.", f"{skipped} tanesi zaten kuyruktaydı."]
            if no_violation:
                lines.append(f"{no_violation} gönderide AI ihlal görmedi (açıklama boş bırakıldı).")
            if failed:
                lines.append(f"\n{len(failed)} bağlantı alınamadı (silinmiş/korumalı olabilir):")
                lines += ["• " + f[:160] for f in failed[:12]]
            messagebox.showinfo("Toplu içe aktarma", "\n".join(lines))
            if added:
                self.bulk_text.delete("1.0", "end")
                self.tabs.select(self.queue_tab)

        self._async(work, done, "Toplu içe aktarma")

    # ---------------------------------------------------------------- kuyruk
    @staticmethod
    def _kind_label(item):
        return "DM / konuşma" if item.get("kind") == "dm" else "Düz gönderi"

    @staticmethod
    def _outcome_label(item):
        return {"accepted": "İşlem yapıldı / kabul", "rejected": "İşlem yok / reddedildi"}.get(
            item.get("outcome"), "Sonuç bekleniyor" if item.get("done") else "Sırada")

    def _refresh_all(self):
        self._refresh_queue()
        self._refresh_dashboard()
        self._refresh_learning()
        self._refresh_mail()

    def _refresh_dashboard(self):
        self.stat_vars["total"].set(str(len(self.items)))
        self.stat_vars["pending"].set(str(sum(not x.get("done") for x in self.items)))
        self.stat_vars["done"].set(str(sum(bool(x.get("done")) for x in self.items)))
        self.stat_vars["learned"].set(str(len(core.labeled_items(self.items))))
        self.recent_tree.delete(*self.recent_tree.get_children())
        for i, item in enumerate(self.items[:8]):
            self.recent_tree.insert("", "end", iid="recent" + str(i), values=(
                self._kind_label(item), item.get("target", ""), item.get("category", ""), self._outcome_label(item)))

    def _matches_filter(self, item):
        flt = self.filter_var.get()
        if flt == "Düz gönderi" and item.get("kind") != "post":
            return False
        if flt == "DM / konuşma" and item.get("kind") != "dm":
            return False
        if flt == "Bekliyor" and item.get("done"):
            return False
        if flt == "Raporlandı" and not item.get("done"):
            return False
        if flt == "Sonucu girilmemiş" and (item.get("outcome") or not item.get("done")):
            return False
        query = core.fold_tr(self.search_var.get().strip())
        if query:
            hay = core.fold_tr(" ".join(str(item.get(k, "")) for k in ("target", "category", "content", "text", "reference")))
            return query in hay
        return True

    def _refresh_queue(self):
        if not hasattr(self, "tree"):
            return
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for item in self.items:
            if self._matches_filter(item):
                self.tree.insert("", "end", iid=item["id"], values=(
                    self._kind_label(item), item.get("target", ""), item.get("category", ""),
                    self._outcome_label(item), item.get("date", "")[:10]))
        if keep and self.tree.exists(keep[0]):
            self.tree.selection_set(keep[0])
        self._select_item()

    def _selected_item(self):
        selected = self.tree.selection() if hasattr(self, "tree") else ()
        return next((x for x in self.items if selected and x["id"] == selected[0]), None)

    def _select_item(self, _event=None):
        item = self._selected_item()
        if not item:
            return
        source = ("\nSonuç kaynağı: " + (item.get("outcome_source") or "elle işaretlenmedi")) if item.get("outcome") else ""
        self.detail_var.set(
            f"{self._kind_label(item)} · {item.get('target') or 'Hedef yok'} · {item.get('category', '')} · "
            f"{self._outcome_label(item)}\n{item.get('reference') or 'X DM ekranını açıp ilgili mesajı bul.'}\n"
            f"{item.get('text') or '(Ek açıklama yok)'}{source}")

    def _open_reference(self, item):
        ref = item.get("reference", "")
        if ref.startswith("https://"):
            webbrowser.open(ref)
            return True
        messagebox.showinfo("DM kaydı", "Bu kayıtta doğrudan bağlantı yok. X'te DM gelen kutunu açıp ilgili konuşmayı bul.")
        return False

    def open_selected(self):
        item = self._selected_item()
        if item:
            self._open_reference(item)

    def open_and_copy(self):
        item = self._selected_item()
        if not item:
            messagebox.showinfo("Kuyruk", "Önce bir kayıt seç.")
            return
        self._do_open_and_copy(item)

    def _do_open_and_copy(self, item):
        if item.get("text"):
            self.clipboard_clear()
            self.clipboard_append(item["text"])
        if self._open_reference(item):
            self.status_var.set("Açıldı ve açıklama panoya kopyalandı. Raporu X'te sen gönder, sonra 'Raporladım' de.")

    def open_next(self):
        item = next((x for x in self.items if not x.get("done") and x.get("reference", "").startswith("https://")), None)
        if not item:
            messagebox.showinfo("Kuyruk", "Bekleyen bağlantılı kayıt yok.")
            return
        self.tabs.select(self.queue_tab)
        self.filter_var.set("Tümü")
        self.search_var.set("")
        self._refresh_queue()
        if self.tree.exists(item["id"]):
            self.tree.selection_set(item["id"])
            self.tree.see(item["id"])
        self._do_open_and_copy(item)

    def copy_selected_item(self):
        item = self._selected_item()
        if item and item.get("text"):
            self.clipboard_clear()
            self.clipboard_append(item["text"])
            self.status_var.set("Açıklama panoya kopyalandı")

    def mark_done(self):
        item = self._selected_item()
        if item:
            item["done"] = True
            self._save()
            self._refresh_all()

    def set_outcome(self, outcome):
        item = self._selected_item()
        if item:
            item["outcome"] = outcome
            item["outcome_source"] = "Kullanıcı tarafından kaydedildi"
            item["done"] = True
            self._save()
            self._refresh_all()

    def delete_selected(self):
        item = self._selected_item()
        if item and messagebox.askyesno("Kaydı sil", f"{item.get('target', '')} kaydı silinsin mi?"):
            self.items.remove(item)
            self._save()
            self._refresh_all()
            self.detail_var.set("Kayıt silindi.")

    def edit_selected(self):
        item = self._selected_item()
        if not item:
            messagebox.showinfo("Kuyruk", "Önce bir kayıt seç.")
            return
        dlg = tk.Toplevel(self)
        dlg.title("Kaydı düzenle")
        dlg.configure(bg=BG)
        dlg.transient(self)
        dlg.geometry("640x520")
        frame = ttk.Frame(dlg, padding=14)
        frame.pack(fill="both", expand=True)
        target_var = tk.StringVar(value=item.get("target", ""))
        cat_var = tk.StringVar(value=item.get("category", CATEGORIES[-1]))
        self._make_entry(frame, "Raporlanan hesap", target_var)
        self._make_combo(frame, "Kategori", cat_var, CATEGORIES)
        ttk.Label(frame, text="İçerik (salt okunur)").pack(anchor="w", pady=(6, 0))
        content = tk.Text(frame, height=6, wrap="word", font=("Segoe UI", 9), relief="solid", bd=1)
        content.insert("1.0", item.get("content", ""))
        content.configure(state="disabled")
        content.pack(fill="x", pady=(3, 6))
        desc, counter = self._make_desc(frame, "Rapor açıklaması")
        self._set_text(desc, item.get("text", ""))

        def rewrite():
            self._draft_async(item.get("kind", "post"), target_var.get(), cat_var.get(), item.get("content", ""),
                              lambda t: dlg.winfo_exists() and self._set_text(desc, t))

        def save():
            text = desc.get("1.0", "end").strip()
            if len(text) > MAX_DESC:
                if not messagebox.askyesno("Karakter sınırı", f"{len(text)} karakter. Otomatik kısaltılsın mı?", parent=dlg):
                    return
                text = core.trim_desc(text)
            target = target_var.get().strip()
            item["target"] = ("@" + target.lstrip("@")) if target else ""
            item["category"] = cat_var.get()
            item["text"] = text
            self._save()
            self._refresh_all()
            dlg.destroy()

        row = ttk.Frame(frame)
        row.pack(fill="x", pady=10)
        ttk.Button(row, text="250'ye kısalt", command=lambda: self._set_text(desc, core.trim_desc(desc.get("1.0", "end")))).pack(side="left")
        ttk.Button(row, text="AI ile yeniden yaz", command=rewrite).pack(side="left", padx=6)
        ttk.Button(row, text="Vazgeç", command=dlg.destroy).pack(side="right")
        ttk.Button(row, text="Kaydet", style="Primary.TButton", command=save).pack(side="right", padx=6)

    # -------------------------------------------------------- yerel öğrenme
    def _refresh_learning(self):
        if not hasattr(self, "signals"):
            return
        summary = core.local_report_summary(self.items)
        model = summary["model"]
        acc = model.loo_accuracy()
        acc_text = f"   ·   Kaba doğruluk (leave-one-out): %{round(acc * 100)}" if acc is not None else ""
        self.learning_stats.set(f"Etiketli kayıt: {summary['labeled']}   ·   Kabul/işlem: {summary['accepted']}   ·   "
                                f"Ret/işlem yok: {summary['rejected']}{acc_text}\n"
                                "Bu istatistikler geçmişini özetler; gelecek kararları garanti etmez.")
        lines = ["KATEGORİ SONUÇ ÖZETİ"]
        for category, count in summary["categories"].most_common():
            lines.append(f"• {category}: {count} etiketli kayıt")
        lines += ["", "KELİME GÖRÜNÜRLÜĞÜ (her grupta en az 2 kayıtta geçenler, 5 harfli kök)"]
        if model.ready:
            for label, title in (("accepted", "Kabul/işlem"), ("rejected", "İşlem yok/ret")):
                top = model.top_tokens(label)
                lines.append(f"{title} ({model.n[label]} kayıt): " +
                             (", ".join(f"{w} ({n})" for w, n in top) if top else "Tekrarlanan kelime yok"))
            lines.append("\nNot: kelimelerin birlikte görülmesi nedensellik göstermez ve X'in kararını açıklamaz.")
        else:
            lines.append("Anlamlı karşılaştırma için her iki sonuç grubunda en az 2 kayıt gerekli. "
                         "Etiketleri yalnızca gerçek X bildirimlerinden gir.")
        self.signals.configure(state="normal")
        self.signals.delete("1.0", "end")
        self.signals.insert("1.0", "\n".join(lines))
        self.signals.configure(state="disabled")

    def predict_selected(self):
        item = self._selected_item()
        if not item:
            self.prediction_var.set("Önce Kuyruk sekmesinde bir kaydı seç.")
            return
        result = core.local_prediction(self.items, item.get("content", ""), item.get("text", ""), item.get("category", "Diğer"))
        if result is None:
            self.prediction_var.set("Model için en az 2 kabul ve 2 ret sonucu gerekir.")
            return
        probability, count = result
        label = ("kabul etiketli örneklere daha yakın" if probability >= .6 else
                 "ret etiketli örneklere daha yakın" if probability <= .4 else "iki gruba da benzer")
        self.prediction_var.set(f"Geçmişteki {count} rapora göre: %{round(probability * 100)} kabul benzerliği · {label}. "
                                "Bu yalnızca yerel metin örüntüsüdür; ihlal veya gelecek kararı değildir.")

    def clear_outcomes(self):
        if messagebox.askyesno("Öğrenme verisi", "Kayıtların sonuç etiketleri temizlensin mi? Kayıtlar ve açıklamalar kalır."):
            for item in self.items:
                item["outcome"] = ""
                item["outcome_source"] = ""
            self._save()
            self._refresh_all()

    # ------------------------------------------------------ dışa/içe aktarma
    def export(self, kind):
        path = filedialog.asksaveasfilename(defaultextension="." + kind,
                                            filetypes=[("JSON", "*.json")] if kind == "json" else [("CSV", "*.csv")])
        if not path:
            return
        try:
            if kind == "json":
                Path(path).write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                    stream.write(core.items_to_csv(self.items))
        except OSError as exc:
            messagebox.showerror("Dışa aktarma", str(exc))
            return
        messagebox.showinfo("Dışa aktarıldı", "Rapor kayıtları dosyaya kaydedildi.")

    def import_json(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            incoming = data if isinstance(data, list) else data.get("items", [])
            if not isinstance(incoming, list):
                raise ValueError("kayıt listesi bulunamadı")
        except (OSError, ValueError, AttributeError) as exc:
            messagebox.showerror("İçe aktarma", f"Dosya okunamadı: {exc}")
            return
        added = core.merge_items(self.items, incoming)
        self._save()
        self._refresh_all()
        messagebox.showinfo("İçe aktarma", f"{added} yeni kayıt eklendi; aynı bağlantılı kayıtlar atlandı.")


def selftest() -> int:
    """Paketlenmiş exe'nin temel bileşenlerini doğrular (CI kullanır): xautorep_pc.exe --selftest"""
    lines, ok = [], True
    try:
        import tkinter  # noqa: F401
        lines.append("tkinter: ok")
    except Exception as exc:  # noqa: BLE001
        ok = False
        lines.append(f"tkinter: FAIL {exc!r}")
    if KEYRING is None:
        ok = False
        lines.append("keyring: FAIL (yok)")
    else:
        name = KEYRING.get_keyring().__class__.__name__
        lines.append("keyring backend: " + name)
        if sys.platform == "win32" and "WinVault" not in name:
            ok = False
        try:
            set_secret("selftest", "x")
            ok = ok and get_secret("selftest") == "x"
            delete_secret("selftest")
            lines.append("keyring roundtrip: ok")
        except Exception as exc:  # noqa: BLE001
            ok = False
            lines.append(f"keyring roundtrip: FAIL {exc!r}")
    lines.append("SELFTEST " + ("OK" if ok else "FAILED"))
    try:
        core.APP_DIR.mkdir(parents=True, exist_ok=True)
        (core.APP_DIR / "selftest.txt").write_text("\n".join(lines), encoding="utf-8")
    except OSError:
        pass
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    XAutoRepPC().mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - pencereli exe'de sessizce kapanmasın
        log_exception(traceback.format_exc())
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("XAutoRep başlatılamadı", f"Ayrıntılar: {core.LOG_FILE}\n\n{traceback.format_exc()[-600:]}")
        except Exception:  # noqa: BLE001
            pass
        raise
