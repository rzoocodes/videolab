const P=__DATA__, TM={}; let SCN=[], TT=[];
const cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)), eo=x=>1-Math.pow(1-cl(x),3), back=x=>{x=cl(x);return 1+2.2*Math.pow(x-1,3)+1.2*Math.pow(x-1,2)};
const bounce=x=>{x=cl(x);const n=7.5625,d=2.75;return x<1/d?n*x*x:x<2/d?n*(x-=1.5/d)*x+.75:x<2.5/d?n*(x-=2.25/d)*x+.9375:n*(x-=2.625/d)*x+.984375};
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
function setTimes(t){TT=t;if(window.onTimes)onTimes()}            // [{t0,d}] per scene, from the voice lengths
const total=()=>TT.at(-1).t0+TT.at(-1).d;
const at=t=>{let k=0;while(k<TT.length-1&&t>=TT[k+1].t0)k++;return [k,t-TT[k].t0]};
