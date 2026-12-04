import re, json, collections
t=re.sub(r"\s+"," ",open("list.txt").read())
C="New Zealand|Australia|India|Sri Lanka|West Indies|England|South Africa|Afghanistan|Zimbabwe|USA|United States of America|United States"
# number, set number, set code ... ends with Capped/Uncapped/Associate + price
R=re.compile(r"(?<!\S)(\d{1,3}) (\d{1,2}) ([A-Z]{2,4}\d{1,2}) (.+?) (Capped|Uncapped|Associate) (\d{2,3})(?!\S)")
P=[]
for m in R.finditer(t):
    n,s,code,body,cu,pr=m.groups()
    b=re.match(rf"(.+?) ({C}) (.*?)(\d\d/\d\d/\d{{4}}) (\d\d) (BATTER|ALL-ROUNDER|WICKETKEEPER|BOWLER)(.*)",body)
    if not b: print("??",n,body[:90]); continue
    tm=re.findall(r"\b(CSK|MI|RCB|KKR|SRH|RR|DC|PBKS|LSG|GT)\b",b[7])
    P.append(dict(n=int(n),set=code,name=b[1],country=b[2],age=int(b[5]),role=b[6],style=b[7],team=tm[-1] if tm else "",cap=cu,price=int(pr)))
json.dump(P,open("players.json","w"),indent=0)
print(len(P),"missing",sorted(set(range(1,283))-{p["n"] for p in P}))
print(collections.Counter(p["price"] for p in P)); print(collections.Counter((p["country"]=="India",p["cap"]) for p in P))
for p in P:
    if p["price"]==200: print(p["n"],p["name"],p["country"],p["role"],p["team"],p["age"])
print(min(P,key=lambda p:p["age"]),max(P,key=lambda p:p["age"]))
