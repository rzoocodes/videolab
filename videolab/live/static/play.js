// "Playing" background: a small driving game that plays itself behind the stadium (GTA styles). One WebGL canvas, nothing else on the page is touched.
// window.PLAY(parent, look, info) -> {stop, step, event}. info() gives {wickets, hidden}. Returns null when the computer can't draw it.
window.PLAY=(par,look,info,lost)=>{
const W=1240,H=818,cv=document.createElement("canvas");const Q=.78;cv.width=Math.round(W*Q);cv.height=Math.round(H*Q);cv.style.cssText="position:absolute;inset:0;width:100%;height:100%";
const gl=cv.getContext("webgl2",{antialias:true,alpha:false,powerPreference:"high-performance"});if(!gl)return null;
const hx={},hex=h=>hx[h]||(hx[h]=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255)),rnd=i=>{const x=Math.sin(i*127.1+311.7)*43758.5453;return x-Math.floor(x)},mix=(a,b,t)=>a+(b-a)*t,cl=(v,a,b)=>Math.min(b,Math.max(a,v));
const TT={gta:{top:"#2a1060",mid:"#d8407f",low:"#ffab62",fog:"#f08a72",road:"#3b2a55",line:"#ffe9c9",walk:"#c98a94",sand:"#e59a78",sea:"#7a3f96",foam:"#ffd2b0",amb:"#8a5fa8",sun:"#ffc48a",night:.55,sunp:[105,150,58],suncol:"#ffeaa0",car:"#ff3f8f",b:["#f07fa6","#7fd0c8","#f6b27a","#a98be0","#f3d58a","#e8718f"]},
 beach:{top:"#0d7fc0",mid:"#39bfdc",low:"#d6f5e6",fog:"#bfeee6",road:"#5a6686",line:"#ffffff",walk:"#e9d9c4",sand:"#ffe2a2",sea:"#17a9c4",foam:"#ffffff",amb:"#9fb9cf",sun:"#fff6dd",night:0,sunp:[120,120,34],suncol:"#fffbe0",car:"#ff3f6f",b:["#ffb3c7","#a8ecd6","#ffd9a0","#cdbcff","#fff0a8","#9fdcff"]},
 chase:{top:"#050a24",mid:"#1a2a72",low:"#6a3f96",fog:"#352a72",road:"#1b2038",line:"#cfd8ff",walk:"#3a4268",sand:"#1d2346",sea:"#0e1740",foam:"#5f7fd0",amb:"#3a4684",sun:"#7f8fd8",night:1,sunp:[112,140,24],suncol:"#eef2ff",car:"#ff3f9a",b:["#2a3470","#233062","#3a2d6e","#1f2a5c","#34306a","#283a78"]}};
// sunset, night, dawn, day, and round again; each style starts at its own time
const DAY=[TT.gta,TT.chase,{...TT.gta,top:"#24408c",mid:"#c77fc0",low:"#ffd3a0",fog:"#f0b3a8",sand:"#efb795",sea:"#5f7fb8",road:"#4b4468",amb:"#9a86b8",sun:"#ffd6b0",night:.25},TT.beach],START={gta:0,chase:1,cover:2,beach:3}[look]??0;
const SUN=look==="beach";if(SUN){const B=TT.beach;DAY[0]={...B,top:"#3f93d6",mid:"#ffc7a0",low:"#ffeabc",fog:"#ffe0c2",sea:"#2bb5c4",amb:"#b9a9ba",sun:"#ffe9c8"};DAY[1]={...B,top:"#6a9fe4",mid:"#f6b8d6",low:"#ffe4d4",fog:"#fbd8dc",sea:"#58c4d8",sun:"#fff0e4"};DAY[2]={...B,top:"#1a9be0",mid:"#6fd6ea",low:"#e6fbf0",fog:"#d2f4ee",sea:"#1fc0cf"}}
const KEYS=["top","mid","low","fog","road","line","walk","sand","sea","foam","amb","sun","suncol"],HX=DAY.map(d=>({...Object.fromEntries(KEYS.map(k=>[k,hex(d[k])])),b:d.b.map(hex)})),C={},T={night:0,sunp:[0,0,0],b:[],car:"#ff3f8f"};
const clock=t=>{const h=t/170,i=Math.floor(h),f=cl((h-i-.84)/.16,0,1),q=f*f*(3-2*f),a=(i+START)%4,b=(a+1)%4,A=DAY[a],B=DAY[b];for(const k of KEYS)C[k]=HX[a][k].map((x,j)=>mix(x,HX[b][k][j],q));T.b=HX[a].b.map((c,n)=>c.map((x,j)=>mix(x,HX[b].b[n][j],q)));T.night=mix(A.night,B.night,q);
 const S=f<.5?A.sunp:B.sunp,d=Math.abs(f-.5)*2;T.sunp=[S[0],mix(270,S[1],d*(2-d)),S[2]]};clock(0);
// the places on the way: 0 beach, 1 downtown, 2 bridge, 3 port, 4 tunnel. [place, length in metres]
const WAY=SUN?[[0,1500,0],[9,1300],[0,1500,1],[14,620],[0,1500,2],[2,1000],[10,1800],[0,1500,1],[5,1500],[0,1400,2]]:[[0,900],[14,620],[1,700],[6,1800],[1,1000],[9,1300],[2,900],[7,1400],[4,460],[10,1800],[3,900],[13,1700],[1,800],[8,1300],[0,900],[5,1500]],LAP=WAY.reduce((a,w)=>a+w[1],0);
const wat=k=>k===5||k===9||k===10,flyk=k=>k===6||k===10,part_=s=>{let m=((s%LAP)+LAP)%LAP,n=0;for(const[k,l]of WAY){if(k>4)n++;if(m<l)break;m-=l}return n+Math.floor(s/LAP)*WAY.filter(w=>w[0]>4).length};
const place=s=>{let m=((s%LAP)+LAP)%LAP;for(const[k,l,q]of WAY){if(m<l)return[k,l-m,q||0];m-=l}return[0,1,0]};
const VH=`#version 300 es
precision highp float;uniform vec4 cam;uniform vec4 bend;uniform float roll,slide;
vec4 proj(vec3 p){float X=p.x+bend.x*p.z*p.z,Y=p.y+bend.y*p.z*p.z,f=cam.z;vec2 c=vec2(2.*f/1240.*X+(2.*cam.x/1240.-1.)*p.z,2.*f/818.*(Y-cam.w)+(1.-2.*cam.y/818.)*p.z);c+=vec2(-c.y*.66,c.x*1.5)*roll;return vec4(c,1.01005*p.z-3.015,p.z);}
`,FH=`#version 300 es
precision highp float;out vec4 o;uniform vec3 fog,amb,sun;uniform float night,time,dist;
float h1(float n){return fract(sin(n*127.1+311.7)*43758.5453);}float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
uniform float zA,zB,edge,grade;vec3 gd(vec3 c){float l=dot(c,vec3(.3,.59,.11));return mix(c,mix(c,l*vec3(.86,.97,1.16),.72)*.66,grade);}vec3 haze(vec3 c,float z){return gd(mix(c,fog,1.-exp(-pow(z/190.,1.7))));}
`;
const prog=(v,f)=>{const p=gl.createProgram();for(const[t,s]of[[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw Error("play: "+gl.getShaderInfoLog(x));gl.attachShader(p,x)}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error("play: "+gl.getProgramInfoLog(p));const u={},n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=gl.getActiveUniform(p,i).name.replace("[0]","");u[a]=gl.getUniformLocation(p,a)}return{p,u}};
// sky
const pSky=prog(`#version 300 es
in vec2 a;void main(){gl_Position=vec4(a,.9999,1.);}`,FH+`uniform vec3 top,mid,low,suncol;uniform vec3 sunp;uniform float yh,turn;
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+1.),f.x),f.y);}
void main(){vec2 p=vec2(gl_FragCoord.x/.78,818.-gl_FragCoord.y/.78);float t=clamp(p.y/yh,0.,1.);vec3 c=t<.6?mix(top,mid,t/.6):mix(mid,low,(t-.6)/.4);
float q=ns(vec2((p.x+turn)*.006,p.y*.03))*.6+ns(vec2((p.x+turn)*.015+9.,p.y*.07))*.4;c=mix(c,mix(low,suncol,.35),smoothstep(.56,.8,q)*.5*(1.-night*.6)*smoothstep(0.,.3,t));
if(night>.6){vec2 g=floor(vec2(p.x+turn,p.y)/5.);c+=step(.986,h2(g))*(.4+.4*sin(time*2.+h2(g+3.)*9.))*(1.-t)*(night-.6)*2.5;}
float d=distance(p,vec2(sunp.x+turn*-1.,sunp.y));c=mix(c,suncol,smoothstep(sunp.z+1.,sunp.z-1.,d));c+=suncol*.35*exp(-max(d-sunp.z,0.)/60.);o=vec4(gd(c),1.);}`);
// ground: road, pavement, sand, sea, plus the light and shadow of every car
const pG=prog(VH+`in vec2 a;out vec3 w;void main(){w=vec3(a.x,0.,a.y);gl_Position=proj(w);}`,FH+`in vec3 w;uniform vec3 road,line,walk,sand,sea,foam;uniform vec4 cars[12];uniform vec4 cinf[12];
float ln(float x,float c,float h){float f=fwidth(x)*.8;return smoothstep(h+f,h-f,abs(x-c));}
float wt(float k){return k>10.5?k:k>8.5?5.:k;}
void main(){float x=w.x,s=w.z+dist,z=w.z,ax=abs(x);vec3 c;float cr=mod(s,120.),q=wt(z<edge?zA:zB),cross_=(q==2.||q==4.||q==5.||q>6.5)?0.:step(cr,14.);
float n=h2(floor(vec2(x,s)*5.))*.06*smoothstep(50.,10.,z);
c=road*(1.+n-.03);if(cross_<.5){float d=step(.45,fract(s/9.));float l=max(max(ln(ax,2.7,.08),ln(ax,5.4,.08)),ln(ax,8.1,.08))*d;l=max(l,ln(ax,10.75,.1));c=mix(c,line,l*.85);c=mix(c,vec3(1.,.78,.2),max(ln(ax,.22,.09),0.));}
else{float zb=step(cr,2.6)+step(11.4,cr);c=mix(c,line,zb*step(.5,fract(x/1.5))*step(ax,10.6)*.8);}
float wet=.0;
if(ax>11.1&&(cross_<.5||(x<0.&&q==0.))){float k=step(ax,11.4);vec3 t=walk*(.94+.06*step(.04,fract(s/2.))*step(.04,fract(x/2.)));c=mix(t,walk*1.25,k);
 if(q==0.&&x<-14.5){float e=-34.+sin(s*.05)*2.+sin(s*.13+time)*.6;c=sand*(1.+h2(floor(vec2(x,s)*2.))*.08-.04);c=mix(c,sand*.82,smoothstep(e+5.,e,x));if(x<e){float sp=step(.82,h2(floor(vec2(x*.35+time*1.5,s*.7))));c=mix(sea,foam,sp*.5);c=mix(foam,c,smoothstep(0.,1.6,e-x+sin(s*.6)*.5));}}
 if(((q==1.||q==6.)&&ax>14.5)||(q==0.&&x>14.5))c=walk*.8;
 if(q==2.&&ax>13.){float sp=step(.84,h2(floor(vec2(x*.3+time*1.5,s*.6))));c=mix(sea,foam,sp*.45*smoothstep(260.,40.,z));}
 if(q==3.&&ax>12.6){c=mix(road*1.35,walk,.25)*(.97+.05*step(.03,fract(s/8.))*step(.03,fract(x/8.)));if(x<-46.){float sp=step(.84,h2(floor(vec2(x*.3+time*1.5,s*.6))));c=mix(sea,foam,sp*.45);}}
 if(q==4.)c=road*.6;}
c*=mix(vec3(1.),amb*.5+sun*.75,.55);
if(q>13.5){vec2 u=vec2(x,s)*.55;float ca=pow(.5+.5*sin(u.x+sin(u.y*1.3+time*.9)*1.6)*sin(u.y*1.1+sin(u.x*1.2-time*.7)*1.6),5.);c=sand*(.8+.1*sin(s*1.5+sin(x*.5)*2.))*mix(vec3(1.),amb*.6+sun*.6,.8);c+=vec3(.5,.9,.95)*ca*.4*smoothstep(90.,15.,z);}
else if(q>12.5){if(ax>10.2){vec3 gr=mix(vec3(.24,.56,.28),vec3(.3,.64,.33),step(.5,fract(s/16.)));gr=ax<11.6?mix(vec3(.95),vec3(.88,.12,.16),step(.5,fract(s/4.))):gr;c=gr*(amb*.45+sun*.75);}float ck=mod(s,425.);if(ck<4.&&ax<10.2)c=mix(vec3(.08),vec3(.95),mod(floor(x)+floor(ck),2.));}
else if(q>10.5){float lf=h2(floor(vec2(x*2.2,s*2.2))),e=sin(s*.13)*1.3+sin(s*.41)*.5;vec3 gr=mix(vec3(.2,.46,.24),vec3(.34,.62,.28),h2(floor(vec2(x,s)*.8)));c=mix(vec3(.55,.4,.26)*(.94+.1*lf),gr,smoothstep(8.8,10.6,ax+e));c=mix(c,vec3(.86,.55,.2),step(.965,lf)*.7*smoothstep(70.,20.,z));c*=amb*.45+sun*.75;}
else if(q>6.5){float du=sin(x*.16+sin(s*.05)*2.)*.5+.5;vec3 gr=q<7.5?mix(vec3(.93,.56,.3),vec3(1.,.74,.45),du):mix(vec3(.74,.84,.97),vec3(1.),du);if(ax>11.1)c=gr*(1.+h2(floor(vec2(x,s)*3.))*.05);else c=mix(c,gr,smoothstep(9.2,11.,ax+sin(s*.4)*.5)*.8+(q>7.5?.22:.1));}
if(q==5.){vec2 g=vec2(x*.55+sin(s*.21+time)*.5,s*2.1-time*1.4);float sp=step(.9,h2(floor(g)));c=mix(sea*(.82+.18*sin(s*.5+x*.3+time*1.6)*smoothstep(120.,20.,z)),foam,sp*.45*smoothstep(260.,30.,z));}
if(q==4.){c*=.5;float tl=mod(s,16.)-8.;c+=vec3(1.,.62,.25)*.3*exp(-tl*tl*.05)*smoothstep(14.,4.,ax);}
float ls=mod(s,30.)-15.;if(q<4.)c+=vec3(1.,.75,.45)*night*.55*exp(-(pow(ax-8.5,2.)*.06+ls*ls*.05));
for(int i=0;i<12;i++){if(cars[i].w<.5)continue;vec2 d=vec2(x,z)-cars[i].xy;float a=cars[i].z;d=mat2(cos(a),sin(a),-sin(a),cos(a))*d;
 if(q==5.&&d.y<-1.5&&d.y>-16.){float wk=abs(abs(d.x)-.7+d.y*.16);c=mix(c,foam,smoothstep(.7,.1,wk)*exp(d.y*.16+.2)*.9);c=mix(c,foam,smoothstep(.9,.2,abs(d.x))*exp(d.y*.3+.4)*.8);}
 if(cars[i].w<.9)d*=1.9;
 float sh=smoothstep(1.35,.75,abs(d.x))*smoothstep(2.9,1.9,abs(d.y));c*=1.-.62*sh;
 float hd=d.y*cinf[i].x;if(hd>2.)c+=vec3(1.,.92,.7)*(.12+.6*night)*exp(-(hd-2.)*.13)*smoothstep(1.+hd*.26,.2,abs(d.x));
 if(cinf[i].x>0.&&d.y<-2.)c+=vec3(1.,.06,.12)*(.15+.35*night)*exp(d.y*.7+1.4)*smoothstep(1.8,.2,abs(d.x));
 if(cinf[i].y>.5){float bl=step(.5,fract(time*2.3+cinf[i].z));c+=mix(vec3(1.,.05,.15),vec3(.1,.25,1.),bl)*.5*exp(-dot(d,d)*.085);}
 if(cinf[i].w>.01)c+=vec3(.2,.7,1.)*cinf[i].w*exp(-dot(d+vec2(0.,3.4),d+vec2(0.,3.4))*.3);}
o=vec4(haze(c,z),1.);}`);
// boxes: buildings, lamp posts, signs
const pB=prog(VH+`in vec3 a;in vec3 nn;in vec4 p0;in vec4 p1;in vec4 p2;out vec3 l,n,sz;out vec4 col;out float z,sd;void main(){vec3 q=a*p1.xyz;l=q;n=nn;sz=p1.xyz;col=vec4(p2.rgb,p1.w);sd=p2.a;vec3 w=vec3(p0.x+q.x,p0.y+q.y,p0.z+q.z-slide);z=w.z;gl_Position=proj(w);}`,FH+`in vec3 l,n,sz;in vec4 col;in float z,sd;
void main(){vec3 N=n,c=col.rgb;float k=col.a,li=.62+.38*max(dot(N,normalize(vec3(-.75,.5,-.35))),0.);c*=amb*.45+sun*li*.85;
if(k>.5&&k<1.5){vec2 u=abs(N.x)>.5?vec2(l.z,l.y):vec2(l.x,l.y);float hgt=sz.y;u.y+=hgt*.5;
 if(abs(N.y)<.5){vec2 g=u/vec2(2.2,3.1),i=floor(g),f=fract(g);float fw=max(fwidth(g.x),fwidth(g.y));float m=smoothstep(.16-fw,.16+fw,f.x)*smoothstep(.84+fw,.84-fw,f.x)*smoothstep(.26-fw,.26+fw,f.y)*smoothstep(.8+fw,.8-fw,f.y);m*=smoothstep(.9,.35,fw);
  float lit=step(1.-.18-.34*night,h2(i+sd*17.));vec3 gls=mix(mix(c*.5,fog*.75,.4),vec3(1.,.83,.5),lit*(.25+.75*night));c=mix(c,gls,m);
  float bd=step(.93,f.y);c=mix(c,c*1.25,bd);if(u.y<3.6){vec3 nc=h1(sd)<.33?vec3(1.,.3,.65):h1(sd)<.66?vec3(.25,.9,1.):vec3(1.,.8,.3);float sg=smoothstep(.35,.1,abs(u.y-3.1));c=mix(c*.75,vec3(1.,.8,.55),.55*step(.2,fract(u.x/3.))*step(u.y,2.6)*(.3+night*.7));c+=nc*sg*(.35+.8*night);}
  float top=hgt-u.y;vec3 nc=h1(sd+2.)<.5?vec3(1.,.25,.6):vec3(.2,.85,1.);c+=nc*smoothstep(.5,.1,abs(top-.6))*(.15+night)*step(.45,h1(sd+5.));}
 else c*=.8;}
if(k>1.5)c=col.rgb*(1.15+.15*sin(time*5.+sd*9.)*step(2.5,k));
o=vec4(haze(c,z*(k>1.5?.6:1.)),1.);}`);
// cars
const pC=prog(VH+`in vec3 a;in vec3 nn;in float m;uniform vec4 car;uniform vec4 tilt;uniform float time;out vec3 l,n,v;out float mt,z;void main(){l=a;mt=m;float c=cos(car.z),s=sin(car.z);vec3 q=a;if(m>12.5)q.x+=sin(time*8.)*max(0.,.2-q.z)*.28;else if(m>11.5)q.y+=sin(time*9.+(q.x>0.?3.1416:0.))*max(0.,-q.z-.5)*.35;if(m>6.5&&m<10.5){float P=m<8.5?1.75:2.6,f=mod(m,2.)<.5?3.1416:0.,h=max(0.,P-q.y);q.z+=h*sin(time*11.+f)*.75;q.y+=h*max(0.,cos(time*11.+f))*.28;}if(m>5.5&&m<6.5){float r=time*19.;q.xz=mat2(cos(r),sin(r),-sin(r),cos(r))*q.xz;}q.y+=tilt.w+q.x*tilt.x+q.z*tilt.y;q.y+=tilt.z*step(m,2.5);if(car.w<0.)q.xz=-q.xz;vec3 N=nn;if(car.w<0.)N.xz=-N.xz;q=vec3(c*q.x+s*q.z,q.y,-s*q.x+c*q.z);n=vec3(c*N.x+s*N.z,N.y,-s*N.x+c*N.z);vec3 w=vec3(car.x,0.,car.y)+q;v=w-vec3(0.,cam.w,0.);z=w.z;gl_Position=proj(w);}`,FH+`in vec3 l,n,v;in float mt,z;uniform vec3 paint,low,top,mid;uniform vec4 opt;
void main(){vec3 N=normalize(n),V=normalize(v),R=reflect(V,N);float fr=.06+.94*pow(1.-max(dot(-V,N),0.),4.);
vec3 env=R.y>0.?mix(low,mix(mid,top,smoothstep(.25,.9,R.y)),smoothstep(.0,.35,R.y)):mix(low*.5,vec3(.05,.04,.1),smoothstep(0.,-.25,R.y));
env+=vec3(1.,.9,.75)*pow(max(dot(R,normalize(vec3(-.55,.42,.75))),0.),40.)*1.2;
float d=.5+.5*dot(N,normalize(vec3(-.5,.8,-.3)));vec3 c=paint;float sp=1.,em=0.;
if(mt<.5){ // body
 if(opt.x>.5&&abs(l.x)>.7&&l.y>.5&&l.y<.66)c=vec3(.08,.25,.85);
 if(opt.x>.5&&abs(l.z)<.75&&abs(l.x)>.7&&l.y>.3)c=mix(c,vec3(.06,.07,.16),step(.0,.66-l.y)*0.);
 if(l.y<.36){c=vec3(.05,.05,.09);sp=.3;}
 float sd=min(smoothstep(.012,.0,abs(abs(l.z-.1)-.72)),step(.7,abs(l.x)));c*=1.-.45*sd*step(.4,l.y);
 if(l.z<-2.12){float ax=abs(l.x);
  if(l.y>.66&&l.y<.82){c=vec3(.12,.02,.05);sp=.4;if(ax>.18||opt.x<.5){float ba=smoothstep(.02,.05,min(l.y-.67,.81-l.y));c=mix(c,vec3(1.,.07,.14)*(1.1+opt.y*1.4),ba);em=ba*.9;}}
  if(ax<.27&&l.y>.46&&l.y<.6){c=vec3(.95,.95,.9);em=.3;if(abs(l.y-.53)<.03&&fract(l.x*11.)>.3)c=vec3(.15,.2,.5);}
  if(l.y<.42&&ax>.4&&ax<.66){c=vec3(.6,.6,.68);}}
 if(l.z>2.05&&abs(l.x)>.42&&l.y>.5){c=vec3(1.,.97,.85)*1.3;em=1.;}
 if(l.z>2.1&&abs(l.x)<.36){c=vec3(.05,.05,.1);sp=.4;}
}else if(mt<1.5){ // cabin: glass with a painted roof
 if(l.y>1.27){c=paint;}else{c=vec3(.03,.04,.09);sp=2.2;if(abs(abs(l.x)-.66)<.035&&l.z<-.2||abs(l.z+.25)<.05&&abs(l.x)>.5){c=paint*.8;sp=.6;}}
}else if(mt<2.5){c=l.x<0.?vec3(1.,.05,.12):vec3(.08,.25,1.);float b=step(.5,fract(time*2.3+opt.z));em=1.;c*=(l.x<0.?1.-b:b)*2.2+.25;sp=.2;
}else if(mt<3.5){float r=length(vec2(l.y-.34,fract((l.z+10.)/2.8)*2.8-mod(1.4+10.,2.8)));r=min(r,length(vec2(l.y-.34,abs(l.z)-1.38)));float an=atan(l.y-.34,abs(l.z)-1.38)+time*-14.;c=r<.23?mix(vec3(.2),vec3(.75,.77,.85),step(0.,sin(an*5.)+.2)):vec3(.035,.035,.06);sp=.2;}else if(mt>12.5){c=mix(paint,vec3(.93),step(l.y,1.6)*.45);}else if(mt>11.5){c=vec3(1.,.8,.12);}else if(mt>10.5){c=vec3(.88,.16,.22);}else if(mt>6.5){c=paint*.66;}else if(mt>5.5){c=vec3(.07,.07,.12);}else if(mt>4.5){if(l.z>.75&&l.y>.75&&l.y<1.6){c=vec3(.03,.05,.1);sp=2.2;}if(l.y<.0)c=vec3(.1);if(opt.x>.5&&abs(l.y-1.)<.12)c=vec3(.08,.25,.85);}else{if(l.y>.84&&N.y>.5)c=vec3(.95,.9,.8);if(l.y<.3)c=vec3(.96);if(opt.x>.5&&l.y>.45&&l.y<.65)c=vec3(.08,.25,.85);}
vec3 lit=c*max(amb*.55+sun*d*.75,vec3(.42+.5*d)*(.6+.4*step(mt,1.5)));c=mix(lit,c,em);c=mix(c,env,clamp(fr*sp*(1.-em)+.05*sp*(1.-em),0.,.8));o=vec4(haze(c,z),1.);}`);
// palm trees (flat art, always facing us) and soft glows
const pP=prog(VH+`in vec2 a;in vec4 p0;in vec4 p1;out vec2 u;out vec4 c;out float z;void main(){u=a;c=p1;vec3 w=p0.xyz;w.z-=slide;z=w.z;vec4 q=proj(w);q.xy+=vec2(a.x*p0.w*2.*cam.z/1240.*(p1.w>1.5?sign(p1.x):1.),a.y*abs(p0.w)*2.*cam.z/818.);gl_Position=q;}`,FH+`in vec2 u;in vec4 c;in float z;uniform sampler2D tx;uniform float kind;void main(){if(kind<.5){vec4 t=texture(tx,vec2(u.x*.5+.5,1.-u.y*.5));if(t.a<.06)discard;vec3 q=t.rgb/max(t.a,.01);q*=mix(vec3(1.),amb*.5+sun*.75,.5);o=vec4(haze(q,z),t.a);}else{float d=length(u);float g=pow(max(1.-d,0.),2.6);o=vec4(c.rgb*g*c.a,0.);}}`);
const buf=(d,t=gl.ARRAY_BUFFER,u=gl.STATIC_DRAW)=>{const b=gl.createBuffer();gl.bindBuffer(t,b);gl.bufferData(t,d,u);return b};
const vao=(P,L,idx)=>{const v=gl.createVertexArray();gl.bindVertexArray(v);for(const[b,st,at]of L){gl.bindBuffer(gl.ARRAY_BUFFER,b);for(const[n,s,o,dv]of at){const i=gl.getAttribLocation(P.p,n);if(i<0)continue;gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,s,gl.FLOAT,false,st*4,o*4);if(dv)gl.vertexAttribDivisor(i,1)}}if(idx)gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,idx);gl.bindVertexArray(null);return v};
const sq=buf(new Float32Array([-1,-1,3,-1,-1,3])),vSky=vao(pSky,[[sq,2,[["a",2,0]]]]);
const gv=[],zs=[];for(let i=0;i<=70;i++)zs.push(3.2+390*Math.pow(i/70,2.1));for(let i=0;i<70;i++)gv.push(-700,zs[i],700,zs[i],-700,zs[i+1],700,zs[i],700,zs[i+1],-700,zs[i+1]);const vG=vao(pG,[[buf(new Float32Array(gv)),2,[["a",2,0]]]]);
const cube=[];[[0,1,2],[1,2,0],[2,0,1]].forEach(([x,y,z])=>[-1,1].forEach(s=>[[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]].forEach(([u,v])=>{const p=[0,0,0],n=[0,0,0];p[x]=s*.5;p[y]=u*.5;p[z]=v*.5;n[x]=s;cube.push(...p,...n)})));
const BN=1500,bd=new Float32Array(BN*12),bB=buf(bd,gl.ARRAY_BUFFER,gl.DYNAMIC_DRAW),vB=vao(pB,[[buf(new Float32Array(cube)),6,[["a",3,0],["nn",3,3]]],[bB,12,[["p0",4,0,1],["p1",4,4,1],["p2",4,8,1]]]]);
const PN=200,pd=new Float32Array(PN*8),bP=buf(pd,gl.ARRAY_BUFFER,gl.DYNAMIC_DRAW),vP=vao(pP,[[buf(new Float32Array([-1,0,1,0,1,2,-1,0,1,2,-1,2])),2,[["a",2,0]]],[bP,8,[["p0",4,0,1],["p1",4,4,1]]]]),vL=vao(pP,[[buf(new Float32Array([-1,-1,1,-1,1,1,-1,-1,1,1,-1,1])),2,[["a",2,0]]],[bP,8,[["p0",4,0,1],["p1",4,4,1]]]]);
// the car body: smooth rings from back to front
const cp=[],cn=[],cm=[],ci=[];const loft=(S,m,e,M=28)=>{const b0=cp.length/3;S.forEach(([z,w,y0,y1,tw])=>{for(let j=0;j<M;j++){const t=j/M*Math.PI*2,c=Math.cos(t),s=Math.sin(t),q=2/e,yy=Math.sign(s)*Math.abs(s)**q;cp.push(Math.sign(c)*Math.abs(c)**q*w*(yy>0?mix(1,tw??1,yy):1),(y0+y1)/2+yy*(y1-y0)/2,z);cn.push(0,0,0);cm.push(m)}});for(let i=0;i<S.length-1;i++)for(let j=0;j<M;j++){const a=b0+i*M+j,b=b0+i*M+(j+1)%M;ci.push(a,b,a+M,b,b+M,a+M)}};
loft([[-2.24,.01,.6,.62],[-2.24,.8,.36,.9],[-2.2,.9,.3,.96],[-2.05,.95,.26,1],[-1.4,.98,.24,1],[-.5,.95,.24,.94],[.5,.95,.24,.91],[1.3,.97,.24,.87],[1.9,.92,.26,.77],[2.14,.82,.3,.68],[2.24,.66,.36,.6],[2.24,.01,.48,.5]],0,5);
loft([[-1.95,.5,.8,.92],[-1.6,.76,.6,1.08,.84],[-1,.8,.5,1.32,.76],[-.45,.8,.5,1.4,.74],[0,.8,.5,1.38,.74],[.5,.79,.5,1.2,.78],[1,.75,.6,.96,.9],[1.2,.6,.7,.86]],1,3.6);
const nCab=ci.length;loft([[-.42,.01,1.46,1.47],[-.42,.6,1.39,1.54],[-.14,.6,1.39,1.54],[-.14,.01,1.46,1.47]],2,6,16);const nBar=ci.length;
for(const x of[-.83,.83])for(const z of[-1.38,1.38]){const b=cp.length/3,N=16,o=Math.sign(x);for(const[dx,r]of[[-.13,.34],[.15,.34],[.15,.01]])for(let j=0;j<N;j++){const t=j/N*6.28318;cp.push(x+dx*o,.34+Math.sin(t)*r,z+Math.cos(t)*r);cn.push(0,0,0);cm.push(3)}for(let i=0;i<2;i++)for(let j=0;j<N;j++){const a=b+i*N+j,c=b+i*N+(j+1)%N;ci.push(a,c,a+N,c,c+N,a+N)}}
const nWh=ci.length;loft([[-2.9,.01,.3,.32],[-2.9,1,.05,.85],[-1,1.12,0,.9],[1,1,0,1],[2.3,.6,.15,1.12],[3.2,.05,.75,1.2]],4,3.4);loft([[-1.1,.5,.8,.95],[-.6,.78,.7,1.25,.8],[.3,.76,.7,1.22,.8],[1,.55,.8,.98]],1,3.6);
const nHe=ci.length;loft([[-4.6,.01,1.2,1.25],[-4.5,.12,1.1,1.4],[-1.6,.26,.9,1.5],[-.9,.8,.4,1.75],[.4,.95,.2,1.85],[1.5,.8,.3,1.5],[2.2,.3,.5,.95],[2.3,.01,.7,.75]],5,2.6);loft([[-4.8,.06,1.5,2.3],[-4.1,.06,1.2,1.5]],5,4,8);
for(const e of[-1,1]){const b=cp.length;loft([[-1.5,.07,-.32,-.18],[1.7,.07,-.32,-.18]],5,3,8);for(let i=b;i<cp.length;i+=3)cp[i]+=e*.85}loft([[-3.7,.13,1.98,2.05],[3.7,.13,1.98,2.05]],6,4,8);
for(let i=ci[nHe]*3;i<cp.length;i++)cp[i]*=.66;
const nBk=ci.length,made=(k,f)=>{const i=ci.length,v=cp.length;f();for(let j=v;j<cp.length;j++)cp[j]*=k;return[ci.length-i,i*2]};
const rider=y=>{loft([[-.5,.2,y,y+.5],[-.2,.3,y,y+.8],[.15,.24,y+.2,y+.82],[.25,.01,y+.5,y+.52]],4,3,12);loft([[-.12,.01,y+.95,y+.97],[-.06,.14,y+.84,y+1.12],[.16,.16,y+.82,y+1.14],[.28,.01,y+.95,y+.97]],3,2.4,12)};
const BIKE=made(1.5,()=>{for(const z of[-.8,.8])loft([[z-.34,.01,.33,.35],[z-.24,.09,.1,.58],[z,.1,0,.68],[z+.24,.09,.1,.58],[z+.34,.01,.33,.35]],3,3,12);loft([[-1,.1,.78,.95],[-.3,.2,.45,1],[.4,.24,.45,1.1],[.95,.1,.65,1.05]],5,3,16);rider(.95)}),
SKI=made(1.45,()=>{loft([[-1.6,.01,.2,.22],[-1.6,.6,.05,.5],[0,.65,0,.7],[1,.45,.15,.78],[1.7,.04,.5,.8]],5,3,16);loft([[.1,.5,1.05,1.13],[.22,.5,1.05,1.13]],3,3,8);rider(.65)}),
PLANE=made(.8,()=>{loft([[-3.2,.1,1.1,1.5],[-1,.5,.7,1.7],[1,.6,.5,1.8],[2.4,.4,.6,1.4],[2.6,.01,1,1.05]],5,2.4);loft([[-.3,.01,1.5,1.6],[-.3,2.3,1.5,1.6],[.8,2.3,1.48,1.64],[.8,.01,1.5,1.6]],5,6,16);loft([[-3.3,1.1,1.35,1.43],[-2.7,1.1,1.35,1.45]],5,6,12);loft([[-3.4,.06,1.4,2.5],[-2.5,.06,1.3,1.5]],5,4,8)});
const CT={},bx=(x,z,w,d,y0,y1,m)=>{const b=cp.length/3,y=(y0+y1)/2;loft([[z-d,.01,y-.01,y+.01],[z-d*.96,w*.92,y0+.03,y1-.03],[z-d*.7,w,y0,y1],[z+d*.7,w,y0,y1],[z+d*.96,w*.92,y0+.03,y1-.03],[z+d,.01,y-.01,y+.01]],m,3.4,12);for(let i=b;i<cp.length/3;i++){cp[i*3]+=x;CT[i]=[x,y,z]}};
const legs4=(w,h)=>[[-1,-1,7],[1,-1,8],[-1,1,8],[1,1,7]].forEach(([a,b,m])=>bx(a*w,b*.85,h,h,0,1.75,m));
const RUN=made(1,()=>{bx(0,0,.42,.27,1.6,2.65,11);bx(0,0,.29,.29,2.75,3.35,3);bx(0,-.42,.3,.2,1.75,2.5,5);bx(-.2,0,.17,.18,0,1.75,7);bx(.2,0,.17,.18,0,1.75,8);bx(-.56,0,.12,.13,1.6,2.6,10);bx(.56,0,.12,.13,1.6,2.6,9)}),
deer=()=>{bx(0,0,.46,1.2,1.5,2.4,5);bx(0,1.1,.2,.26,2,3.1,5);bx(0,1.5,.2,.45,2.85,3.25,5);bx(0,-1.28,.1,.16,1.5,2.3,3);legs4(.28,.14)},
DEER=made(1,()=>{deer();for(const e of[-.2,.2])bx(e,1.2,.05,.05,3.2,4,3)}),
HORSE=made(1,()=>{deer();bx(0,.95,.07,.2,2.3,3.3,3);bx(0,-.05,.36,.25,2.45,3.4,11);bx(0,-.05,.25,.25,3.45,3.95,3)}),
DIVER=made(1.15,()=>{bx(0,0,.4,.62,1.5,2,5);bx(0,-.02,.2,.45,2,2.42,11);bx(0,.88,.24,.26,1.6,2.12,3);for(const e of[-.19,.19]){bx(e,-1.15,.14,.6,1.58,1.86,5);bx(e,-1.95,.22,.34,1.66,1.78,12)}for(const e of[-.52,.52])bx(e,.45,.11,.5,1.55,1.8,5)}),
FISH=made(1,()=>{bx(0,.3,.24,.7,1.4,2.2,13);bx(0,-.75,.06,.35,1.25,2.35,13)}),
SHARK=made(1,()=>{bx(0,.3,.55,1.9,1.3,2.4,13);bx(0,.1,.07,.45,2.3,3.1,13);bx(0,-1.95,.08,.35,1.1,3,13);bx(0,.5,1.3,.32,1.6,1.76,13)}),
BEAR=made(1,()=>{bx(0,-.1,.8,1.4,1.1,2.7,5);bx(0,1.45,.5,.5,1.7,2.6,5);bx(0,1.95,.24,.25,1.75,2.1,3);for(const e of[-.36,.36])bx(e,1.35,.14,.1,2.5,2.85,5);legs4(.48,.26)});
// soft normals, always pointing away from the middle of their part
for(let i=0;i<ci.length;i+=3){const[a,b,c]=[ci[i]*3,ci[i+1]*3,ci[i+2]*3],u=[0,1,2].map(k=>cp[b+k]-cp[a+k]),v=[0,1,2].map(k=>cp[c+k]-cp[a+k]);let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];const m=cm[ci[i]],ctr=CT[a/3]||(m===0?[0,.6,cl(cp[a+2],-1.6,1.6)]:m===1?[0,.8,cl(cp[a+2],-.9,.6)]:m===2?[0,1.46,-.28]:m===5?[0,1.1,cl(cp[a+2],-4,1.2)]:m===6?[0,2,cp[a+2]]:m===4?[0,.5,cl(cp[a+2],-1.8,1.6)]:[Math.sign(cp[a])*.6,.34,Math.sign(cp[a+2])*1.38]);if(n[0]*(cp[a]-ctr[0])+n[1]*(cp[a+1]-ctr[1])+n[2]*(cp[a+2]-ctr[2])<0)n=n.map(x=>-x);for(const q of[a,b,c])for(let k=0;k<3;k++)cn[q+k]+=n[k]}
for(let i=0;i<cn.length;i+=3){const l=Math.hypot(cn[i],cn[i+1],cn[i+2])||1;cn[i]/=l;cn[i+1]/=l;cn[i+2]/=l}
const vC=vao(pC,[[buf(new Float32Array(cp)),3,[["a",3,0]]],[buf(new Float32Array(cn)),3,[["nn",3,0]]],[buf(new Float32Array(cm)),1,[["m",1,0]]]],buf(new Uint16Array(ci),gl.ELEMENT_ARRAY_BUFFER));
// palm picture
const tc=document.createElement("canvas");tc.width=tc.height=512;{const g=tc.getContext("2d");g.lineJoin="round";WORLDS(g).city.palm(212,508,.72,0)}
{const g=tc.getContext("2d");for(let y=0;y<512;y++){const a=g.getImageData(0,y,512,1).data;let n=0;for(let x=3;x<2048;x+=4)n+=a[x]>20;if(n>26)break;g.clearRect(0,y,512,1)}}
const tx=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tx);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,tc);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
// ---------- the game itself
const MY=["#ff3f8f","#ffc21f","#19c3e6","#8b5bff","#ff5a2a","#2fd08a"].map(hex),PZ=14.6;const PRE=/[?&]preview=/.test(location.search);let fr=0,id=0,last=0,dead=false,was={},t=0,D=0,v=30,px=6.8,pvx=0,yaw=0,boost=0,hit=0,turn=0,shake=0;
const pal=["#ffd23f","#ffffff","#25c5d9","#ff7a3c","#8f6bff","#2fbf71","#e8425a"].map(hex),traf=[];
// same-way traffic on the right, oncoming traffic on the left
[[9.45,17,0,60],[9.45,17,0,190],[4.05,20,0,40],[4.05,20,0,150],[-6.75,-13,1,50],[-6.75,-13,1,170],[-4.05,-17,1,90],[-4.05,-17,1,210]].forEach(([x,v,on,z],i)=>traf.push({x,v,on,z,c:pal[i%7]}));
const cops=[{x:9.5,z:17,o:0},{x:-9.7,z:18.8,o:2},{x:-9.6,z:29,o:4}].map(c=>({...c,ox:c.x,oz:c.z}));
const mm=document.createElement("canvas");mm.width=300;mm.height=212;mm.style.cssText="position:absolute;left:14px;top:698px;width:150px;height:106px;border-radius:9px;box-shadow:0 0 0 3px #0b0b16e0";const mg=mm.getContext("2d");
const kap=s=>.00052*Math.sin(s/210)+.00034*Math.sin(s/83+2),hill=s=>.00006*Math.sin(s/160+1);
const SC=['POLICE CHASE','STREET RACE','STORM CHASE'],RC=['#19e0ff','#b6ff2e','#ff8a1f'].map(hex);let sc=0,GR=0;const film=()=>place(D)[0]<5&&(sc===0||look==="chase");
const step=dt=>{t+=dt;sc=SUN?1:part_(D)%3;GR+=((film()?1:0)-GR)*Math.min(1,dt*1.5);const SP=({11:.38,12:.6,13:1.2,14:.4})[place(D)[0]]||1;const race=sc===1?1:0;if(!was.hidden){boost=Math.max(0,boost-dt/5);hit=Math.max(0,hit-dt/3)}const b=Math.min(1,boost*4);v+=((30+26*b-9*Math.min(1,hit*3))*SP-v)*Math.min(1,dt*1.6);D+=v*dt;
 const want=7.05+.7*b+.35*Math.sin(t*.62)+.2*Math.sin(t*1.47)+(hit?.5*Math.sin(t*9)*hit:0),a=(want-px)*9-pvx*5;pvx+=a*dt;px+=pvx*dt;yaw+=((pvx*.16+kap(D)*140)-yaw)*Math.min(1,dt*6);turn=60*Math.sin(D/210);
 for(const c of traf){c.z+=(c.v*SP-v)*dt;if(c.z<1.5){c.z+=250;c.c=pal[Math.floor(rnd(t+3)*7)]}}
 // the police car beside you drops back when there is traffic in its lane, then comes at you again
 cops.forEach((c,i)=>{const r=t*.5+c.o,busy=!i&&traf.some(q=>q.x===9.45&&q.z>-6&&q.z<46),lunge=i?0:Math.max(0,Math.sin(r*2.2))**6;c.px=c.x;c.x=c.ox+Math.sin(r*1.3)*.5-lunge*.4-(hit>0&&!i?.2:0);if(c.r===undefined)c.r=race;if(c.r!==race&&c.z<4.5)c.r=race;const wz=busy||c.r!==race?-4:c.oz+Math.sin(r*.7)*2.4-b*12;c.z+=cl((wz-c.z)*1.4,-17,9)*dt;c.yaw=cl((c.x-c.px)/Math.max(dt,.001)*.07,-.25,.25)})};
const mine=()=>film()?[.16,.17,.2]:MY[part_(D)%MY.length];
let D0=-1e9,n=0,p=0,sg=[],slide=0;
const SEA={top:"#0a4f7c",mid:"#0f7ba6",low:"#36b3c8",fog:"#1c86aa",sand:"#d8c48c",amb:"#5aa6c4",sun:"#a6e2ea",suncol:"#d8fbff"};
const draw=()=>{clock(t);if(place(D)[0]===14){for(const k in SEA)C[k]=hex(SEA[k]);T.night=.25;T.sunp=[130,60,26]}const fresh=D-D0>8||D<D0;if(fresh)D0=D;slide=D-D0;const z6=place(D),air=flyk(z6[0]),up=air?cl(Math.min(z6[1],1800-z6[1])/220,0,1):0,lift=11*up*up*(3-2*up);const z0=place(D),ZN=[z0[0],z0[1],place(D+z0[1]+1)[0]];const I=info()||{},nc=Math.min(3,1+Math.floor((I.wickets||0)/3)),b=Math.min(1,boost*4),sh=(.5+b*1.4+hit*5),cam=[620+Math.sin(t*23)*sh*.5,215+Math.sin(t*31)*sh*.6,1100-110*b,5.85+lift],bend=[kap(D),hill(D),0,0],roll=-kap(D)*9;
 const cars=[{x:px,z:PZ,yaw,c:mine(),me:1},...traf.map(c=>({x:c.x,z:c.z,yaw:0,c:c.c,on:c.on})),...cops.slice(0,nc).map(c=>({x:c.x,z:c.z,yaw:c.yaw,c:c.r?RC[cops.indexOf(c)]:[.93,.95,1],cop:c.r?0:1,o:c.o}))].filter(c=>c.z>5.6).sort((a,b)=>a.z-b.z);
 const use=P=>{gl.useProgram(P.p);const u=P.u;for(const[k,q]of[["cam",cam],["bend",bend]])u[k]&&gl.uniform4fv(u[k],q);u.roll&&gl.uniform1f(u.roll,roll);u.slide&&gl.uniform1f(u.slide,slide);u.grade&&gl.uniform1f(u.grade,GR);for(const k in C)u[k]&&gl.uniform3fv(u[k],C[k]);u.night&&gl.uniform1f(u.night,T.night);u.time&&gl.uniform1f(u.time,t%600);u.dist&&gl.uniform1f(u.dist,D%7200);u.edge&&(gl.uniform1f(u.edge,ZN[1]),gl.uniform1f(u.zA,ZN[0]),gl.uniform1f(u.zB,ZN[2]));return u};
 gl.viewport(0,0,cv.width,cv.height);gl.clear(gl.DEPTH_BUFFER_BIT);gl.disable(gl.BLEND);gl.disable(gl.DEPTH_TEST);
 let u=use(pSky);gl.uniform3fv(u.sunp,T.sunp);gl.uniform1f(u.yh,cam[1]+6);gl.uniform1f(u.turn,turn);gl.bindVertexArray(vSky);gl.drawArrays(gl.TRIANGLES,0,3);
 gl.enable(gl.DEPTH_TEST);u=use(pG);const A=new Float32Array(48),F=new Float32Array(48);cars.slice(0,12).forEach((c,i)=>{A.set([c.x,c.z,c.yaw,air&&(c.me||!c.on&&c.o!==undefined)?0:place(D+c.z)[0]===13&&c.on?0:place(D+c.z)[0]>10?.6:1],i*4);const wild=place(D+c.z)[0]>10;F.set([wild?0:c.on?-1:1,c.cop&&!wild?1:0,c.o||0,c.me?b:0],i*4)});gl.uniform4fv(u.cars,A);gl.uniform4fv(u.cinf,F);gl.bindVertexArray(vG);gl.drawArrays(gl.TRIANGLES,0,gv.length/2);
 // street furniture, laid out from the distance driven, so it never repeats visibly
 const glow=sg.map(g=>g);if(fresh){n=0;sg=glow;glow.length=0;const put=(x,y,s,w,h,d,k,c,sd)=>{const z=s-D0;if(n<BN&&z+d/2>2&&z<390)bd.set([x,y+h/2,z,0,w,h,d,k,c[0],c[1],c[2],sd],n++*12)};
 const NE=["#ff4fa8","#3fe6ff","#ffd84a","#9b6bff"].map(hex),AW=["#ff6f9c","#ffffff","#5fe0d0"].map(hex),BOX=["#e2483d","#2f7fd0","#f2a12e","#2fa36b","#8a5fd0","#e9e4da"].map(hex),day=c=>c.map((x,j)=>x*Math.min(1,C.amb[j]*.5+C.sun[j]*.8));
 for(let i=Math.floor(D/20)-1;i<D/20+19;i++){const s=i*20+24,q=rnd(i),m=((s%120)+120)%120,k0=place(s)[0],k=k0===6?1:k0,far=place(s-11)[0]!==k0||place(s+11)[0]!==k0;if(far||k===2||k>3)continue;
  if(k===3){for(const e of[-1,1])for(let h=0;h<1+Math.floor(rnd(i*3+e)*3.4);h++)if(m>18&&m<116){put(e*(19.5+rnd(i+e)*3),h*2.7,s,5,2.6,12.4,0,BOX[Math.floor(rnd(i*7+h*3+e)*6)],0);if(rnd(i+h+e*5)<.6)put(e*28,h*2.7,s,5,2.6,12.4,0,BOX[Math.floor(rnd(i*5+h+e)*6)],0)}
   if(i%5===0){const c=day(hex("#ff8a2a"));for(const dz of[-7,7]){put(-33,0,s+dz,1.3,34,1.3,0,c,0);put(-45,0,s+dz,1.3,34,1.3,0,c,0)}put(-39,32,s,14,1.6,16,0,c,0);put(-44,36,s,56,1.8,2,0,c,0);put(-36,38,s,1.2,12,1.2,0,c,0);glow.push([-36,51,s-D0,2.4,1,.1,.1,.4+.5*T.night])}continue}
  const V=place(s)[2];if(k===0&&V){if(m>13&&m<121){const c=day(hex(["#ffd3de","#c9f2e6","#ffe9c2","#dfd6ff","#fff6cf","#cdeeff"][Math.floor(q*6)])),w=day([1,1,1]),o=day(hex(["#ff8f7a","#5fb8c9","#f2a65a"][Math.floor(rnd(i+3)*3)]));
   put(24,0,s,9,4.6+q*2,9,0,c,0);for(let j=0;j<3;j++)put(24,4.6+q*2+j*1,s,10-j*3,1,10-j*1.6,0,o,0);put(19.4,0,s,.2,2.4,1.3,0,day(hex("#4f8fb0")),0);for(const d of[-2.8,2.8]){put(19.4,1.7,s+d,.2,1.5,1.5,0,w,0);put(19.3,1.9,s+d,.2,1.1,1.1,0,day(hex("#6cc0da")),0)}}continue}
  if(m<=13||m>=121)continue;
  for(const e of k===1?[1,-1]:[1]){const j=e>0?i:i+500,c=T.b[Math.floor(rnd(j)*6)],h=(k===1?16+rnd(j+.5)*30:9+rnd(j+.5)*(13+T.night*6)),x=k===1?23.5:26.5,nc=NE[j&3];
   put(e*x,0,s,13,h,17.5,1,c,j%97);put(e*(x+2.5),h,s,8,3+rnd(j+7)*5,10,1,c,j%89);put(e*(x-7.3),3.8+rnd(j)*2,s-5,.35,4.6,1.3,3,nc,j%13);if(T.night>.3)glow.push([e*(x-7.5),6.4,s-5-D0,4.2,...nc,.32*T.night]);put(e*(x-7.6),3.1,s,2.4,.25,14,0,AW[((j%3)+3)%3],1);
   if(k===1&&j%3===0){put(e*(x-7),11,s,.4,6.5,9,3,NE[(j>>2)&3],j%11);put(e*(x-7.25),12,s,.1,1.1,6.5,2,[1,1,1],0);put(e*(x-7.25),14.2,s,.1,1.9,4.4,2,[.1,.06,.22],0)}}}
 // skyline in the distance
 for(let i=Math.floor(D/46);i<D/46+9;i++){const s=i*46+30,k_=place(s)[0],k=wat(k_)?5:k_,h=34+rnd(i*3)*58,c=T.b[(((i*5)%6)+6)%6].map(x=>x*.75);if(k===0&&place(s)[2]){const g=day(hex(["#8fd08a","#a6dc94","#7cc596"][((i%3)+3)%3]));put(70+rnd(i)*30,0,s,60,h*.22,46,0,g,0);put(76+rnd(i)*30,h*.22,s,38,h*.12,30,0,g.map(v=>v*1.06),0);continue}if(k===4)continue;if(k===7||k===8||k>10){for(const e of[-1,1]){const x=e*(60+rnd(i+e)*50),H=h*.5,C1=day(hex(k===14?"#1d5b80":k>10?"#2c6b4a":k===7?"#c8643c":"#8fa3c4")),C2=day(hex(k===14?"#2b7fa3":k>10?"#3f8a58":k===7?"#e08a54":"#f4f8ff"));put(x,0,s,38,H*.6,30,0,C1,0);put(x,H*.6,s,26,H*.4,20,0,C2,0);put(x,H,s,14,H*.3,11,0,C2,0)}continue}put((k===2?150:62)+rnd(i)*40,0,s,22,h,24,1,c,i%83);if(k===1)put(-62-rnd(i+9)*40,0,s,22,h*.9,24,1,c,i%79);if(k===5){put(-90-rnd(i)*40,0,s,22,h*.7,24,1,c,i%71);for(const e of[-1,1]){put(e*28,0,s,22,.5,15,0,C.sand,0);put(e*11.6,0,s-12,.7,1.5,.7,0,[.95,.2,.2],0)}}if(k===2)put(-170-rnd(i)*50,0,s,24,h*.6,24,1,c,i%71)}
 for(let i=Math.floor(D/30);i<D/30+9;i++){const s=i*30+30,k=place(s)[0];if(k<4)for(const e of[-1,1]){const x=e*12.1,g=[.16,.16,.26];put(x,0,s,.2,7.6,.2,0,g,0);put(x-e*1.2,7.5,s,2.6,.16,.2,0,g,0);put(x-e*2.3,7.36,s,.8,.14,.34,2,[1,.9,.68],0);if(T.night>.3)glow.push([x-e*2.3,7.3,s-D0,2.1,1,.8,.5,.5*T.night])}}
 // desert cactus, snowy pines
 for(let i=Math.floor(D/13);i<D/13+18;i++){const s=i*13+9,k=place(s)[0];if(k!==7&&k!==8)continue;for(const e of[-1,1]){const x=e*(13.5+rnd(i*3+e)*12);if(k===7){const c=day(hex("#2f8f5a")),h=2.6+rnd(i+e)*2.4;put(x,0,s,.6,h,.6,0,c,0);put(x+.8,h*.45,s,1.2,.45,.45,0,c,0);put(x+1.2,h*.45,s,.45,h*.4,.45,0,c,0);if(rnd(i+e*7)<.3)put(x+e*4,0,s+4,3,1.6,2.6,0,day(hex("#b0583a")),0)}else{const c=day(hex("#23694f")),w=day(hex("#f4f8ff"));put(x,0,s,.5,1.4,.5,0,day(hex("#5a3d2c")),0);for(let j=0;j<4;j++){const q=4.2-j*1.05;put(x,1.2+j*1.5,s,q,1.2,q,0,c,0);put(x,2.4+j*1.5,s,q*.82,.28,q*.82,0,w,0)}}}}
 // the woods
 for(let i=Math.floor(D/8);i<D/8+22;i++){const s=i*8+9;if(place(s)[0]!==11&&place(s)[0]!==12)continue;for(const e of[-1,1]){const a=rnd(i*3+e),x=e*(13+a*11),h=7+rnd(i+e*5)*6,c=day(hex(["#2f7d46","#3d9150","#24683f","#5a9a3c"][Math.floor(a*4)])),w=day(hex("#6b4a33"));
  put(x,0,s,1,h,1,0,w,0);put(x,h*.62,s,6.2,2.6,5.6,0,c,0);put(x+.4,h*.62+2.6,s+.3,4.6,2.2,4.2,0,c.map(v=>v*1.12),0);put(x-.3,h*.62+4.8,s,2.6,1.5,2.4,0,c.map(v=>v*1.22),0);
  if(a<.45)put(e*(11.6+a*2),0,s+3,1.5,.8,1.3,0,c,0);else if(a>.8){put(e*11.8,0,s+3,.22,.6,.22,0,[.95,.92,.85],0);put(e*11.8,.6,s+3,.8,.35,.8,0,[.9,.18,.2],0)}
  glow.push([e*(10.5+a*6),1+rnd(i*9+e)*3.5,s-D0,.34,.85,1,.4,.45+.5*T.night])}}
 // race track: tyre walls, flags, stands full of people, arches. Sea bed: coral, seaweed, rocks and treasure
 for(let i=Math.floor(D/9);i<D/9+24;i++){const s=i*9+9,k=place(s)[0];if(k!==13&&k!==14)continue;for(const e of[-1,1]){const a=rnd(i*3+e),b=rnd(i*5+e*2);
  if(k===13){put(e*13,0,s,1,1,4.4,0,i&1?[.92,.92,.92]:day(hex("#d8232f")),0);for(let j=0;j<4;j++){put(e*(19+j*2.4),0,s,2.4,2.2+j*1.5,9,0,day(hex("#8c96ad")),0);for(let h=0;h<5;h++)put(e*(19+j*2.4),2.2+j*1.5,s-3.6+h*1.8,.8,1,.7,0,day(BOX[Math.floor(rnd(i*7+j*5+h*3+e)*6)]),0)}if(i%4===0){put(e*14.5,0,s,.2,7,.2,0,[.9,.9,.9],0);put(e*15.6,5.2,s,2.2,1.6,.1,2,NE[i>>2&3],0)}}
  else{const c=day(hex(["#ff6f91","#ff9a3d","#b06bff","#ffd84a","#ff4f6d"][Math.floor(a*5)])),x=e*(10.5+b*14);if(a<.6){put(x,0,s,.7,1.6+b*1.6,.7,0,c,0);put(x+.8,.6,s,.9,.5,.5,0,c,0);put(x+1.1,.6,s,.45,1.5,.45,0,c,0);put(x-.7,1,s+.2,.45,1.3+b,.45,0,c,0)}else if(a<.85)for(let j=0;j<3;j++)put(x+j*.8,0,s+j*.6,.3,3+b*5+j,.3,0,day(hex("#2fa56b")),0);else put(x,0,s,3+b*3,1.6+b*2,3,0,day(hex("#4a7a94")),0);
   if(((i%5)+5)%5===0){const X=e*(e>0?10.2:9.8);put(X,0,s+4,2.1,1,1.4,0,[.46,.27,.13],0);put(X,1,s+4,1.8,.35,1.1,2,[1,.8,.2],0);put(X,.45,s+3.25,.35,.45,.1,2,[1,.85,.3],0);put(X,1.35,s+4.6,2.1,.9,.25,0,[.5,.3,.15],0);glow.push([X,1.5,s+4-D0,2.8,1,.75,.2,.6])}}}
  if(k===13&&i%24===0){for(const e of[-1,1])put(e*12,0,s,.7,9,.7,0,[.2,.2,.28],0);put(0,8.4,s,25,2.2,.8,2,NE[(i/24)&3],0)}}
 // sailing boats, flowers by the road and hot-air balloons
 if(SUN){for(let i=Math.floor(D/34);i<D/34+10;i++){const s=i*34+20,[k,,V]=place(s);if(k!==0&&k!==2)continue;const x=-50-rnd(i)*34,c=hex(["#ff6f91","#ffffff","#ffd23f","#5fd0e0"][((i%4)+4)%4]);put(x,0,s,2.4,1.1,6.5,0,[.97,.97,.97],0);put(x,1.1,s,.2,9,.2,0,[.8,.7,.55],0);for(let j=0;j<5;j++)put(x,1.8+j*1.35,s-1.9+j*.3,.2,1.35,3.6-j*.65,0,c,0),put(x+1.5-j*.2,1.8+j*1.35,s,2.8-j*.5,1.35,.15,0,c,0);
   if(V&&i%3===0){const X=-34-rnd(i+4)*30,y=24+rnd(i+8)*12,b=hex(["#ff7f9f","#ffb84f","#7fa8ff"][Math.floor(rnd(i+2)*3)]);put(X,y,s,1.6,1.4,1.6,0,[.6,.42,.25],0);[[3,3],[6,2],[8,3.4],[6.4,1.8],[3.4,1]].reduce((h,[w,t],j)=>{put(X,h,s,w,t,w,0,j&1?[1,1,1]:b,0);return h+t},y+3)}}
  for(let i=Math.floor(D/4);i<D/4+30;i++){const s=i*4+6,[k,,V]=place(s);if(k!==0||!V)continue;const m=((s%120)+120)%120;if(m<16)continue;for(const x of[14.6,15.5,-14.2]){put(x,0,s,.7,.45,2.6,0,day(hex("#5fb56a")),0);put(x+rnd(i+x)*.3,.45,s+rnd(i*3+x)-.5,.55,.45,.55,0,hex(["#ff6fa5","#ffd84a","#c48bff","#ffffff","#ff8f5a"][Math.floor(rnd(i*5+x)*5)]),0)}}}
 // beach umbrellas and lifeguard huts
 for(let i=Math.floor(D/24);i<D/24+9;i++){const s=i*24+12;if(place(s)[0]!==0)continue;if(rnd(i*7)<.5){const x=-19-rnd(i)*9,c=hex(["#ff5c7a","#18b5c9","#ffd23f","#ffffff"][i&3]);put(x,0,s,.14,2.6,.14,0,[.9,.9,.9],0);put(x,2.4,s,3.2,.22,3.2,0,c,0);put(x,2.62,s,1.7,.2,1.7,0,[1,1,1],0)}if(i%9===0){put(-25,1.4,s,3.6,2.4,3.6,0,hex("#ff7fa8"),0);put(-25,3.8,s,4.4,.35,4.4,0,hex("#5fe0d0"),0);put(-25,0,s,2.8,1.4,2.8,0,[.95,.95,.95],0)}}
 // bridge: railings, towers and the hanging cables
 for(let i=Math.floor(D/10)-1;i<D/10+30;i++){const s=i*10+5,k=place(s)[0];if(k===2){const u=(((s%200)+200)%200)/100-1,y=7+27*u*u,c=day(hex("#ff5a3c"));for(const e of[-1,1]){put(e*13,.9,s,.2,.2,10,0,c,0);put(e*13,0,s,.2,1,.2,0,c,0);put(e*13,0,s,.14,y,.14,0,c,0);for(let j=0;j<5;j++){const a=u+(j-2.5)*.02,b=a+.02,A=7+27*a*a,B=7+27*b*b;put(e*13,Math.min(A,B)-.3,s+(j-2)*2,.45,Math.abs(A-B)+.5,2,0,c,0)}}
   if(((i%20)+20)%20===0&&place(s+8)[0]===2){for(const e of[-1,1]){put(e*13.6,0,s,2,38,2.4,0,c,0);glow.push([e*13.6,39,s-D0,2.6,1,.1,.1,.4+.5*T.night])}put(0,30,s,27,2.2,1.6,0,c,0);put(0,20,s,27,1.6,1.6,0,c,0)}}
  else if(k===4){const g=C.walk.map(x=>x*.55),y=[1,.62,.25];for(const e of[-1,1]){put(e*36,0,s,47,13,10,0,hex("#3f7a52").map((x,j)=>x*(.35+.65*C.sun[j])),0);put(e*12.4,0,s,.4,9,10,0,g,0);put(e*12.1,4.6,s,.12,.3,6,2,y,0);put(e*12.1,1.2,s,.1,.5,10,2,[.75,.2,.35],0)}put(0,8.6,s,25,4.4,10,0,g,0);if(i%2)put(0,8.4,s,5,.2,3,2,[1,.85,.6],0)}}}
 gl.bindBuffer(gl.ARRAY_BUFFER,bB);if(fresh)gl.bufferSubData(gl.ARRAY_BUFFER,0,bd,0,n*12);use(pB);gl.bindVertexArray(vB);gl.drawArraysInstanced(gl.TRIANGLES,0,36,n);
 u=use(pC);gl.bindVertexArray(vC); const live=[],push=g=>{g[2]+=slide;live.push(g)};for(const c of cars){const i=c.me,wet=wat(place(D+c.z)[0]),KM=c.me?z6[0]:0,fly=air&&(c.me||!c.on&&c.o!==undefined);gl.uniform4f(u.car,c.x,c.z,c.yaw,c.on?-1:1);gl.uniform4f(u.tilt,i?pvx*.02:0,i?-b*.012:0,Math.sin(t*17+c.x)*.008,0);gl.uniform3fv(u.paint,c.c);gl.uniform4f(u.opt,c.cop?1:0,i&&hit>0?1:.2,c.o||0,0);
  const kz=place(D+c.z)[0];if(kz>10){if(kz===13&&c.on)continue;const M=({11:[RUN,BEAR,DEER],12:[HORSE,HORSE,DEER],13:[BIKE,BIKE,BIKE],14:[DIVER,SHARK,FISH]})[kz][c.me?0:c.o!==undefined?1:2];if(kz===13)gl.uniform4f(u.tilt,(c.me?pvx:Math.sin(t*1.7+c.z))*-.12,0,0,0);else if(kz===14)gl.uniform4f(u.tilt,Math.sin(t+c.x)*.08,Math.sin(t*1.5+c.x)*.06,0,.4+.35*Math.sin(t*1.5+c.x));else gl.uniform4f(u.tilt,0,Math.sin(t*11+c.x)*.03,0,Math.abs(Math.sin(t*11+c.x))*.12);gl.uniform3fv(u.paint,kz===13?(c.o!==undefined?RC[c.o>>1]:c.c):kz===14?(c.me?[1,.42,.14]:c.o!==undefined?[.4,.5,.6]:c.c):c.me&&kz===11?[.2,.36,.8]:M===BEAR?[.36,.22,.14]:M===DEER?[.78,.5,.26]:c.me?[.95,.93,.88]:[.5,.3,.18]);gl.uniform4f(u.opt,0,0,0,0);gl.drawElements(gl.TRIANGLES,M[0],gl.UNSIGNED_SHORT,M[1]);continue}
  if(fly){gl.uniform4f(u.tilt,pvx*.05+Math.sin(t*1.3+c.x)*.04,-.05,0,lift+Math.sin(t*1.7+c.x)*.2);gl.drawElements(gl.TRIANGLES,KM===10?PLANE[0]:nBk-nHe,gl.UNSIGNED_SHORT,KM===10?PLANE[1]:nHe*2);const f=(t*2.3+(c.o||0))%1>=.5;push([c.x,lift+.1,c.z,c.cop?2.4:1,...(f?[.15,.35,1]:[1,.08,.2]),c.cop?.9:.5]);continue}if(wet){gl.uniform4f(u.tilt,Math.sin(t*2.1+c.x)*.04,Math.sin(t*2.7+c.x)*.035,-.1,0);gl.drawElements(gl.TRIANGLES,KM===9?SKI[0]:nHe-nWh,gl.UNSIGNED_SHORT,KM===9?SKI[1]:nWh*2);if(c.cop)gl.drawElements(gl.TRIANGLES,nBar-nCab,gl.UNSIGNED_SHORT,nCab*2)}else if(KM===7)gl.drawElements(gl.TRIANGLES,BIKE[0],gl.UNSIGNED_SHORT,BIKE[1]);else{gl.drawElements(gl.TRIANGLES,c.cop?nBar:nCab,gl.UNSIGNED_SHORT,0);gl.drawElements(gl.TRIANGLES,nWh-nBar,gl.UNSIGNED_SHORT,nBar*2)}
  if(c.cop){const f=(t*2.3+c.o)%1>=.5;push([c.x+(f?.35:-.35),1.5,c.z-.3,2.6,...(f?[.15,.35,1]:[1,.08,.2]),.95])}
  if(c.on)for(const e of[-.6,.6])push([c.x+e,.65,c.z-2.4,.9+T.night*.5,1,.93,.75,.4+.5*T.night]);else if(!c.on)for(const e of[-.6,.6])push([c.x+e,.75,c.z-2.35,.6,1,.1,.18,.25+.4*T.night]);
  if(i&&b>0)for(const e of[-.5,.5])for(let k=0;k<3;k++)push([c.x+e,.42,c.z-2.5-k*.4,(.62-k*.13)*(1+.25*Math.sin(t*60+k+e)),...(k?[.25,.6,1]:[1,.85,.6]),b])}
 if(z6[0]===14)for(let j=0;j<26;j++){const q=(t*.35+rnd(j))%1;push([j<9?px+Math.sin(t*3+j)*.25:(rnd(j+5)-.5)*30,j<9?2.6+q*5:q*9,j<9?PZ+1-q:9+rnd(j+9)*22,.1+rnd(j)*.16,.7,.95,1,.8*(1-q)])}
 // palms, far to near
 p=0; for(let i=Math.ceil(D/15)+15;i>D/15-1;i--){for(const e of[-1,1]){const s=i*15+(e>0?7:0)+6,z=s-D,k0=place(s)[0],k=wat(k0)?5:k0;if((k===0||k===1&&i%3===0||k===5&&(i%3+3)%3===0)&&z>4&&z<240&&p<PN)pd.set([e*(k===5?24+rnd(i)*8:13.1),0,z+slide,4.6+rnd(i+e)*1.1,(i+e)&2?1:-1,0,0,2],p++*8)}}
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);u=use(pP);gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);gl.disable(gl.BLEND);gl.uniform1f(u.kind,0);gl.bindTexture(gl.TEXTURE_2D,tx);gl.bindBuffer(gl.ARRAY_BUFFER,bP);gl.bufferSubData(gl.ARRAY_BUFFER,0,pd,0,p*8);gl.bindVertexArray(vP);gl.drawArraysInstanced(gl.TRIANGLES,0,6,p);gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);p=0;for(const g of sg.concat(live))if(g[2]-slide>3.4&&p<PN)pd.set(g,p++*8);gl.bufferSubData(gl.ARRAY_BUFFER,0,pd,0,p*8);gl.uniform1f(u.kind,1);gl.bindVertexArray(vL);gl.drawArraysInstanced(gl.TRIANGLES,0,6,p);gl.depthMask(true);gl.disable(gl.BLEND);
 map(cars);hud()};
// the little map, bottom left like the game
let mk=0;const map=cars=>{if(mk++%4)return;const g=mg,S=1.5,X=150,Y=150;g.fillStyle=place(D)[0]===14?"#1f6f9c":place(D)[0]>10?"#2f6b45":T.night>.6?"#1b2136":"#39405c";g.fillRect(0,0,300,212);const cx=z=>kap(D)*z*z*1.1,P=(x,z)=>[X+(x+cx(z))*S,Y-z*S],strip=(a,b,c)=>{g.fillStyle=c;g.beginPath();for(let z=-50;z<=110;z+=8)g.lineTo(...P(a,z));for(let z=110;z>=-50;z-=8)g.lineTo(...P(b,z));g.fill()};
 const K=place(D)[0];if(K===2||wat(K)){strip(-300,300,"#2f74b8")}else if(K!==1&&K!==4&&K<5){strip(-300,K===3?-46:-34,"#2f74b8");if(!K)strip(-34,-13,"#b9a878")}if(K!==2&&K<4){g.strokeStyle="#aab3cc";g.lineWidth=13;for(let i=Math.floor(D/120)-1;i<D/120+2;i++){const z=i*120+7-D;g.beginPath();g.moveTo(...P(8,z));g.lineTo(...P(300,z));g.stroke()}for(const x of[58]){strip(x-5,x+5,"#8891ad")}}strip(-11,11,"#d4daea");
 g.strokeStyle="#c04bff";g.lineWidth=8;g.beginPath();for(let z=0;z<=110;z+=8)g.lineTo(...P(5,z));g.stroke();
 for(const c of cars)if(c.cop){const f=(t*2.3+c.o)%1>=.5;g.fillStyle=f?"#2f6bff":"#ff2f4f";g.strokeStyle="#fff";g.lineWidth=2.5;g.beginPath();g.arc(...P(c.x*2,(c.z-PZ)*2.2-14),8,0,7);g.fill();g.stroke()}
 g.fillStyle="#fff";g.strokeStyle="#0b0b16";g.lineWidth=4;g.beginPath();[[0,-15],[11,12],[0,6],[-11,12]].forEach(([a,b])=>g.lineTo(X+px*S+a,Y+b));g.closePath();g.stroke();g.fill();
 g.fillStyle="#0b0b16";g.fillRect(0,194,300,18);g.fillStyle="#57c46a";g.fillRect(5,199,142*(1-((info()||{}).wickets||0)/10),8);g.fillStyle="#4aa8ff";g.fillRect(153,199,142*(.35+.65*Math.min(1,v/56)),8)};
const rain=document.createElement("div"),fade=document.createElement("div"),tag=document.createElement("div");
{const k=document.createElement("canvas");k.width=k.height=256;const g=k.getContext("2d");g.strokeStyle="#dfeaff70";g.lineWidth=1.6;g.beginPath();for(let i=0;i<46;i++){const x=rnd(i)*250,y=rnd(i+90)*214;g.moveTo(x+7,y);g.lineTo(x,y+30)}g.stroke();rain.style.cssText="position:absolute;inset:0;overflow:hidden;background:#0a153066;opacity:0;transition:opacity 4s";const q=document.createElement("div");q.style.cssText=`position:absolute;left:0;right:-80px;top:-512px;bottom:0;background:url(${k.toDataURL()})`;q.animate([{transform:"translate3d(0,0,0)"},{transform:"translate3d(-60px,512px,0)"}],{duration:620,iterations:Infinity});rain.append(q)}
fade.style.cssText="position:absolute;inset:0;background:#05030c;opacity:0";tag.style.cssText="position:absolute;left:15px;top:671px;font:400 21px 'Bebas Neue',sans-serif;letter-spacing:.04em;color:#fff;text-shadow:0 0 5px #000,2px 2px 0 #000";
let hudT="",fo=0;const hud=()=>{const z=place(D),k=z[0],x=({13:"BIKE RACE",14:"TREASURE HUNT",11:"FOREST RUN",12:"HORSE RIDE",5:"BOAT CHASE",6:"HELICOPTER",7:"DESERT BIKE",8:"SNOW ESCAPE",9:"JET SKI",10:"PLANE"})[k]||(SUN?(k===2?"SEA BRIDGE":["BEACH DRIVE","FLOWER COAST","SUNNY BAY"][z[2]]):SC[sc]);if(x!==hudT)tag.textContent=hudT=x;const w=sc===2&&k<4?"1":"0";if(rain.style.opacity!==w)rain.style.opacity=w;const e=k>4||place(D+z[1]+1)[0]>4?z[1]:1e9,back=place(D-30),f=Math.max(cl(1-(e-4)/30,0,1),back[0]!==k&&(k>4||back[0]>4)?cl(back[1]/30,0,1):0),v=Math.round(f*50)/50;if(v!==fo)fade.style.opacity=fo=v};
const sh=document.createElement("div");sh.style.cssText=`position:absolute;left:0;right:0;top:0;height:120px;background:linear-gradient(${look==="beach"?"#06304ad8":"#140828d8"},${look==="beach"?"#06304a90":"#14082890"} 55%,transparent)`;
cv.addEventListener("webglcontextlost",()=>{if(dead)return;dead=true;cancelAnimationFrame(id);par.replaceChildren();lost&&lost()});const ink=document.createElement("style");ink.textContent=".lk.lk.lk #brkinn,.lk.lk.lk #brkinn *{color:#fff!important}";par.append(cv,rain,fade,sh,mm,tag,ink);was=info()||{};for(let i=0;i<120;i++)step(1/60);
// Starting soon and Break: the same drive, full screen behind the words
const big=["soon","brk"].map(i=>document.getElementById(i)).filter(Boolean),home=()=>{const e=big.find(e=>getComputedStyle(e).display!=="none"&&getComputedStyle(e).visibility!=="hidden"&&+getComputedStyle(e).opacity>.05),to=e||par;if(cv.parentNode!==to&&!dead){to.prepend(cv);cv.style.cssText=`position:absolute;inset:0;width:100%;height:100%;object-fit:cover;${e?"z-index:-1;filter:brightness(.5)":""}`;big.forEach(x=>x.style.isolation=x===e?"isolate":"")}};const hm=setInterval(home,1000);
const run=n=>{if(dead)return;id=requestAnimationFrame(run);const I=info()||{};if(I.runs-was.runs>=4&&I.runs-was.runs<8)boost=1;if(I.wickets===was.wickets+1)hit=1;was=I;const dt=Math.min(.05,(n-last)/1000||.016);last=n;step(dt);if(!I.hidden&&(!PRE||!(fr++%5)))draw()};draw();id=requestAnimationFrame(run);
return{stop(){clearInterval(hm);big.forEach(x=>x.style.isolation="");cv.remove();dead=true;cancelAnimationFrame(id);gl.getExtension("WEBGL_lose_context")?.loseContext()},pause(){dead=true;cancelAnimationFrame(id)},step(dt){step(dt);draw();gl.finish()},jump(d,h){D=d;if(h!=null)t=h},event(k){if(k==="boost")boost=1;else hit=1}}};
