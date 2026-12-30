"""W.211 160v layout trial. Run from handwriting with PYTHONPATH=. .venv/bin/python ../shared/160v-fit/proof.py"""
from pathlib import Path
from copy import deepcopy
import json
import sys
from PIL import Image
from measure import choices,measures
import numpy as np
from motthe import typeset as T,project,pipeline as P
pid="w211-160v"
p=project.load(pid)
pg=p["pages"][0]
k=pg["letter_height"]/T.XH
rgb=project.pixels(pid,pg)
prot,areas=P.masks(pg,rgb,k)
write=areas[pg["regions"][0]["id"]]|areas[pg["regions"][1]["id"]]
def widths(i):
 return [(s["x1"]-s["x0"])/k for s in P.slots(pg["regions"][i],write,k)]
def words(s,i):
 return T.words(s,f"7-{i}")

here=Path(__file__).resolve().parent
lines="""that your blessed glory may lift
us from the weight of sin and you
may lead us to eternal rewards.
Blessed Judoc, pray we merit
Christ's promise. Let us pray.
O almighty God,
through the prayers of
blessed Judoc, your confessor,
may the heavenly food we have
received guard us from all harm.
Through Christ our Lord. Amen.""".splitlines()
def select(line,width):
 # One state per whole pixel. Prefer common widths, then a gap near 7 px.
 paths={0:(0,0,[])}
 for word in line.split():
  lo,med,hi=measures(word)
  candidates={}
  for w in choices(word):
   wd=w["width"]
   charge=((wd-med)/max(2,hi-lo))**2
   for cost,used,path in paths.values():
    u=wd+used
    if round(u) not in candidates or candidates[round(u)][0]>cost+charge:
     candidates[round(u)]=(cost+charge,u,path+[w])
  paths=candidates
 ranked=[]
 for cost,used,path in paths.values():
  g=(width-used)/(len(path)-1)
  gap=np.clip(g,4.8,12)
  diff=(gap-g)*(len(path)-1)
  ranked.append((cost+((gap-7)/3)**2+diff**2,gap,diff,path))
 return min(ranked,key=lambda x:x[0])
def measure_existing():
 for i,r in enumerate(pg["regions"]):
  ws=widths(i)
  tok=words(r['english'],i)
  a=tok.index(None) if not i else None
  for tt,slots in [(tok[:a],ws[:3]),(tok[a+1:],ws[3:])] if not i else [(tok,ws[:6])]:
   ink=sum(w['width'] for w in tt)
   print("ink alone / min gap / available (bank units)",np.round([ink,ink+6.5*(len(tt)-len(slots)),sum(slots)]))
  ls,left,_=T.flow(tok,ws,.77)
  for n,(line,space) in enumerate(zip(ls,ws)):
   count=len(line)-1
   ink=sum(w['width'] for w in line)
   gap=(space/.77-ink)/max(1,count)
   actual=gap if gap<=16 and n<len(ls)-1 else min(9.25,gap)
   print(n+1,"width used %",round(77*(ink+count*actual)/space,1)," ".join(w['text'] for w in line))
if __name__=='__main__':
 cue="--incipit" in sys.argv
 if not cue:
  measure_existing()
 base,_=P.render(pid,pg,p['settings'],want_erased=True)
 original,report=P.render(pid,pg,p['settings'])
 if cue:
  # Keep the Latin incipit by reserving the entire first line, including Q and the rubric.
  # Freeze all original masks. Re-detecting around a new box changes the art mask.
  save_mask=prot.copy()
  save_mask[578:636,585:1067]=True
  allowed=write & ~save_mask
  base=np.where(allowed[...,None],base,rgb)
  lines[6:9]=["O almighty God, by the","prayers of your blessed confessor","Judoc, may the heavenly food we"]
 else:
  allowed=write
  assert report['size']==.77
  Image.fromarray(original).save(here/'current.png')
  edited=deepcopy(pg)
  edited["regions"][0]["english"]=" ".join(lines[:3])+"\n"+" ".join(lines[3:5])
  edited["regions"][1]["english"]=" ".join(lines[5:])
  second,second_report=P.render(pid,edited,p["settings"])
  print("Edited-only",second_report["size"],[r["lines"] for r in second_report["regions"].values()])
  Image.fromarray(second).save(here/'wording.png')
  (here/'wording.json').write_text(json.dumps(second_report,indent=1,default=float))
 out=base.astype(float)
 slots=[s for r in pg["regions"] for s in P.slots(r,write,k) if r["lines"][s["line"]]["kind"]=="text"]
 assert len(lines)==len(slots)==11
 size=.96 # relative to the 34 px source bank
 T.GAP_MIN=4.79
 data=[]
 for i,(line,s) in enumerate(zip(lines,slots)):
  if cue and i==5: continue
  # Use the existing annotated source baseline of each line. Optically align regular edges.
  b=T.bank()["metrics"]["baselines"][str(i+1)]
  x=max(431,s["x0"])
  right=min(s["x1"],1055)
  y=lambda x:b["slope"]*x+b["intercept"]+{4:-3,7:3}.get(i,0)
  sl=dict(x0=x,x1=right,y0=y(x),y1=y(right))
  cost,gap,err,ws=select(line,(right-x)/size)
  T.GAP=float(gap)
  assert err<=0.001
  before=out.copy()
  res=T.draw(out,allowed,ws,[sl],1,size,np.array(report["ink"]),align="left")
  print(i+1,sl,round(gap,1),round(err,2),res["clipped"],res['overflow'],res['lines'])
  assert res["lines"]==[line] and not res["clipped"] and not res["overflow"]
  assert all(g['status']!='missing' for g in res['characters'])
  cols=np.nonzero((np.abs(before-out).max(axis=2)>20).any(axis=0))[0]
  data.append(dict(line=line,first=int(cols[0]),last=int(cols[-1]),slot=sl,gap=float(gap),error_px=float(err*size),report=res))
 trial=np.clip(out,0,255).round().astype(np.uint8)
 change=(trial!=rgb).any(-1)
 assert not (change & (prot|~write)).any()
 if cue:
  assert not change[578:636,585:1067].any()
  assert not (change & (save_mask|~allowed)).any()
 Image.fromarray(trial).save(here/('incipit.png' if cue else 'trial.png'))
 (here/('incipit.json' if cue else 'metrics.json')).write_text(json.dumps(dict(xheight=size*34,changed_protected=int((change&prot).sum()),changed_outside=int((change&~write).sum()),lines=data),indent=1,default=float))
