"""XAutoRep çekirdek mantığı (arayüzsüz, test edilebilir).

Bu modül tkinter'a bağlı değildir. Rapor göndermez, X'e giriş yapmaz; yalnızca
taslak hazırlamaya, kayıt tutmaya ve yerel istatistik çıkarmaya yarar.
"""
from __future__ import annotations

import csv
import email
import html
import io
import itertools
import json
import math
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from email.header import decode_header as _email_decode_header
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Callable, Iterable

APP_VERSION = "3.3.0"
APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "XAutoRep"
DATA_FILE = APP_DIR / "workspace.json"
LEGACY_DATA_FILE = APP_DIR / "queue.json"
SETTINGS_FILE = APP_DIR / "settings.json"
BACKUP_DIR = APP_DIR / "backups"
LOG_FILE = APP_DIR / "error.log"
KEYRING_SERVICE = "XAutoRep"

CATEGORIES = ["Nefret dolu davranış", "Taciz", "Şiddet içeren konuşma", "Spam", "Diğer"]
MAX_DESC = 250
NO_VIOLATION = "İHLAL_YOK"

# kind: ollama | openai_compatible | anthropic | gemini
PROVIDERS: dict[str, dict] = {
    "Yerel Ollama (ücretsiz)": {"kind": "ollama", "base": "http://localhost:11434", "model": "gemma3:1b",
                                "note": "Tamamen yerel ve ücretsiz. Ollama kurulu ve çalışıyor olmalı."},
    "Google Gemini": {"kind": "gemini", "base": "https://generativelanguage.googleapis.com", "model": "gemini-3.8-flash",
                      "note": "aistudio.google.com üzerinden ücretsiz katman anahtarı alınabilir."},
    "Groq": {"kind": "openai_compatible", "base": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile",
             "note": "console.groq.com — ücretsiz katman var."},
    "Cerebras": {"kind": "openai_compatible", "base": "https://api.cerebras.ai/v1", "model": "llama-3.3-70b",
                 "note": "cloud.cerebras.ai — ücretsiz katman var."},
    "OpenRouter": {"kind": "openai_compatible", "base": "https://openrouter.ai/api/v1",
                   "model": "meta-llama/llama-3.3-70b-instruct:free",
                   "note": "Sonu ':free' olan modeller ücretsizdir; model adı değişebilir, openrouter.ai/models'e bak."},
    "Mistral": {"kind": "openai_compatible", "base": "https://api.mistral.ai/v1", "model": "mistral-small-latest",
                "note": "console.mistral.ai — deneme/ücretsiz katman olabilir."},
    "OpenAI": {"kind": "openai_compatible", "base": "https://api.openai.com/v1", "model": "gpt-4o-mini",
               "note": "Ücretli."},
    "Anthropic": {"kind": "anthropic", "base": "https://api.anthropic.com", "model": "claude-haiku-5-5",
                  "note": "Ücretli."},
    "xAI Grok": {"kind": "openai_compatible", "base": "https://api.x.ai/v1", "model": "grok-4",
                 "note": "Ücretli olabilir; kredi gerekir."},
    "Özel OpenAI uyumlu": {"kind": "openai_compatible", "base": "", "model": "",
                           "note": "LM Studio, vLLM vb. için Base URL ve model adını kendin gir."},
}
DEFAULT_PROVIDER = "Yerel Ollama (ücretsiz)"


# ----------------------------------------------------------------- yardımcılar
def provider_secret_key(provider_name: str) -> str:
    return "ai." + re.sub(r"[^a-z0-9]+", "_", provider_name.casefold()).strip("_")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


_id_counter = itertools.count()


def new_id() -> str:
    """Aynı mikrosaniyede bile benzersiz kayıt numarası."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + f"-{next(_id_counter):04d}"


_X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com", "mobile.x.com"}


def clean_url(raw: str) -> str:
    raw = raw.strip()
    if raw and "://" not in raw:
        raw = "https://" + raw
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme not in ("https", "http") or (parts.hostname or "").lower() not in _X_HOSTS:
        raise ValueError("Geçerli bir x.com veya twitter.com bağlantısı girin.")
    match = re.search(r"/status/(\d+)", parts.path)
    if not match:
        raise ValueError("Gönderi bağlantısında /status/ ve gönderi numarası bulunmalı.")
    user = parts.path.strip("/").split("/")[0]
    return f"https://x.com/{user}/status/{match.group(1)}"


def target_from_url(url: str) -> str:
    try:
        user = urllib.parse.urlsplit(url).path.strip("/").split("/")[0]
    except (IndexError, ValueError):
        return ""
    if not user or user.lower() in ("i", "status", "intent"):
        return ""
    return "@" + user


_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.|mobile\.)?(?:x|twitter)\.com/[A-Za-z0-9_]+(?:/web)?/status/\d+", re.I)


def extract_links(text: str) -> list[str]:
    """Metin içindeki tüm gönderi bağlantılarını sırayla, tekrarsız döndürür."""
    seen: dict[str, None] = {}
    for m in _LINK_RE.finditer(text or ""):
        try:
            seen.setdefault(clean_url(m.group(0)), None)
        except ValueError:
            continue
    return list(seen)


def trim_desc(text: str, limit: int = MAX_DESC) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    # kelime ortasında kesmemeye çalış
    if " " in cut[limit // 2:]:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "…"


def csv_safe(value) -> str:
    """CSV/Excel formül enjeksiyonuna karşı hücreyi güvenli yapar."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def items_to_csv(items: list[dict]) -> str:
    fields = ["kind", "target", "reference", "category", "content", "text", "date", "done", "outcome", "outcome_source"]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for item in items:
        writer.writerow({k: csv_safe(item.get(k, "")) for k in fields})
    return buf.getvalue()


# ------------------------------------------------------------------ ağ / hatalar
def friendly_http_error(code: int, detail: str, who: str = "AI servisi") -> str:
    hint = {
        400: "İstek reddedildi (model adı veya içerik hatalı olabilir).",
        401: "Anahtar geçersiz veya eksik.",
        403: "Erişim reddedildi (anahtar yetkisi / bölge / hesap sorunu).",
        404: "Adres ya da model bulunamadı. Model adı kaldırılmış olabilir; Ayarlar'dan güncelle.",
        408: "Zaman aşımı.",
        429: "Kullanım limiti doldu. Biraz bekle veya başka sağlayıcıya geç.",
    }.get(code, "Sunucu hatası." if code >= 500 else "")
    return f"{who} HTTP {code}. {hint} {detail[:300]}".strip()


def http_json(url: str, body: dict | None = None, headers: dict | None = None, timeout: int = 120,
              method: str | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {"User-Agent": f"XAutoRep/{APP_VERSION}", **(headers or {})}
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(friendly_http_error(exc.code, detail)) from exc
    except urllib.error.URLError as exc:
        reason = str(getattr(exc, "reason", exc))
        local = "localhost" in url or "127.0.0.1" in url
        extra = " Ollama çalışıyor mu? (ollama serve) " if local else " İnternet bağlantını kontrol et."
        raise RuntimeError("Bağlantı kurulamadı: " + reason + "." + extra) from exc
    except TimeoutError as exc:
        raise RuntimeError("Zaman aşımı: sunucu yanıt vermedi.") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Sunucudan geçersiz (JSON olmayan) yanıt geldi.") from exc


def fetch_public_post(url: str) -> tuple[str, str]:
    """Resmî herkese açık oEmbed ile metin ve yazar kullanıcı adını (@...) döndürür."""
    url = clean_url(url)
    parts = urllib.parse.urlsplit(url)
    tw = urllib.parse.urlunsplit(("https", "twitter.com", parts.path, "", ""))
    query = urllib.parse.urlencode({"url": tw, "omit_script": "true", "dnt": "true"})
    try:
        payload = http_json("https://publish.twitter.com/oembed?" + query, None, timeout=20)
    except RuntimeError as exc:
        msg = str(exc)
        if "HTTP 404" in msg or "HTTP 403" in msg:
            raise RuntimeError("Gönderi alınamadı: silinmiş, korumalı veya erişilemez olabilir.") from exc
        raise
    paragraph = re.search(r"(?is)<p\b[^>]*>(.*?)</p>", payload.get("html", ""))
    if not paragraph:
        raise ValueError("Gönderi metni alınamadı; silinmiş, korumalı veya erişilemez olabilir.")
    text = re.sub(r"<br\s*/?>", "\n", paragraph.group(1), flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
    handle = ""
    author = payload.get("author_url", "")
    if author:
        name = urllib.parse.urlsplit(author).path.strip("/").split("/")[0]
        if name:
            handle = "@" + name
    return text, handle


# ---------------------------------------------------------------------- AI
def ai_complete(provider_name: str, model: str, base_url: str, api_key: str, prompt: str,
                max_tokens: int = 700) -> str:
    spec = PROVIDERS.get(provider_name)
    if spec is None:
        raise ValueError("Bilinmeyen sağlayıcı: " + provider_name)
    kind = spec["kind"]
    base = (base_url or spec["base"]).strip().rstrip("/")
    model = (model or spec["model"]).strip()
    if not base:
        raise ValueError("Base URL boş. Ayarlar sekmesinde servis adresini gir.")
    if not model:
        raise ValueError("Model adı boş. Ayarlar sekmesinde model adını gir.")
    if kind != "ollama" and not api_key:
        raise ValueError(f"{provider_name} için API anahtarı kayıtlı değil. Ayarlar sekmesinden kaydet.")
    if kind == "ollama":
        data = http_json(base + "/api/generate", {"model": model, "prompt": prompt, "stream": False})
        result = data.get("response", "")
    elif kind == "anthropic":
        data = http_json(base + "/v1/messages", {
            "model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]
        }, {"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        result = "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text")
    elif kind == "gemini":
        url = base + f"/v1beta/models/{urllib.parse.quote(model, safe='')}:generateContent"
        data = http_json(url, {"contents": [{"parts": [{"text": prompt}]}]}, {"x-goog-api-key": api_key})
        cands = data.get("candidates") or [{}]
        parts = (cands[0].get("content") or {}).get("parts") or []
        result = "".join(x.get("text", "") for x in parts)
    else:
        data = http_json(base + "/chat/completions", {
            "model": model, "messages": [{"role": "user", "content": prompt}]
        }, {"Authorization": "Bearer " + api_key})
        choices = data.get("choices") or [{}]
        result = (choices[0].get("message") or {}).get("content", "")
    if not str(result).strip():
        raise RuntimeError("AI sağlayıcısından boş yanıt geldi.")
    return str(result).strip()


def ai_complete_chain(chain: list[dict], prompt: str, on_note: Callable[[str], None] | None = None,
                      sleep: Callable[[float], None] = time.sleep) -> tuple[str, str]:
    """Sırayla sağlayıcıları dener. 429/503'te iki kez bekleyip tekrar dener.
    chain: [{"name","model","base","key"}]. (yanıt, kullanılan_sağlayıcı) döndürür."""
    if not chain:
        raise ValueError("Kullanılabilir AI sağlayıcısı yok. Ayarlar sekmesinden bir sağlayıcı seç / anahtar kaydet.")
    errors = []
    for entry in chain:
        for attempt in range(3):
            try:
                text = ai_complete(entry["name"], entry["model"], entry["base"], entry["key"], prompt)
                return text, entry["name"]
            except RuntimeError as exc:
                msg = str(exc)
                # 429 (limit) ve 503 (yoğunluk) geçicidir: biraz bekleyip tekrar dene
                if attempt < 2 and ("HTTP 429" in msg or "HTTP 503" in msg):
                    wait = 4 * (attempt + 1)
                    if on_note:
                        on_note(f"{entry['name']}: sunucu yoğun/limit, {wait} sn sonra tekrar denenecek…")
                    sleep(wait)
                    continue
                errors.append(f"{entry['name']}: {msg}")
                break
            except ValueError as exc:
                errors.append(f"{entry['name']}: {exc}")
                break
        if on_note and len(chain) > 1:
            on_note(f"{entry['name']} başarısız, sıradaki deneniyor…")
    raise RuntimeError("Tüm sağlayıcılar başarısız oldu:\n" + "\n".join(errors))


def draft_prompt(kind: str, target: str, category: str, content: str, lang: str = "tr") -> str:
    if lang == "en":
        return ("Write a neutral, factual description for a platform report about the content below. Do not present "
                "it as a definitive ruling on whether rules were broken. Do not attack the person, invent intent, "
                "or try to influence the moderation outcome. If the content does not appear to violate rules, reply "
                f"with exactly '{NO_VIOLATION}' followed by one short reason, and no report text. "
                "Maximum 250 characters. Reply in English.\n"
                f"Type: {kind}\nReported account: {target}\nCategory chosen by the user: {category}\nContent:\n{content}")
    return ("Bu içerik için yalnızca tarafsız ve olgusal bir rapor açıklama taslağı hazırla. İçeriğin gerçekten "
            "kural ihlali olup olmadığını kesin hüküm gibi sunma. Kişiye saldırma, niyet uydurma, kabul edilme "
            "olasılığı veya moderasyon sonucunu etkilemeye çalışma. İhlal görünmüyorsa yanıtın SADECE "
            f"'{NO_VIOLATION}' ile başlasın, ardından tek cümlelik kısa gerekçe yaz; rapor metni yazma. "
            "Rapor metni yazarsan en fazla 250 karakter olsun. Türkçe yanıtla.\n"
            f"Tür: {kind}\nHedef hesap: {target}\nKullanıcının seçtiği kategori: {category}\nİçerik:\n{content}")


def parse_draft(answer: str) -> tuple[str | None, str]:
    """(taslak, not). İhlal görünmüyorsa taslak None olur ve not gerekçeyi içerir."""
    answer = (answer or "").strip().strip("`").strip()
    if answer.upper().replace("İ", "I").startswith(NO_VIOLATION.upper().replace("İ", "I")):
        reason = answer[len(NO_VIOLATION):].strip(" :-–—\n")
        return None, reason or "AI ihlal görmedi."
    draft = trim_desc(answer)
    note = "Taslak 250 karaktere kısaltıldı." if len(re.sub(r"\s+", " ", answer)) > MAX_DESC else ""
    return draft, note


# ------------------------------------------------------------------ e-posta
def decode_mime_header(value: str) -> str:
    pieces = []
    try:
        decoded = _email_decode_header(value or "")
    except Exception:
        return str(value or "")
    for part, charset in decoded:
        if isinstance(part, bytes):
            try:
                pieces.append(part.decode(charset or "utf-8", errors="replace"))
            except LookupError:
                pieces.append(part.decode("utf-8", errors="replace"))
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
        try:
            text = data.decode(part.get_content_charset() or "utf-8", errors="replace")
        except LookupError:
            text = data.decode("utf-8", errors="replace")
        if part.get_content_type() == "text/html":
            text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
            text = re.sub(r"<[^>]+>", " ", text)
        chunks.append(html.unescape(text))
    return "\n".join(chunks)


_ACCEPTED = ["we took action", "we have taken action", "action was taken", "content has been removed",
             "account has been suspended", "we've taken action", "işlem yaptık", "işlem uyguladık",
             "içerik kaldırıldı", "hesap askıya alındı", "hesabını askıya aldık"]
_REJECTED = ["we didn't find a violation", "we did not find a violation", "no violation was found",
             "does not violate our rules", "unable to take action", "ihlal bulmadık",
             "kurallarımızı ihlal etmiyor", "işlem yapamayacağız", "ihlal tespit edilmedi"]


def detect_outcome(subject: str, body: str) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", (subject + " " + body).casefold()).replace("’", "'")
    # "didn't find" kalıpları "took action"tan önce kontrol edilmez: ikisi birden varsa belirsiz say
    acc = next((p for p in _ACCEPTED if p in text), None)
    rej = next((p for p in _REJECTED if p in text), None)
    if acc and rej:
        return "unknown", "E-postada hem olumlu hem olumsuz ifade var; elle doğrula"
    if acc:
        return "accepted", acc
    if rej:
        return "rejected", rej
    return "unknown", "Karar ifadesi tanınmadı"


def parse_x_message(msg, uid_hint: str = "") -> dict | None:
    """X/Twitter'dan gelen e-postayı olay sözlüğüne çevirir; X'ten değilse None."""
    sender_raw = decode_mime_header(msg.get("From", ""))
    addr = parseaddr(msg.get("From", ""))[1].casefold()
    domain = addr.rpartition("@")[2]
    if not any(domain == d or domain.endswith("." + d) for d in ("x.com", "twitter.com")):
        return None
    message_id = (msg.get("Message-ID") or uid_hint)[:300]
    subject = decode_mime_header(msg.get("Subject", ""))
    body = message_text(msg)
    outcome, evidence = detect_outcome(subject, body)
    blob = subject + " " + body
    status_ids = list(dict.fromkeys(re.findall(r"/status/(\d{8,22})", blob)))
    handles = list(dict.fromkeys("@" + x.casefold() for x in re.findall(r"(?<![\w.])@([A-Za-z0-9_]{1,15})\b", blob)))
    try:
        sent_at = parsedate_to_datetime(msg.get("Date", "")).isoformat()
    except Exception:
        sent_at = now_iso()
    return {"message_id": message_id, "sender": sender_raw[:240], "subject": subject[:300], "date": sent_at,
            "outcome": outcome, "evidence": evidence, "target": "", "matched_id": "",
            "status_ids": status_ids, "handles": handles}


def match_event(event: dict, items: list[dict]) -> list[dict]:
    """Önce gönderi numarasıyla, yoksa hesap adıyla aday kayıtlar. Numara eşleşmesi önceliklidir."""
    ids = event.get("status_ids", [])
    by_id = [x for x in items if ids and any(i in (x.get("reference", "") + x.get("url", "")) for i in ids)]
    if by_id:
        return by_id
    handles = {h.casefold() for h in event.get("handles", [])}
    return [x for x in items if x.get("target") and x["target"].casefold() in handles]


# --------------------------------------------------------------- yerel öğrenme
def fold_tr(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


_TOKEN_RE = re.compile(r"[a-z0-9_ğüşöçıâîû]{3,}")
_STOP = {"ve", "bir", "bu", "için", "ile", "gibi", "çok", "daha", "that", "the", "and", "for", "with", "this"}


def tokens_of(text: str) -> set[str]:
    out = set()
    words = [w[:5] for w in _TOKEN_RE.findall(fold_tr(text)) if w not in _STOP]
    out.update(words)
    out.update(a + "_" + b for a, b in zip(words, words[1:]))
    return out


def _features(item: dict) -> set[str]:
    feats = tokens_of((item.get("text", "") or "") + " " + (item.get("content", "") or ""))
    feats.add("cat:" + (item.get("category") or "Diğer"))
    return feats


def labeled_items(items: Iterable[dict]) -> list[dict]:
    return [x for x in items if x.get("outcome") in ("accepted", "rejected")]


class LocalModel:
    """Laplace düzgünleştirmeli küçük Naive Bayes; yalnızca yerel etiketlerden öğrenir."""

    def __init__(self, items: list[dict]):
        self.rows = [(x["outcome"], _features(x)) for x in labeled_items(items)]
        self.n = Counter(label for label, _ in self.rows)
        self.df = {"accepted": Counter(), "rejected": Counter()}
        for label, feats in self.rows:
            self.df[label].update(feats)

    @property
    def ready(self) -> bool:
        return self.n["accepted"] >= 2 and self.n["rejected"] >= 2

    def _p(self, feats: set[str], skip: tuple[str, set[str]] | None = None) -> float:
        n = dict(self.n)
        df = {k: Counter(v) for k, v in self.df.items()}
        if skip:
            n[skip[0]] -= 1
            df[skip[0]].subtract(skip[1])
        vocab = set(df["accepted"]) | set(df["rejected"])
        probe = {f for f in feats if f in vocab and (df["accepted"][f] > 0 or df["rejected"][f] > 0)}
        total = n["accepted"] + n["rejected"]
        if not probe:
            return 0.5
        score = {}
        for label in ("accepted", "rejected"):
            lp = math.log((n[label] + 1) / (total + 2))
            for f in probe:
                lp += math.log((df[label][f] + 1) / (n[label] + 2))
            score[label] = lp
        delta = max(min(score["accepted"] - score["rejected"], 20), -20)
        return 1 / (1 + math.exp(-delta))

    def predict(self, item: dict) -> float | None:
        return self._p(_features(item)) if self.ready else None

    def loo_accuracy(self, cap: int = 300) -> float | None:
        """Leave-one-out doğruluk (küçük örneklemde yalnızca kaba fikir verir)."""
        if not self.ready or len(self.rows) > cap:
            return None
        hit = 0
        for label, feats in self.rows:
            if self.n[label] <= 1:
                continue
            p = self._p(feats, skip=(label, feats))
            hit += (p >= 0.5) == (label == "accepted")
        return hit / len(self.rows)

    def top_tokens(self, label: str, limit: int = 18) -> list[tuple[str, int]]:
        return [(t, c) for t, c in self.df[label].most_common(limit * 3)
                if c >= 2 and not t.startswith("cat:") and "_" not in t][:limit]


def local_report_summary(items: list[dict]) -> dict:
    labeled = labeled_items(items)
    model = LocalModel(items)
    return {"labeled": len(labeled), "accepted": model.n["accepted"], "rejected": model.n["rejected"],
            "categories": Counter(x.get("category", "Diğer") for x in labeled), "model": model}


def local_prediction(items: list[dict], content: str, description: str, category: str) -> tuple[float, int] | None:
    model = LocalModel(items)
    if not model.ready:
        return None
    p = model.predict({"text": description, "content": content, "category": category})
    return p, len(model.rows)


def few_shot_block(items: list[dict], limit: int = 3) -> str:
    """Kabul edilmiş son açıklamalardan, yalnızca üslup örneği olarak prompt eki."""
    ok = [x["text"] for x in items if x.get("outcome") == "accepted" and x.get("text")][:limit]
    if not ok:
        return ""
    return "\n\nİşlem yapılan geçmiş raporlarımdan kısa, olgusal üslup örnekleri (içeriği kopyalama):\n" + \
        "\n".join(f"- {t}" for t in ok)


# ------------------------------------------------------------------- depolama
def save_json_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def normalize_item(item: dict, used_ids: set[str]) -> dict:
    item.setdefault("kind", "post")
    ref = item.get("reference") or item.get("url", "")
    item["reference"] = ref
    item.setdefault("url", ref if item["kind"] == "post" else "")
    item.setdefault("target", target_from_url(item.get("url", "")))
    item.setdefault("content", item.get("tweet", ""))
    item.setdefault("category", "Diğer")
    item.setdefault("text", "")
    item.setdefault("date", now_iso())
    item.setdefault("outcome", "")
    item.setdefault("outcome_source", "")
    item.setdefault("done", False)
    iid = str(item.get("id") or "")
    while not iid or iid in used_ids:
        iid = new_id()
    item["id"] = iid
    used_ids.add(iid)
    return item


def load_workspace(data_file: Path = DATA_FILE, legacy: Path = LEGACY_DATA_FILE) -> tuple[list[dict], list[dict], str]:
    """(items, mail_events, uyarı). Bozuk dosyayı silmez, .corrupt-ZAMAN olarak yedekler."""
    source = data_file if data_file.exists() else legacy
    if not source.exists():
        return [], [], ""
    warning = ""
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(data, list):
            items, events = data, []
        elif isinstance(data, dict):
            items, events = data.get("items", []), data.get("mail_events", [])
        else:
            raise ValueError("beklenmeyen biçim")
        items = [x for x in items if isinstance(x, dict)]
        events = [x for x in events if isinstance(x, dict)]
    except (OSError, ValueError) as exc:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = source.with_name(source.name + f".corrupt-{stamp}")
        try:
            shutil.copy2(source, backup)
            warning = f"Kayıt dosyası okunamadı ({exc}). Kopyası şuraya alındı: {backup}"
        except OSError:
            warning = f"Kayıt dosyası okunamadı ({exc})."
        return [], [], warning
    used: set[str] = set()
    items = [normalize_item(x, used) for x in items]
    return items, events, warning


def daily_backup(data_file: Path = DATA_FILE, backup_dir: Path = BACKUP_DIR, keep: int = 7) -> Path | None:
    if not data_file.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"workspace-{datetime.now().strftime('%Y%m%d')}.json"
    if not target.exists():
        shutil.copy2(data_file, target)
    old = sorted(backup_dir.glob("workspace-*.json"))
    for extra in old[:-keep]:
        try:
            extra.unlink()
        except OSError:
            pass
    return target


def merge_items(existing: list[dict], incoming: list[dict]) -> int:
    """JSON içe aktarma: aynı referans (veya aynı id) olanları atlar. Eklenen sayıyı döndürür."""
    refs = {x.get("reference") for x in existing if x.get("reference")}
    ids = {x.get("id") for x in existing}
    used = set(ids)
    added = 0
    for raw in incoming:
        if not isinstance(raw, dict):
            continue
        ref = raw.get("reference") or raw.get("url", "")
        if raw.get("id") in ids or (ref and ref in refs):
            continue
        existing.append(normalize_item(dict(raw), used))
        if ref:
            refs.add(ref)
        added += 1
    existing.sort(key=lambda x: x.get("date", ""), reverse=True)
    return added


def make_item(kind: str, target: str, reference: str, category: str, content: str, text: str) -> dict:
    return {"id": new_id(), "kind": kind, "target": target, "reference": reference,
            "url": reference if kind == "post" else "", "category": category, "content": content,
            "tweet": content if kind == "post" else "", "text": text, "date": now_iso(),
            "done": False, "outcome": "", "outcome_source": ""}
