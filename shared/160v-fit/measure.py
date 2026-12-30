from motthe import typeset as T
from functools import lru_cache
from itertools import product
import numpy as np
@lru_cache(None)
def choices(w):
 d={}
 for i in range(32):
  a=T._word(w,0,i,'modern',True,{})
  d[round(a['width'],1)]=a
 return sorted(d.values(),key=lambda g:g['width'])
@lru_cache(None)
def measures(w):
 arr=[x['width'] for x in choices(w)]
 return np.array([min(arr),np.median(arr),max(arr)])
def test(sentence, widths):
 arr=np.array([measures(w) for w in sentence.split()])
 words=sentence.split()
 cum=np.vstack([np.zeros(3),np.cumsum(arr,axis=0)])
 states={0:(0,[])}
 for wi,wd in enumerate(widths):
  nxt={}
  for j,(cost,lines) in states.items():
   for h in range(j+1,len(words)+1):
    if wi==len(widths)-1 and h!=len(words): continue
    lo,med,hi=cum[h]-cum[j]
    gaps=h-j-1
    if lo+gaps*4>wd+70: break
    dif=med+7*gaps-wd
    dev=(dif/(1+(med-lo+gaps*2 if dif>0 else hi-med+gaps*4)))**2
    err=max(0,lo+gaps*5-wd,wd-hi-12*gaps)
    val=cost+dev+err*0.2
    if h not in nxt or val<nxt[h][0]:
     nxt[h]=(val,lines+[(int(wd),round(dif),round(err),' '.join(words[j:h]))])
  states=nxt
 return states.get(len(words),(1e6,[]))
def run(candidates,widths,n=6):
 ranked=sorted(test(s,widths) for s in candidates)
 for v,ls in ranked[:n]:
  print(round(v,3),ls)
