import json,subprocess,sys,glob,os,statistics as st
W="/home/user/work"; H="/home/user/docmem-dev/docs/eval/2026-12-06-product-corpora/harness"
rows={json.loads(l)["run"]:json.loads(l) for f in sys.argv[1:] for l in open(f)}
out=[]
for r,x in sorted(rows.items()):
    arm,c=r[0],r.rsplit("_",1)[1]
    v=x["verify"]; sourced=v["quotes_checked"]-v["quotes_not_in_kb"] if isinstance(v,dict) else None
    sysml=glob.glob(f"{W}/models/{r}/target/*.sysml")[0]
    l=json.loads(subprocess.run(["/home/user/rsysdsl-dev/target/release/rsysdsl","lint","--files",sysml,"--format","json"],capture_output=True,text=True).stdout)
    rd=l["summary"].get("readability",{})
    rsp=sum(1 for f in l["findings"] if f["code"]=="repeated_sibling_part")
    warns=sum(1 for f in l["findings"] if f.get("severity")=="warning")
    f1=None
    if c=="oresat":
        t=subprocess.run(["python3",f"{H}/oresat_cards.py",sysml,f"{W}/oresat/oresat-configs/oresat_configs"],capture_output=True,text=True).stdout
        try: f1=json.loads(t.strip().splitlines()[-1])["card_count_f1"]
        except Exception: pass
    out.append(dict(run=r,arm=arm,corpus=c,cost=x["cost"],steps=x["steps"],parts=x["parts"],abstract=x["abstract"],redef=x["redef"],dup=x["dup"],sourced=sourced,bad_quotes=v.get("quotes_not_in_kb") if isinstance(v,dict) else None,reqs=x["reqs"],rep_part=rsp,lint_warn=warns,shared_pct=rd.get("shared_usage_pct"),doc_pct=rd.get("doc_coverage_pct"),depth=rd.get("max_composition_depth"),fanout=rd.get("max_fanout"),card_f1=f1))
json.dump(out,open(f"{W}/summary_rows.json","w"),indent=1)
keys=["cost","steps","parts","abstract","redef","dup","sourced","bad_quotes","reqs","rep_part","lint_warn","shared_pct","doc_pct","depth","fanout","card_f1"]
for c in ["uboat","apollo","oresat"]:
  for arm in "bav":
    g=[o for o in out if o["corpus"]==c and o["arm"]==arm]
    if not g: continue
    s=f"{c:7}{arm} n={len(g)} "
    for k in keys:
      vals=[o[k] for o in g if o[k] is not None]
      if vals: s+=f"{k}={st.mean(vals):.2f}[{min(vals):g}-{max(vals):g}] "
    print(s)
