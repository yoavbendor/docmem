"""Score modeling runs: usage: EVAL_WORK=<dir with models/ runs/ apollo/ uboat/> python score_runs.py h55c1_apollo ...
Cost uses Haiku 5.5 list prices, cache writes 1.25x and reads 0.1x."""
import json,sys,subprocess,re,os,glob
W=os.environ.get("EVAL_WORK", "/home/user/work"); H="" + __import__("os").path.dirname(__import__("os").path.abspath(__file__)) + ""
rows=[]
for r in sys.argv[1:]:
    run,d=r.rsplit("_",1); M=f"{W}/models/{r}"
    src=f"{M}/src/all.rs" if os.path.exists(f"{M}/src/all.rs") else f"{M}/src/lib.rs"
    parts_rs=sorted(glob.glob(f"{M}/src/*.rs"))
    if not os.path.exists(f"{M}/src/all.rs") and len(parts_rs)>1:  # loop v3 writes one file per package
        os.makedirs(f"{M}/target",exist_ok=True); src=f"{M}/target/all_src.rs"
        open(src,"w").write("\n".join(open(f).read() for f in parts_rs))
    ev=[json.loads(l) for l in open(f"{W}/runs/{r}/agent_trace.jsonl")]
    cost=0;steps=0;itok=0
    for e in ev:
        u=e.get("usage")
        if u:
            steps+=1;i=u["input_tokens"];o=u["output_tokens"];cw=u.get("cache_creation_input_tokens") or 0;cr=u.get("cache_read_input_tokens") or 0
            hi=(i+cw+cr)>100000;itok+=i+cw+cr;rate=0.5 if hi else 0.1
            cost+=(i+1.25*cw+0.1*cr)*rate/1e6+o*(2.5 if hi else 0.5)/1e6
    w=[e for e in ev if e.get("tool") in("write_and_test_model","write_files","edit_file")]
    fails=sum(1 for e in w if e.get("rc",0)!=0)
    q=json.loads(subprocess.run(["python3",f"{H}/quality.py",src,f"{W}/{d}/sections.txt"],capture_output=True,text=True).stdout)
    lint=json.loads(subprocess.run(f"/home/user/rsysdsl/target/release/rsysdsl lint --files {M}/target/*.sysml --format json",shell=True,capture_output=True,text=True).stdout)
    rep=sum(int(re.match(r'(\d+)',f['message']).group(1)) for f in lint['findings'] if f['code']=='repeated_sibling_attribute')
    ren=sum(1 for f in lint['findings'] if f['code']=='renamed_inherited_attribute')
    cnt=sum(1 for f in lint['findings'] if f['code']=='count_attribute_instead_of_multiplicity')
    vs=subprocess.run(["python3",f"{H}/verify_sources.py",src,f"{W}/{d}/{d}.jsonl"],capture_output=True,text=True).stdout.strip().splitlines()
    rows.append(dict(run=r,steps=steps,writes=f"{len(w)}({fails})",cost=round(cost,3),Mtok_in=round(itok/1e6,2),parts=q['parts'],abstract=q['abstract_parts'],redef=lint['summary']['redefinitions'],dup=rep+ren,count_attr=cnt,valued=q['attrs_with_default'],tbd=q['tbd_values'],reqs=q['requirements'],prov=f"{q['prov_paths_valid']}/{q['prov_paths']}",verify=(lambda t:(json.loads(t) if t.startswith("{") else t[-80:]))("\n".join(vs)) if vs else "?"))
for x in rows: print(json.dumps(x))
