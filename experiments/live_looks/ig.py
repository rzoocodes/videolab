# what Instagram shows: the same crops as ig_canvas.py
from PIL import Image
S="/private/tmp/claude-501/s/462035996817/scratchpad/lv/"
def ig(src):
    W,H,GAP,M=1080,1920,18,100; im=Image.open(src).convert("RGB"); o=Image.new("RGB",(W,H),"#000")
    R=[((48,32,1012,208),W-2*M),((1012,32,1872,208),W-2*M),((48,230,1288,1048),W-2*M),((1312,236,1872,760),W-2*M)]
    hs=[round((b-t)*w/(r-l)) for (l,t,r,b),w in R]; y=max(M,(H-sum(hs)-GAP*3)/2)
    for (c,w),h in zip(R,hs): o.paste(im.crop(c).resize((w,h),Image.LANCZOS),(M,int(y))); y+=h+GAP
    return o
if __name__=="__main__":
    import sys; o=Image.new("RGB",(540*3+40,960),"#fff")
    for i,t in enumerate(("gta","blocks","game")): o.paste(ig(S+f"live-{t}.png").resize((540,960),Image.LANCZOS),(i*560,0))
    o.save(S+"ig-all.png")
