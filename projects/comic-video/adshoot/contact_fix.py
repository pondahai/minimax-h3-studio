from PIL import Image, ImageDraw, ImageFont
f=ImageFont.truetype("C:/Windows/Fonts/msjhbd.ttc",28); s=Image.new("RGB",(3*640,4*366)); d=ImageDraw.Draw(s)
for r,(k,n) in enumerate([("D2","製片"),("D3","助理"),("D4","導演"),("D5","攝影師")]):
    for c,(p,t) in enumerate([(f"crop_{k}","原全景取景"),(f"{k}_seed2",n+" 2"),(f"{k}_seed3",n+" 3")]):
        s.paste(Image.open(f"frames/{p}.png").convert("RGB").resize((640,366)),(c*640,r*366)); w=d.textlength(t,font=f); d.rectangle((c*640,r*366,c*640+w+12,r*366+38),fill="black"); d.text((c*640+6,r*366),t,font=f,fill="white")
s.save("frames/contact_fix.png")
