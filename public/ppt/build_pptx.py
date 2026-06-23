"""Build Prahari_Deck.pptx (16:9, brand-light, screenshot-forward)."""
from pptx import Presentation
from pptx.util import Inches as I, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
import os

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "..", "productImage")

BLUE=RGBColor(0x00,0x52,0xFF); INK=RGBColor(0x0A,0x0B,0x0D); MUTED=RGBColor(0x6B,0x72,0x80)
LINE=RGBColor(0xE6,0xE8,0xEC); SOFT=RGBColor(0xF6,0xF8,0xFB); WHITE=RGBColor(0xFF,0xFF,0xFF)
GREEN=RGBColor(0x0A,0x8A,0x54); RED=RGBColor(0xCF,0x20,0x2F); BLUEL=RGBColor(0x7F,0xA0,0xFF)
DARK=RGBColor(0x0A,0x0B,0x0D); LBLUEBG=RGBColor(0xEA,0xF0,0xFF)
FONT="Inter"; MONO="IBM Plex Mono"

prs=Presentation(); prs.slide_width=I(13.333); prs.slide_height=I(7.5)
BLANK=prs.slide_layouts[6]
SW, SH = 13.333, 7.5

def slide(bg=WHITE):
    s=prs.slides.add_slide(BLANK)
    r=s.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,prs.slide_width,prs.slide_height)
    r.fill.solid(); r.fill.fore_color.rgb=bg; r.line.fill.background()
    r.shadow.inherit=False
    return s

def tb(s,x,y,w,h,runs,align=PP_ALIGN.LEFT,anchor=MSO_ANCHOR.TOP,sp=1.0):
    box=s.shapes.add_textbox(I(x),I(y),I(w),I(h)); tf=box.text_frame
    tf.word_wrap=True; tf.vertical_anchor=anchor
    if isinstance(runs[0],tuple): runs=[runs]
    for i,line in enumerate(runs):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.alignment=align; p.line_spacing=sp
        for txt,sz,col,bold,font in line:
            r=p.add_run(); r.text=txt; f=r.font
            f.size=Pt(sz); f.color.rgb=col; f.bold=bold; f.name=font
    return box

def card(s,x,y,w,h,fill=SOFT,border=LINE):
    r=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(y),I(w),I(h))
    r.fill.solid(); r.fill.fore_color.rgb=fill
    if border: r.line.color.rgb=border; r.line.width=Pt(1)
    else: r.line.fill.background()
    r.shadow.inherit=False
    try: r.adjustments[0]=0.06
    except: pass
    return r

def kicker(s,txt,col=BLUE,x=0.6,y=0.5):
    tb(s,x,y,11,0.4,[[(txt.upper(),12,col,True,MONO)]])

def h2(s,txt,col=INK,x=0.6,y=0.92,sz=30):
    tb(s,x,y,12,0.9,[[(txt,sz,col,True,FONT)]])

def stat(s,x,y,w,num,lbl,ncol=BLUE,nsz=34,fill=SOFT,lcol=MUTED,h=1.9):
    card(s,x,y,w,h,fill=fill,border=(None if fill==BLUE else LINE))
    tb(s,x+0.25,y+0.22,w-0.5,0.9,[[(num,nsz,ncol,True,FONT)]])
    tb(s,x+0.25,y+1.0,w-0.5,h-1.05,[[(lbl,10.5,lcol,True,FONT)]],sp=1.0)

def pic(s,path,x,y,w,h=None):
    p=os.path.join(IMG,path)
    if h: s.shapes.add_picture(p,I(x),I(y),I(w),I(h))
    else: s.shapes.add_picture(p,I(x),I(y),width=I(w))

def src(s,txt):
    tb(s,0.6,7.05,12,0.35,[[(txt,8.5,RGBColor(0x9C,0xA3,0xAF),False,MONO)]])

def pill(s,x,y,txt,bg=RGBColor(0x1A,0x22,0x30),fg=BLUEL,w=1.7):
    r=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(y),I(w),I(0.42))
    r.fill.solid(); r.fill.fore_color.rgb=bg; r.line.fill.background(); r.shadow.inherit=False
    try: r.adjustments[0]=0.5
    except: pass
    tf=r.text_frame; tf.word_wrap=False; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER
    run=p.add_run(); run.text=txt; run.font.size=Pt(11); run.font.bold=True; run.font.color.rgb=fg; run.font.name=MONO

# ---------- 1 COVER ----------
s=slide(DARK)
kicker(s,"Praharī · प्रहरी · the sentinel",BLUEL)
tb(s,0.6,1.4,11,2.0,[[("The AI deployment brain",46,WHITE,True,FONT)],[("for India's streets.",46,WHITE,True,FONT)]],sp=1.0)
tb(s,0.6,3.7,8.4,1.6,[[("Predict where incidents cluster → pre-position units, staff, barricades, diversions - ",18,RGBColor(0xC7,0xCC,0xD4),False,FONT),("3 hours before the jam.",18,BLUEL,True,FONT),(" Voice-first. Vernacular. Human-in-command.",18,RGBColor(0xC7,0xCC,0xD4),False,FONT)]],sp=1.15)
for i,t in enumerate(["predict","pre-position","prevent"]): pill(s,0.6+i*1.9,5.5,t)
tb(s,0.6,6.6,12,0.5,[[("Gridlock Hackathon 2.0 · Theme 2 - Event-Driven Congestion · Bengaluru Traffic Police × Flipkart",11,MUTED,False,MONO)]])

# ---------- 2 COLD OPEN ----------
s=slide(DARK)
kicker(s,"4 June 2025 · Chinnaswamy Stadium",RGBColor(0xFF,0x6B,0x6B))
tb(s,0.6,1.1,11,1.3,[[("11 dead.",58,WHITE,True,FONT)]])
tb(s,0.6,2.6,9.6,1.7,[[("~3 lakh crowd at a 35,000-seat stadium. ~12 hours notice. Only ",19,RGBColor(0xE6,0xE8,0xEC),False,FONT),("79 of 515",19,RGBColor(0xFF,0x6B,0x6B),True,FONT),(" officers posted outside the gates. The control room never alerted the field.",19,RGBColor(0xE6,0xE8,0xEC),False,FONT)]],sp=1.2)
tb(s,0.6,4.45,11,0.9,[[("Not a data problem. A ",30,WHITE,True,FONT),("deployment",30,BLUEL,True,FONT),(" problem.",30,WHITE,True,FONT)]])
tb(s,0.6,5.35,11,0.8,[[("No tool existed to forecast the surge and pre-position the force. So we built one.",17,RGBColor(0x9C,0xA3,0xAF),False,FONT)]])
src(s,"Source: D'Cunha commission report (accepted by Karnataka Cabinet)")

# ---------- 3 WHY NOW ----------
s=slide(); kicker(s,"Why now"); h2(s,"Three curves are colliding.")
stat(s,0.6,1.9,3.95,"16.6 km/h","Bengaluru rush-hour speed - 3rd-slowest city on Earth (TomTom 2025)",ncol=INK)
stat(s,4.7,1.9,3.95,"AI-native","Vernacular LLMs (Kannada/Hindi), cheap conformal forecasting, agentic voice - newly possible")
stat(s,8.8,1.9,3.95,"DPDP 2023","Sovereign-cloud mandate → on-prem India-resident AI is now buyable by govt",ncol=INK)
tb(s,0.6,4.1,12,0.9,[[("For the first time, a ",18,RGBColor(0x37,0x41,0x51),False,FONT),("beat constable can command a forecasting engine - by voice, in Kannada.",18,BLUE,True,FONT)]])

# ---------- 4 PROBLEM ----------
s=slide(); kicker(s,"The problem"); h2(s,"Today, deployment is a guess.")
stat(s,0.6,1.9,6.0,"~54%","Traffic-police manpower shortage (1 : 700 vs benchmark)",ncol=RED,h=1.55)
stat(s,6.75,1.9,6.0,"15 min","ASTraM alerts - after the jam forms. Reactive, never pre-emptive.",ncol=INK,h=1.55)
stat(s,0.6,3.6,6.0,'"local requirement"',"Bandobast force = experience guess, no formula (the RCB failure)",ncol=INK,nsz=24,h=1.55)
stat(s,6.75,3.6,6.0,"4 hrs","A single ORR breakdown → standstill, handled reactively today",ncol=RED,h=1.55)
tb(s,0.6,5.45,12,0.7,[[("No forward forecast → no pre-positioning math. ",17,INK,True,FONT),("Gut + roster + reaction.",17,MUTED,False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 5 MARKET ----------
s=slide(); kicker(s,"The market"); h2(s,"A ₹20,000 crore wound - one city.")
stat(s,0.6,1.85,2.95,"₹20,000 cr","Bengaluru's annual congestion loss (TQI, Oct 2024)",ncol=WHITE,nsz=24,fill=BLUE,lcol=RGBColor(0xD8,0xE3,0xFF))
stat(s,3.7,1.85,2.95,"₹47,652 cr","Smart Cities Mission spend · 100 cities - our SAM",ncol=INK,nsz=24)
stat(s,6.8,1.85,2.95,"$323→995M","India ITMS market by 2030 · 21.3% CAGR",nsz=22)
stat(s,9.9,1.85,2.85,"$28.6B","Global ITMS market by 2030 - TAM ceiling",ncol=INK,nsz=24)
tb(s,0.6,4.05,12.1,1.1,[[("SOM",17,BLUE,True,FONT),(" Bengaluru/BTP → ",17,RGBColor(0x37,0x41,0x51),False,FONT),("SAM",17,BLUE,True,FONT),(" 100 Smart-City + state police → ",17,RGBColor(0x37,0x41,0x51),False,FONT),("TAM",17,BLUE,True,FONT),(" public-safety ops, BMTC, disaster & crowd events. India is ",17,RGBColor(0x37,0x41,0x51),False,FONT),("10× underpenetrated",17,BLUE,True,FONT),(" vs US EMS/FSP.",17,RGBColor(0x37,0x41,0x51),False,FONT)]],sp=1.2)
src(s,"Sources: BusinessToday/Swarajya (TQI 2024) · IBEF Smart Cities Mission · Grand View Research India ITMS 2024-2030")

# ---------- 6 PRODUCT FLOW ----------
s=slide(); kicker(s,"The product"); h2(s,"Praharī turns risk into a deployment order.")
flow=[("ASTraM\nincident feed",INK,WHITE),("LEARNED\nforecast risk",LBLUEBG,BLUE),("PRESCRIBED\nplace·staff·divert",LBLUEBG,BLUE),("VALIDATE\nwith/without sim",LBLUEBG,BLUE),("ACT\nofficer approves",INK,WHITE)]
x=0.6
for i,(t,bg,fg) in enumerate(flow):
    c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(1.95),I(2.18),I(0.95))
    c.fill.solid(); c.fill.fore_color.rgb=bg; c.line.color.rgb=(BLUE if bg==LBLUEBG else bg); c.line.width=Pt(1.5); c.shadow.inherit=False
    tf=c.text_frame; tf.word_wrap=True; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER
    for j,ln in enumerate(t.split("\n")):
        pp=p if j==0 else tf.add_paragraph(); pp.alignment=PP_ALIGN.CENTER
        r=pp.add_run(); r.text=ln; r.font.size=Pt(11); r.font.bold=True; r.font.color.rgb=fg; r.font.name=FONT
    if i<4: tb(s,x+2.2,2.1,0.45,0.6,[[("→",22,BLUE,True,FONT)]])
    x+=2.55
cards=[("Forecast","LightGBM-Poisson + conformal upper bound. Incident intensity per corridor × shift."),("Prescribe","MCLP placement + Erlang-C staffing + k-shortest-path diversion + IRC SP:55 barricade."),("Validate","Larson 2-level sim → coverage % & response-time, with-vs-without, before anyone moves.")]
for i,(t,d) in enumerate(cards):
    x=0.6+i*4.12; card(s,x,3.4,3.9,1.7)
    tb(s,x+0.22,3.55,3.5,0.5,[[(t,15,INK,True,FONT)]])
    tb(s,x+0.22,4.05,3.5,1.0,[[(d,11,MUTED,False,FONT)]],sp=1.05)
tb(s,0.6,5.4,12.1,0.6,[[("One contract - forecast.parquet - model re-tunes without touching the rest.",15,RGBColor(0x37,0x41,0x51),False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 7 SCREENSHOT command center ----------
s=slide(DARK)
pic(s,"1.png",0.45,1.15,12.43)  # width-scaled
# caption
c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(0.6),I(0.45),I(7.2),I(0.55)); c.fill.solid(); c.fill.fore_color.rgb=RGBColor(0x14,0x1A,0x24); c.line.fill.background(); c.shadow.inherit=False
tb(s,0.75,0.52,7.0,0.42,[[("COMMAND CENTER · ",11,WHITE,True,MONO),("live real-event replay",11,BLUEL,True,MONO),(" · real Bengaluru map",11,WHITE,True,MONO)]])
chips=["8,173 real events","1×·4×·16× clock","3 alert triggers","predicted-vs-actual"]
x=1.4
for ch in chips:
    cc=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(6.75),I(2.55),I(0.5)); cc.fill.solid(); cc.fill.fore_color.rgb=RGBColor(0x14,0x1A,0x24); cc.line.fill.background(); cc.shadow.inherit=False
    tf=cc.text_frame; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER; r=p.add_run(); r.text=ch; r.font.size=Pt(10); r.font.bold=True; r.font.color.rgb=WHITE; r.font.name=MONO
    x+=2.7

# ---------- 8 SURGE / RCB ----------
s=slide(); kicker(s,"The RCB fix · planned-event surge"); h2(s,"It would have seen the RCB surge coming.",sz=26)
pic(s,"3.png",0.6,1.7,7.4)
bx=8.3
tb(s,bx,1.7,4.4,3.6,[
 [("•  RCB match-end surge flagged CRITICAL - 280,000 dispersing",13,INK,False,FONT)],
 [("•  Metro ridership 966,000 · social buzz 17,000,000 - signals nobody fused",13,INK,False,FONT)],
 [("•  One tap → Bandobast: manpower + IRC SP:55 barricades + diversion",13,INK,False,FONT)],
 [('•  "Pre-position 60+ officers on CBD 1 - playbook 48h ahead"',13,INK,False,FONT)],
],sp=1.25)
tb(s,bx,5.2,4.4,0.9,[[("12 hours of guesswork → ",14,RGBColor(0x37,0x41,0x51),False,FONT),("12 seconds",14,BLUE,True,FONT),(", editable & audited.",14,RGBColor(0x37,0x41,0x51),False,FONT)]],sp=1.15)
src(s,"Screenshot: Praharī Crowd-Surge Early-Warning (live build)")

# ---------- 9 DIVERSION ----------
s=slide(); kicker(s,"Diversion & barricade - codified, not hand-drawn"); h2(s,"Close a corridor → instant detour + barricade bill.",sz=24)
pic(s,"4.png",0.6,1.75,7.7)
bx=8.6
tb(s,bx,1.85,4.2,3.4,[
 [("•  k-shortest-path detour on the real corridor graph",13,INK,False,FONT)],
 [("•  IRC SP:55 bill of materials: Type-III barriers, cones, drums, flagmen, night-lanterns",13,INK,False,FONT)],
 [("•  Signal-preempt list for interior corridors",13,INK,False,FONT)],
 [("•  Export barricade order → PDF · shift public advisory",13,INK,False,FONT)],
],sp=1.25)
tb(s,bx,4.9,4.2,0.9,[[("The event-diversion SOP BTP never had - generated, editable.",13,MUTED,False,FONT)]],sp=1.15)

# ---------- 10 VOICE / FIELD ----------
s=slide(); kicker(s,"Voice-native · for the frontline officer"); h2(s,"Run the city by voice - in Kannada.",sz=26)
# left stats
stat(s,0.6,1.8,2.7,"26","Voice commands",h=1.5)
stat(s,3.4,1.8,2.7,"KN·EN·HI","Sarvam Saaras+Bulbul v3",ncol=INK,nsz=20,h=1.5)
stat(s,0.6,3.4,2.7,"HITL","Confirm every mutation",ncol=GREEN,h=1.5)
stat(s,3.4,3.4,2.7,"143","Voice tests passing",ncol=INK,h=1.5)
tb(s,0.6,5.05,5.5,0.8,[[("The officer talks to it",14,BLUE,True,FONT),(" - not a data scientist.",14,RGBColor(0x37,0x41,0x51),False,FONT)]])
pic(s,"9.png",6.5,1.55,3.4)  # tall mobile-ish; width scaled

# ---------- 11 COPILOT ----------
s=slide(); kicker(s,"AI-native · grounded copilot"); h2(s,"Ask anything. Every number traces to a tool.",sz=25)
pic(s,"7.png",0.6,1.75,7.7)
bx=8.6
tb(s,bx,1.9,4.2,3.6,[
 [("•  LiteLLM gateway → Claude Opus 4.8 / Sonnet 4.6 / Haiku 4.5 + Gemini (video)",13,INK,False,FONT)],
 [("•  Pydantic-AI agents + MCP tools; pgvector RAG, enforced citations",13,INK,False,FONT)],
 [('•  "Where deploy 16 units S2 tonight?" → answer + live risk heatmap',13,INK,False,FONT)],
 [("•  Grounded-by-construction → no hallucinated metrics",13,INK,False,FONT)],
],sp=1.3)

# ---------- 12 RESULTS ----------
s=slide(); kicker(s,"The proof · real results"); h2(s,"It beats every baseline. Honestly.")
tb(s,0.6,1.75,6,0.4,[[("Forecast - walk-forward, held-out (8,001 rows)",13,INK,True,FONT)]])
rows=[("Metric","Praharī","best baseline"),("Poisson deviance ↓","1.0907","1.136 (hist)"),("Precision@5 ↑","0.624","0.619 (hist)"),("PAI / PEI","1.97 / 0.62","-"),("PICP @ 90%","0.918","-"),("Calibration slope","0.994","1.377 (raw)")]
tbl=s.shapes.add_table(len(rows),3,I(0.6),I(2.2),I(5.9),I(3.0)).table
tbl.columns[0].width=I(2.7); tbl.columns[1].width=I(1.7); tbl.columns[2].width=I(1.5)
for ri,row in enumerate(rows):
    for ci,val in enumerate(row):
        cell=tbl.cell(ri,ci); cell.fill.solid(); cell.fill.fore_color.rgb=WHITE
        cell.margin_top=Pt(3); cell.margin_bottom=Pt(3); cell.margin_left=Pt(7)
        p=cell.text_frame.paragraphs[0]; r=p.add_run(); r.text=val; r.font.name=FONT; r.font.size=Pt(12)
        if ri==0: r.font.color.rgb=MUTED; r.font.bold=True; r.font.size=Pt(10)
        elif ci==1: r.font.color.rgb=GREEN; r.font.bold=True
        else: r.font.color.rgb=INK
tb(s,6.85,1.75,6,0.4,[[("Deployment - MCLP + Erlang-C (8 units)",13,INK,True,FONT)]])
stat(s,6.85,2.2,2.85,"48→92%","Coverage vs no-action",ncol=GREEN,nsz=26,h=1.4)
stat(s,9.85,2.2,2.85,"10.8→6.6m","Expected response",ncol=GREEN,nsz=24,h=1.4)
stat(s,6.85,3.75,2.85,"0.239","Coverage Gini (equity floor)",ncol=INK,h=1.4)
stat(s,9.85,3.75,2.85,"0.717","Severity F1-macro (leak-safe)",ncol=INK,h=1.4)
tb(s,0.6,5.45,12.1,0.7,[[("Honest: predicts incident risk, not measured delay. Post-event clearance MAE 105.65 min surfaced as a lesson, not hidden.",12,MUTED,False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 13 ANALYTICS SCREENSHOT ----------
s=slide(DARK)
pic(s,"8.png",0.6,1.2,12.13)
c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(0.6),I(0.45),I(10.2),I(0.55)); c.fill.solid(); c.fill.fore_color.rgb=RGBColor(0x14,0x1A,0x24); c.line.fill.background(); c.shadow.inherit=False
tb(s,0.75,0.52,10.0,0.42,[[("ANALYTICS · ",11,WHITE,True,MONO),("92.1% coverage · 6.6 min response · +44 pts vs BAU",11,BLUEL,True,MONO),(" · beats baselines in-app",11,WHITE,True,MONO)]])

# ---------- 14 ML MODEL DETAILS ----------
s=slide(); kicker(s,"ML model details"); h2(s,"Four models, one honest contract.",sz=27)
def mcard(x,y,title,body,res):
    card(s,x,y,6.0,1.6)
    tb(s,x+0.22,y+0.12,5.6,0.4,[[(title,12.5,INK,True,FONT)]])
    tb(s,x+0.22,y+0.5,5.6,0.75,[[(body,9.5,MUTED,False,FONT)]],sp=1.02)
    tb(s,x+0.22,y+1.26,5.6,0.3,[[(res,9.5,BLUE,True,FONT)]])
mcard(0.6,1.75,"1 · Forecast - LightGBM Poisson","num_leaves 31 · lr 0.03 · L2 1.0 · n_est 2000 · early-stop 100. Isotonic calibration + MAPIE conformal (3-quantile, α=0.1). Blend 0.6 to causal mean. 8 feature groups. Walk-forward 5 folds.","Poisson-dev 1.0907 · P@5 0.624 · PICP 0.918 · calib 0.994")
mcard(6.75,1.75,"2 · Optimization - MCLP + Erlang-C","MCLP placement (PuLP/HiGHS), severity-fused demand, soft Gini equity floor. Erlang-C staffing P(wait>τ)≤0.2. Larson 2-level response sim.","Coverage 48→92% · response 6.6 min · Gini 0.239")
mcard(0.6,3.5,"3 · Severity - LightGBM multiclass","3-class (low / elevated / critical), class-weighted, 42 leakage-safe features (causality + bilingual text + LSA). Chronological split.","F1-macro 0.717 · F1-weighted 0.832")
mcard(6.75,3.5,"4 · Clearance - LightGBM log1p regression","log1p count regression, right-censored aware (62% never-closed). Per-corridor exp_clearance_min feeds Erlang-C. OR service-time = WeibullAFT RMST. + Hawkes cascade · IRC SP:55.","CV L1/MAE 52.3 min · honest post-event 105.65 min")
tb(s,0.6,5.3,12.1,0.6,[[("Dataset: 8,173 events · 21 corridors · 152 days (2023-11-09 to 2024-04-08) · 3 shifts. Predicts incident risk, not measured delay.",11,MUTED,False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 15 DATA -> FEATURES ----------
s=slide(); kicker(s,"Data → features pipeline"); h2(s,"8,173 raw events → leakage-safe feature matrix.",sz=24)
fsteps=["ASTraM CSV","IST parse · dedup","snap 21 corridors","3×8h shift bins","panel 0-filled · exposure offset"]
x=0.6
for i,t in enumerate(fsteps):
    bg=LBLUEBG if i==4 else SOFT; fg=BLUE if i==4 else INK; w=3.0 if i==4 else 2.25
    c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(1.7),I(w),I(0.6)); c.fill.solid(); c.fill.fore_color.rgb=bg; c.line.color.rgb=(BLUE if bg==LBLUEBG else LINE); c.line.width=Pt(1.2); c.shadow.inherit=False
    tf=c.text_frame; tf.word_wrap=True; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER; r=p.add_run(); r.text=t; r.font.size=Pt(9.5); r.font.bold=True; r.font.color.rgb=fg; r.font.name=FONT
    if i<4: tb(s,x+w-0.02,1.78,0.4,0.5,[[("→",16,BLUE,True,FONT)]])
    x+=w+0.42
frows=[("Feature group","Signal — all past-only, shift(1) before rolling"),
 ("cyclical (8)","sin/cos of shift · dow · month · doy"),
 ("calendar (5)","weekend · KA holiday · days-to-holiday · long-weekend · anomaly_day (prior day)"),
 ("lags (3)","lag_1 prev shift · lag_3 prev day · lag_21 prev week"),
 ("rolling (8)","mean/std 3·9·21 + EWMA hl9 + roll_cshift_mean (causal base-rate)"),
 ("spatial (3)","BallTree k=3 neighbor prev · zone-mean · city-mean (hierarchical)"),
 ("severity (4)","rolling closure-rate · priority-high · breakdown-share · time-since-last"),
 ("text (~10)","bilingual concept counts (closure/accident/breakdown/water/vip/tree…) + Kannada-share"),
 ("static (2)","betweenness centrality · dist-to-bottleneck km"),
 ("categorical (3)","corridor · zone · police_station — native LightGBM")]
tbl=s.shapes.add_table(len(frows),2,I(0.6),I(2.55),I(12.1),I(3.5)).table
tbl.columns[0].width=I(2.6); tbl.columns[1].width=I(9.5)
for ri,(a,b) in enumerate(frows):
    for ci,val in enumerate((a,b)):
        cell=tbl.cell(ri,ci); cell.fill.solid(); cell.fill.fore_color.rgb=(SOFT if ri==0 else WHITE)
        cell.margin_top=Pt(2); cell.margin_bottom=Pt(2); cell.margin_left=Pt(7)
        p=cell.text_frame.paragraphs[0]; r=p.add_run(); r.text=val; r.font.name=FONT; r.font.size=Pt(10)
        if ri==0: r.font.color.rgb=MUTED; r.font.bold=True; r.font.size=Pt(9)
        elif ci==0: r.font.color.rgb=INK; r.font.bold=True
        else: r.font.color.rgb=MUTED
tb(s,0.6,6.25,12.1,0.5,[[("Leakage-safe by construction · joblib-cached per group → flipping a group = instant ablation.",10.5,MUTED,False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 16 MODELING + VALIDATION ----------
s=slide(); kicker(s,"Modeling + validation"); h2(s,"LightGBM-Poisson - calibrated, conformal, walk-forward.",sz=23)
msteps=["features + log(exposure)","LightGBM Poisson","× exposure","blend 0.6 + 0.4 base","isotonic calib","MAPIE conformal → λ"]
x=0.6
for i,t in enumerate(msteps):
    bg=LBLUEBG if i in(1,5) else SOFT; fg=BLUE if i in(1,5) else INK; w=2.45 if i in(0,5) else 1.85
    c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(1.65),I(w),I(0.6)); c.fill.solid(); c.fill.fore_color.rgb=bg; c.line.color.rgb=(BLUE if bg==LBLUEBG else LINE); c.line.width=Pt(1.2); c.shadow.inherit=False
    tf=c.text_frame; tf.word_wrap=True; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER; r=p.add_run(); r.text=t; r.font.size=Pt(8.5); r.font.bold=True; r.font.color.rgb=fg; r.font.name=FONT
    if i<5: tb(s,x+w-0.04,1.73,0.34,0.5,[[("→",13,BLUE,True,FONT)]])
    x+=w+0.3
card(s,0.6,2.55,6.0,3.0); tb(s,0.8,2.68,5.6,0.4,[[("Model",13.5,INK,True,FONT)]])
tb(s,0.8,3.1,5.6,2.4,[[("objective=poisson (beats tweedie on walk-forward dev) · num_leaves 31 · lr 0.03 · L2 1.0 · min_child 50 · feat/bag 0.8 · n_est 2000 · early-stop 100. init_score=log(exposure) → true rate net of Monday-dip. Blend 0.6·LGBM + 0.4·causal base-rate. Isotonic recalibration (slope 1.377→0.994). MAPIE CQR 90% (3 quantile LGBMs) → λ_upper = robust demand.",10.5,MUTED,False,FONT)]],sp=1.12)
card(s,6.75,2.55,6.0,3.0); tb(s,6.95,2.68,5.6,0.4,[[("Validation - expanding walk-forward",13.5,INK,True,FONT)]])
tb(s,6.95,3.08,5.6,0.6,[[("5 folds · 8,001 held-out rows · train dates strictly < test · inner 15% early-stop.",10,MUTED,False,FONT)]],sp=1.05)
vrows=[("metric","Praharī","baseline"),("Poisson dev ↓","1.0907","1.136 / 1.758"),("Precision@5 ↑","0.624","0.619 hist"),("PICP@90 / PAI","0.918 / 1.97","-")]
vt=s.shapes.add_table(len(vrows),3,I(6.95),I(3.75),I(5.6),I(1.6)).table
vt.columns[0].width=I(2.2); vt.columns[1].width=I(1.7); vt.columns[2].width=I(1.7)
for ri,row in enumerate(vrows):
    for ci,val in enumerate(row):
        cell=vt.cell(ri,ci); cell.fill.solid(); cell.fill.fore_color.rgb=(SOFT if ri==0 else WHITE)
        cell.margin_top=Pt(2); cell.margin_bottom=Pt(2); cell.margin_left=Pt(6)
        p=cell.text_frame.paragraphs[0]; r=p.add_run(); r.text=val; r.font.name=FONT; r.font.size=Pt(10.5)
        if ri==0: r.font.color.rgb=MUTED; r.font.bold=True; r.font.size=Pt(9)
        elif ci==1: r.font.color.rgb=GREEN; r.font.bold=True
        else: r.font.color.rgb=INK
tb(s,0.6,5.75,12.1,0.5,[[("0 outcome labels → strict LEARNED (forecast) vs PRESCRIBED (OR) split. Predicts incident risk, not measured delay.",10.5,MUTED,False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 17 SYSTEM ARCHITECTURE (svg->png) ----------
s=slide(); kicker(s,"System architecture")
s.shapes.add_picture(os.path.join(HERE,"architecture.png"),I(1.06),I(1.0),width=I(11.2))

# ---------- 16 TECH STACK ----------
s=slide(); kicker(s,"Tech stack"); h2(s,"Production-grade, India-sovereign.",sz=27)
def tcard(x,y,title,body):
    card(s,x,y,3.9,1.75)
    tb(s,x+0.22,y+0.14,3.5,0.4,[[(title,12.5,INK,True,FONT)]])
    tb(s,x+0.22,y+0.56,3.5,1.1,[[(body,9.5,MUTED,False,FONT)]],sp=1.08)
stacks=[("Frontend","Next.js 16 · React 19 · TypeScript · deck.gl 9.3 · MapLibre GL 5.24 · Zustand 5 · TanStack Query 5 · Tailwind 4"),
("Backend","FastAPI · Uvicorn · Pydantic v2 · sse-starlette · orjson · httpx · threadpool solves"),
("ML / OR","LightGBM · MAPIE conformal · PuLP / HiGHS · lifelines WeibullAFT · NetworkX · scikit-learn · pandas / numpy / pyarrow"),
("AI-native","LiteLLM · Claude Opus 4.8 / Sonnet 4.6 / Haiku 4.5 · Gemini · Pydantic-AI · MCP · pgvector RAG · Sarvam Saaras + Bulbul v3"),
("Data","PostgreSQL 17 · PostGIS 3.6 · TimescaleDB · pgvector 0.8 · Valkey · 16 parquet / pkl / json artifacts"),
("Infra","Docker · docker-compose · nginx · SSE realtime · AWS ap-south-1 → MeghRaj / NIC (DPDP) · integrations env-flagged")]
for i,(t,b) in enumerate(stacks):
    x=0.6+(i%3)*4.12; y=1.85+(i//3)*1.95
    tcard(x,y,t,b)

# ---------- 15 TRUST ----------
s=slide(); kicker(s,"Trust - the India moat"); h2(s,"The reason a police force can actually buy this.",sz=27)
card(s,0.6,1.9,6.0,2.9)
tb(s,0.85,2.05,5.6,2.6,[
 [("Roads, never persons.",13,BLUE,True,FONT),(" Corridor-level only; plates dropped (PII).",13,INK,False,FONT)],
 [("Demand, not enforcement.",13,BLUE,True,FONT),(" No PredPol feedback loop.",13,INK,False,FONT)],
 [("Assist, not decide.",13,BLUE,True,FONT),(" HITL approve/edit on every action.",13,INK,False,FONT)],
],sp=1.5)
card(s,6.75,1.9,6.0,2.9)
tb(s,7.0,2.05,5.6,2.6,[
 [("Hash-chain audit",13,BLUE,True,FONT),(" - every rec + decision, RTI / court-ready.",13,INK,False,FONT)],
 [("Confidence + abstain + override-with-reason",13,BLUE,True,FONT),(" per card.",13,INK,False,FONT)],
 [("DPDP 2023 §17(1)(c) + §8",13,BLUE,True,FONT),(", data-in-India, model card published.",13,INK,False,FONT)],
],sp=1.5)
tb(s,0.6,5.1,12.1,0.7,[[("PredPol & ShotSpotter died over person-scoring and no audit. ",15,RGBColor(0x37,0x41,0x51),False,FONT),("We designed against both.",15,BLUE,True,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 16 COMPETITION ----------
s=slide(); kicker(s,"Competition"); h2(s,"Everyone watches. We deploy.")
rows=[("System","What it does","Praharī's edge"),
 ("ASTraM (Arcadis)","Descriptive · 15-min alerts","We are the prescriptive layer on top"),
 ("Mappls / TomTom","Reroute drivers","We deploy police, pre-emptively"),
 ("PredPol / ShotSpotter","Score persons (banned)","Places-only, audited, DPDP-safe"),
 ("GRAND-VISION (research)","DL→MIP deploy (Singapore)","Indian, vernacular-voice, on-prem, shipped")]
tbl=s.shapes.add_table(len(rows),3,I(0.6),I(1.9),I(12.1),I(3.0)).table
tbl.columns[0].width=I(3.2); tbl.columns[1].width=I(4.0); tbl.columns[2].width=I(4.9)
for ri,row in enumerate(rows):
    for ci,val in enumerate(row):
        cell=tbl.cell(ri,ci); cell.fill.solid(); cell.fill.fore_color.rgb=(SOFT if ri==0 else WHITE)
        cell.margin_top=Pt(5); cell.margin_bottom=Pt(5); cell.margin_left=Pt(9)
        p=cell.text_frame.paragraphs[0]; r=p.add_run(); r.text=val; r.font.name=FONT; r.font.size=Pt(12.5)
        if ri==0: r.font.color.rgb=MUTED; r.font.bold=True; r.font.size=Pt(10.5)
        elif ci==2: r.font.color.rgb=GREEN; r.font.bold=True
        else: r.font.color.rgb=INK
tb(s,0.6,5.25,12.1,0.6,[[("Axis: predictive × deployment-action - we sit alone, top-right.",15,RGBColor(0x37,0x41,0x51),False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 17 GTM ----------
s=slide(); kicker(s,"Go-to-market & model"); h2(s,"Land on ASTraM. Expand to the nation.")
steps=["ASTraM MoU","1 corridor pilot","Bengaluru city","100 Smart Cities + state police","BMTC · disaster · crowd ops"]
x=0.6
for i,t in enumerate(steps):
    bg=LBLUEBG if i==0 else (INK if i==4 else SOFT); fg=BLUE if i==0 else (WHITE if i==4 else INK)
    c=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,I(x),I(1.95),I(2.18),I(0.95)); c.fill.solid(); c.fill.fore_color.rgb=bg; c.line.color.rgb=(BLUE if bg==LBLUEBG else LINE); c.line.width=Pt(1.3); c.shadow.inherit=False
    tf=c.text_frame; tf.word_wrap=True; p=tf.paragraphs[0]; p.alignment=PP_ALIGN.CENTER; r=p.add_run(); r.text=t; r.font.size=Pt(10.5); r.font.bold=True; r.font.color.rgb=fg; r.font.name=FONT
    if i<4: tb(s,x+2.18,2.1,0.42,0.6,[[("→",20,BLUE,True,FONT)]])
    x+=2.55
card(s,0.6,3.4,6.0,1.7); tb(s,0.8,3.52,5.6,0.4,[[("Business model",14,INK,True,FONT)]])
tb(s,0.8,3.95,5.6,1.1,[[("Per-city annual SaaS (police + municipal + Smart-City funds) · per-seat field app · integration/MoU revenue · data-platform upsell. Via GeM procurement.",11,MUTED,False,FONT)]],sp=1.05)
card(s,6.75,3.4,6.0,1.7); tb(s,6.95,3.52,5.6,0.4,[[("Why it sticks",14,INK,True,FONT)]])
tb(s,6.95,3.95,5.6,1.1,[[("Lives in daily ops + immutable audit = high switching cost. Complement, don't replace - zero new hardware.",11,MUTED,False,FONT)]],sp=1.05)
tb(s,0.6,5.4,12.1,0.6,[[("Wedge = officer usefulness, not surveillance.",15,RGBColor(0x37,0x41,0x51),False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 18 ROADMAP ----------
s=slide(); kicker(s,"Roadmap"); h2(s,"From shipped demo to national OS.")
items=[("Contest ✅","Shipped, offline. Forecast + OR + live replay + voice + audit.",True),("Finale","Mappls live · real-LLM grounding · full voice · anomaly agent.",False),("Production","ASTraM MoU · CCTV VLM · RAG SOPs · multi-city · MeghRaj.",False),("Category","The public-safety deployment OS for every Indian city.",False)]
for i,(t,d,hl) in enumerate(items):
    x=0.6+i*3.1
    card(s,x,2.0,2.9,2.6,fill=(BLUE if hl else SOFT),border=(None if hl else LINE))
    tb(s,x+0.22,2.18,2.5,0.5,[[(t,15,(WHITE if hl else INK),True,FONT)]])
    tb(s,x+0.22,2.75,2.5,1.7,[[(d,11,(RGBColor(0xE6,0xEC,0xFF) if hl else MUTED),False,FONT)]],sp=1.1)

# ---------- 19 TEAM ----------
s=slide(); kicker(s,"The team"); h2(s,"notGRPO  ·  IIIT Gwalior")
members=[("RR","Ronit Raj","TEAM LEADER",True),("KS","Khushi Singh","MEMBER",False),("VK","Vibhor Kumar","MEMBER",False),("JT","Jaipreeth Tiruvaipati","MEMBER",False)]
for i,(ini,nm,role,lead) in enumerate(members):
    x=0.6+i*3.1
    card(s,x,2.0,2.9,2.7,fill=(BLUE if lead else SOFT),border=(None if lead else LINE))
    cx=x+(2.9-1.1)/2
    o=s.shapes.add_shape(MSO_SHAPE.OVAL,I(cx),I(2.3),I(1.1),I(1.1))
    o.fill.solid(); o.fill.fore_color.rgb=(WHITE if lead else LBLUEBG); o.line.fill.background(); o.shadow.inherit=False
    otf=o.text_frame; otf.word_wrap=False; otf.vertical_anchor=MSO_ANCHOR.MIDDLE
    op=otf.paragraphs[0]; op.alignment=PP_ALIGN.CENTER; orun=op.add_run(); orun.text=ini; orun.font.size=Pt(22); orun.font.bold=True; orun.font.color.rgb=BLUE; orun.font.name=FONT
    nsz=14 if len(nm)<16 else 12
    tb(s,x+0.1,3.6,2.7,0.45,[[(nm,nsz,(WHITE if lead else INK),True,FONT)]],align=PP_ALIGN.CENTER)
    tb(s,x+0.1,4.1,2.7,0.35,[[(role,10,(RGBColor(0xD8,0xE3,0xFF) if lead else MUTED),True,MONO)]],align=PP_ALIGN.CENTER)
tb(s,0.6,5.3,12.1,0.6,[[("Team Leader - Ronit Raj  ·  dev.ronitraj@gmail.com",15,RGBColor(0x37,0x41,0x51),False,FONT)]],align=PP_ALIGN.CENTER)

# ---------- 20 CLOSE ----------
s=slide(BLUE)
kicker(s,"The vision",RGBColor(0xBF,0xD2,0xFF))
tb(s,0.6,1.5,11.5,2.0,[[("Every Indian city, pre-positioned",40,WHITE,True,FONT)],[("before the crisis - not after.",40,WHITE,True,FONT)]],sp=1.05)
tb(s,0.6,3.9,10,1.0,[[("In the officer's own language. With a human in command. On sovereign soil.",18,RGBColor(0xE6,0xEC,0xFF),False,FONT)]],sp=1.2)
tb(s,0.6,5.1,11,0.9,[[("Praharī · प्रहरी",34,WHITE,True,FONT)]])
tb(s,0.6,6.2,11,0.5,[[("thisisprahari.vercel.app · Theme 2 · BTP × Flipkart",13,RGBColor(0xBF,0xD2,0xFF),False,MONO)]])

out=os.path.join(HERE,"Prahari_Deck.pptx"); prs.save(out)
print("SAVED", out, len(prs.slides.__iter__.__self__._sldIdLst), "slides")
