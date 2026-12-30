# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Small standard-library Research UI for browsing the local research workspace."""
from __future__ import annotations

import functools
import html
import json
import urllib.error
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.research_material_manager import ResearchMaterialManager
from remgu.research_ui_handler import ResearchUIRequestHandler


class ResearchUIServer:
    """Render a local overview of materials, proposals and hypotheses."""

    def __init__(self, base_path: str | Path = ".research", host: str = "127.0.0.1",
                 port: int = 8765) -> None:
        """Configure the local UI server and its workspace.

        Args:
            base_path: Research workspace directory containing the knowledge store.
            host: Interface address; loopback is the safe default.
            port: TCP port to bind, where zero asks the operating system to choose one.

        Returns:
            None: Stores the server configuration.
        """
        self.base_path = Path(base_path)
        self.host = host
        self.port = port
        self.store = KnowledgeStore(self.base_path)
        self.site_path = self.base_path / "research-ui"

    def build_page(self, material_id: str | None = None) -> Path:
        """Build a searchable, filterable Research UI with graph and review controls.

        Args:
            material_id: Optional material ID to highlight in the page.

        Returns:
            Path: Path to the generated HTML entry page.
        """
        self.site_path.mkdir(parents=True, exist_ok=True)
        material_records = {str(item.get("id")): item for item in self.store.list("paper")}
        discovery_records = ResearchMaterialManager(self.base_path).list()
        for item in discovery_records:
            material_records.setdefault(str(item.get("id")), item)
        sections = [
            ("Materials", [material_records[key] for key in sorted(material_records)], "title", "material"),
            ("Proposals", self.store.list("proposal"), "id", "proposal"),
            ("Ontology concepts", self.store.list("concept"), "name", "concept"),
            ("Ontology relations", self.store.list("relation"), "predicate", "relation"),
            ("Hypotheses and notes", self.store.list("hypothesis"), "text", "hypothesis"),
        ]
        content = []
        for title, records, label_field, record_type in sections:
            rows = []
            for record in records:
                record_id = str(record.get("id", ""))
                label = str(record.get(label_field) or record_id)
                status = str(record.get("status") or record.get("type") or "")
                selected = " selected" if material_id and record_id == material_id else ""
                searchable = html.escape(" ".join(str(value) for value in record.values()), quote=True)
                summary_text = (self._material_summary(record) if record_type == "material"
                                else self._record_summary(record))
                summary = html.escape(summary_text)
                details_text = (self._material_details(record) if record_type == "material"
                                else self._record_details(record))
                actions = ""
                if record_type == "proposal":
                    payload = record.get("payload") or {}
                    proposal_entities = payload.get("entities", []) if isinstance(payload, dict) else []
                    for proposal_entity in proposal_entities:
                        if not isinstance(proposal_entity, dict) or not proposal_entity.get("id"):
                            continue
                        item_id = str(proposal_entity.get("id"))
                        item_type = str(proposal_entity.get("type", "entity"))
                        actions += (f'<div class="candidate"><span>Proposal item: '
                                    f'{html.escape(item_type)} · {html.escape(item_id)}</span>'
                                    f'<button data-proposal-review="accept" data-proposal="{html.escape(record_id, quote=True)}" '
                                    f'data-item="{html.escape(item_id, quote=True)}">Accept item</button>'
                                    f'<button data-proposal-review="reject" data-proposal="{html.escape(record_id, quote=True)}" '
                                    f'data-item="{html.escape(item_id, quote=True)}">Reject item</button></div>')
                    for concept_id, candidates in (record.get("match_candidates") or {}).items():
                        for candidate in candidates:
                            candidate_id = str(candidate.get("candidate_id", ""))
                            candidate_name = html.escape(str(candidate.get("name") or candidate_id))
                            candidate_status = html.escape(str(candidate.get("decision", "pending")))
                            actions += (f'<div class="candidate"><span>{html.escape(str(concept_id))} → '
                                        f'{candidate_name} · score {float(candidate.get("score", 0)):.3f} · '
                                        f'{candidate_status}</span>'
                                        f'<button data-review="accept" data-proposal="{html.escape(record_id, quote=True)}" '
                                        f'data-concept="{html.escape(str(concept_id), quote=True)}" '
                                        f'data-candidate="{html.escape(candidate_id, quote=True)}">Accept</button>'
                                        f'<button data-review="reject" data-proposal="{html.escape(record_id, quote=True)}" '
                                        f'data-concept="{html.escape(str(concept_id), quote=True)}" '
                                        f'data-candidate="{html.escape(candidate_id, quote=True)}">Reject</button>'
                                        f'<button data-review="create_relation" data-proposal="{html.escape(record_id, quote=True)}" '
                                        f'data-concept="{html.escape(str(concept_id), quote=True)}" '
                                        f'data-candidate="{html.escape(candidate_id, quote=True)}">Create relation</button></div>')
                rows.append(
                    f'<li class="record{selected}" data-type="{record_type}" data-status="{html.escape(status, quote=True)}" data-search="{searchable}">'
                    f'<details><summary><strong>{html.escape(label)}</strong>'
                    f'<span>{html.escape(record_id)} · {html.escape(status)}</span></summary>'
                    f'<p>{summary}</p>{actions}<pre>{html.escape(details_text)}</pre>'
                    f'</details></li>'
                )
            if not rows:
                rows.append("<li class=empty>No records yet.</li>")
            content.append(f'<section data-section="{record_type}"><h2>{html.escape(title)} '
                           f'<small>({len(records)})</small></h2><ul>{"".join(rows)}</ul></section>')
        selected_note = (f"<p class=notice>Selected material: {html.escape(material_id)}</p>" if material_id else "")
        graph = self._graph_markup()
        page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReMgu Research</title><style>
:root{color-scheme:light dark;font:15px system-ui,sans-serif}body{max-width:1280px;margin:2rem auto;padding:0 1.2rem;line-height:1.5}
h1{margin-bottom:.2rem}p.sub{color:gray;margin-top:0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1rem}
section,.panel{border:1px solid #8886;border-radius:12px;padding:1rem;min-width:0}ul{padding-left:1.2rem}li{margin:.65rem 0;overflow-wrap:anywhere}
li span{display:block;color:gray;font-size:.88rem}.selected{background:#8882;border-radius:6px;padding:.3rem}.empty{color:gray}.notice{font-weight:600}
summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:22rem;overflow:auto;background:#8881;padding:.7rem;border-radius:6px}
input,select,button{font:inherit;padding:.55rem;border:1px solid #8888;border-radius:7px;margin:.2rem}button{cursor:pointer}button:hover{background:#8883}
.toolbar{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin:1rem 0}.candidate{border-top:1px solid #8884;padding:.5rem 0;display:flex;align-items:center;gap:.4rem;flex-wrap:wrap}
.candidate span{flex:1;min-width:180px}.pager{display:flex;gap:.5rem;align-items:center}.graph{width:100%;height:auto;max-height:340px}.graph line{stroke:#888;stroke-width:1.5}.graph circle{fill:#7896bb}.graph text{font-size:11px;fill:currentColor}.graph .edge-label{font-size:9px}
#notice{min-height:1.5rem;color:gray}.research-section{margin:1rem 0;padding:1rem;border:1px solid #8884;border-radius:12px;background:transparent}.research-section h3{margin:.1rem 0 .65rem}.research-item{padding:.55rem .7rem;margin:.45rem 0;border-left:2px solid #7896bb;background:#88808;border-radius:5px}.research-item p{margin:.25rem 0;white-space:pre-wrap}.muted,.review-status{color:gray;font-size:.9rem}.key-contribution{background:#7896bb12;border-color:#7896bb55}.key-contribution p:last-child{font-size:1.05rem;margin:.2rem 0}.eyebrow{font-size:.72rem;letter-spacing:.09em;font-weight:700;color:gray;margin:0 0 .4rem}.overview-list{padding-left:1.25rem;margin:.4rem 0}.overview-list li{margin:.45rem 0;line-height:1.45}.technical-details{margin-top:.7rem;border-top:1px solid #8883;padding-top:.55rem}.technical-details>summary{color:gray;font-size:.9rem}.technical-details pre{font-size:.82rem} .concept-map-section{overflow:hidden}.concept-map{width:100%;height:auto;max-height:none;display:block;overflow:visible}.concept-map-controls{display:flex;justify-content:flex-end;gap:.4rem;margin:.2rem 0}.concept-map-controls button{font-size:.85rem}.overview-list li[hidden]{display:none}.overview-extra[hidden]{display:none}.research-section[data-focus-section][hidden]{display:none}.concept-map .concept-edge{fill:none;stroke:#71839a;stroke-width:1.7;opacity:.82}.concept-map .edge-label{font-size:10px;fill:currentColor;text-anchor:middle;pointer-events:none}.concept-map .edge-label-bg{fill:Canvas;stroke:#8493a7;stroke-width:.8;opacity:.97}.concept-map .edge-label-group{cursor:pointer}.concept-map .edge-label-group:focus .edge-label-bg{stroke:#2563eb;stroke-width:2}.concept-map .edge-hit{fill:none;stroke:transparent;stroke-width:13px;cursor:pointer}.concept-node{cursor:pointer;outline:none}.concept-node rect{fill:#7896bb16;stroke:#7896bb;stroke-width:1.7;rx:11;transition:fill .16s,stroke-width .16s,filter .16s}.concept-node:hover rect,.concept-node:focus rect,.concept-node.is-active rect{fill:#7896bb38;stroke-width:2.8;filter:drop-shadow(0 2px 4px #7896bb44)}.concept-node text{font-size:12px;font-weight:600;fill:currentColor;pointer-events:none;text-anchor:middle}.concept-node .node-rank{font-size:9px;font-weight:500;opacity:.65}.concept-preview{height:142px;min-height:142px;max-height:142px;box-sizing:border-box;overflow:auto;padding:.75rem;margin:.4rem 0 .8rem;border-radius:8px;background:#8881;line-height:1.45}.concept-preview p{margin:.35rem 0}.concept-preview blockquote{margin:.45rem 0;padding-left:.65rem;border-left:2px solid #7896bb;color:inherit}.concept-preview .muted{font-size:.82rem}.overview-list li.concept-highlight{background:#7896bb20;outline:1px solid #7896bb66;border-radius:7px;padding:.5rem .65rem;transition:background .18s,outline .18s}.overview-list li.concept-highlight mark{background:#f2d87988;color:inherit;border-radius:3px}.concept-map-legend{display:flex;gap:.8rem;flex-wrap:wrap;font-size:.82rem;color:gray}

.synthesis-map{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}.synthesis-nodes{display:contents}.synthesis-node{min-height:54px;border:1px solid #9ca3af;border-radius:10px;background:#f8fafc;padding:10px;text-align:left;cursor:pointer}.synthesis-node:hover,.synthesis-node.selected{border-color:#2563eb;background:#eff6ff}.synthesis-detail{grid-column:1/-1;min-height:80px}.research-section details{margin:8px 0}.research-section details>summary{cursor:pointer;font-weight:600;padding:8px 0}.research-section blockquote{border-left:3px solid #94a3b8;padding-left:10px;color:#475569}
</style></head><body data-selected-material="__SELECTED_MATERIAL__"><h1>ReMgu Research</h1><p class="sub">Local research workspace · records remain in your .research directory.</p>
""" + selected_note + """
<div class="toolbar"><label>Search <input id="record-search" type="search" placeholder="Title, ID, status or keyword"></label>
<label>Type <select id="type-filter"><option value="">All types</option><option value="material">Materials</option><option value="proposal">Proposals</option><option value="concept">Concepts</option><option value="relation">Relations</option><option value="hypothesis">Hypotheses</option></select></label>
<label>Status <input id="status-filter" placeholder="Any status"></label>
<label>Per page <select id="page-size"><option>10</option><option selected>25</option><option>50</option><option>100</option></select></label></div>
<p id="notice" role="status"></p><div class="panel" id="entity-card" aria-live="polite"><h2>Research card</h2><p>Select any record to open its connected sources, claims, results, relations and hypotheses.</p></div><div class="panel"><h2>Research notes</h2><p id="note-context">No card selected. Open a material, concept or relation to attach a note automatically.</p><textarea id="new-note-text" rows="3" style="width:95%" placeholder="Research question, hypothesis, observation or experiment idea"></textarea><select id="new-note-type"><option value="hypothesis">Hypothesis</option><option value="question">Question</option><option value="observation">Observation</option><option value="comment">Comment</option><option value="criticism">Criticism</option><option value="experiment_idea">Experiment idea</option></select><label>Additional material ID <input id="note-material" placeholder="Optional"></label><label>Concept ID <input id="note-concept" placeholder="Optional"></label><label>Relation ID <input id="note-relation" placeholder="Optional"></label><button id="create-note">Create note</button></div>
<div class="panel" id="simulator-panel"><h2>Simulator</h2><p>Run the built-in graph-dependency simulation in this Research workspace. Results are saved under <code>simulations/</code>.</p><label>Experiment ID <input id="sim-id" value="research-ui-run"></label><label>Hypothesis <input id="sim-hypothesis" value="Removing the critical bridge reduces prediction accuracy"></label><label>Seed <input id="sim-seed" type="number" value="0"></label><label>Community A <input id="sim-a" type="number" min="1" value="5"></label><label>Community B <input id="sim-b" type="number" min="1" value="5"></label><label>Edge probability <input id="sim-edge" type="number" min="0" max="1" step="0.05" value="0.6"></label><button id="sim-run">Run simulation</button><div id="sim-result" role="status">No simulation run in this session.</div></div><div class="panel"><h2>Workspace records</h2><div id="record-results" aria-live="polite"></div></div><div class="panel"><h2>Ontology graph · current local records</h2><div class="toolbar"><button id="graph-zoom-in">Zoom in</button><button id="graph-zoom-out">Zoom out</button><button id="graph-reset">Reset view</button><input id="graph-concept" placeholder="Concept ID to expand"><input id="graph-search" placeholder="Filter node text"><input id="graph-relation" placeholder="Relation type"><input id="graph-node-type" placeholder="Node type"><input id="graph-status" placeholder="Status"><input id="graph-provenance" placeholder="Provenance filter"><label>Depth <select id="graph-depth"><option>1</option><option selected>2</option><option>3</option></select></label><button id="graph-expand">Apply graph filters</button></div><div id="graph-details" role="status"></div><div id="graph-groups" class="toolbar" aria-label="Graph groups"></div>""" + graph + """</div>
<div class="panel"><h2>LLM usage</h2><p>Completed requests, token usage and known costs from the existing request queue.</p><label>From <input id="usage-since" type="date"></label><label>Through <input id="usage-until" type="date"></label><button id="usage-load">Refresh usage</button><div id="usage-results">Usage has not been loaded yet.</div></div>
<div class="panel"><h2>Related literature</h2><p>Choose a registered material to rank other local publications using shared concepts, relations, methods and domain.</p>
<select id="literature-material"><option value="">Select a material…</option>""" + "".join(
            f'<option value="{html.escape(str(item.get("id", "")), quote=True)}">{html.escape(str(item.get("title") or item.get("id")))}</option>'
            for item in material_records.values()) + """</select><input id="literature-type" placeholder="Material type"><input id="literature-year-from" type="number" placeholder="Year from"><input id="literature-year-to" type="number" placeholder="Year to"><button id="literature-load">Rank related publications</button><div id="literature-results"></div></div>
<div class="grid" id="static-records">""" + "".join(content) + """</div>
<div class="pager"><button id="previous-page">Previous</button><span id="page-label"></span><button id="next-page">Next</button></div>
<script>
const search=document.getElementById('record-search'),typeFilter=document.getElementById('type-filter'),statusFilter=document.getElementById('status-filter'),pageSize=document.getElementById('page-size');
let page=0,total=0;const results=document.getElementById('record-results');
let activeEntity={type:null,id:null};
function renderSynthesis(panel,synthesis){
const wrap=document.createElement('section');wrap.className='research-section ai-synthesis-section';const heading=document.createElement('h3');heading.textContent='AI research synthesis';wrap.append(heading);
const note=document.createElement('p');note.className='muted';note.textContent='LLM-generated interpretation grounded in the paper and local knowledge. It is not a verbatim author claim.';wrap.append(note);
if(synthesis.key_contribution){const contribution=document.createElement('article');contribution.className='research-item';const strong=document.createElement('strong');strong.textContent='Key contribution';const text=document.createElement('p');text.textContent=formatMathText(synthesis.key_contribution);contribution.append(strong,text);wrap.append(contribution);}
if(synthesis.executive_summary){const summary=document.createElement('p');summary.textContent=formatMathText(synthesis.executive_summary);wrap.append(summary);}
const sections=[['Main ideas','ranked_ideas'],['Methods','methods'],['Datasets','datasets'],['Results','results'],['Limitations','limitations'],['Connections to other papers','cross_paper_connections'],['Potential contradictions','contradictions'],['Open questions','open_questions']];sections.forEach(([label,key])=>{const items=synthesis[key]||[];if(!items.length)return;const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent=label+' ('+items.length+')';details.append(summary);items.forEach(item=>{const card=document.createElement('article');card.className='research-item';if(typeof item==='string'){card.textContent=formatMathText(item);}else{const title=document.createElement('strong');title.textContent=item.title||item.name||item.topic||item.target_title||label;card.append(title);['explanation','assessment','evidence','statement_a','statement_b','source_excerpt'].forEach(key=>{if(!item[key])return;const p=document.createElement('p');p.textContent=formatMathText(item[key]);card.append(p);});if(item.importance){const rank=document.createElement('small');rank.textContent='Importance: '+item.importance+'/5';card.append(rank);}if(item.confidence!==undefined){const confidence=document.createElement('small');confidence.textContent=' · Match confidence: '+Math.round(item.confidence*100)+'%';card.append(confidence);}}details.append(card);});wrap.append(details);});
const provenance=document.createElement('details');const summary=document.createElement('summary');summary.textContent='Synthesis provenance';provenance.append(summary);const meta=document.createElement('p');meta.textContent='Generated: '+(synthesis.generated_at||'unknown')+' · Provider: '+(synthesis.provider||'unknown')+' · Model: '+(synthesis.model||'unknown')+' · Request: '+(synthesis.request_id||'');provenance.append(meta);wrap.append(provenance);panel.insertBefore(wrap,panel.children[0]||null);
}
function reviewText(value){if(value===null||value===undefined)return '';if(typeof value==='string'||typeof value==='number'||typeof value==='boolean')return String(value);if(Array.isArray(value))return value.map(reviewText).filter(Boolean).join('\\n');return Object.entries(value).map(([key,item])=>key.replaceAll('_',' ')+': '+reviewText(item)).join('\\n');}
function cleanText(value){if(value===null||value===undefined)return '';if(typeof value==='string'||typeof value==='number')return String(value).trim();return reviewText(value).trim();}
function uniqueItems(items,keyFn){const seen=new Set();return (items||[]).filter(item=>{if(!item)return false;const key=keyFn(item);if(seen.has(key))return false;seen.add(key);return true;});}
function formatMathText(value){const subscript={'0':'₀','1':'₁','2':'₂','3':'₃','4':'₄','5':'₅','6':'₆','7':'₇','8':'₈','9':'₉','+':'₊','-':'₋','=':'₌','(':'₍',')':'₎','a':'ₐ','e':'ₑ','h':'ₕ','i':'ᵢ','j':'ⱼ','k':'ₖ','l':'ₗ','m':'ₘ','n':'ₙ','o':'ₒ','p':'ₚ','r':'ᵣ','s':'ₛ','t':'ₜ','u':'ᵤ','v':'ᵥ','x':'ₓ'};return String(value||'').replace(/([A-Za-zΑ-Ωα-ω])_\\{?([A-Za-z0-9+-]+)\\}?/g,(match,base,index)=>{const converted=Array.from(index).map(char=>subscript[char]).join('');return converted&&converted.length===Array.from(index).length?base+converted:match;}).replace(/\\^\\{?([0-9+-]+)\\}?/g,(match,index)=>{const superscript={'0':'⁰','1':'¹','2':'²','3':'³','4':'⁴','5':'⁵','6':'⁶','7':'⁷','8':'⁸','9':'⁹','+':'⁺','-':'⁻'};const converted=Array.from(index).map(char=>superscript[char]).join('');return converted&&converted.length===Array.from(index).length?converted:match;});}
function addCompactSection(panel,heading,items,emptyText){const section=document.createElement('section');section.className='research-section';const title=document.createElement('h3');title.textContent=heading;section.append(title);const usable=uniqueItems(items||[],item=>cleanText(item.text||item.name||item.hypothesis||item.method||item.result||item.dataset||item.id).toLowerCase());if(!usable.length){const empty=document.createElement('p');empty.className='muted';empty.textContent=emptyText||'Not reported in the available analysis.';section.append(empty);}else{const list=document.createElement('ul');list.className='overview-list';usable.forEach((item,index)=>{const li=document.createElement('li');if(index>=5){li.classList.add('overview-extra');li.hidden=true;}const main=cleanText(item.text||item.name||item.hypothesis||item.method||item.result||item.dataset||item.id);const description=cleanText(item.description||item.definition||item.summary||item.value||item.task);li.textContent=formatMathText(main+(description&&description.toLowerCase()!==main.toLowerCase()?': '+description:''));li.dataset.originalText=li.textContent;list.append(li);});section.append(list);if(usable.length>5){const count=document.createElement('p');count.className='muted';count.textContent='+'+(usable.length-5)+' more items';section.append(count);}const details=document.createElement('details');details.className='technical-details';const summary=document.createElement('summary');summary.textContent='Show all details ('+usable.length+')';details.append(summary);usable.forEach(item=>{const block=document.createElement('article');block.className='research-item';Object.entries(item).forEach(([key,value])=>{if(value===null||value===undefined||value===''||['evidence','provenance','source_id','created_by','review_status','status','type'].includes(key))return;const line=document.createElement('p'),label=document.createElement('strong');label.textContent=key.replaceAll('_',' ')+': ';line.append(label,document.createTextNode(formatMathText(reviewText(value))));block.append(line);});const provenance=item.evidence||item.provenance||item.source_id||item.created_by||item.review_status||item.status||item.type;if(provenance){const extra=document.createElement('details');const extraTitle=document.createElement('summary');extraTitle.textContent='Source and extraction metadata';const pre=document.createElement('pre');pre.textContent=reviewText(provenance);extra.append(extraTitle,pre);block.append(extra);}details.append(block);});section.append(details);}panel.append(section);return section;}
function renderConceptMap(panel,all,relations){
const section=document.createElement('section');section.className='research-section concept-map-section';
const heading=document.createElement('h3');heading.textContent='Concept map';section.append(heading);
const allowed=['concept','method','algorithm','architecture','operator','metric','dataset'];
const candidates=uniqueItems(all.filter(item=>allowed.includes(item.type)),item=>item.type+':'+item.id);
const relationList=uniqueItems((relations||[]).map(rel=>({raw:rel,source:String(rel.source?.id||rel.source||rel.source_id||''),target:String(rel.target?.id||rel.target||rel.target_id||''),predicate:cleanText(rel.predicate||rel.relation_type||rel.type||'related to')})).filter(rel=>rel.source&&rel.target&&rel.source!==rel.target),rel=>rel.source+'|'+rel.predicate.toLowerCase()+'|'+rel.target);
const degree=new Map();relationList.forEach(rel=>{degree.set(rel.source,(degree.get(rel.source)||0)+1);degree.set(rel.target,(degree.get(rel.target)||0)+1);});
const score=item=>{const explicit=Number(item.importance||item.relevance||item.salience||0);const central=degree.get(String(item.id))||0;return Math.max(0,Math.min(5,explicit))*2+Math.min(central,8)*1.1+(item.type==='concept'?1:0);};
const ranked=candidates.slice().sort((a,b)=>(degree.get(String(b.id))||0)-(degree.get(String(a.id))||0)||score(b)-score(a)||cleanText(a.name||a.id).localeCompare(cleanText(b.name||b.id)));
const selected=ranked.slice(0,10),selectedIds=new Set(selected.map(item=>String(item.id)));
const visibleRelations=relationList.filter(rel=>selectedIds.has(rel.source)&&selectedIds.has(rel.target));
const names=new Map(all.map(item=>[String(item.id),cleanText(item.name||item.text||item.id)]));
const preview=document.createElement('div');preview.className='concept-preview';preview.setAttribute('aria-live','polite');
const initial=document.createElement('span');initial.className='muted';initial.textContent='Hover to preview. Click a concept to keep its related article sections in focus.';preview.append(initial);section.append(preview);
const controls=document.createElement('div');controls.className='concept-map-controls';
const clearButton=document.createElement('button');clearButton.type='button';clearButton.textContent='Show all sections';clearButton.addEventListener('click',()=>{pinnedConcept=null;resetConceptFocus();});controls.append(clearButton);section.append(controls);
if(!selected.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='No concepts or methods are linked to this article yet.';section.append(empty);panel.append(section);return;}
const width=1120,marginX=42,marginY=58,columnGap=54,rowGap=142,columns=3;
const nodeData=selected.map(item=>{const name=cleanText(item.name||item.text||item.id);const words=name.split(/\\s+/);const lines=[];let line='';words.forEach(word=>{const candidate=line?line+' '+word:word;if(candidate.length>19&&line){lines.push(line);line=word;}else line=candidate;});if(line)lines.push(line);while(lines.length>2){lines[1]=lines.slice(1).join(' ');lines.length=2;}const importance=Math.max(1,Math.min(5,Number(item.importance)||Math.round(score(item)/3)||1));const scale=.88+importance*.045;const maxLine=Math.max(...lines.map(value=>value.length));const w=Math.max(148,Math.min(250,(maxLine*7.1+34)*scale));const h=(lines.length===1?66:78)*scale;return {item,id:String(item.id),name,lines,w,h,importance,degree:degree.get(String(item.id))||0,x:0,y:0};});
nodeData.sort((a,b)=>(b.degree>0)-(a.degree>0)||b.degree-a.degree||b.importance-a.importance||a.name.localeCompare(b.name));
const connected=nodeData.filter(node=>node.degree>0),isolated=nodeData.filter(node=>node.degree===0);const connectedRows=Math.max(1,Math.ceil(connected.length/columns));const isolatedRows=isolated.length?Math.ceil(isolated.length/columns):0;const height=marginY+connectedRows*rowGap+isolatedRows*rowGap+visibleRelations.length*25+115;
const columnWidth=(width-2*marginX)/columns;
nodeData.forEach((node,index)=>{const group=node.degree>0?connected:isolated;const groupIndex=group.indexOf(node);const row=node.degree>0?Math.floor(groupIndex/columns):connectedRows+Math.floor(groupIndex/columns);const col=groupIndex%columns;node.x=marginX+columnWidth*col+columnWidth/2;node.y=marginY+row*rowGap+48;});
const byId=new Map(nodeData.map(node=>[node.id,node]));
const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 '+width+' '+height);svg.setAttribute('class','concept-map');svg.setAttribute('role','group');svg.setAttribute('aria-label','Interactive article concept map');
const defs=document.createElementNS(svg.namespaceURI,'defs'),marker=document.createElementNS(svg.namespaceURI,'marker');marker.setAttribute('id','concept-arrow-marker');marker.setAttribute('viewBox','0 0 10 10');marker.setAttribute('refX','9');marker.setAttribute('refY','5');marker.setAttribute('markerWidth','7');marker.setAttribute('markerHeight','7');marker.setAttribute('orient','auto');const arrow=document.createElementNS(svg.namespaceURI,'path');arrow.setAttribute('d','M 0 0 L 10 5 L 0 10 z');arrow.setAttribute('fill','#71839a');marker.append(arrow);defs.append(marker);svg.append(defs);
const boundary=(node,dx,dy)=>{const scale=1/Math.max(Math.abs(dx)/(node.w/2),Math.abs(dy)/(node.h/2),.0001);return {x:node.x+dx*scale,y:node.y+dy*scale};};
const rectsOverlap=(a,b,pad=0)=>Math.abs(a.x-b.x)<(a.w+b.w)/2+pad&&Math.abs(a.y-b.y)<(a.h+b.h)/2+pad;
const labelBoxes=[];
const relationPaths=[],occupiedEdgePoints=[];
visibleRelations.forEach((rel,index)=>{const a=byId.get(rel.source),b=byId.get(rel.target);if(!a||!b)return;const dx=b.x-a.x,dy=b.y-a.y;const start=boundary(a,dx,dy),finish=boundary(b,-dx,-dy);const norm=Math.max(1,Math.hypot(dx,dy));const bends=[0,42,-42,68,-68,96,-96,128,-128];let route=null;for(const bend of bends){const mx=(start.x+finish.x)/2-(dy/norm)*bend,my=(start.y+finish.y)/2+(dx/norm)*bend;let blocked=false;const samples=[];for(let sample=1;sample<10;sample++){const t=sample/10,u=1-t;const px=u*u*start.x+2*u*t*mx+t*t*finish.x,py=u*u*start.y+2*u*t*my+t*t*finish.y;samples.push({x:px,y:py});if(nodeData.some(node=>node.id!==a.id&&node.id!==b.id&&Math.abs(px-node.x)<node.w/2+7&&Math.abs(py-node.y)<node.h/2+7)||occupiedEdgePoints.some(point=>Math.hypot(px-point.x,py-point.y)<15)){blocked=true;break;}}if(!blocked){route={mx,my,bend,samples};break;}}if(!route){const laneY=Math.min(start.y,finish.y)-82-(index%3)*22;route={mx:(start.x+finish.x)/2,my:laneY,bend:0,samples:[]};}const mx=route.mx,my=route.my;const acceptedSamples=route.samples||[];if(!acceptedSamples.length){for(let sample=1;sample<10;sample++){const t=sample/10,u=1-t;acceptedSamples.push({x:u*u*start.x+2*u*t*mx+t*t*finish.x,y:u*u*start.y+2*u*t*my+t*t*finish.y});}}occupiedEdgePoints.push(...acceptedSamples);const d=`M ${start.x} ${start.y} Q ${mx} ${my} ${finish.x} ${finish.y}`;const labelX=(start.x+2*mx+finish.x)/4,labelY=(start.y+2*my+finish.y)/4;relationPaths.push({rel,a,b,d,mx,my,labelX,labelY,dx,dy,index});});
const showRelation=rel=>{preview.replaceChildren();const title=document.createElement('strong');title.textContent=(names.get(rel.source)||rel.source)+' — '+rel.predicate+' → '+(names.get(rel.target)||rel.target);const desc=document.createElement('p');desc.textContent=formatMathText(cleanText(rel.raw.description||rel.raw.summary||rel.raw.explanation)||'This relation is recorded in the article analysis.');preview.append(title,desc);if(rel.raw.evidence||rel.raw.source_excerpt){const excerpt=document.createElement('blockquote');excerpt.textContent=formatMathText(cleanText(rel.raw.source_excerpt||rel.raw.evidence));preview.append(excerpt);}};
relationPaths.forEach(edge=>{const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',edge.d);path.setAttribute('class','concept-edge');path.setAttribute('marker-end','url(#concept-arrow-marker)');svg.append(path);const hit=document.createElementNS(svg.namespaceURI,'path');hit.setAttribute('d',edge.d);hit.setAttribute('class','edge-hit');hit.setAttribute('tabindex','0');hit.setAttribute('role','button');hit.setAttribute('aria-label',edge.rel.predicate+' from '+edge.a.name+' to '+edge.b.name);hit.addEventListener('mouseenter',()=>showRelation(edge.rel));hit.addEventListener('focus',()=>showRelation(edge.rel));hit.addEventListener('click',()=>showRelation(edge.rel));hit.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();showRelation(edge.rel);}});svg.append(hit);});
relationPaths.forEach(edge=>{const labelText=edge.rel.predicate.length>27?edge.rel.predicate.slice(0,25)+'…':edge.rel.predicate;const labelWidth=Math.max(58,labelText.length*6.2+16),labelHeight=22;const norm=Math.max(1,Math.hypot(edge.dx,edge.dy)),nx=-edge.dy/norm,ny=edge.dx/norm;const candidates=[0,24,-24,42,-42,62,-62,82,-82].map(offset=>({x:edge.labelX+nx*offset,y:edge.labelY+ny*offset}));let position=null;for(const candidate of candidates){const box={x:candidate.x,y:candidate.y,w:labelWidth,h:labelHeight};const hitsNode=nodeData.some(node=>rectsOverlap(box,node,9));const hitsLabel=labelBoxes.some(other=>rectsOverlap(box,other,5));if(!hitsNode&&!hitsLabel){position=candidate;labelBoxes.push(box);break;}}if(!position){const fallbackIndex=labelBoxes.length;position={x:width/2,y:height-28-fallbackIndex*24};labelBoxes.push({x:position.x,y:position.y,w:labelWidth,h:labelHeight});}const group=document.createElementNS(svg.namespaceURI,'g');group.setAttribute('class','edge-label-group');const bg=document.createElementNS(svg.namespaceURI,'rect');bg.setAttribute('x',position.x-labelWidth/2);bg.setAttribute('y',position.y-labelHeight/2);bg.setAttribute('width',labelWidth);bg.setAttribute('height',labelHeight);bg.setAttribute('rx','7');bg.setAttribute('class','edge-label-bg');const label=document.createElementNS(svg.namespaceURI,'text');label.setAttribute('x',position.x);label.setAttribute('y',position.y+4);label.setAttribute('class','edge-label');label.textContent=labelText;group.append(bg,label);group.addEventListener('mouseenter',()=>showRelation(edge.rel));group.addEventListener('focus',()=>showRelation(edge.rel));group.setAttribute('tabindex','0');group.setAttribute('role','button');group.setAttribute('aria-label',edge.rel.predicate);group.addEventListener('click',()=>showRelation(edge.rel));svg.append(group);});
const normalizeTerm=value=>cleanText(value).toLocaleLowerCase().replace(/[\u2010-\u2015]/g,'-').replace(/\\s+/g,' ').trim();
const getTerms=node=>uniqueItems([node.name,...(Array.isArray(node.item.aliases)?node.item.aliases:[]),...(Array.isArray(node.item.alternatives)?node.item.alternatives:[])].map(normalizeTerm).filter(term=>term.length>2),term=>term);
const markTerm=(element,terms)=>{const text=element.textContent,lower=text.toLocaleLowerCase();const isWordChar=char=>!!char&&(char.toLocaleLowerCase()!==char.toLocaleUpperCase()||'0123456789'.includes(char));let match=null;for(const term of terms.slice().sort((a,b)=>b.length-a.length)){let index=lower.indexOf(term);while(index>=0){const before=text[index-1]||'',after=text[index+term.length]||'';if(!isWordChar(before)&&!isWordChar(after)){match={index,length:term.length};break;}index=lower.indexOf(term,index+1);}if(match)break;}if(!match)return false;element.replaceChildren(document.createTextNode(text.slice(0,match.index)));const mark=document.createElement('mark');mark.textContent=text.slice(match.index,match.index+match.length);element.append(mark,document.createTextNode(text.slice(match.index+match.length)));return true;};
let pinnedConcept=null;
const resetConceptFocus=()=>{document.querySelectorAll('.overview-list li').forEach(li=>{li.hidden=li.classList.contains('overview-extra');li.classList.remove('concept-highlight');li.replaceChildren(document.createTextNode(li.dataset.originalText||li.textContent));});document.querySelectorAll('.research-section[data-focus-section]').forEach(section=>{section.hidden=false;});svg.querySelectorAll('.concept-node').forEach(node=>node.classList.remove('is-active'));};
const applyConceptFocus=node=>{resetConceptFocus();const terms=getTerms(node);document.querySelectorAll('.research-section').forEach(articleSection=>{if(articleSection===section||articleSection.classList.contains('ai-synthesis-section'))return;const items=Array.from(articleSection.querySelectorAll('.overview-list li'));if(!items.length)return;let matches=0;items.forEach(li=>{const text=li.dataset.originalText||li.textContent;li.dataset.originalText=text;li.replaceChildren(document.createTextNode(text));const found=markTerm(li,terms);li.hidden=!found;if(found){matches++;li.classList.add('concept-highlight');}});articleSection.hidden=matches===0;articleSection.dataset.focusSection='true';});};
nodeData.forEach(node=>{const group=document.createElementNS(svg.namespaceURI,'g');group.setAttribute('class','concept-node');group.setAttribute('tabindex','0');group.setAttribute('role','button');group.setAttribute('aria-label',node.name+', importance '+node.importance+' of 5');group.dataset.conceptId=node.id;const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('x',node.x-node.w/2);rect.setAttribute('y',node.y-node.h/2);rect.setAttribute('width',node.w);rect.setAttribute('height',node.h);rect.setAttribute('rx','11');rect.style.strokeWidth=String(1.3+node.importance*.22);group.append(rect);node.lines.forEach((line,index)=>{const text=document.createElementNS(svg.namespaceURI,'text');text.setAttribute('x',node.x);text.setAttribute('y',node.y+(node.lines.length===1?0: -7+(index*16)));text.textContent=line;group.append(text);});const rank=document.createElementNS(svg.namespaceURI,'text');rank.setAttribute('x',node.x);rank.setAttribute('y',node.y+node.h/2-8);rank.setAttribute('class','node-rank');rank.textContent='Importance '+node.importance+'/5';group.append(rank);const show=()=>{if(pinnedConcept&&pinnedConcept.id!==node.id)return;applyConceptFocus(node);svg.querySelectorAll('.concept-node').forEach(element=>element.classList.toggle('is-active',element===group));preview.replaceChildren();const title=document.createElement('strong');title.textContent=node.name;const desc=document.createElement('p');desc.textContent=formatMathText(cleanText(node.item.definition||node.item.description||node.item.summary||node.item.text)||'No article-specific explanation was extracted for this item.');preview.append(title,desc);if(node.item.source_excerpt){const excerpt=document.createElement('blockquote');excerpt.textContent=formatMathText(cleanText(node.item.source_excerpt));preview.append(excerpt);}const related=visibleRelations.filter(rel=>rel.source===node.id||rel.target===node.id);if(related.length){const rels=document.createElement('p');rels.className='muted';rels.textContent=related.slice(0,5).map(rel=>(names.get(rel.source)||rel.source)+' — '+rel.predicate+' → '+(names.get(rel.target)||rel.target)).join(' · ');preview.append(rels);}else{const note=document.createElement('p');note.className='muted';note.textContent='No connected relations are available for this concept in the current article graph.';preview.append(note);}};group.addEventListener('mouseenter',show);group.addEventListener('focus',show);group.addEventListener('click',()=>{if(pinnedConcept&&pinnedConcept.id===node.id){pinnedConcept=null;resetConceptFocus();}else{pinnedConcept=node;show();}});group.addEventListener('mouseleave',()=>{if(!pinnedConcept)resetConceptFocus();});group.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();group.click();}});svg.append(group);});
section.append(svg);const legend=document.createElement('p');legend.className='muted';legend.textContent='Showing '+nodeData.length+' prioritized concepts, '+visibleRelations.length+' labeled relations. Isolated concepts are grouped below connected concepts.';section.append(legend);panel.append(section);
}

function renderResearchReview(panel,review){const summary=review.summary||{},metadata=review.metadata||{},entities=[...(review.entities||[]),...(review.linked_entities||[])];const unique=new Map();entities.forEach(item=>{if(item&&item.id)unique.set(item.type+':'+item.id,item);});const all=[...unique.values()];const byType=type=>all.filter(item=>item.type===type);const status=review.proposal_status||'unknown';if(review.synthesis){const synthesisNodes=Array.isArray(review.synthesis.concept_map)?review.synthesis.concept_map:[];const nameToId=new Map(all.map(item=>[cleanText(item.name||item.text||item.id).toLowerCase(),String(item.id)]));synthesisNodes.forEach((item,index)=>{if(!item||typeof item!=='object')return;const name=cleanText(item.name||item.title);if(!name)return;let id=nameToId.get(name.toLowerCase());if(!id){id='synthesis:'+name.toLowerCase();const nodeType=['concept','method','algorithm','architecture','operator','metric','dataset'].includes(item.type)?item.type:'concept';all.push({id,name,type:nodeType,definition:item.explanation||'',description:item.explanation||'',source_excerpt:item.source_excerpt||'',importance:item.importance||3});nameToId.set(name.toLowerCase(),id);}else{const existing=all.find(candidate=>String(candidate.id)===id);if(existing){existing.definition=item.explanation||existing.definition||'';existing.description=item.explanation||existing.description||'';existing.source_excerpt=item.source_excerpt||existing.source_excerpt||'';existing.importance=item.importance||existing.importance||3;}}});const synthesisRelations=[];synthesisNodes.forEach(item=>{if(!item||typeof item!=='object')return;const source=nameToId.get(cleanText(item.name||item.title).toLowerCase());(Array.isArray(item.relations)?item.relations:[]).forEach(relation=>{const target=nameToId.get(cleanText(relation.target).toLowerCase());if(source&&target)synthesisRelations.push({source,target,predicate:relation.predicate||'related to',description:relation.explanation||relation.source_excerpt||''});});});review.synthesis_article_relations=synthesisRelations;}const title=document.createElement('p');title.className='review-status';title.textContent='Research overview · '+(review.proposals_count||0)+' analysis version(s)';panel.append(title);if(review.synthesis)renderSynthesis(panel,review.synthesis);
const contribution=cleanText(review.synthesis?.key_contribution?'':summary.key_idea||review.short_explanation||summary.contribution);if(contribution){const hero=document.createElement('section');hero.className='research-section key-contribution';const label=document.createElement('p');label.className='eyebrow';label.textContent='KEY CONTRIBUTION';const text=document.createElement('p');text.textContent=contribution;hero.append(label,text);panel.append(hero);}
renderConceptMap(panel,all,byType('relation').concat(review.synthesis_article_relations||[]));
const claims=uniqueItems(byType('claim'),item=>cleanText(item.text||item.name).toLowerCase());const hypotheses=uniqueItems(byType('hypothesis'),item=>cleanText(item.text||item.name).toLowerCase());const keyIdeas=[];if(summary.key_idea)keyIdeas.push({text:summary.key_idea});claims.forEach(item=>keyIdeas.push({text:item.text||item.name||item.id,source:item.evidence||item.provenance}));hypotheses.forEach(item=>keyIdeas.push({text:item.text||item.name||item.id,status:item.status}));addCompactSection(panel,'Main ideas and hypotheses',keyIdeas,'No explicit hypothesis or key idea was extracted.');
const methods=byType('method').concat(byType('algorithm'),byType('architecture'),byType('operator'));const methodItems=[];if(summary.method)methodItems.push({name:'Method summary',description:summary.method});if(summary.architecture)methodItems.push({name:'Architecture',description:summary.architecture});methods.forEach(item=>methodItems.push({name:item.name||item.id,description:item.description||item.summary||item.role,evidence:item.evidence||item.provenance,type:item.type}));addCompactSection(panel,'Methods and architecture',methodItems,'No method description is available in this analysis.');
const experiments=Array.isArray(review.experiments)?review.experiments:[];const datasetItems=experiments.filter(item=>item&&item.dataset).map(item=>({name:item.dataset,task:item.task,split:item.split,conditions:item.conditions,evidence:item.evidence}));byType('dataset').forEach(item=>datasetItems.push({name:item.name||item.id,description:item.description,evidence:item.evidence||item.provenance}));addCompactSection(panel,'Datasets and experimental setup',datasetItems,'No dataset or experimental setup was reported.');
const resultItems=experiments.map(item=>({name:item.metric||item.task||item.dataset||'Experiment result',baseline:item.baseline,baseline_value:item.baseline_value,proposed_value:item.proposed_value,reported_delta:item.reported_delta,calculated_delta:item.calculated_delta,ablation:item.ablation,evidence:item.evidence}));byType('result').forEach(item=>resultItems.push({name:item.name||item.text||item.id,description:item.description||item.value,metric:item.metric,evidence:item.evidence||item.provenance}));addCompactSection(panel,'Results and findings',resultItems,'No quantitative or qualitative results were extracted.');
const concepts=byType('concept').map(item=>({name:item.name||item.id,description:item.definition||item.description,status:item.status,evidence:item.evidence||item.provenance}));addCompactSection(panel,'Key concepts',concepts,'No concepts are linked to this article yet.');
const relations=byType('relation');const relationDetails=document.createElement('details');relationDetails.className='technical-details';const relationSummary=document.createElement('summary');relationSummary.textContent='All extracted relations ('+relations.length+')';relationDetails.append(relationSummary);const relationList=document.createElement('ul');relationList.className='overview-list';relations.forEach(item=>{const source=item.source?.id||item.source||item.source_id||'Unknown';const target=item.target?.id||item.target||item.target_id||'Unknown';const relationText=(all.find(entity=>String(entity.id)===String(source))?.name||source)+' — '+(item.predicate||item.relation_type||'related to')+' → '+(all.find(entity=>String(entity.id)===String(target))?.name||target);const listItem=document.createElement('li');listItem.textContent=relationText;listItem.dataset.originalText=relationText;relationList.append(listItem);const row=document.createElement('p');row.textContent=relationText;relationDetails.append(row);});const relSection=document.createElement('section');relSection.className='research-section';const relTitle=document.createElement('h3');relTitle.textContent='Relations';relSection.append(relTitle);if(relations.length)relSection.append(relationList,relationDetails);else{const empty=document.createElement('p');empty.className='muted';empty.textContent='No article-specific relations are available.';relSection.append(empty);}panel.append(relSection);
const reviewDetails=document.createElement('details');reviewDetails.className='technical-details';const reviewSummary=document.createElement('summary');reviewSummary.textContent='Full analysis, evidence and source metadata';reviewDetails.append(reviewSummary);const critical=review.critical_review||{};const supplemental={analysis_status:review.analysis_status,critical_review:critical,author_abstract:metadata.author_abstract,key_formulas:review.key_formulas,proposal_status:status,proposal_id:review.proposal_id};const pre=document.createElement('pre');pre.textContent=reviewText(supplemental)||'No additional review details.';reviewDetails.append(pre);panel.append(reviewDetails);}
async function openEntityCard(entityType,entityId){activeEntity={type:entityType,id:entityId};document.getElementById('note-context').textContent='New note will be linked to '+entityType+' '+entityId;const panel=document.getElementById('entity-card');panel.replaceChildren();const heading=document.createElement('h2');heading.textContent='Loading '+entityType+'/'+entityId;panel.append(heading);try{const response=await fetch('/api/entity/'+encodeURIComponent(entityType)+'/'+encodeURIComponent(entityId));const data=await response.json();if(!response.ok)throw new Error(data.error||'Could not load entity');panel.replaceChildren();const title=document.createElement('h2');title.textContent=(data.entity.title||data.entity.name||data.entity.text||data.entity.id)+' · '+data.entity_type;panel.append(title);if(data.research_review){renderResearchReview(panel,data.research_review);if(entityType==='paper'||entityType==='material'){const synthButton=document.createElement('button');synthButton.type='button';synthButton.textContent=data.research_review.synthesis?'Regenerate AI synthesis':'Generate AI synthesis';const privateConsent=document.createElement('label');privateConsent.className='muted';const consent=document.createElement('input');consent.type='checkbox';consent.checked=false;privateConsent.append(consent,document.createTextNode(' I explicitly allow sending this private paper and related private workspace context to an external LLM provider'));if(data.entity.visibility==='private')panel.insertBefore(privateConsent,panel.children[1]||null);synthButton.onclick=async()=>{synthButton.disabled=true;synthButton.textContent='Synthesizing…';try{const result=await fetch('/api/paper-synthesis',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({paper_id:entityId,force:!!data.research_review.synthesis,allow_private_external:consent.checked})});const body=await result.json();if(!result.ok)throw new Error(body.error||'Synthesis failed');await openEntityCard(entityType,entityId);}catch(error){synthButton.textContent='Retry AI synthesis';const message=document.createElement('p');message.className='muted';message.textContent=error.message;synthButton.after(message);}finally{synthButton.disabled=false;}};panel.insertBefore(synthButton,panel.children[1]||null);}}else{const detail=document.createElement('pre');detail.textContent=JSON.stringify(data.entity,null,2);panel.append(detail);}const linksTitle=document.createElement('h3');linksTitle.textContent='Connected records ('+data.links.length+')';panel.append(linksTitle);if(!data.links.length){const empty=document.createElement('p');empty.textContent='No linked records were found in the local knowledge store.';panel.append(empty);}data.links.forEach(link=>{const button=document.createElement('button');button.type='button';button.textContent=link.type+': '+link.title+' · '+link.relationship;button.onclick=()=>openEntityCard(link.type,link.id);panel.append(button);});const url=new URL(location.href);url.searchParams.set('entity_type',entityType);url.searchParams.set('entity_id',entityId);history.replaceState(null,'',url);}catch(error){panel.textContent=error.message;}}
async function refresh(){const size=Number(pageSize.value),params=new URLSearchParams({q:search.value,type:typeFilter.value,status:statusFilter.value,offset:String(page*size),limit:String(size),sort:'title'});try{const response=await fetch('/api/records?'+params);const data=await response.json();if(!response.ok)throw new Error(data.error||'Could not load records');total=data.total;results.innerHTML='';if(!data.records.length){results.textContent='No matching records.';}data.records.forEach(record=>{const article=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('pre');summary.textContent=(record.title||record.name||record.text||record.id)+' · '+record.id+' · '+(record.status||record.type||'');body.textContent=JSON.stringify(record,null,2);article.append(summary);const openCard=document.createElement('button');openCard.type='button';openCard.textContent='Open connected card';openCard.onclick=()=>openEntityCard(record._ui_type==='material'?'paper':record._ui_type,record.id);article.append(openCard,body);if(record._ui_type==='hypothesis'){const edit=document.createElement('textarea'),save=document.createElement('button'),remove=document.createElement('button');edit.value=record.text||'';edit.rows=2;save.textContent='Save note';save.onclick=async()=>{const response=await fetch('/api/hypothesis/'+encodeURIComponent(record.id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:edit.value})});const data=await response.json();document.getElementById('notice').textContent=response.ok?'Note saved.':data.error;refresh();};remove.textContent='Delete note';remove.onclick=async()=>{if(!confirm('Delete this research note?'))return;const response=await fetch('/api/hypothesis/'+encodeURIComponent(record.id),{method:'DELETE'});document.getElementById('notice').textContent=response.ok?'Note deleted.':'Could not delete note.';refresh();};const status=document.createElement('select');['idea','under_investigation','needs_evidence','supported','rejected','archived'].forEach(value=>{const option=document.createElement('option');option.value=value;option.textContent=value;status.appendChild(option);});status.value=record.status||'idea';const saveStatus=document.createElement('button');saveStatus.textContent='Update status';saveStatus.onclick=async()=>{const response=await fetch('/api/hypothesis/'+encodeURIComponent(record.id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:status.value,interpretation:['supported','rejected'].includes(status.value)?prompt('Add the interpretation required for this status:'):undefined})});const data=await response.json();document.getElementById('notice').textContent=response.ok?'Status updated.':data.error;refresh();};const linkType=document.createElement('select');['paper','concept','relation','claim','result'].forEach(value=>{const option=document.createElement('option');option.value=value;option.textContent=value;linkType.appendChild(option);});const linkId=document.createElement('input');linkId.placeholder='Existing entity ID';const link=document.createElement('button');link.textContent='Link entity';link.onclick=async()=>{const response=await fetch('/api/hypothesis/link',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hypothesis_id:record.id,entity_type:linkType.value,entity_id:linkId.value.trim()})});const data=await response.json();document.getElementById('notice').textContent=response.ok?'Entity linked.':data.error;refresh();};article.append(edit,save,remove,status,saveStatus,linkType,linkId,link);}if(document.body.dataset.selectedMaterial===record.id){article.open=true;}results.appendChild(article);});const pages=Math.max(1,Math.ceil(total/size));document.getElementById('page-label').textContent=`Page ${page+1} of ${pages} · ${total} records`;document.getElementById('previous-page').disabled=page===0;document.getElementById('next-page').disabled=page>=pages-1;}catch(error){results.textContent=error.message;}}
document.getElementById('create-note').onclick=async()=>{const text=document.getElementById('new-note-text').value.trim(),note_type=document.getElementById('new-note-type').value;if(!text){document.getElementById('notice').textContent='Enter note text first.';return;}const linked_materials=[],linked_concepts=[],linked_relations=[];if(activeEntity.id){if(activeEntity.type==='paper'||activeEntity.type==='material')linked_materials.push(activeEntity.id);if(activeEntity.type==='concept')linked_concepts.push(activeEntity.id);if(activeEntity.type==='relation')linked_relations.push(activeEntity.id);}const material=document.getElementById('note-material').value.trim(),concept=document.getElementById('note-concept').value.trim(),relation=document.getElementById('note-relation').value.trim();if(material)linked_materials.push(material);if(concept)linked_concepts.push(concept);if(relation)linked_relations.push(relation);try{const response=await fetch('/api/hypothesis',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,note_type,linked_materials,linked_concepts,linked_relations})});const data=await response.json();if(!response.ok)throw new Error(data.error);document.getElementById('new-note-text').value='';document.getElementById('record-search').value='';document.getElementById('status-filter').value='';typeFilter.value='hypothesis';page=0;document.getElementById('notice').textContent='Created '+data.id+' and linked it to the selected context.';refresh();}catch(error){document.getElementById('notice').textContent=error.message;}};
document.getElementById('sim-run').onclick=async()=>{const output=document.getElementById('sim-result');output.textContent='Simulation running…';try{const response=await fetch('/api/simulation/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({experiment_id:document.getElementById('sim-id').value,hypothesis:document.getElementById('sim-hypothesis').value,seed:Number(document.getElementById('sim-seed').value),nodes_a:Number(document.getElementById('sim-a').value),nodes_b:Number(document.getElementById('sim-b').value),edge_probability:Number(document.getElementById('sim-edge').value),critical_bridge:true})});const data=await response.json();if(!response.ok)throw new Error(data.error||'Simulation failed');const metrics=data.result.metrics||{};output.textContent='Status: '+data.result.status+' · Accuracy: '+metrics.accuracy+' · Correct: '+metrics.correct+'/'+metrics.count+' · Saved: '+data.path;}catch(error){output.textContent=error.message;}};
if(document.body.dataset.selectedMaterial){search.value=document.body.dataset.selectedMaterial;typeFilter.value='material';} [search,typeFilter,statusFilter,pageSize].forEach(x=>x.addEventListener('input',()=>{page=0;refresh()}));document.getElementById('previous-page').onclick=()=>{page--;refresh()};document.getElementById('next-page').onclick=()=>{page++;refresh()};refresh();const deepLink=new URLSearchParams(location.search);if(deepLink.get('entity_type')&&deepLink.get('entity_id'))openEntityCard(deepLink.get('entity_type'),deepLink.get('entity_id'));
document.querySelectorAll('[data-review]').forEach(button=>button.addEventListener('click',async()=>{const notice=document.getElementById('notice');button.disabled=true;try{const response=await fetch('/api/match/decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({proposal_id:button.dataset.proposal,concept_id:button.dataset.concept,candidate_id:button.dataset.candidate,decision:button.dataset.review})});const data=await response.json();if(!response.ok)throw new Error(data.error||'Review failed');notice.textContent=`Saved ${button.dataset.review} decision for ${button.dataset.candidate}. Reload to refresh proposal details.`;}catch(error){notice.textContent=error.message;button.disabled=false;}}));
document.querySelectorAll('[data-proposal-review]').forEach(button=>button.addEventListener('click',async()=>{const notice=document.getElementById('notice');button.disabled=true;try{const response=await fetch('/api/proposal/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({proposal_id:button.dataset.proposal,decision:button.dataset.proposalReview,item_id:button.dataset.item})});const data=await response.json();if(!response.ok)throw new Error(data.error||'Proposal review failed');notice.textContent=`Saved ${button.dataset.proposalReview} decision for ${button.dataset.item}. Reload to refresh proposal details.`;}catch(error){notice.textContent=error.message;button.disabled=false;}}));
const graph=document.getElementById('ontology-graph'),graphContent=document.getElementById('graph-content');let graphScale=1,graphX=0,graphY=0,drag=null;function applyGraphTransform(){if(graphContent)graphContent.setAttribute('transform',`translate(${graphX} ${graphY}) scale(${graphScale})`);}if(graph){graph.addEventListener('wheel',event=>{event.preventDefault();graphScale=Math.max(.5,Math.min(4,graphScale+(event.deltaY<0?.1:-.1)));applyGraphTransform();},{passive:false});graph.addEventListener('pointerdown',event=>{drag={x:event.clientX-graphX,y:event.clientY-graphY};graph.setPointerCapture(event.pointerId);});graph.addEventListener('pointermove',event=>{if(drag){graphX=event.clientX-drag.x;graphY=event.clientY-drag.y;applyGraphTransform();}});graph.addEventListener('pointerup',()=>drag=null);}document.getElementById('graph-zoom-in').onclick=()=>{graphScale=Math.min(4,graphScale+.2);applyGraphTransform();};document.getElementById('graph-zoom-out').onclick=()=>{graphScale=Math.max(.5,graphScale-.2);applyGraphTransform();};document.getElementById('graph-reset').onclick=()=>{graphScale=1;graphX=0;graphY=0;applyGraphTransform();};document.getElementById('graph-expand').onclick=async()=>{const id=document.getElementById('graph-concept').value.trim(),target=document.getElementById('graph-details'),params=new URLSearchParams({limit:'100',depth:document.getElementById('graph-depth').value,q:document.getElementById('graph-search').value,relation_type:document.getElementById('graph-relation').value,node_type:document.getElementById('graph-node-type').value,status:document.getElementById('graph-status').value,provenance:document.getElementById('graph-provenance').value});if(id)params.set('concept_id',id);try{const response=await fetch('/api/graph?'+params);const data=await response.json();if(!response.ok)throw new Error(data.error);const svg=document.getElementById('ontology-graph'),group=document.getElementById('graph-content'),groupControls=document.getElementById('graph-groups');group.replaceChildren();groupControls.replaceChildren();const hiddenGroups=new Set(),points=new Map(),cx=380,cy=165,r=Math.min(135,25+data.nodes.length*4);data.nodes.forEach((node,index)=>{const angle=2*Math.PI*index/Math.max(1,data.nodes.length);points.set(node.id,{x:cx+r*Math.cos(angle),y:cy+r*Math.sin(angle)});});data.edges.forEach(edge=>{const a=points.get(edge.source),b=points.get(edge.target);if(!a||!b)return;const line=document.createElementNS('http://www.w3.org/2000/svg','line');line.setAttribute('x1',a.x);line.setAttribute('y1',a.y);line.setAttribute('x2',b.x);line.setAttribute('y2',b.y);line.dataset.sourceGroup=edge.source_group||'';line.dataset.targetGroup=edge.target_group||'';group.appendChild(line);const label=document.createElementNS('http://www.w3.org/2000/svg','text');label.setAttribute('x',(a.x+b.x)/2);label.setAttribute('y',(a.y+b.y)/2);label.setAttribute('class','edge-label');label.dataset.sourceGroup=edge.source_group||'';label.dataset.targetGroup=edge.target_group||'';label.textContent=edge.type||'related';label.addEventListener('click',()=>target.textContent=JSON.stringify(edge,null,2));group.appendChild(label);});data.nodes.forEach(node=>{const point=points.get(node.id),circle=document.createElementNS('http://www.w3.org/2000/svg','circle');circle.setAttribute('cx',point.x);circle.setAttribute('cy',point.y);circle.setAttribute('r','8');circle.dataset.group=node.group_id||'';circle.setAttribute('tabindex','0');circle.setAttribute('role','button');circle.addEventListener('click',()=>target.textContent=JSON.stringify(node,null,2));const label=document.createElementNS('http://www.w3.org/2000/svg','text');label.setAttribute('x',point.x+11);label.setAttribute('y',point.y+4);label.dataset.group=node.group_id||'';label.textContent=(node.name||node.id).slice(0,28);group.append(circle,label);});data.groups.forEach(item=>{const control=document.createElement('button');control.type='button';control.textContent=`Hide ${item.type} · ${item.status} (${item.node_ids.length})`;control.onclick=()=>{if(hiddenGroups.has(item.id)){hiddenGroups.delete(item.id);control.textContent=`Hide ${item.type} · ${item.status} (${item.node_ids.length})`;}else{hiddenGroups.add(item.id);control.textContent=`Show ${item.type} · ${item.status} (${item.node_ids.length})`;}group.querySelectorAll('[data-group]').forEach(element=>{element.style.display=hiddenGroups.has(element.dataset.group)?'none':'';});group.querySelectorAll('[data-source-group]').forEach(element=>{element.style.display=hiddenGroups.has(element.dataset.sourceGroup)||hiddenGroups.has(element.dataset.targetGroup)?'none':'';});};groupControls.appendChild(control);});graphScale=1;graphX=0;graphY=0;applyGraphTransform();target.textContent=`Showing ${data.nodes.length} nodes and ${data.edges.length} relations. Select a node or edge for its details and evidence.`;}catch(error){target.textContent=error.message;}};
document.getElementById('usage-load').onclick=async()=>{const target=document.getElementById('usage-results');target.textContent='Loading…';try{const params=new URLSearchParams({since:document.getElementById('usage-since').value,until:document.getElementById('usage-until').value});const response=await fetch('/api/llm/usage?'+params);const data=await response.json();if(!response.ok)throw new Error(data.error||'Usage request failed');target.textContent=`Completed requests: ${data.totals.requests} · input tokens: ${data.totals.input_tokens} · output tokens: ${data.totals.output_tokens} · known cost: ${Object.entries(data.known_cost).map(([currency,value])=>value.toFixed(6)+' '+currency).join(', ')||'unknown'} · requests with unknown cost: ${data.unknown_cost_requests}`;}catch(error){target.textContent=error.message;}};
document.getElementById('literature-load').onclick=async()=>{const id=document.getElementById('literature-material').value,container=document.getElementById('literature-results');if(!id){container.textContent='Select a material first.';return;}container.textContent='Ranking…';try{const params=new URLSearchParams({material_id:id,material_type:document.getElementById('literature-type').value,year_from:document.getElementById('literature-year-from').value,year_to:document.getElementById('literature-year-to').value});const response=await fetch('/api/literature?'+params);const data=await response.json();if(!response.ok)throw new Error(data.error||'Literature ranking failed');if(!response.ok)throw new Error(data.error);container.innerHTML='';if(!data.results.length){container.textContent='No other local materials found.';return;}const table=document.createElement('table');table.style.width='100%';table.innerHTML='<thead><tr><th>Publication</th><th>Score</th><th>Components</th></tr></thead>';data.results.forEach(item=>{const row=table.insertRow();row.insertCell().textContent=item.title;row.insertCell().textContent=item.score===null?'Not enough shared data':item.score.toFixed(3);row.insertCell().textContent=Object.entries(item.components).map(([k,v])=>k+': '+(v===null?'n/a':v.toFixed(2))).join(' · ');});container.appendChild(table);}catch(error){container.textContent=error.message;}};
</script></body></html>"""
        target = self.site_path / "index.html"
        target.write_text(page.replace("__SELECTED_MATERIAL__", html.escape(material_id or "", quote=True)), encoding="utf-8")
        return target

    def _graph_markup(self) -> str:
        """Render a bounded SVG view of ontology concepts and their relations.

        Returns:
            str: Accessible SVG markup for up to 24 concepts and 48 edges.
        """
        concepts = self.store.list("concept")[:24]
        if not concepts:
            return ('<svg id="ontology-graph" class="graph" viewBox="0 0 760 330" '
                    'role="img" aria-label="Ontology concept graph"><g id="graph-content"></g></svg>'
                    '<p class="sub">No ontology concepts have been registered yet.</p>')
        positions = {}
        center_x, center_y, radius = 360, 155, 125
        import math
        for index, concept in enumerate(concepts):
            angle = 2 * math.pi * index / max(1, len(concepts))
            positions[str(concept.get("id"))] = (center_x + radius * math.cos(angle),
                                                   center_y + radius * math.sin(angle))
        edges = []
        for relation in self.store.list("relation")[:48]:
            source, target = str(relation.get("source", "")), str(relation.get("target", ""))
            if source in positions and target in positions:
                x1, y1 = positions[source]; x2, y2 = positions[target]
                label = html.escape(str(relation.get("predicate") or relation.get("relation_type") or "related"))
                edges.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/><text class="edge-label" x="{(x1+x2)/2:.1f}" y="{(y1+y2)/2:.1f}">{label}</text>')
        nodes = []
        for concept in concepts:
            concept_id = str(concept.get("id")); x, y = positions[concept_id]
            label = html.escape(str(concept.get("name") or concept_id)[:26])
            nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7"><title>{html.escape(concept_id)}</title></circle><text x="{x+10:.1f}" y="{y+4:.1f}">{label}</text>')
        return '<svg id="ontology-graph" class="graph" viewBox="0 0 760 330" role="img" aria-label="Ontology concept graph"><g id="graph-content">' + ''.join(edges + nodes) + '</g></svg><p class="sub">Showing at most 24 concepts and 48 relations. Use Expand neighbors for a bounded subgraph with evidence.</p>'


    def _reuse_running_server(self, open_browser: bool) -> bool:
        """Reuse an existing ReMgu UI on the requested local address.

        Args:
            open_browser: Whether to open the existing UI URL in a browser.

        Returns:
            bool: True when the port serves a recognizable ReMgu UI; otherwise False.
        """
        if self.port == 0:
            return False
        probe_host = "127.0.0.1" if self.host in {"0.0.0.0", "::"} else self.host
        if ":" in probe_host and not probe_host.startswith("["):
            probe_host = f"[{probe_host}]"
        url = f"http://{probe_host}:{self.port}/"
        request = urllib.request.Request(url, headers={"User-Agent": "ReMgu-Research-UI-check"})
        try:
            with urllib.request.urlopen(request, timeout=0.5) as response:
                page = response.read(65536).decode("utf-8", errors="replace")
        except (OSError, urllib.error.URLError, TimeoutError):
            return False
        if "<title>ReMgu Research</title>" not in page:
            return False
        print(f"ReMgu Research UI is already running: {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        return True

    def _material_details(self, record: dict) -> str:
        """Include the stored material record, source-text preview and proposal history.

        Args:
            record: Stored or Discovery publication record.

        Returns:
            str: Record details followed by available text and analysis history.
        """
        material_id = str(record.get("id", ""))
        details = self._record_details(record)
        paper_path = self.store.entity_path("paper", material_id)
        text_path = paper_path.parent / "attachments" / "source.txt"
        if not text_path.is_file():
            text_path = paper_path.with_name("paper.md")
        if text_path.is_file():
            source_text = text_path.read_text(encoding="utf-8", errors="replace")[:12000]
            details += "\n\n--- Stored source text / notes preview ---\n" + source_text
        proposals = [item for item in self.store.list("proposal")
                     if str((item.get("source") or {}).get("paper_id") or item.get("paper_id") or "") == material_id]
        if proposals:
            details += "\n\n--- Analysis history ---"
            for proposal in sorted(proposals, key=lambda item: str(item.get("created_at", ""))):
                details += (f"\n{proposal.get('id')} · {proposal.get('status', 'unknown')} · "
                            f"{proposal.get('created_at', 'date unknown')}")
        return details

    def _material_summary(self, record: dict) -> str:
        """Summarize bibliography, text/analysis state and linked knowledge counts.

        Args:
            record: Stored or Discovery publication record.

        Returns:
            str: Bibliographic and research-state summary for a material card.
        """
        material_id = str(record.get("id", ""))
        authors = record.get("authors") or []
        if isinstance(authors, str):
            author_text = authors
        else:
            author_text = ", ".join(str(author) for author in authors)
        text_status = record.get("text_status") or (
            "available" if str(record.get("text") or "").strip()
            or (self.store.entity_path("paper", material_id).with_name("paper.md").is_file())
            else "not_available"
        )
        analysis_status = record.get("analysis_status") or record.get("extraction_status") or "not_analyzed"
        proposals = [item for item in self.store.list("proposal")
                     if str((item.get("source") or {}).get("paper_id") or item.get("paper_id") or "") == material_id]
        entity_count = 0
        relation_count = 0
        for entity_type in ("concept", "method", "algorithm", "dataset", "metric", "claim", "result"):
            entity_count += sum(1 for item in self.store.list(entity_type)
                                if self._linked_to_material(item, material_id))
        relation_count = sum(1 for item in self.store.list("relation")
                             if self._linked_to_material(item, material_id))
        fields = [str(record.get("title") or material_id)]
        if author_text:
            fields.append(author_text)
        if record.get("year"):
            fields.append(str(record["year"]))
        if record.get("venue"):
            fields.append(str(record["venue"]))
        if record.get("doi"):
            fields.append("DOI: " + str(record["doi"]))
        if record.get("url"):
            fields.append("URL: " + str(record["url"]))
        fields.extend([f"text: {text_status}", f"analysis: {analysis_status}",
                       f"entities: {entity_count}", f"relations: {relation_count}",
                       f"proposals: {len(proposals)}"])
        return " · ".join(fields)

    def _linked_to_material(self, entity: dict, material_id: str) -> bool:
        """Check explicit material links used for card-level entity counts.

        Args:
            entity: Knowledge entity being inspected.
            material_id: Publication identifier to match.

        Returns:
            bool: True only when a stored source or linked-material field matches.
        """
        provenance = entity.get("provenance") or {}
        values = [entity.get("paper_id"), entity.get("material_id"), entity.get("source_id"),
                  provenance.get("source_id"), provenance.get("material_id")]
        for field in ("paper_ids", "source_ids", "linked_materials"):
            stored = entity.get(field)
            if isinstance(stored, (list, tuple, set)):
                values.extend(stored)
        return material_id in {str(value) for value in values if value is not None}

    def _record_summary(self, record: dict) -> str:
        """Create a concise human-readable summary for a workspace record.

        Args:
            record: Stored material, proposal, ontology or hypothesis mapping.

        Returns:
            str: The record's first useful descriptive field, or a fallback label.
        """
        for field in ("abstract", "summary", "short_explanation", "text", "description"):
            value = record.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()[:1200]
        return "Open the record details to inspect its stored fields."

    def _record_details(self, record: dict) -> str:
        """Serialize the complete record for inspection without changing storage.

        Args:
            record: Stored record whose fields should be shown in the UI.

        Returns:
            str: Readable JSON containing the record's current fields.
        """
        return json.dumps(record, ensure_ascii=False, indent=2, default=str)

    def serve(self, material_id: str | None = None, open_browser: bool = True) -> None:
        """Serve the generated Research UI until the user stops the process.

        Args:
            material_id: Optional material ID to highlight in the overview.
            open_browser: Whether to open the local page in the default browser.

        Returns:
            None: Runs the HTTP server until interrupted.
        """
        self.build_page(material_id)
        handler = functools.partial(ResearchUIRequestHandler, ui_server=self, directory=str(self.site_path))
        try:
            server = ThreadingHTTPServer((self.host, self.port), handler)
        except OSError as exc:
            if self._reuse_running_server(open_browser):
                return
            raise RuntimeError(
                f"Could not start Research UI on {self.host}:{self.port}; the address is in use by another service"
            ) from exc
        actual_host, actual_port = server.server_address[:2]
        display_host = "127.0.0.1" if actual_host in {"0.0.0.0", "::"} else actual_host
        if ":" in display_host and not display_host.startswith("["):
            display_host = f"[{display_host}]"
        url = f"http://{display_host}:{actual_port}/"
        print(f"ReMgu Research UI: {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nResearch UI stopped.")
        finally:
            server.server_close()
