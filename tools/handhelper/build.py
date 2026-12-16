# build.py SITE PAGE OUT : OUT/index.html + OUT/d<hash>/..., a new data folder name for every data version (no stale browser cache)
import sys,os,hashlib,shutil,glob
site,page,out=sys.argv[1:4]; h=hashlib.sha256()
fs=sorted(f for f in glob.glob(site+'/data/**/*',recursive=True) if os.path.isfile(f))
for f in fs: h.update(open(f,'rb').read())
d='d'+h.hexdigest()[:8]; shutil.rmtree(out,ignore_errors=True); shutil.copytree(site+'/data',f'{out}/{d}')
s=open(page,encoding='utf-8').read(); a="const DATA = 'data/';"; assert s.count(a)==1
open(out+'/index.html','w',encoding='utf-8',newline='\n').write(s.replace(a,f"const DATA = '{d}/';"))
import json; root=os.path.abspath(out)
print(json.dumps([{'as':os.path.relpath(f,root).replace('\\','/'),'path':f} for f in sorted(glob.glob(root+'/**/*',recursive=True)) if os.path.isfile(f)]))
