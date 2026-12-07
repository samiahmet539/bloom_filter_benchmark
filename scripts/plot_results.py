import argparse, csv, pathlib
import matplotlib.pyplot as plt

def main():
    p=argparse.ArgumentParser();p.add_argument('csv');p.add_argument('--out',default='results/plots');a=p.parse_args();out=pathlib.Path(a.out);out.mkdir(parents=True,exist_ok=True)
    with open(a.csv,newline='') as f: rows=list(csv.DictReader(f))
    groups={}
    for r in rows: groups.setdefault(r['version'],[]).append(r)
    fig,ax=plt.subplots()
    for name,rs in groups.items():
        rs=sorted(rs,key=lambda x:float(x['bits_per_key']));ax.plot([float(x['bits_per_key']) for x in rs],[float(x['fpr']) for x in rs],marker='o',label=name)
    ax.set(xlabel='Configured bits per stored key',ylabel='Measured false positive rate',title='Bloom filter FPR vs memory');ax.grid(True,alpha=.3);ax.legend();fig.tight_layout();fig.savefig(out/'fpr_vs_bits_per_key.png',dpi=180);fig.savefig(out/'fpr_vs_bits_per_key.pdf');plt.close(fig)
    fig,ax=plt.subplots(); names=list(groups); vals=[sum(float(x['rebuild_ms']) for x in groups[n]) for n in names];ax.bar(names,vals);ax.set(ylabel='Total rebuild time (ms)',title='Rebuild overhead');fig.tight_layout();fig.savefig(out/'rebuild_overhead.png',dpi=180);fig.savefig(out/'rebuild_overhead.pdf');plt.close(fig)
    print(f'Figures saved under {out}')
if __name__=='__main__': main()
