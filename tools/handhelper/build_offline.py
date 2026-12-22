# build_offline.py PUB OUT : one self-contained HTML file of the guide (all data gzipped + base64 inside), opens from disk with no internet
import sys,glob,gzip,base64,os,re
pub,out=sys.argv[1:3]; s=open(pub+'/index.html',encoding='utf-8').read()
d=re.search(r"const DATA = '([^']+)';",s)[1]; root=os.path.join(pub,d)
rows=[]
for f in sorted(glob.glob(root+'**/*.json',recursive=True)):
    rel=os.path.relpath(f,root).replace(os.sep,'/'); rows.append(rel+' '+base64.b64encode(gzip.compress(open(f,'rb').read(),9,mtime=0)).decode())
a=s.index('<!--dl-->'); b=s.index('<!--/dl-->')+len('<!--/dl-->'); s=s[:a]+s[b:]
loader=("<script type=\"text/plain\" id=\"pack\">\n"+'\n'.join(rows)+"\n</script>\n<script>\n{ const P = {}; for (const l of document.getElementById('pack').textContent.split('\\n')) { const i = l.indexOf(' '); if (i > 0) P[l.slice(0, i)] = l.slice(i + 1); }\n"
 "  self.OFF = async p => { if (!(p in P)) throw new Error('missing ' + p); const b = Uint8Array.from(atob(P[p]), c => c.charCodeAt(0)); return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))); }; }\n</script>\n")
i=s.index('<script>\n')
s=s[:i]+loader+s[i:]
open(out,'w',encoding='utf-8',newline='\n').write(s); print(len(rows),'files',round(os.path.getsize(out)/1e6,1),'MB')
