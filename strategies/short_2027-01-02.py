# Short Seller diagnostics, 2027-01-02. Read-only: changes no repo file. Output: short_2027-01-02.txt
import sys,json,urllib.request,numpy as np,pandas as pd
sys.dont_write_bytecode=True
import os;R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path.insert(0,R+'/strategies')
import backtest as b
px=pd.read_csv(R+'/data/prices.csv',parse_dates=['date']).pivot(index='date',columns='ticker',values='close').sort_index()
ev=pd.read_csv(R+'/data/events_index.csv',parse_dates=['effective_date','announce_date'])
def go(px,ev,hold=20,hedge=None,cost=1.0,entry_off=0):
    out=[]
    for r in ev.itertuples():
        h=hedge or r.hedge
        cal=px[h].dropna().index; i=len(cal[cal<r.effective_date])-1+entry_off
        if r.ticker not in px or i+hold>=len(cal): continue
        w=px.loc[cal[i:i+hold+1],[r.ticker,h]]
        if w.isna().any().any(): continue
        s=w.iloc[-1]/w.iloc[0]
        hs,sl=(.005,.005) if r.small_cap else (.0005,.0005)
        a=(.0001+hs+sl); c=.0011
        net=(s.iloc[0]-s.iloc[1]-cost*(a*(1+s.iloc[0])+c*(1+s.iloc[1])+.01*hold/252))/2
        out.append((r.effective_date,r.ticker,net,(s.iloc[0]-s.iloc[1])/2,s.iloc[0]-1,s.iloc[1]-1))
    return pd.DataFrame(out,columns=['d','t','net','gross','long','hedge'])
def stat(x,l):
    n=x.net
    g=n.groupby(x.d).mean(); 
    # cluster-robust se of trade mean
    u=(n-n.mean()).groupby(x.d).sum(); G=len(u); se=np.sqrt((u**2).sum()*G/(G-1))/len(n)
    print(f"{l}: n={len(n)} mean={n.mean():.2%} med={n.median():.2%} win={(n>0).mean():.0%} t={n.mean()/n.std()*len(n)**.5:.2f} clust_t={n.mean()/se:.2f} dates={G} datemean={g.mean():.2%} gross={x.gross.mean():.2%} sd={n.std():.2%} total$={n.sum()*500:.0f}")
base=go(px,ev);stat(base,'base')
print(base.sort_values('net').to_string())
print(base.groupby('d').net.agg(['count','mean','sum']))
for h in [1,3,5,10,15,20,30,40,60]: stat(go(px,ev,h),f'hold{h}')
for h in ['IJR','SPY']: stat(go(px,ev,hedge=h),h)
for c in [0,2,5]: stat(go(px,ev,cost=c),f'cost x{c}')
for o in [-1,1]: stat(go(px,ev,entry_off=o),f'entry{o}')
for d in base.d.unique(): 
    s=base[base.d!=d].net.mean(); print('drop',str(d)[:10],f'{s:.2%}',end='; ')
srt=base.net.sort_values()
print('\nex worst2',srt.iloc[2:].mean(),'ex best2',srt.iloc[:-2].mean())
r=b.run(R)[1]['index_deletion'];print(r)
# extra names
rows=[]
for t in ['WHR','ZION','CTLT','SEE','CMA','QRVO','MKTX']:
    try:
        u=f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&period1=1690848000&period2=1798761600"
        j=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'research-client'}),timeout=20))['chart']['result'][0]
        d=pd.to_datetime(j['timestamp'],unit='s').normalize(); s=pd.Series(j['indicators']['adjclose'][0]['adjclose'],index=d).dropna()
        print(t,len(s),s.index.min().date(),s.index.max().date()); rows.append(s.rename(t))
    except Exception as e: print(t,e)
if rows:
    p2=px.drop(columns=[s.name for s in rows if s.name in px]).join(pd.concat(rows,axis=1))
    e2=pd.concat([ev,pd.DataFrame([dict(effective_date=pd.Timestamp('2024-03-18'),ticker=t,hedge='SPY',small_cap=0) for t in ['WHR','ZION']])])
    x=go(p2,e2);stat(x,'plus');print(x[x.t.isin(['WHR','ZION','SEE','CMA','QRVO','MKTX'])])
print('--extra')
x=go(px,ev[ev.effective_date<'2025-01-01']);stat(x,'<2025')
x=go(px,ev[ev.effective_date>='2025-01-01']);stat(x,'>=2025')
print('per long-leg',base.net.mean()*2, 'worst$',base.net.min()*500)
