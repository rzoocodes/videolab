// "Playing" background: a small driving game that plays itself behind the stadium (GTA styles). One WebGL canvas, nothing else on the page is touched.
// window.PLAY(parent, look, info) -> {stop, step, event}. info() gives {wickets, hidden}. Returns null when the computer can't draw it.
window.PLAY=(par,look,info,lost)=>{
const W=1240,H=818,cv=document.createElement("canvas");cv.width=W;cv.height=H;cv.style.cssText="position:absolute;inset:0;width:100%;height:100%";
const gl=cv.getContext("webgl2",{antialias:true,alpha:false,powerPreference:"high-performance"});if(!gl)return null;
const hex=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255),rnd=i=>{const x=Math.sin(i*127.1+311.7)*43758.5453;return x-Math.floor(x)},mix=(a,b,t)=>a+(b-a)*t,cl=(v,a,b)=>Math.min(b,Math.max(a,v));
const TT={gta:{top:"#2a1060",mid:"#d8407f",low:"#ffab62",fog:"#f08a72",road:"#3b2a55",line:"#ffe9c9",walk:"#c98a94",sand:"#e59a78",sea:"#7a3f96",foam:"#ffd2b0",amb:"#8a5fa8",sun:"#ffc48a",night:.55,sunp:[105,150,58],suncol:"#ffeaa0",car:"#ff3f8f",b:["#f07fa6","#7fd0c8","#f6b27a","#a98be0","#f3d58a","#e8718f"]},
 beach:{top:"#0d7fc0",mid:"#39bfdc",low:"#d6f5e6",fog:"#bfeee6",road:"#5a6686",line:"#ffffff",walk:"#e9d9c4",sand:"#ffe2a2",sea:"#17a9c4",foam:"#ffffff",amb:"#9fb9cf",sun:"#fff6dd",night:0,sunp:[120,120,34],suncol:"#fffbe0",car:"#ff3f6f",b:["#ffb3c7","#a8ecd6","#ffd9a0","#cdbcff","#fff0a8","#9fdcff"]},
 chase:{top:"#050a24",mid:"#1a2a72",low:"#6a3f96",fog:"#352a72",road:"#1b2038",line:"#cfd8ff",walk:"#3a4268",sand:"#1d2346",sea:"#0e1740",foam:"#5f7fd0",amb:"#3a4684",sun:"#7f8fd8",night:1,sunp:[112,140,24],suncol:"#eef2ff",car:"#ff3f9a",b:["#2a3470","#233062","#3a2d6e","#1f2a5c","#34306a","#283a78"]}};
// sunset, night, dawn, day, and round again; each style starts at its own time
const DAY=[TT.gta,TT.chase,{...TT.gta,top:"#24408c",mid:"#c77fc0",low:"#ffd3a0",fog:"#f0b3a8",sand:"#efb795",sea:"#5f7fb8",road:"#4b4468",amb:"#9a86b8",sun:"#ffd6b0",night:.25},TT.beach],START={gta:0,chase:1,cover:2,beach:3}[look]??0;
const KEYS=["top","mid","low","fog","road","line","walk","sand","sea","foam","amb","sun","suncol"],HX=DAY.map(d=>({...Object.fromEntries(KEYS.map(k=>[k,hex(d[k])])),b:d.b.map(hex)})),C={},T={night:0,sunp:[0,0,0],b:[],car:"#ff3f8f"};
const clock=t=>{const h=t/170,i=Math.floor(h),f=cl((h-i-.84)/.16,0,1),q=f*f*(3-2*f),a=(i+START)%4,b=(a+1)%4,A=DAY[a],B=DAY[b];for(const k of KEYS)C[k]=HX[a][k].map((x,j)=>mix(x,HX[b][k][j],q));T.b=HX[a].b.map((c,n)=>c.map((x,j)=>mix(x,HX[b].b[n][j],q)));T.night=mix(A.night,B.night,q);
 const S=f<.5?A.sunp:B.sunp,d=Math.abs(f-.5)*2;T.sunp=[S[0],mix(270,S[1],d*(2-d)),S[2]]};clock(0);
// the places on the way: 0 beach, 1 downtown, 2 bridge, 3 port, 4 tunnel. [place, length in metres]
const WAY=[[0,2000],[1,1700],[4,460],[2,1400],[3,1200],[4,460],[1,1300],[2,1100]],LAP=WAY.reduce((a,w)=>a+w[1],0);
const place=s=>{let m=((s%LAP)+LAP)%LAP;for(const[k,l]of WAY){if(m<l)return[k,l-m];m-=l}return[0,1]};
const VH=`#version 300 es
precision highp float;uniform vec4 cam;uniform vec4 bend;uniform float roll;
vec4 proj(vec3 p){float X=p.x+bend.x*p.z*p.z,Y=p.y+bend.y*p.z*p.z,f=cam.z;vec2 c=vec2(2.*f/1240.*X+(2.*cam.x/1240.-1.)*p.z,2.*f/818.*(Y-cam.w)+(1.-2.*cam.y/818.)*p.z);c+=vec2(-c.y*.66,c.x*1.5)*roll;return vec4(c,1.01005*p.z-3.015,p.z);}
`,FH=`#version 300 es
precision highp float;out vec4 o;uniform vec3 fog,amb,sun;uniform float night,time,dist;
float h1(float n){return fract(sin(n*127.1+311.7)*43758.5453);}float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
uniform float zA,zB,edge;vec3 haze(vec3 c,float z){return mix(c,fog,1.-exp(-pow(z/190.,1.7)));}
`;
const prog=(v,f)=>{const p=gl.createProgram();for(const[t,s]of[[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw Error("play: "+gl.getShaderInfoLog(x));gl.attachShader(p,x)}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error("play: "+gl.getProgramInfoLog(p));const u={},n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=gl.getActiveUniform(p,i).name.replace("[0]","");u[a]=gl.getUniformLocation(p,a)}return{p,u}};
// sky
const pSky=prog(`#version 300 es
in vec2 a;void main(){gl_Position=vec4(a,.9999,1.);}`,FH+`uniform vec3 top,mid,low,suncol;uniform vec3 sunp;uniform float yh,turn;
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+1.),f.x),f.y);}
void main(){vec2 p=vec2(gl_FragCoord.x,818.-gl_FragCoord.y);float t=clamp(p.y/yh,0.,1.);vec3 c=t<.6?mix(top,mid,t/.6):mix(mid,low,(t-.6)/.4);
float q=ns(vec2((p.x+turn)*.006,p.y*.03))*.6+ns(vec2((p.x+turn)*.015+9.,p.y*.07))*.4;c=mix(c,mix(low,suncol,.35),smoothstep(.56,.8,q)*.5*(1.-night*.6)*smoothstep(0.,.3,t));
if(night>.6){vec2 g=floor(vec2(p.x+turn,p.y)/5.);c+=step(.986,h2(g))*(.4+.4*sin(time*2.+h2(g+3.)*9.))*(1.-t)*(night-.6)*2.5;}
float d=distance(p,vec2(sunp.x+turn*-1.,sunp.y));c=mix(c,suncol,smoothstep(sunp.z+1.,sunp.z-1.,d));c+=suncol*.35*exp(-max(d-sunp.z,0.)/60.);o=vec4(c,1.);}`);
// ground: road, pavement, sand, sea, plus the light and shadow of every car
const pG=prog(VH+`in vec2 a;out vec3 w;void main(){w=vec3(a.x,0.,a.y);gl_Position=proj(w);}`,FH+`in vec3 w;uniform vec3 road,line,walk,sand,sea,foam;uniform vec4 cars[12];uniform vec4 cinf[12];
float ln(float x,float c,float h){float f=fwidth(x)*.8;return smoothstep(h+f,h-f,abs(x-c));}
void main(){float x=w.x,s=w.z+dist,z=w.z,ax=abs(x);vec3 c;float cr=mod(s,120.),q=z<edge?zA:zB,cross_=(q==2.||q==4.)?0.:step(cr,14.);
float n=h2(floor(vec2(x,s)*5.))*.06*smoothstep(50.,10.,z);
c=road*(1.+n-.03);if(cross_<.5){float d=step(.45,fract(s/9.));float l=max(max(ln(ax,2.7,.08),ln(ax,5.4,.08)),ln(ax,8.1,.08))*d;l=max(l,ln(ax,10.75,.1));c=mix(c,line,l*.85);c=mix(c,vec3(1.,.78,.2),max(ln(ax,.22,.09),0.));}
else{float zb=step(cr,2.6)+step(11.4,cr);c=mix(c,line,zb*step(.5,fract(x/1.5))*step(ax,10.6)*.8);}
float wet=.0;
if(ax>11.1&&(cross_<.5||(x<0.&&q==0.))){float k=step(ax,11.4);vec3 t=walk*(.94+.06*step(.04,fract(s/2.))*step(.04,fract(x/2.)));c=mix(t,walk*1.25,k);
 if(q==0.&&x<-14.5){float e=-34.+sin(s*.05)*2.+sin(s*.13+time)*.6;c=sand*(1.+h2(floor(vec2(x,s)*2.))*.08-.04);c=mix(c,sand*.82,smoothstep(e+5.,e,x));if(x<e){float sp=step(.82,h2(floor(vec2(x*.35+time*1.5,s*.7))));c=mix(sea,foam,sp*.5);c=mix(foam,c,smoothstep(0.,1.6,e-x+sin(s*.6)*.5));}}
 if((q==1.&&ax>14.5)||(q==0.&&x>14.5))c=walk*.8;
 if(q==2.&&ax>13.){float sp=step(.84,h2(floor(vec2(x*.3+time*1.5,s*.6))));c=mix(sea,foam,sp*.45*smoothstep(260.,40.,z));}
 if(q==3.&&ax>12.6){c=mix(road*1.35,walk,.25)*(.97+.05*step(.03,fract(s/8.))*step(.03,fract(x/8.)));if(x<-46.){float sp=step(.84,h2(floor(vec2(x*.3+time*1.5,s*.6))));c=mix(sea,foam,sp*.45);}}
 if(q==4.)c=road*.6;}
c*=mix(vec3(1.),amb*.5+sun*.75,.55);
if(q==4.){c*=.5;float tl=mod(s,16.)-8.;c+=vec3(1.,.62,.25)*.3*exp(-tl*tl*.05)*smoothstep(14.,4.,ax);}
float ls=mod(s,30.)-15.;if(q!=4.)c+=vec3(1.,.75,.45)*night*.55*exp(-(pow(ax-8.5,2.)*.06+ls*ls*.05));
for(int i=0;i<12;i++){if(cars[i].w<.5)continue;vec2 d=vec2(x,z)-cars[i].xy;float a=cars[i].z;d=mat2(cos(a),sin(a),-sin(a),cos(a))*d;
 float sh=smoothstep(1.35,.75,abs(d.x))*smoothstep(2.9,1.9,abs(d.y));c*=1.-.62*sh;
 float hd=d.y*cinf[i].x;if(hd>2.)c+=vec3(1.,.92,.7)*(.12+.6*night)*exp(-(hd-2.)*.13)*smoothstep(1.+hd*.26,.2,abs(d.x));
 if(cinf[i].x>0.&&d.y<-2.)c+=vec3(1.,.06,.12)*(.15+.35*night)*exp(d.y*.7+1.4)*smoothstep(1.8,.2,abs(d.x));
 if(cinf[i].y>.5){float bl=step(.5,fract(time*2.3+cinf[i].z));c+=mix(vec3(1.,.05,.15),vec3(.1,.25,1.),bl)*.5*exp(-dot(d,d)*.085);}
 if(cinf[i].w>.01)c+=vec3(.2,.7,1.)*cinf[i].w*exp(-dot(d+vec2(0.,3.4),d+vec2(0.,3.4))*.3);}
o=vec4(haze(c,z),1.);}`);
// boxes: buildings, lamp posts, signs
const pB=prog(VH+`in vec3 a;in vec3 nn;in vec4 p0;in vec4 p1;in vec4 p2;out vec3 l,n,sz;out vec4 col;out float z,sd;void main(){vec3 q=a*p1.xyz;l=q;n=nn;sz=p1.xyz;col=vec4(p2.rgb,p1.w);sd=p2.a;vec3 w=vec3(p0.x+q.x,p0.y+q.y,p0.z+q.z);z=w.z;gl_Position=proj(w);}`,FH+`in vec3 l,n,sz;in vec4 col;in float z,sd;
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
const pC=prog(VH+`in vec3 a;in vec3 nn;in float m;uniform vec4 car;uniform vec4 tilt;out vec3 l,n,v;out float mt,z;void main(){l=a;mt=m;float c=cos(car.z),s=sin(car.z);vec3 q=a;q.y+=q.x*tilt.x+q.z*tilt.y;q.y+=tilt.z*step(m,2.5);if(car.w<0.)q.xz=-q.xz;vec3 N=nn;if(car.w<0.)N.xz=-N.xz;q=vec3(c*q.x+s*q.z,q.y,-s*q.x+c*q.z);n=vec3(c*N.x+s*N.z,N.y,-s*N.x+c*N.z);vec3 w=vec3(car.x,0.,car.y)+q;v=w-vec3(0.,cam.w,0.);z=w.z;gl_Position=proj(w);}`,FH+`in vec3 l,n,v;in float mt,z;uniform vec3 paint,low,top,mid;uniform vec4 opt;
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
}else{float r=length(vec2(l.y-.34,fract((l.z+10.)/2.8)*2.8-mod(1.4+10.,2.8)));r=min(r,length(vec2(l.y-.34,abs(l.z)-1.38)));float an=atan(l.y-.34,abs(l.z)-1.38)+time*-14.;c=r<.23?mix(vec3(.2),vec3(.75,.77,.85),step(0.,sin(an*5.)+.2)):vec3(.035,.035,.06);sp=.2;}
vec3 lit=c*max(amb*.55+sun*d*.75,vec3(.42+.5*d)*(.6+.4*step(mt,1.5)));c=mix(lit,c,em);c=mix(c,env,clamp(fr*sp*(1.-em)+.05*sp*(1.-em),0.,.8));o=vec4(haze(c,z),1.);}`);
// palm trees (flat art, always facing us) and soft glows
const pP=prog(VH+`in vec2 a;in vec4 p0;in vec4 p1;out vec2 u;out vec4 c;out float z;void main(){u=a;c=p1;z=p0.z;vec3 w=p0.xyz;vec4 q=proj(w);q.xy+=vec2(a.x*p0.w*2.*cam.z/1240.*(p1.w>1.5?sign(p1.x):1.),a.y*abs(p0.w)*2.*cam.z/818.);gl_Position=q;}`,FH+`in vec2 u;in vec4 c;in float z;uniform sampler2D tx;uniform float kind;void main(){if(kind<.5){vec4 t=texture(tx,vec2(u.x*.5+.5,1.-u.y*.5));if(t.a<.06)discard;vec3 q=t.rgb/max(t.a,.01);q*=mix(vec3(1.),amb*.5+sun*.75,.5);o=vec4(haze(q,z),t.a);}else{float d=length(u);float g=pow(max(1.-d,0.),2.6);o=vec4(c.rgb*g*c.a,0.);}}`);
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
// soft normals, always pointing away from the middle of their part
for(let i=0;i<ci.length;i+=3){const[a,b,c]=[ci[i]*3,ci[i+1]*3,ci[i+2]*3],u=[0,1,2].map(k=>cp[b+k]-cp[a+k]),v=[0,1,2].map(k=>cp[c+k]-cp[a+k]);let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];const m=cm[ci[i]],ctr=m===0?[0,.6,cl(cp[a+2],-1.6,1.6)]:m===1?[0,.8,cl(cp[a+2],-.9,.6)]:m===2?[0,1.46,-.28]:[Math.sign(cp[a])*.6,.34,Math.sign(cp[a+2])*1.38];if(n[0]*(cp[a]-ctr[0])+n[1]*(cp[a+1]-ctr[1])+n[2]*(cp[a+2]-ctr[2])<0)n=n.map(x=>-x);for(const q of[a,b,c])for(let k=0;k<3;k++)cn[q+k]+=n[k]}
for(let i=0;i<cn.length;i+=3){const l=Math.hypot(cn[i],cn[i+1],cn[i+2])||1;cn[i]/=l;cn[i+1]/=l;cn[i+2]/=l}
const vC=vao(pC,[[buf(new Float32Array(cp)),3,[["a",3,0]]],[buf(new Float32Array(cn)),3,[["nn",3,0]]],[buf(new Float32Array(cm)),1,[["m",1,0]]]],buf(new Uint16Array(ci),gl.ELEMENT_ARRAY_BUFFER));
// palm picture
const tc=document.createElement("canvas");tc.width=tc.height=512;{const g=tc.getContext("2d");g.lineJoin="round";WORLDS(g).city.palm(212,508,.72,0)}
{const g=tc.getContext("2d");for(let y=0;y<512;y++){const a=g.getImageData(0,y,512,1).data;let n=0;for(let x=3;x<2048;x+=4)n+=a[x]>20;if(n>26)break;g.clearRect(0,y,512,1)}}
const tx=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tx);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,tc);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
// ---------- the game itself
const MY=["#ff3f8f","#ffc21f","#19c3e6","#8b5bff","#ff5a2a","#2fd08a"].map(hex),PZ=14.6;let id=0,last=0,dead=false,was={},t=0,D=0,v=30,px=6.8,pvx=0,yaw=0,boost=0,hit=0,turn=0,shake=0;
const pal=["#ffd23f","#ffffff","#25c5d9","#ff7a3c","#8f6bff","#2fbf71","#e8425a"].map(hex),traf=[];
// same-way traffic on the right, oncoming traffic on the left
[[9.45,17,0,60],[9.45,17,0,190],[4.05,20,0,40],[4.05,20,0,150],[-6.75,-13,1,50],[-6.75,-13,1,170],[-4.05,-17,1,90],[-4.05,-17,1,210]].forEach(([x,v,on,z],i)=>traf.push({x,v,on,z,c:pal[i%7]}));
const cops=[{x:9.5,z:17,o:0},{x:-9.7,z:18.8,o:2},{x:-9.6,z:29,o:4}].map(c=>({...c,ox:c.x,oz:c.z}));
const mm=document.createElement("canvas");mm.width=300;mm.height=212;mm.style.cssText="position:absolute;left:14px;top:698px;width:150px;height:106px;border-radius:9px;box-shadow:0 0 0 3px #0b0b16e0";const mg=mm.getContext("2d");
const kap=s=>.00052*Math.sin(s/210)+.00034*Math.sin(s/83+2),hill=s=>.00006*Math.sin(s/160+1);
const step=dt=>{t+=dt;if(!was.hidden){boost=Math.max(0,boost-dt/5);hit=Math.max(0,hit-dt/3)}const b=Math.min(1,boost*4);v+=((30+26*b-9*Math.min(1,hit*3))-v)*Math.min(1,dt*1.6);D+=v*dt;
 const want=7.05+.7*b+.35*Math.sin(t*.62)+.2*Math.sin(t*1.47)+(hit?.5*Math.sin(t*9)*hit:0),a=(want-px)*9-pvx*5;pvx+=a*dt;px+=pvx*dt;yaw+=((pvx*.16+kap(D)*140)-yaw)*Math.min(1,dt*6);turn=60*Math.sin(D/210);
 for(const c of traf){c.z+=(c.v-v)*dt;if(c.z<1.5){c.z+=250;c.c=pal[Math.floor(rnd(t+3)*7)]}}
 // the police car beside you drops back when there is traffic in its lane, then comes at you again
 cops.forEach((c,i)=>{const r=t*.5+c.o,busy=!i&&traf.some(q=>q.x===9.45&&q.z>-6&&q.z<46),lunge=i?0:Math.max(0,Math.sin(r*2.2))**6;c.px=c.x;c.x=c.ox+Math.sin(r*1.3)*.5-lunge*.4-(hit>0&&!i?.2:0);const wz=busy?-4:c.oz+Math.sin(r*.7)*2.4-b*12;c.z+=cl((wz-c.z)*1.4,-17,9)*dt;c.yaw=cl((c.x-c.px)/Math.max(dt,.001)*.07,-.25,.25)})};
const mine=()=>{const m=D%LAP,u=Math.floor(D/LAP)*2+cl((m-3850)/160,0,1)+cl((m-6910)/160,0,1),i=Math.floor(u);return MY[i%MY.length].map((x,j)=>mix(x,MY[(i+1)%MY.length][j],u-i))};
const draw=()=>{clock(t);const z0=place(D),ZN=[z0[0],z0[1],place(D+z0[1]+1)[0]];const I=info()||{},nc=Math.min(3,1+Math.floor((I.wickets||0)/3)),b=Math.min(1,boost*4),sh=(.5+b*1.4+hit*5),cam=[620+Math.sin(t*23)*sh*.5,215+Math.sin(t*31)*sh*.6,1100-110*b,5.85],bend=[kap(D),hill(D),0,0],roll=-kap(D)*9;
 const cars=[{x:px,z:PZ,yaw,c:mine(),me:1},...traf.map(c=>({x:c.x,z:c.z,yaw:0,c:c.c,on:c.on})),...cops.slice(0,nc).map(c=>({x:c.x,z:c.z,yaw:c.yaw,c:[.93,.95,1],cop:1,o:c.o}))].filter(c=>c.z>5.6).sort((a,b)=>a.z-b.z);
 const use=P=>{gl.useProgram(P.p);const u=P.u;for(const[k,q]of[["cam",cam],["bend",bend]])u[k]&&gl.uniform4fv(u[k],q);u.roll&&gl.uniform1f(u.roll,roll);for(const k in C)u[k]&&gl.uniform3fv(u[k],C[k]);u.night&&gl.uniform1f(u.night,T.night);u.time&&gl.uniform1f(u.time,t%600);u.dist&&gl.uniform1f(u.dist,D%7200);u.edge&&(gl.uniform1f(u.edge,ZN[1]),gl.uniform1f(u.zA,ZN[0]),gl.uniform1f(u.zB,ZN[2]));return u};
 gl.viewport(0,0,W,H);gl.clear(gl.DEPTH_BUFFER_BIT);gl.disable(gl.BLEND);gl.disable(gl.DEPTH_TEST);
 let u=use(pSky);gl.uniform3fv(u.sunp,T.sunp);gl.uniform1f(u.yh,cam[1]+6);gl.uniform1f(u.turn,turn);gl.bindVertexArray(vSky);gl.drawArrays(gl.TRIANGLES,0,3);
 gl.enable(gl.DEPTH_TEST);u=use(pG);const A=new Float32Array(48),F=new Float32Array(48);cars.slice(0,12).forEach((c,i)=>{A.set([c.x,c.z,c.yaw,1],i*4);F.set([c.on?-1:1,c.cop?1:0,c.o||0,c.me?b:0],i*4)});gl.uniform4fv(u.cars,A);gl.uniform4fv(u.cinf,F);gl.bindVertexArray(vG);gl.drawArrays(gl.TRIANGLES,0,gv.length/2);
 // street furniture, laid out from the distance driven, so it never repeats visibly
 let n=0,p=0;const put=(x,y,s,w,h,d,k,c,sd)=>{const z=s-D;if(n<BN&&z+d/2>2&&z<390)bd.set([x,y+h/2,z,0,w,h,d,k,c[0],c[1],c[2],sd],n++*12)};const glow=[];
 const NE=["#ff4fa8","#3fe6ff","#ffd84a","#9b6bff"].map(hex),AW=["#ff6f9c","#ffffff","#5fe0d0"].map(hex),BOX=["#e2483d","#2f7fd0","#f2a12e","#2fa36b","#8a5fd0","#e9e4da"].map(hex),day=c=>c.map((x,j)=>x*Math.min(1,C.amb[j]*.5+C.sun[j]*.8));
 for(let i=Math.floor(D/20)-1;i<D/20+19;i++){const s=i*20+24,q=rnd(i),m=((s%120)+120)%120,k=place(s)[0],far=place(s-11)[0]!==k||place(s+11)[0]!==k;if(far||k===2||k===4)continue;
  if(k===3){for(const e of[-1,1])for(let h=0;h<1+Math.floor(rnd(i*3+e)*3.4);h++)if(m>18&&m<116){put(e*(19.5+rnd(i+e)*3),h*2.7,s,5,2.6,12.4,0,BOX[Math.floor(rnd(i*7+h*3+e)*6)],0);if(rnd(i+h+e*5)<.6)put(e*28,h*2.7,s,5,2.6,12.4,0,BOX[Math.floor(rnd(i*5+h+e)*6)],0)}
   if(i%5===0){const c=day(hex("#ff8a2a"));for(const dz of[-7,7]){put(-33,0,s+dz,1.3,34,1.3,0,c,0);put(-45,0,s+dz,1.3,34,1.3,0,c,0)}put(-39,32,s,14,1.6,16,0,c,0);put(-44,36,s,56,1.8,2,0,c,0);put(-36,38,s,1.2,12,1.2,0,c,0);glow.push([-36,51,s-D,2.4,1,.1,.1,.4+.5*T.night])}continue}
  if(m<=13||m>=121)continue;
  for(const e of k===1?[1,-1]:[1]){const j=e>0?i:i+500,c=T.b[Math.floor(rnd(j)*6)],h=(k===1?16+rnd(j+.5)*30:9+rnd(j+.5)*(13+T.night*6)),x=k===1?23.5:26.5,nc=NE[j&3];
   put(e*x,0,s,13,h,17.5,1,c,j%97);put(e*(x+2.5),h,s,8,3+rnd(j+7)*5,10,1,c,j%89);put(e*(x-7.3),3.8+rnd(j)*2,s-5,.35,4.6,1.3,3,nc,j%13);if(T.night>.3)glow.push([e*(x-7.5),6.4,s-5-D,4.2,...nc,.32*T.night]);put(e*(x-7.6),3.1,s,2.4,.25,14,0,AW[((j%3)+3)%3],1);
   if(k===1&&j%3===0){put(e*(x-7),11,s,.4,6.5,9,3,NE[(j>>2)&3],j%11);put(e*(x-7.25),12,s,.1,1.1,6.5,2,[1,1,1],0);put(e*(x-7.25),14.2,s,.1,1.9,4.4,2,[.1,.06,.22],0)}}}
 // skyline in the distance
 for(let i=Math.floor(D/46);i<D/46+9;i++){const s=i*46+30,k=place(s)[0],h=34+rnd(i*3)*58,c=T.b[(((i*5)%6)+6)%6].map(x=>x*.75);if(k===4)continue;put((k===2?150:62)+rnd(i)*40,0,s,22,h,24,1,c,i%83);if(k===1)put(-62-rnd(i+9)*40,0,s,22,h*.9,24,1,c,i%79);if(k===2)put(-170-rnd(i)*50,0,s,24,h*.6,24,1,c,i%71)}
 for(let i=Math.floor(D/30);i<D/30+9;i++){const s=i*30+30,k=place(s)[0];if(k!==4)for(const e of[-1,1]){const x=e*12.1,g=[.16,.16,.26];put(x,0,s,.2,7.6,.2,0,g,0);put(x-e*1.2,7.5,s,2.6,.16,.2,0,g,0);put(x-e*2.3,7.36,s,.8,.14,.34,2,[1,.9,.68],0);if(T.night>.3)glow.push([x-e*2.3,7.3,s-D,2.1,1,.8,.5,.5*T.night])}}
 // beach umbrellas and lifeguard huts
 for(let i=Math.floor(D/24);i<D/24+9;i++){const s=i*24+12;if(place(s)[0]!==0)continue;if(rnd(i*7)<.5){const x=-19-rnd(i)*9,c=hex(["#ff5c7a","#18b5c9","#ffd23f","#ffffff"][i&3]);put(x,0,s,.14,2.6,.14,0,[.9,.9,.9],0);put(x,2.4,s,3.2,.22,3.2,0,c,0);put(x,2.62,s,1.7,.2,1.7,0,[1,1,1],0)}if(i%9===0){put(-25,1.4,s,3.6,2.4,3.6,0,hex("#ff7fa8"),0);put(-25,3.8,s,4.4,.35,4.4,0,hex("#5fe0d0"),0);put(-25,0,s,2.8,1.4,2.8,0,[.95,.95,.95],0)}}
 // bridge: railings, towers and the hanging cables
 for(let i=Math.floor(D/10)-1;i<D/10+30;i++){const s=i*10+5,k=place(s)[0];if(k===2){const u=(((s%200)+200)%200)/100-1,y=7+27*u*u,c=day(hex("#ff5a3c"));for(const e of[-1,1]){put(e*13,.9,s,.2,.2,10,0,c,0);put(e*13,0,s,.2,1,.2,0,c,0);put(e*13,0,s,.14,y,.14,0,c,0);for(let j=0;j<5;j++){const a=u+(j-2.5)*.02,b=a+.02,A=7+27*a*a,B=7+27*b*b;put(e*13,Math.min(A,B)-.3,s+(j-2)*2,.45,Math.abs(A-B)+.5,2,0,c,0)}}
   if(((i%20)+20)%20===0&&place(s+8)[0]===2){for(const e of[-1,1]){put(e*13.6,0,s,2,38,2.4,0,c,0);glow.push([e*13.6,39,s-D,2.6,1,.1,.1,.4+.5*T.night])}put(0,30,s,27,2.2,1.6,0,c,0);put(0,20,s,27,1.6,1.6,0,c,0)}}
  else if(k===4){const g=C.walk.map(x=>x*.55),y=[1,.62,.25];for(const e of[-1,1]){put(e*36,0,s,47,13,10,0,hex("#3f7a52").map((x,j)=>x*(.35+.65*C.sun[j])),0);put(e*12.4,0,s,.4,9,10,0,g,0);put(e*12.1,4.6,s,.12,.3,6,2,y,0);put(e*12.1,1.2,s,.1,.5,10,2,[.75,.2,.35],0)}put(0,8.6,s,25,4.4,10,0,g,0);if(i%2)put(0,8.4,s,5,.2,3,2,[1,.85,.6],0)}}
 gl.bindBuffer(gl.ARRAY_BUFFER,bB);gl.bufferSubData(gl.ARRAY_BUFFER,0,bd,0,n*12);use(pB);gl.bindVertexArray(vB);gl.drawArraysInstanced(gl.TRIANGLES,0,36,n);
 u=use(pC);gl.bindVertexArray(vC);for(const c of cars){const i=c.me;gl.uniform4f(u.car,c.x,c.z,c.yaw,c.on?-1:1);gl.uniform4f(u.tilt,i?pvx*.02:0,i?-b*.012:0,Math.sin(t*17+c.x)*.008,0);gl.uniform3fv(u.paint,c.c);gl.uniform4f(u.opt,c.cop?1:0,i&&hit>0?1:.2,c.o||0,0);
  gl.drawElements(gl.TRIANGLES,c.cop?nBar:nCab,gl.UNSIGNED_SHORT,0);gl.drawElements(gl.TRIANGLES,ci.length-nBar,gl.UNSIGNED_SHORT,nBar*2);
  if(c.cop){const f=(t*2.3+c.o)%1>=.5;glow.push([c.x+(f?.35:-.35),1.5,c.z-.3,2.6,...(f?[.15,.35,1]:[1,.08,.2]),.95])}
  if(c.on)for(const e of[-.6,.6])glow.push([c.x+e,.65,c.z-2.4,.9+T.night*.5,1,.93,.75,.4+.5*T.night]);else if(!c.on)for(const e of[-.6,.6])glow.push([c.x+e,.75,c.z-2.35,.6,1,.1,.18,.25+.4*T.night]);
  if(i&&b>0)for(const e of[-.5,.5])for(let k=0;k<3;k++)glow.push([c.x+e,.42,c.z-2.5-k*.4,(.62-k*.13)*(1+.25*Math.sin(t*60+k+e)),...(k?[.25,.6,1]:[1,.85,.6]),b])}
 // palms, far to near
 for(let i=Math.ceil(D/15)+15;i>D/15-1;i--){for(const e of[-1,1]){const s=i*15+(e>0?7:0)+6,z=s-D,k=place(s)[0];if((k===0||k===1&&i%3===0)&&z>4&&z<240&&p<PN)pd.set([e*13.1,0,z,4.6+rnd(i+e)*1.1,(i+e)&2?1:-1,0,0,2],p++*8)}}
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);u=use(pP);gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);gl.disable(gl.BLEND);gl.uniform1f(u.kind,0);gl.bindTexture(gl.TEXTURE_2D,tx);gl.bindBuffer(gl.ARRAY_BUFFER,bP);gl.bufferSubData(gl.ARRAY_BUFFER,0,pd,0,p*8);gl.bindVertexArray(vP);gl.drawArraysInstanced(gl.TRIANGLES,0,6,p);gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
 gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);p=0;for(const g of glow)if(g[2]>3.4&&p<PN)pd.set(g,p++*8);gl.bufferSubData(gl.ARRAY_BUFFER,0,pd,0,p*8);gl.uniform1f(u.kind,1);gl.bindVertexArray(vL);gl.drawArraysInstanced(gl.TRIANGLES,0,6,p);gl.depthMask(true);gl.disable(gl.BLEND);
 map(cars)};
// the little map, bottom left like the game
let mk=0;const map=cars=>{if(mk++%2)return;const g=mg,S=1.5,X=150,Y=150;g.fillStyle=T.night>.6?"#1b2136":"#39405c";g.fillRect(0,0,300,212);const cx=z=>kap(D)*z*z*1.1,P=(x,z)=>[X+(x+cx(z))*S,Y-z*S],strip=(a,b,c)=>{g.fillStyle=c;g.beginPath();for(let z=-50;z<=110;z+=8)g.lineTo(...P(a,z));for(let z=110;z>=-50;z-=8)g.lineTo(...P(b,z));g.fill()};
 const K=place(D)[0];if(K===2){strip(-300,300,"#2f74b8")}else if(K!==1&&K!==4){strip(-300,K===3?-46:-34,"#2f74b8");if(!K)strip(-34,-13,"#b9a878")}if(K!==2&&K!==4){g.strokeStyle="#aab3cc";g.lineWidth=13;for(let i=Math.floor(D/120)-1;i<D/120+2;i++){const z=i*120+7-D;g.beginPath();g.moveTo(...P(8,z));g.lineTo(...P(300,z));g.stroke()}for(const x of[58]){strip(x-5,x+5,"#8891ad")}}strip(-11,11,"#d4daea");
 g.strokeStyle="#c04bff";g.lineWidth=8;g.beginPath();for(let z=0;z<=110;z+=8)g.lineTo(...P(5,z));g.stroke();
 for(const c of cars)if(c.cop){const f=(t*2.3+c.o)%1>=.5;g.fillStyle=f?"#2f6bff":"#ff2f4f";g.strokeStyle="#fff";g.lineWidth=2.5;g.beginPath();g.arc(...P(c.x*2,(c.z-PZ)*2.2-14),8,0,7);g.fill();g.stroke()}
 g.fillStyle="#fff";g.strokeStyle="#0b0b16";g.lineWidth=4;g.beginPath();[[0,-15],[11,12],[0,6],[-11,12]].forEach(([a,b])=>g.lineTo(X+px*S+a,Y+b));g.closePath();g.stroke();g.fill();
 g.fillStyle="#0b0b16";g.fillRect(0,194,300,18);g.fillStyle="#57c46a";g.fillRect(5,199,142*(1-((info()||{}).wickets||0)/10),8);g.fillStyle="#4aa8ff";g.fillRect(153,199,142*(.35+.65*Math.min(1,v/56)),8)};
const sh=document.createElement("div");sh.style.cssText=`position:absolute;left:0;right:0;top:0;height:120px;background:linear-gradient(${look==="beach"?"#06304ad8":"#140828d8"},${look==="beach"?"#06304a90":"#14082890"} 55%,transparent)`;
cv.addEventListener("webglcontextlost",()=>{if(dead)return;dead=true;cancelAnimationFrame(id);par.replaceChildren();lost&&lost()});par.append(cv,sh,mm);was=info()||{};for(let i=0;i<120;i++)step(1/60);
const run=n=>{if(dead)return;id=requestAnimationFrame(run);const I=info()||{};if(I.runs-was.runs>=4&&I.runs-was.runs<8)boost=1;if(I.wickets===was.wickets+1)hit=1;was=I;const dt=Math.min(.05,(n-last)/1000||.016);last=n;step(dt);if(!I.hidden)draw()};draw();id=requestAnimationFrame(run);
return{stop(){dead=true;cancelAnimationFrame(id);gl.getExtension("WEBGL_lose_context")?.loseContext()},pause(){dead=true;cancelAnimationFrame(id)},step(dt){step(dt);draw();gl.finish()},jump(d,h){D=d;if(h!=null)t=h},event(k){if(k==="boost")boost=1;else hit=1}}};
