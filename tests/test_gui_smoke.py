import sys, types, tempfile, os, json
from pathlib import Path
from unittest.mock import MagicMock
PC = sys.argv[1]
tmp = tempfile.mkdtemp(); os.environ["APPDATA"] = tmp
sys.path.insert(0, PC)

class Var:
    def __init__(self, master=None, value=None): self.v = value if value is not None else ""
    def get(self): return self.v
    def set(self, v): self.v = v
    def trace_add(self, *a): pass
class Widget:
    def __init__(self, *a, **k): self._text = ""; self.kw = k; self.children = []; self.master = a[0] if a and isinstance(a[0], Widget) else None
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return MagicMock()
    def get(self, *a):
        return self._text + "\n"
    def delete(self, *a): self._text = ""
    def insert(self, i, t="", *a, **k):
        if not k and not a or isinstance(t, str) and not k: self._text += t
    def selection(self): return ()
    def get_children(self): return ()
    def exists(self, i): return False
    def winfo_class(self): return "Frame"
    def configure(self, **k): self.kw.update(k)
    config = configure
class Tk(Widget):
    def __init__(self): super().__init__(); self._after = []
    def after(self, ms, fn=None, *a): self._after.append((ms, fn))
    def mainloop(self): pass
    def clipboard_get(self): return "https://x.com/a/status/12345678"
tk = types.ModuleType("tkinter"); tk.Tk = Tk; tk.Toplevel = Widget
for n in ("Canvas", "Text", "Frame"): setattr(tk, n, Widget)
tk.StringVar = Var; tk.BooleanVar = Var; tk.TclError = Exception
ttk = types.ModuleType("tkinter.ttk")
for n in ("Frame","Label","Button","Entry","Combobox","Notebook","Treeview","Scrollbar","LabelFrame","Checkbutton"): setattr(ttk, n, Widget)
ttk.Style = lambda *a, **k: MagicMock()
mb = MagicMock(); fd = MagicMock()
tk.ttk = ttk; tk.messagebox = mb; tk.filedialog = fd; tk.END = "end"
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": mb, "tkinter.filedialog": fd})
import xautorep_pc as app
import xcore as core
a = app.XAutoRepPC()
# veri akışı
a.post_url.set("https://x.com/abc/status/1111111111"); a.post_content._text = "içerik"; a.post_draft._text = "kısa açıklama"
a.add_item("post"); assert len(a.items) == 1 and a.items[0]["target"] == "@abc", a.items
a.add_item("post")  # aynı link: ikinci eklenmemeli
assert len(a.items) == 1
a.dm_target.set("kisi"); a.dm_content._text = "dm"; a.dm_draft._text = "x" * 300
mb.askyesno.return_value = True
a.add_item("dm"); assert len(a.items) == 2 and len(a.items[0]["text"]) <= 250 and a.items[0]["target"] == "@kisi"
# sağlayıcı değişimi: model/base ayrı hatırlanır
a.ai_model_var.set("benim-model"); a.provider_var.set("Anthropic"); a.provider_changed()
assert a.ai_model_var.get() == "claude-haiku-5-5", a.ai_model_var.get()
a.provider_var.set(core.DEFAULT_PROVIDER); a.provider_changed()
assert a.settings["providers"][core.DEFAULT_PROVIDER]["model"] == "benim-model"
# anahtar silinmemeli: boş token ile kaydet
called = []
app.delete_secret = lambda k: called.append(k)
a.ai_token._text = ""; assert a.save_ai() and not called
# sahte keyring ile zincir: yanlış anahtar adı hatası yok
store = {core.provider_secret_key("Groq"): "gk"}
app.get_secret = lambda k: store.get(k, "")
a.fallback_var.set(True); a.provider_var.set("Google Gemini"); a.provider_changed()
chain = a._chain(); print([ (c["name"], bool(c["key"])) for c in chain])
assert chain[0]["name"] == "Google Gemini" and chain[0]["model"] == "gemini-3.8-flash" and any(c["name"] == "Groq" and c["key"] == "gk" for c in chain)
# _async + poll (thread güvenli kuyruk)
res = []
a._async(lambda p: (p("adım"), 42)[1], res.append, "deneme")
import time; time.sleep(0.2); a._poll(); assert res == [42] and not a.busy
a._async(lambda p: 1/0, res.append, "hata"); time.sleep(0.2); a._poll(); assert not a.busy and mb.showerror.called
# kuyruk filtre/arama ve diğer yenilemeler
a.search_var.set("kisi"); assert a._matches_filter(a.items[0]) and not a._matches_filter(a.items[1])
a.search_var.set(""); a._refresh_all()
# e-posta akışı
ev = {"message_id": "m", "outcome": "accepted", "evidence": "x", "status_ids": ["1111111111"], "handles": [], "date": "2026-12-14", "sender": "x", "subject": "s", "target": "", "matched_id": ""}
a._apply_mail_events([ev]); assert a.mail_events[0]["matched_id"] == a.items[1]["id"], a.mail_events
# kaydetme: dosya yazıldı, anahtar içermiyor
a._save(); data = (Path(tmp)/"XAutoRep"/"workspace.json").read_text(); assert "gk" not in data and "abc" in data
assert "gk" not in (Path(tmp)/"XAutoRep"/"settings.json").read_text()
# toplu içe aktarma (ağ yok: oEmbed taklit edilir)
def fake_fetch(url):
    if url.endswith("22222222"): return ("metin bir", "@zz")
    raise RuntimeError("silinmis")
core.fetch_public_post = fake_fetch
n0 = len(a.items)
a.bulk_text._text = "https://x.com/zz/status/22222222 ve https://x.com/zz/status/33333333"
a.bulk_import()
for _ in range(100):
    time.sleep(0.05); a._poll()
    if not a.busy: break
assert len(a.items) == n0 + 1 and a.items[0]["target"] == "@zz" and a.items[0]["content"] == "metin bir", a.items[0]
assert "1 gönderi kuyruğa eklendi" in mb.showinfo.call_args[0][1] and "1 bağlantı alınamadı" in mb.showinfo.call_args[0][1]
print("GUI SMOKE OK")
