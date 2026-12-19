import sys, os, json, tempfile, threading, http.server, email
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import xcore as c

# links
t = "bak https://x.com/abc/status/1234567890123 ve twitter.com/Zed_1/status/99999999999?s=20, tekrar https://x.com/abc/status/1234567890123?t=1 https://x.com/i/web/status/5555555555"
l = c.extract_links(t); print(l)
assert l[0]=="https://x.com/abc/status/1234567890123" and len(l)==3, l
assert c.target_from_url("https://x.com/i/status/5")=="" and c.target_from_url(l[0])=="@abc"
try: c.clean_url("https://evil.com/a/status/1"); assert 0
except ValueError: pass
# trim
s = "kelime "*60; r = c.trim_desc(s); assert len(r)<=250 and r.endswith("…"), len(r)
assert c.trim_desc("kısa")=="kısa"
# csv
out = c.items_to_csv([{"target":"=HYPERLINK(\"x\")","text":"+1","content":"ok"}]); assert "'=HYPERLINK" in out and "'+1" in out
# draft parse
assert c.parse_draft("İHLAL_YOK: normal tweet")==(None,"normal tweet")
assert c.parse_draft("ihlal_yok - x")[0] is None
d,n = c.parse_draft("a "*200); assert len(d)<=250 and n
# header decode (eski recursion hatası)
assert c.decode_mime_header("=?utf-8?B?SGVsbG8gw7zDvA==?=")=="Hello üü"
assert c.decode_mime_header("düz")=="düz"
# outcome
assert c.detect_outcome("x","We took action on the account")[0]=="accepted"
assert c.detect_outcome("x","We didn’t find a violation")[0]=="rejected"
assert c.detect_outcome("x","hello")[0]=="unknown"
assert c.detect_outcome("x","we took action ... unable to take action")[0]=="unknown"
# mail parse
raw = b"From: Twitter <info@x.com>\r\nSubject: =?utf-8?B?UmFwb3J1bnV6?=\r\nMessage-ID: <1@x>\r\nDate: Mon, 14 Dec 2026 10:00:00 +0000\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nWe took action. https://x.com/abc/status/1234567890123 @abc\r\n"
ev = c.parse_x_message(email.message_from_bytes(raw)); print(ev)
assert ev["outcome"]=="accepted" and ev["status_ids"]==["1234567890123"] and "@abc" in ev["handles"]
assert c.parse_x_message(email.message_from_bytes(b"From: a@evil.com\r\nSubject: x\r\n\r\nhi")) is None
items=[{"id":"1","reference":"https://x.com/abc/status/1234567890123","target":"@abc"},{"id":"2","reference":"https://x.com/q/status/1","target":"@q"}]
assert [x["id"] for x in c.match_event(ev,items)]==["1"]
# NB
def mk(o,t,cat="Taciz"): return {"outcome":o,"text":t,"content":"","category":cat}
its=[mk("accepted","hakaret ve tehdit içeren mesaj"),mk("accepted","tehdit ve hakaret"),mk("rejected","fikir ayrılığı eleştiri"),mk("rejected","siyasi eleştiri görüş")]
m=c.LocalModel(its); assert m.ready
p=m.predict({"text":"hakaret tehdit","content":"","category":"Taciz"}); q=m.predict({"text":"siyasi eleştiri","content":"","category":"Taciz"}); print(p,q); assert p>.5>q
print("loo",m.loo_accuracy(), m.top_tokens("accepted"))
assert c.local_prediction(its[:2],"","x","Taciz") is None
# storage
tmp=Path(tempfile.mkdtemp()); f=tmp/"w.json"
assert c.load_workspace(f,tmp/"q.json")==([],[],"")
f.write_text("{bozuk",encoding="utf-8"); it,ev2,w=c.load_workspace(f,tmp/"q.json"); assert it==[] and w and list(tmp.glob("w.json.corrupt-*")) and f.exists()
f.write_text(json.dumps({"items":[{"url":"https://x.com/a/status/1"},{"id":"a"},{"id":"a"}],"mail_events":[]}),encoding="utf-8")
it,_,w=c.load_workspace(f,tmp/"q.json"); ids=[x["id"] for x in it]; assert len(set(ids))==3 and all("id" in x for x in it) and not w, ids
c.save_json_atomic(f,{"items":it}); assert json.loads(f.read_text())["items"]
b=c.daily_backup(f,tmp/"bk"); assert b and b.exists()
ex=[]; assert c.merge_items(ex,[{"reference":"r1","id":"x"},{"reference":"r1","id":"y"},{"reference":"r2"}])==2
# AI against mock server
calls=[]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        n=int(self.headers["Content-Length"]); body=json.loads(self.rfile.read(n)); calls.append((self.path,{k.lower():v for k,v in self.headers.items()},body))
        if "fail429" in self.path:
            self.send_response(429); self.end_headers(); self.wfile.write(b"limit"); return
        if "gemini" in self.path or "generateContent" in self.path: out={"candidates":[{"content":{"parts":[{"text":"gem ok"}]}}]}
        elif "v1/messages" in self.path: out={"content":[{"type":"text","text":"anth ok"}]}
        elif "api/generate" in self.path: out={"response":"ollama ok"}
        else: out={"choices":[{"message":{"content":"oai ok"}}]}
        d=json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(d)
srv=http.server.HTTPServer(("127.0.0.1",0),H); port=srv.server_address[1]; threading.Thread(target=srv.serve_forever,daemon=True).start()
B=f"http://127.0.0.1:{port}"
assert c.ai_complete("Google Gemini","gm",B,"KEY","p")=="gem ok"
path,hd,_=calls[-1]; assert "key=" not in path and hd.get("x-goog-api-key")=="KEY", (path,hd)
assert c.ai_complete("Anthropic","m",B,"K","p")=="anth ok" and calls[-1][1].get("x-api-key")=="K"
assert c.ai_complete("OpenAI","m",B,"K","p")=="oai ok" and calls[-1][1]["authorization"]=="Bearer K"
assert c.ai_complete("Yerel Ollama (ücretsiz)","m",B,"","p")=="ollama ok"
try: c.ai_complete("OpenAI","m",B,"","p"); assert 0
except ValueError as e: print(e)
# bağlantı hatası dostça
try: c.ai_complete("Yerel Ollama (ücretsiz)","m","http://127.0.0.1:1","","p"); assert 0
except RuntimeError as e: print(e); assert "Ollama" in str(e)
# fallback chain: 429 -> bekle -> yine 429 -> sıradaki
slept=[]
chain=[{"name":"OpenAI","model":"m","base":B+"/fail429","key":"k"},{"name":"Groq","model":"m","base":B,"key":"k"}]
txt,used=c.ai_complete_chain(chain,"p",None,slept.append); assert txt=="oai ok" and used=="Groq" and slept==[4,8], (txt,used,slept)
try: c.ai_complete_chain([{"name":"OpenAI","model":"m","base":B+"/fail429","key":"k"}],"p",None,lambda s:None); assert 0
except RuntimeError as e: assert "429" in str(e)
print("ALL CORE TESTS OK")
