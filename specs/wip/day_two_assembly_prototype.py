"""Prototype: documentary spine from the service DSL."""
import json, sys
from pathlib import Path
from lxml import etree
from opensiddur.importer.marmorstein_rosh_hashanah_2 import PROJECTS, IDENTIFIER, BOOK
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import header_factory, compare, pretty_lines, recipe_units
from opensiddur.importer.marmorstein_rosh_hashanah_2.rows import folios
from opensiddur.importer.scan.authoring import element, normalized_xml, TEI, XML
from opensiddur.importer.util.internet_archive import page_image_url
import difflib

S=Path("sourcetexts/sources")/BOOK; P=Path("opensiddur-projects/project")
FOL=folios(S)
NOTE_TYPE={"instruction":"instruction","editorial_note":"description"}

class Spine:
    def __init__(self, recipe, lang):
        self.lang=lang; self.project=PROJECTS[lang]
        self.units={u["stem"]:u for u in recipe_units(recipe)}
        self.notes={}
        for n in recipe.get("unassigned",[]):
            self.notes.setdefault(n["key"],[]).append(n)
        self.page=None
    def transclude(self, parent, target, end=None):
        a={"type":"external","target":target+"@"+self.project}
        if end: a["targetEnd"]=end
        element(parent,"j:transclude",**a)
    def notes_step(self, parent, keys):
        for k in keys:
            for n in self.notes.get(k,[]):
                if n["witness"]!=self.lang or n["kind"] not in NOTE_TYPE: continue
                if self.page is not None and n["scan"]!=self.page:
                    element(parent,"pb",ed="1965",n=FOL[n["scan"]],facs=page_image_url(IDENTIFIER,n["scan"]-1,size=""))
                self.page=n["scan"]
                note=element(parent,"note",n["text"],type=NOTE_TYPE[n["kind"]])
                note.set(XML+"lang",n["language"])
                note.set("facs",page_image_url(IDENTIFIER,n["scan"]-1,size=""))
    def steps(self, parent, steps):
        for s in steps:
            if isinstance(s,str):
                u=self.units.get(s)
                if u is None: raise KeyError(s)
                if u["languages"].get(self.lang): self.transclude(parent,u["urn"])
            elif "notes" in s: self.notes_step(parent,s["notes"])
            elif "module" in s:
                u=self.units[s["module"]]
                if u["languages"].get(self.lang):
                    self.transclude(parent,u["urn"]+"/"+s["part"], u["urn"]+"/"+s["targetEnd"] if s.get("targetEnd") else None)
            elif "steps" in s: self.group(parent,s)
            else: print("UNHANDLED",s)
    def group(self, parent, g, heading_urn=None):
        if g.get("expanded_only"): return
        div=element(parent,"div"); div.set(XML+"id",g["id"])
        if g.get("heading"): self.transclude(div, self.heading_urns[g["heading"]])
        self.steps(div,g["steps"])

def build(recipe, key, urn, title, heading_urns, lang):
    sp=Spine(recipe,lang); sp.heading_urns=heading_urns
    root,body=header_factory()(lang, PROJECTS[lang], title[lang], urn)
    div=element(body,"div",corresp=urn); div.set(XML+"id",key)
    sp.group(div, recipe["service"][key])
    return root

r=json.load(open(S/"batches/teqiot_s190_s223/production_recipe.json"))
H={"shofar_heading":"urn:x-opensiddur:text:siddur:rosh_hashanah/day_two/shofar/heading","torah_return_heading":"urn:x-opensiddur:text:siddur:rosh_hashanah/day_two/torah/return/heading","musaf_heading":"urn:x-opensiddur:text:siddur:rosh_hashanah/day_two/musaf/heading"}
for key,urn,title in [("shofar_order","urn:x-opensiddur:text:siddur:rosh_hashanah/day_two/shofar",{"he":"סֵֽדֶר הַתְּקִיעוֹת.","en":"Prayer before the Shofar:"}),
                      ("torah_return_order","urn:x-opensiddur:text:siddur:rosh_hashanah/day_two/torah/return",None)]:
    for lang in ("he","en"):
        path=P/PROJECTS[lang]/(key+".xml")
        com=path.read_text()
        t=title or {l:etree.fromstring(com.encode()).findtext(".//{%s}title"%TEI) for l in ("he","en")}
        if title is None: t={lang:etree.fromstring(com.encode()).findtext(".//{%s}title"%TEI)}
        b=normalized_xml(build(r,key,urn,t,H,lang))
        st=compare(b,com); print(key,lang,st)
        if st!="equal": print("".join(difflib.unified_diff(pretty_lines(com),pretty_lines(b),n=0))[:2500])
