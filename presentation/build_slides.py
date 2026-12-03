"""Build the professor's eight-slide business presentation from tracked results.

Run AFTER python main.py:
    python -m pip install python-pptx==1.0.2
    python presentation/build_slides.py

The PPTX is generated (not hand-edited) to keep graphics and figures traceable.
"""
from pathlib import Path
import csv
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "presentation" / "eu_cars_business.pptx"
FIG = ROOT / "results" / "figures"

def load_results():
    """Load displayed numbers from regenerated model tables, never hardcode them."""
    tables = ROOT / "results" / "tables"
    with (tables / "gaps.csv").open(newline="", encoding="utf-8") as handle:
        gaps = list(csv.DictReader(handle))
    with (tables / "sensitivity.csv").open(newline="", encoding="utf-8") as handle:
        sensitivity = list(csv.DictReader(handle))
    with (tables / "decomposition.csv").open(newline="", encoding="utf-8") as handle:
        decomp = list(csv.DictReader(handle))
    def select(rows, **filters):
        match = [r for r in rows if all(r.get(k) == str(v) for k, v in filters.items())]
        if len(match) != 1:
            raise ValueError(f"Expected one model result for {filters}, got {len(match)}")
        return match[0]
    values = {}
    for key in ("slow", "steps", "cps"):
        row = select(gaps, year=2030, scenario=key, benchmark_type="EU target in force")
        values[key] = float(row["co2_median"])
        values[key + "_meet"] = float(row["p_meet"]) * 100
    new = select(sensitivity, year=2030, scenario="steps", variant="phev_new_rules")
    values["new_meet"] = float(new["p_meet_in_force"]) * 100
    for variant, key in [("baseline", "base"), ("phev_new_rules", "blanket"),
                         ("phev_freeze_half", "half"), ("phev_freeze_all", "all")]:
        for yr in (2028, 2029, 2030):
            row = select(sensitivity, year=yr, scenario="steps", variant=variant)
            values[f"{key}_{yr}"] = float(row["median"])
    observed = [r for r in decomp if r["comparison"] == "observed"
                and r["from_year"] == "2021" and r["to_year"] == "2025"
                and r["lever"] == "electrification"]
    if len(observed) != 2:
        raise ValueError("Missing 2021–2025 electrification decomposition")
    values["observed_elec"] = sum(float(r["share_of_change"]) for r in observed) * 100
    projected = [r for r in decomp if r["comparison"] == "projected"
                 and r["scenario"] == "steps" and r["from_year"] == "2025"
                 and r["to_year"] == "2030" and r["lever"] == "electrification"]
    if len(projected) != 2:
        raise ValueError("Missing STEPS electrification decomposition")
    values["steps_elec"] = sum(float(r["share_of_change"]) for r in projected) * 100
    return values

RESULTS = load_results()
NAVY = RGBColor(9, 43, 62)
TEAL = RGBColor(0, 101, 105)
WHITE = RGBColor(255, 255, 255)
DARK = RGBColor(23, 40, 50)
GREY = RGBColor(88, 106, 113)
PALE = RGBColor(242, 247, 248)
ORANGE = RGBColor(222, 113, 56)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

def rect(slide, left, top, width, height, color, rounded=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape

def textbox(slide, text, x, y, w, h, size=20, color=DARK, bold=False, align=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_top = Inches(0.04)
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        run.font.name = "Aptos"
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
        p.space_after = Pt(11)
        if align is not None:
            p.alignment = align
    return box

def frame(title, page, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, 13.333, 0.18, TEAL)
    textbox(slide, title, 0.65, 0.42, 12, 0.65, 30, NAVY, True)
    if subtitle:
        textbox(slide, subtitle, 0.69, 1.08, 12, 0.4, 15, GREY)
    rect(slide, 0.65, 7.07, 12, 0.02, RGBColor(215, 225, 228))
    textbox(slide, "Research & Emerging Topics in Data Science | Climate Data Scientist", 0.7, 7.13, 11.6, .25, 10, GREY)
    textbox(slide, f"{page}/8", 12.22, 7.12, .5, .25, 10, GREY)
    return slide

def panel(slide, x, y, w, h, title, body, accent=TEAL):
    rect(slide, x, y, w, h, PALE, rounded=True)
    rect(slide, x + .2, y + .25, .055, .38, accent)
    textbox(slide, title, x + .38, y + .24, w - .6, .52, 20, NAVY, True)
    textbox(slide, body, x + .28, y + .88, w - .55, h - 1.0, 17, DARK)

def stat_bar(slide, label, value, x, y, width, max_value=100, accent=TEAL):
    """Native PowerPoint bars: readable on a projection screen and editable."""
    textbox(slide, label, x, y, width * .59, .46, 19, NAVY, True)
    rect(slide, x + width*.60, y+.1, width*.30, .30, RGBColor(225, 233, 235), True)
    rect(slide, x + width*.60, y+.1, width*.30*max(0,min(value/max_value,1)), .30, accent, True)
    textbox(slide, f"{value:.0f}%", x + width*.91, y-.01, width*.09, .55, 19, NAVY, True)

def figure(slide, filename, x, y, w, h):
    path = FIG / filename
    if not path.exists():
        raise FileNotFoundError(f"Run python main.py first: {path}")
    from PIL import Image
    with Image.open(path) as im:
        ratio = im.width / im.height
    avail = w / h
    if ratio > avail:
        out_w, out_h = w, w / ratio
    else:
        out_w, out_h = h * ratio, h
    slide.shapes.add_picture(str(path), Inches(x + (w - out_w)/2),
                             Inches(y + (h - out_h)/2), width=Inches(out_w), height=Inches(out_h))

# Slide 1
s = prs.slides.add_slide(prs.slide_layouts[6])
rect(s, 0, 0, 13.333, 7.5, NAVY)
rect(s, .72, 1.15, .12, 3.5, ORANGE)
textbox(s, "Can the EU new-car market\nmeet its CO₂ targets?", 1.18, 1.32, 11.1, 1.95, 38, WHITE, True)
textbox(s, "A reproducible, scenario-based climate data science pipeline", 1.23, 3.75, 10.6, .7, 23, RGBColor(190, 228, 230))
textbox(s, "Climate Data Scientist  |  EEA + IEA + EU standards\nCentraleSupélec–ESSEC AIDAMS  •  December 2026", 1.23, 5.85, 10.5, .8, 15, WHITE)

# Slide 2
s=frame("The business question",2,"What decisions can better climate data support?")
panel(s,.7,1.72,5.85,3.8,"2030: 49.5 g CO₂/km","The EU target refers to official average new-car tailpipe emissions. The market must accelerate decarbonisation.",TEAL)
panel(s,6.8,1.72,5.85,3.8,"2035: 0 g CO₂/km","Current law is stricter than the Commission's proposed relaxation. We model both as distinct benchmarks.",ORANGE)
textbox(s,"Our value: convert fragmented public data into repeatable, auditable pathways.",1.0,6.0,11.3,.55,22,NAVY,True,PP_ALIGN.CENTER)

# Slide 3
s=frame("Traceable data inputs",3,"Inputs are reusable datasets, not unrecorded spreadsheet assumptions")
panel(s,.7,1.63,3.85,3.85,"EEA monitoring","EU-27 registrations, 2010–2025. Weight CO₂, mass and power by registration counts; 2025 is provisional.")
panel(s,4.76,1.63,3.85,3.85,"IEA scenarios","Global EV Outlook 2026: EU history, Europe projections and ~7 million EU electric cars in STEPS 2030.")
panel(s,8.83,1.63,3.8,3.85,"EU standards","Regulated fleet benchmarks in g/km plus the proposed 2035 relaxation, clearly separated by legal status.")
textbox(s,"Data lineage: data/README.md  •  config.yaml  •  results/run_info.json",.9,6.1,11.7,.45,18,TEAL,True,PP_ALIGN.CENTER)

# Slide 4
s=frame("Automated research, not a one-off notebook",4,"Recreate forecasts, decomposition, checks, and figures with one command")
nodes=[("PUBLIC DATA","EEA + IEA + law"),("CLEANING","EU-27 + powertrains"),("MODELLING","3 scenarios × 5,000 draws"),("OUTPUTS","Tables + figures + provenance")]
for i,(head,body) in enumerate(nodes):
    x=.58+i*3.2
    rect(s,x,2.1,2.95,2.05,PALE,True)
    textbox(s,head,x+.2,2.45,2.5,.4,19,TEAL,True)
    textbox(s,body,x+.2,3.05,2.5,.9,16,DARK)
    if i<3: textbox(s,"→",x+2.99,2.73,.27,.55,23,ORANGE,True)
rect(s,1.0,4.82,11.35,.86,NAVY,True)
textbox(s,"python main.py    •    python -m pytest -q",1.3,5.02,10.75,.45,22,WHITE,True,PP_ALIGN.CENTER)
textbox(s,"Modular src/ code  |  Fixed seed  |  Tests  |  Reusable configuration",1.0,6.1,11.3,.45,18,GREY,False,PP_ALIGN.CENTER)

# Slide 5
s=frame("2030 projections: policy pathways matter",5,"Forecasts are conditional simulations, not calibrated compliance probabilities")
figure(s,"fig_uncertainty_paper.png",.62,1.58,8.4,4.95)
panel(s,9.3,1.72,3.35,4.62,"2030 medians",f"Slow: {RESULTS['slow']:.1f} g/km\nSTEPS: {RESULTS['steps']:.1f} g/km\nCPS: {RESULTS['cps']:.1f} g/km\n\nEU target: 49.5 g/km")
textbox(s,"Caution: 2030 EV shares are reconstructed/assumed, not probability forecasts supplied by the IEA.",.85,6.58,11.8,.4,14,GREY)

# Slide 6
s=frame("What explains the CO₂ decline?",6,"Exact Shapley decomposition of the powertrain-mix accounting identity")
panel(s,.7,1.73,11.9,4.52,"Shapley attribution", "Contribution of electrification to the change in average CO₂:")
stat_bar(s,"Observed 2021–2025",RESULTS["observed_elec"],1.15,3.08,10.65)
stat_bar(s,"STEPS 2025–2030",RESULTS["steps_elec"],1.15,4.08,10.65,accent=ORANGE)
textbox(s,"Remaining contributions: cleaner combustion and plug-in hybrids.",1.17,5.25,10.7,.45,18,GREY)
textbox(s,"Model: CO₂ = EV share × PHEV fraction × PHEV CO₂ + combustion share × combustion CO₂",.79,6.53,11.8,.45,15,GREY)

# Slide 7
s=frame("Uncertainty can reverse the conclusion",7,"Audit the assumptions—not only the central estimate")
panel(s,.70,1.61,5.80,3.02,"2025 PHEV test values",f"2030 STEPS: {RESULTS['base_2030']:.1f} g/km\n{RESULTS['steps_meet']:.0f}% of simulated draws meet 49.5 g/km",TEAL)
panel(s,6.76,1.61,5.82,3.02,"Illustrative blanket multiplier",f"2030 STEPS: {RESULTS['blanket_2030']:.1f} g/km\n{RESULTS['new_meet']:.0f}% of simulated draws meet 49.5 g/km",ORANGE)
textbox(s,"2029 PHEV draft exemption: effect lasts only through 2029",.84,4.93,11.6,.47,21,NAVY,True)
textbox(s,f"No exemption: {RESULTS['blanket_2029']:.1f}  |  50% eligible: {RESULTS['half_2029']:.1f}  |  100% eligible: {RESULTS['all_2029']:.1f} g/km",.90,5.56,11.5,.51,18,TEAL,True)
textbox(s,"Illustrative eligibility fractions—not measured fleet shares. All cases converge again in 2030.",.83,6.42,11.6,.42,15,GREY)

# Slide 8
s=frame("Climate Data Scientist: the value delivered",8,"A workflow decision-makers can rerun and challenge")
panel(s,.74,1.63,5.84,4.62,"Operational deliverable","One entry point: main.py\nTracked input datasets\nVersioned Python modules\nAutomated reproducibility tests\nExportable tables and figures")
panel(s,6.79,1.63,5.85,4.62,"Limits and next decision","Only two held-out years in back-test.\n2035 EU path is model extrapolation.\nPHEV testing and market size matter.\nCosts are indicative, not actual fines.\nNext: monitor EV registrations and rules.",ORANGE)
textbox(s,"Reproduce, inspect, adapt: github.com/camille-tanguy/eu-cars-co2-pathways",.96,6.5,11.45,.42,17,TEAL,True,PP_ALIGN.CENTER)

assert len(prs.slides) == 8
OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(f"Saved {OUT} ({len(prs.slides)} slides, {OUT.stat().st_size:,} bytes)")
