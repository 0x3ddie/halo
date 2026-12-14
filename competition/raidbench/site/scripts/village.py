"""Build the ClashBench village in the projection and palette of the supplied kit."""
from pathlib import Path
import math,random,re
root=Path(__file__).resolve().parents[1]/'dist'; random.seed(3)
out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="13 1 494 324" role="img" aria-label="An illustrated isometric village with an orange-roofed town hall, stone defenses, trees and a marked route.">']
def emit(s):out.append(s)
def p(x,y,z=0):return (260+(x-y)*.70710678,46+(x+y)*.42426407-z)
def path(points,color,stroke=None,sw=1):
 emit('<polygon points="'+' '.join('%.1f,%.1f'%a for a in points)+'" fill="'+color+'"'+(f' stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' if stroke else '')+'/>')
def quad(x,y,w,d,z,col):path([p(x,y,z),p(x+w,y,z),p(x+w,y+d,z),p(x,y+d,z)],col)
def box(x,y,w,d,z,height,top,l,r):
 path([p(x,y+d,z),p(x+w,y+d,z),p(x+w,y+d,z+height),p(x,y+d,z+height)],l)
 path([p(x+w,y,z),p(x+w,y+d,z),p(x+w,y+d,z+height),p(x+w,y,z+height)],r)
 quad(x,y,w,d,z+height,top)
def ellipse(cx,cy,rx,ry,color):
 emit(f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="{rx}" ry="{ry}" fill="{color}"/>')
def tree(x,y,h):
 cx,cy=p(x,y);ellipse(cx+2,cy+1,h*.31,h*.14,'#54884b')
 box(x-2,y-2,4,4,0,7,'#8e6735','#745333','#62452b')
 for lev,ratio,z in [(0,.31,.07),(1,.26,.26),(2,.20,.48)]:
  r=ratio*h; base=cy-z*h; tip=base-h*.54
  path([(cx-r,base),(cx,base+r*.32),(cx,tip)],['#2f8050','#419158','#5aa762'][lev]);path([(cx,base+r*.32),(cx+r,base-1),(cx,tip)],['#286446','#327d48','#3f8b51'][lev])
def rock(x,y,s):
 box(x,y,s,s*.76,0,s*.35,'#c2c6aa','#959f8a','#7a8f79')
def wall(x,y):
 box(x-5,y-5,10,10,0,7,'#d5cda8','#9a997e','#858872');box(x-5.5,y-5.5,11,11,7,3,'#fff0be','#d4c399','#aeaa8b')
def tower(x,y,style):
 if style=='hall':
  box(x-24,y-24,48,48,0,6,'#b4ab7b','#929477','#848a70')
  box(x-20,y-20,40,40,6,20,'#e8bb70','#c78543','#a56535')
  box(x-23,y-23,46,46,25,3,'#a85229','#884b29','#763e26')
  a,b,c,d=p(x-25,y-25,28),p(x+25,y-25,28),p(x+25,y+25,28),p(x-25,y+25,28);t1,t2=p(x-10,y-8,42),p(x+9,y+8,42)
  path([a,b,t2,t1],'#f7ad4e');path([b,c,t2],'#d97530');path([c,d,t1,t2],'#ec8e3b');path([d,a,t1],'#ffbd61')
  box(x-4,y-4,9,9,40,7,'#fee388','#daab48','#bc8731')
  xx,yy=p(x,y,48);emit(f'<path d="M{xx} {yy}v-18" stroke="#4c4838" stroke-width="2"/><path d="M{xx+1} {yy-18}l14 3-14 6z" fill="#f6bd32"/>')
  path([p(x-6,y+20,6),p(x+3,y+20,6),p(x+3,y+20,15),p(x-6,y+20,15)],'#653d26')
 elif style in ('pink','gold'):
  c=['#efd58f','#d5a837','#b98429','#ffe79b'] if style=='gold' else ['#e89ed4','#bd5c9c','#9c4c83','#f6c1e5']
  box(x-11,y-11,22,22,0,4,'#b7b998','#899779','#78866b')
  for z,s,h in [(4,17,6),(10,20,6),(16,14,4)]:box(x-s/2,y-s/2,s,s,z,h,c[0],c[1],c[2])
  box(x-4,y-4,8,8,20,2,c[3],c[0],c[1])
 elif style=='cannon':
  box(x-12,y-12,24,24,0,5,'#b5b79c','#969c80','#838c74');box(x-8,y-8,16,16,5,11,'#666974','#4b4c59','#393e4a')
  xx,yy=p(x,y,15);emit(f'<path d="M{xx} {yy}l10 -5" stroke="#333945" stroke-linecap="round" stroke-width="8"/><ellipse cx="{xx+10}" cy="{yy-5}" rx="3.4" ry="4.5" fill="#727681"/><ellipse cx="{xx+10.4}" cy="{yy-5.4}" rx="1.6" ry="2.5" fill="#30343d"/>')
 elif style=='watch':
  box(x-9,y-9,18,18,0,13,'#a3a8b4','#858b98','#666e7b');box(x-11,y-11,22,22,13,4,'#c3c8cf','#959eab','#737d8a');box(x-6,y-6,12,12,17,6,'#85739a','#6a587e','#5a506d')
 else:
  box(x-7,y-7,14,14,0,7,'#ceae79','#aa8a62','#967753'); a,b,c,d=p(x-9,y-9,7),p(x+9,y-9,7),p(x+9,y+9,7),p(x-9,y+9,7);t=p(x,y,16)
  path([a,b,t],'#d88454');path([b,c,t],'#a95c3e');path([c,d,t],'#bd6c47');path([d,a,t],'#eea270')
# The kit illustration supplies the tile, village footprint, and route.
svg=(root/'kit/assets/illustrations/base-replay.svg').read_text();emit(svg[svg.index('<g transform='):svg.rindex('</svg>')])
jobs=[]
for x,y,h in [(9,24,24),(22,13,33),(46,6,21),(2,78,18),(2,190,26),(15,209,18),(203,7,20),(235,9,29),(260,18,20),(266,174,19),(277,192,23),(78,269,17),(102,273,26),(120,263,17),(218,257,15)]:jobs.append((x+y,tree,(x,y,h)))
for x,y,s in [(10,159,9),(33,228,9),(225,20,8),(178,262,8),(186,267,5),(198,263,5)]:jobs.append((x+y,rock,(x,y,s)))
for x in range(70,211,11):
 for y in [70,210]:
  if not (y==210 and 150<=x<=180):jobs.append((x+y,wall,(x,y)))
for y in range(81,207,11):
 for x in [70,210]:
  if not (x==210 and 145<=y<=177):jobs.append((x+y,wall,(x,y)))
for x,y,k in [(140,140,'hall'),(95,95,'gold'),(185,95,'pink'),(95,185,'watch'),(185,185,'cannon'),(35,140,'watch'),(140,35,'watch'),(245,140,'cannon'),(140,245,'cannon'),(38,88,'hut'),(59,43,'hut'),(94,37,'hut'),(42,172,'hut'),(226,76,'hut'),(237,96,'hut'),(169,238,'hut'),(64,237,'gold'),(180,42,'gold'),(230,213,'watch')]:jobs.append((x+y,tower,(x,y,k)))
for _,fn,args in sorted(jobs,key=lambda t:t[0]):fn(*args)
emit('</svg>'); (root/'art/village.svg').write_text(''.join(out))
