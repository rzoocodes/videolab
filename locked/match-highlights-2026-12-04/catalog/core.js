// Shared by every template. D = the topic's data, T = the theme (from the fixed list), B = one beat of the chosen track in seconds.
const cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),eo=x=>1-Math.pow(1-cl(x),4),ei=x=>Math.pow(cl(x),3),io=x=>{x=cl(x);return x<.5?8*x**4:1-Math.pow(-2*x+2,4)/2},sp=x=>x<=0?0:1-Math.exp(-8.5*x)*(Math.cos(10*x)+.6*Math.sin(10*x)),$=x=>document.getElementById(x),K=s=>[...document.querySelectorAll(s)];
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const cx=document.createElement("canvas").getContext("2d"),wid=(s,f="900 100px Montserrat")=>{cx.font=f;return cx.measureText(s).width},fit=(s,w,mx,f)=>Math.min(mx,w/Math.max(1,wid(s,f))*100); // font size so s fits in w
const fitAll=(a,w,mx)=>Math.min(...a.map(s=>fit(s,w,mx)));
const nb=(secs,min)=>Math.max(min,Math.ceil(secs/B)); // whole beats that hold a spoken line
const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)),lum=h=>{const[r,g,b]=rgb(h).map(v=>(v/=255)<=.03928?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};
const deep=h=>{let c=rgb(h);while(lum("#"+c.map(v=>Math.round(v).toString(16).padStart(2,"0")).join(""))>.29)c=c.map(v=>v*.93);return "#"+c.map(v=>Math.round(v).toString(16).padStart(2,"0")).join("")}; // dark enough for white text
const lines=(a,hl=-1)=>a.map((x,i)=>`<div class="m"><span${i===hl?` style="color:${T.a}"`:""}>${esc(x)}</span></div>`).join("");
// team and country colours: background, second colour, text
const TC={CSK:["#c58300","#1b3a8a","#fff"],DC:["#2f3fc0","#c8102e","#fff"],GT:["#2c4a86","#c9a24a","#fff"],KKR:["#5a2ca0","#c9a24a","#fff"],LSG:["#0086a8","#e8590c","#fff"],MI:["#0b5fc4","#c9a24a","#fff"],PBKS:["#e23a2e","#8d97a5","#fff"],RR:["#e0257f","#1b3a8a","#fff"],RCB:["#b3121d","#2b2b2b","#fff"],SRH:["#e8590c","#2b2b2b","#fff"],
ENG:["#14224a","#c8102e","#fff"],NZ:["#131313","#3a3a3a","#fff"],SL:["#12357f","#d99a00","#fff"],SA:["#00694a","#d18f00","#fff"],AUS:["#ffcd00","#f0a800","#0b3b25"],WI:["#7b0041","#b0205f","#fff"],AFG:["#b3121d","#0b6b39","#fff"],IND:["#0b63ce","#f07f13","#fff"],PAK:["#0b5d38","#2f9a68","#fff"],BAN:["#006a4e","#c8102e","#fff"],ZIM:["#b3121d","#333333","#fff"],IRE:["#0b8f55","#1b3a8a","#fff"],USA:["#14224a","#b3121d","#fff"],NED:["#e8590c","#14224a","#fff"],SCO:["#3b2a7a","#6a55b8","#fff"],UAE:["#00694a","#c8102e","#fff"],NEP:["#14418b","#c8102e","#fff"]};
const MORE=["#2f3fc0","#b3121d","#0b6b4f","#e8590c","#5a2ca0","#0086a8","#e0257f","#c58300","#0b5fc4","#7b0041"],col=(code,i=0)=>TC[code]||[MORE[(i+T.n)%10],MORE[(i+T.n+3)%10],"#fff"];
