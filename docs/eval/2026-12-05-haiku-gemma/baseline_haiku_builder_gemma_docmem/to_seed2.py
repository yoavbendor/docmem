import json,sys
recs=json.load(open(sys.argv[1])); out=[]
for r in recs:
    sec=" › ".join(r["path"].split(" › ")[-2:])
    for f in r["verified"]:
        d={"sec":sec,"subj":f.get("subject"),"f":f.get("fields")}
        if f.get("scope_tag") not in (None,"common"): d["tag"]=f["scope_tag"]
        out.append(d)
s=json.dumps({"extractor":"local Gemma 4 E2B (docmem next-fact extractor, source-verified)","facts":out},ensure_ascii=False,separators=(",",":"))
open(sys.argv[2],"w").write(s); print(len(out),"facts",len(s),"chars")
