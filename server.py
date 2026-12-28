import os, sqlite3, json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
os.chdir(Path(__file__).parent)
DB=os.environ.get("SAHI_DB","scores.sqlite3")
def db():
 c=sqlite3.connect(DB)
 c.execute("CREATE TABLE IF NOT EXISTS scores(id INTEGER PRIMARY KEY,name TEXT NOT NULL,score INTEGER NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP)")
 return c
with db(): pass
class Handler(SimpleHTTPRequestHandler):
 def reply(self,status,obj):
  data=json.dumps(obj,ensure_ascii=False).encode()
  self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path=="/api/scores":
   with db() as c: rows=c.execute("SELECT name,score FROM scores ORDER BY score DESC,id ASC LIMIT 10").fetchall()
   return self.reply(200,[{"name":n,"score":v} for n,v in rows])
  if self.path=="/": self.path="/index.html"
  if self.path!="/index.html": return self.send_error(404)
  return super().do_GET()
 def do_POST(self):
  if self.path!="/api/scores": return self.reply(404,{})
  try:
   size=int(self.headers.get("Content-Length",0))
   if not 0<size<=2048: raise ValueError()
   data=json.loads(self.rfile.read(size));name=data["name"];score=data["score"]
   if not isinstance(name,str) or not 1<=len(name.strip())<=24 or type(score)!=int or not 0<=score<=100000: raise ValueError()
  except (ValueError,KeyError,TypeError): return self.reply(400,{"error":"invalid"})
  with db() as c: c.execute("INSERT INTO scores(name,score) VALUES (?,?)",(name.strip(),score))
  self.reply(201,{"ok":True})
if __name__=="__main__":
 ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))),Handler).serve_forever()
