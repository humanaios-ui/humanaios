"""Deterministic SVG + Markdown renderers for the Execution Observatory.

Only plain SVG elements and attributes are emitted (no style, script, foreignObject, href or
remote references). Every piece of source text passes through esc() / md().
Volatile values are emitted as tokens by observatory_e0 and substituted after hashing.
"""
import re

OBS = "@@OBSERVED_AT@@"
GEN = "@@GENERATED_AT@@"
MS = "@@GENERATION_MS@@"
API = "@@API_REQUESTS@@"
CSEC = "@@COLLECTION_SECONDS@@"

COL = {  # (stroke, fill, text)
    "GREEN": ("#1b6b34", "#e3f4e8", "#14532d"), "AMBER": ("#8a5300", "#fff4d6", "#5c3700"),
    "RED": ("#a4161a", "#fde8e8", "#7f1013"), "GRAY": ("#52606d", "#eceff2", "#323f4b"),
    "BLUE": ("#1c5ea8", "#e5f0fb", "#124a87"),
}
WORD = {"GREEN": "VERIFIED", "AMBER": "INCOMPLETE", "RED": "FAILED", "GRAY": "UNKNOWN", "BLUE": "INFO"}
RANK = {"GREEN": 0, "BLUE": 1, "AMBER": 2, "GRAY": 3, "RED": 4}
FONT = 'font-family="Arial, Helvetica, sans-serif"'
INK, MUTED, EDGE = "#1f2933", "#3e4c59", "#9aa5b1"
_BAD = re.compile("[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd]")


def esc(s):
    s = _BAD.sub("", str(s))
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")


def md(s):
    s = _BAD.sub("", str(s)).replace("\r", " ").replace("\n", " ")
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for ch in ("\\", "|", "`", "*", "_", "[", "]"):
        s = s.replace(ch, "\\" + ch)
    return s


def wrap(text, width_px, fs):
    cpl = max(8, int(width_px / (fs * 0.56)))
    lines, cur = [], ""
    for word in str(text).split():
        while len(word) > cpl:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:cpl])
            word = word[cpl:]
        if len(cur) + len(word) + (1 if cur else 0) <= cpl:
            cur = (cur + " " + word) if cur else word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def text(x, y, s, fs=15, weight="400", fill=INK, anchor="start"):
    a = "" if anchor == "start" else f' text-anchor="{anchor}"'
    return f'<text x="{x}" y="{y}" {FONT} font-size="{fs}" font-weight="{weight}" fill="{fill}"{a}>{esc(s)}</text>'


def para(s, x, y, w, fs=15, fill=INK, weight="400", lead=1.3):
    out = []
    for ln in wrap(s, w, fs):
        y += int(fs * lead)
        out.append(text(x, y, ln, fs, weight, fill))
    return "".join(out), y


def icon(st, cx, cy, r=10):
    s, f, _ = COL[st]
    if st == "GREEN":
        return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{f}" stroke="{s}" stroke-width="2.5"/>'
                f'<polyline points="{cx-r*.5},{cy} {cx-r*.1},{cy+r*.45} {cx+r*.55},{cy-r*.45}" fill="none" stroke="{s}" stroke-width="2.5"/>')
    if st == "AMBER":
        return (f'<polygon points="{cx},{cy-r} {cx+r*1.1},{cy+r*.8} {cx-r*1.1},{cy+r*.8}" fill="{f}" stroke="{s}" stroke-width="2.5"/>'
                f'<rect x="{cx-1}" y="{cy-r*.4}" width="2.4" height="{r*.6}" fill="{s}"/><rect x="{cx-1}" y="{cy+r*.35}" width="2.4" height="2.4" fill="{s}"/>')
    if st == "RED":
        k = r * .42
        pts = f"{cx-k},{cy-r} {cx+k},{cy-r} {cx+r},{cy-k} {cx+r},{cy+k} {cx+k},{cy+r} {cx-k},{cy+r} {cx-r},{cy+k} {cx-r},{cy-k}"
        return (f'<polygon points="{pts}" fill="{f}" stroke="{s}" stroke-width="2.5"/>'
                f'<path d="M{cx-r*.4} {cy-r*.4} L{cx+r*.4} {cy+r*.4} M{cx+r*.4} {cy-r*.4} L{cx-r*.4} {cy+r*.4}" stroke="{s}" stroke-width="2.5"/>')
    if st == "GRAY":
        return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{f}" stroke="{s}" stroke-width="2.5" stroke-dasharray="4 3"/>'
                f'<text x="{cx}" y="{cy+r*.45}" text-anchor="middle" {FONT} font-size="{r*1.3:.0f}" font-weight="700" fill="{s}">?</text>')
    return (f'<polygon points="{cx},{cy-r} {cx+r},{cy} {cx},{cy+r} {cx-r},{cy}" fill="{f}" stroke="{s}" stroke-width="2.5"/>'
            f'<text x="{cx}" y="{cy+r*.4:.0f}" text-anchor="middle" {FONT} font-size="{r*1.1:.0f}" font-weight="700" fill="{s}">i</text>')


def chip(st, x, y, flags=""):
    """Icon plus word label; returns svg. Never color alone."""
    lab = WORD[st] + flags
    return icon(st, x + 10, y - 5) + text(x + 26, y, lab, 13, "700", COL[st][2])


def label_of(c):
    flags = ""
    if c["stale"]:
        flags += " STALE"
    if c["hold"]:
        flags += " HOLD"
    return flags


# ---------------------------------------------------------------- panels

class Panel:
    def __init__(self, w):
        self.w, self.parts, self.y = w, [], 0

    def h(self, s, fs=16):
        self.y += fs + 6
        self.parts.append(text(0, self.y, s, fs, "700", MUTED))

    def p(self, s, fs=15, fill=INK, weight="400", x=0, indent=0):
        svg, self.y = para(s, x + indent, self.y, self.w - x - indent, fs, fill, weight)
        self.parts.append(svg)

    def row_status(self, c, label, fs=15):
        """status chip then wrapped label and summary."""
        self.y += 8
        self.parts.append(chip(c["status"], 0, self.y + 14, label_of(c)))
        svg, self.y = para(label, 0, self.y + 16, self.w, fs, INK, "600")
        self.parts.append(svg)
        svg, self.y = para(c["summary"], 0, self.y, self.w, fs - 2, MUTED)
        self.parts.append(svg)

    def gap(self, n=6):
        self.y += n

    def raw(self, svg, h):
        self.parts.append(svg)
        self.y += h


def build_panels(m):
    f, by = m["facts"], m["by_id"]
    cd = m["claims_doc"]
    claims = m["public_claims"]

    def cl(i):
        return by.get(i)

    P = {}

    # B indicators are rendered separately (tiles)
    # C timeline
    def pc(w):
        p = Panel(w)
        for t in cd.get("timeline", []):
            c = cl(t.get("claim")) if t.get("claim") else None
            p.y += 6
            p.parts.append(icon(c["status"] if c else "BLUE", 10, p.y + 12, 9))
            svg, y2 = para(f"{t['date']}  {t['ref']}", 28, p.y, w - 28, 14, MUTED, "700")
            p.parts.append(svg)
            svg, y2 = para(t["label"] + (f" [{WORD[c['status']]}{label_of(c)}]" if c else " [INFO]"), 28, y2, w - 28, 14)
            p.parts.append(svg)
            p.y = y2
        p.p("Dates come from commit/PR metadata; a merged PR is not an outcome claim.", 13, MUTED)
        return p
    P["C"] = pc

    # D graph
    def pd(w):
        p = Panel(w)
        nodes = cd["graph"]["nodes"]
        ncol = max(n["col"] for n in nodes) + 1
        bw, bh, gx, gy = (w - 30 * (ncol - 1)) / ncol, 78, 30, 26
        pos = {n["id"]: (n["col"] * (bw + gx), 8 + n["row"] * (bh + gy), n) for n in nodes}
        out = []
        for e in cd["graph"]["edges"]:
            a, b = pos.get(e["from"]), pos.get(e["to"])
            if not a or not b:
                continue
            x1, y1, x2, y2 = a[0] + bw / 2, a[1] + bh / 2, b[0] + bw / 2, b[1] + bh / 2
            if a[0] != b[0]:
                x1, x2 = (a[0] + bw, b[0]) if b[0] > a[0] else (a[0], b[0] + bw)
            elif a[1] != b[1]:
                y1, y2 = (a[1] + bh, b[1]) if b[1] > a[1] else (a[1], b[1] + bh)
            obs = e.get("basis") == "OBSERVED"
            dash = "" if obs else ' stroke-dasharray="9 6"'
            out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{"#1f2933" if obs else "#1c5ea8"}" stroke-width="{3 if obs else 2}"{dash}/>')
            out.append(f'<circle cx="{x2:.0f}" cy="{y2:.0f}" r="4" fill="{"#1f2933" if obs else "#1c5ea8"}"/>')
        for nid, (x, y, n) in pos.items():
            c = cl(n.get("claim"))
            st = c["status"] if c else "GRAY"
            s, fl, tx = COL[st]
            dash = ' stroke-dasharray="6 4"' if st == "GRAY" else ""
            out.append(f'<rect x="{x:.0f}" y="{y}" width="{bw:.0f}" height="{bh}" rx="8" fill="{fl}" stroke="{s}" stroke-width="2.5"{dash}/>')
            out.append(icon(st, int(x + 16), y + 17, 9))
            out.append(text(int(x + 32), y + 22, WORD[st] + (label_of(c) if c else ""), 12, "700", tx))
            for k, ln in enumerate(wrap(n["label"], bw - 14, 14)[:3]):
                out.append(text(int(x + 8), y + 42 + k * 16, ln, 14, "600"))
        gh = 8 + (max(n["row"] for n in nodes) + 1) * (bh + gy)
        p.raw("".join(out), gh)
        p.gap(4)
        p.parts.append(f'<line x1="0" y1="{p.y+8}" x2="60" y2="{p.y+8}" stroke="#1f2933" stroke-width="3"/>')
        p.parts.append(text(68, p.y + 13, "OBSERVED relationship (solid)", 13))
        p.parts.append(f'<line x1="330" y1="{p.y+8}" x2="390" y2="{p.y+8}" stroke="#1c5ea8" stroke-width="2" stroke-dasharray="9 6"/>')
        p.parts.append(text(398, p.y + 13, "PROPOSED relationship (dashed, not wired)", 13))
        p.y += 24
        p.h("Evidence chain: claims per stage (worst status)", 14)
        chain = ["intention", "requirements", "resources", "tasks", "implementation", "tests", "findings", "outcomes"]
        cw = w / len(chain)
        for i, st_name in enumerate(chain):
            cs = [c for c in claims if c["chain"] == st_name]
            worst = max((c["status"] for c in cs), key=lambda s: RANK[s]) if cs else "GRAY"
            x = i * cw
            p.parts.append(f'<rect x="{x+2:.0f}" y="{p.y+6}" width="{cw-8:.0f}" height="62" rx="6" fill="{COL[worst][1]}" stroke="{COL[worst][0]}" stroke-width="2"/>')
            p.parts.append(icon(worst, int(x + 18), p.y + 22, 8))
            p.parts.append(text(int(x + 32), p.y + 26, f"{len(cs)}", 13, "700", COL[worst][2]))
            p.parts.append(text(int(x + 8), p.y + 44, st_name[:14], 11, "600"))
            p.parts.append(text(int(x + 8), p.y + 60, WORD[worst], 11, "700", COL[worst][2]))
        p.y += 76
        p.p("Arrow-free strip: intention to outcomes. Counts are catalog claims, not progress percentages.", 13, MUTED)
        return p
    P["D"] = pd

    def sect(letter, title, ids, extra=None):
        def fn(w):
            p = Panel(w)
            for i in ids:
                c = cl(i)
                if c:
                    p.row_status(c, c["text"])
            if extra:
                extra(p)
            return p
        return fn

    def pe(w):
        p = Panel(w)
        for c in [c for c in claims if c["section"] == "E"]:
            p.row_status(c, c["text"])
        ci = [c for c in claims if c["kind"] == "ci"]
        p.gap(8)
        p.p(f"Exact-head runs recorded: {len(f.get('ci_runs', []))}; open PRs: {len(f.get('open_prs', []))} ({sum(1 for x in f.get('open_prs', []) if x.get('author_class') == 'bot')} bot-authored); open issues: {len(f.get('open_issues', []))}.", 13, MUTED)
        p.p("A CI claim is valid only when the run head_sha equals the observed SHA; anything else is STALE or UNKNOWN, never green.", 13, MUTED)
        return p
    P["E"] = pe

    def pf(w):
        p = Panel(w)
        p.h("Measured results and registered facts")
        for c in [c for c in claims if c["section"] == "F"]:
            p.row_status(c, c["text"])
        p.gap(10)
        p.h("Truth ladder (higher levels never implied)")
        for lv in m["ladder"]:
            p.y += 6
            p.parts.append(chip(lv["status"], 0, p.y + 14))
            p.parts.append(text(130, p.y + 14, lv["level"], 14, "700"))
            p.y += 14
        return p
    P["F"] = pf

    def pg(w):
        p = Panel(w)
        for row in cd.get("matrix", []):
            r, g = cl(row["claim"]), cl(row["gap_claim"])
            p.y += 8
            svg, p.y = para("Requirement: " + row["requirement"], 0, p.y, w, 14, INK, "700")
            p.parts.append(svg)
            p.parts.append(chip(r["status"], 0, p.y + 18, label_of(r)))
            svg, p.y = para("Resource: " + row["resource"], 150, p.y + 4, w - 150, 13, MUTED)
            p.parts.append(svg)
            p.parts.append(chip(g["status"], 0, p.y + 16, label_of(g)))
            svg, p.y = para("Gap: " + g["text"], 150, p.y + 2, w - 150, 13, MUTED)
            p.parts.append(svg)
        for c in [c for c in claims if c["section"] == "G"]:
            pass
        return p
    P["G"] = pg

    def ph(w):
        p = Panel(w)
        for fd in cd.get("findings", []):
            c = cl(fd["claim"])
            p.y += 8
            p.parts.append(chip(c["status"], 0, p.y + 14, label_of(c)))
            p.parts.append(text(190, p.y + 14, f"Priority {fd['priority']} ({fd['id']})", 13, "700", MUTED))
            svg, p.y = para(fd["text"], 0, p.y + 16, w, 14)
            p.parts.append(svg)
        return p
    P["H"] = ph

    def pi(w):
        p = Panel(w)
        for it in cd.get("work_items", []):
            c = cl(it["claim"])
            p.y += 8
            human = it["actor"] == "HUMAN_REQUIRED"
            tag = "HUMAN REQUIRED" if human else "AGENT ACTIONABLE"
            shape = (f'<rect x="0" y="{p.y+2}" width="16" height="16" fill="#fff" stroke="{INK}" stroke-width="2.5"/>' if human
                     else f'<polygon points="8,{p.y+2} 17,{p.y+18} -1,{p.y+18}" fill="#fff" stroke="{INK}" stroke-width="2.5"/>')
            p.parts.append(shape)
            p.parts.append(text(26, p.y + 15, tag, 13, "700"))
            p.parts.append(chip(c["status"], 200, p.y + 15, label_of(c)))
            svg, p.y = para(it["item"] + " - " + it["note"], 0, p.y + 18, w, 14)
            p.parts.append(svg)
        p.gap(8)
        p.p("Human-required workload for delivery to end users is UNKNOWN: no task/worker model exists to measure it.", 13, MUTED)
        return p
    P["I"] = pi

    def pj(w):
        p = Panel(w)
        for s in cd.get("critical_path", []):
            c = cl(s["claim"])
            p.y += 8
            p.parts.append(chip(c["status"], 0, p.y + 14, label_of(c)))
            svg, p.y = para(s["step"], 0, p.y + 16, w, 14, INK, "600")
            p.parts.append(svg)
        p.gap(6)
        p.p("Order is a proposal for human decision; each step needs its own verification.", 13, MUTED)
        return p
    P["J"] = pj

    def pcov(w):
        p = Panel(w)
        col = f.get("collection") or {}
        p.p(f"Collection {col.get('status', 'UNKNOWN')}; {API} API requests; reasons: {', '.join(col.get('reasons') or []) or 'none'}.", 13, MUTED)
        for name, cv in sorted((f.get("coverage") or {}).items()):
            st = "GREEN" if cv.get("complete") else "AMBER"
            p.y += 8
            p.parts.append(chip(st, 0, p.y + 14, " COMPLETE" if cv.get("complete") else " PARTIAL"))
            p.parts.append(text(170, p.y + 14, f"{name}: {cv.get('inspected')} of {cv.get('total_available')} (omitted {cv.get('omitted')}, inaccessible {cv.get('inaccessible')}, cap {cv.get('cap')})", 13, "400", INK))
            p.y += 16
        if not f.get("coverage"):
            p.p("Coverage not recorded: UNKNOWN.", 14)
        return p
    P["COV"] = pcov

    def pmech(w):
        p = Panel(w)
        for mech in cd.get("mechanisms", []):
            absent = "NOT FOUND" in mech["cross"] or "ABSENT as code" in mech["cross"]
            p.y += 8
            p.parts.append(chip("GRAY" if absent else "BLUE", 0, p.y + 14, " NOT FOUND" if absent else " EXISTS ELSEWHERE"))
            svg, p.y = para(f"{mech['name']} - {mech['label']}", 0, p.y + 16, w, 14, INK, "600")
            p.parts.append(svg)
            svg, p.y = para(f"{mech['path']} @ operations cb46954 (last touch {mech['touch']}, {mech['size']}). {mech['maturity']}. {mech['local']}; {mech['cross']}; {mech['integration']}.", 0, p.y, w, 12, MUTED)
            p.parts.append(svg)
        p.p(cd.get("mechanisms_note", ""), 12, MUTED)
        return p
    P["MECH"] = pmech

    def ploop(w):
        p = Panel(w)
        steps = ["Observe", "Identify gap", "Match resource", "Perform work", "Verify outcome", "Update evidence", "Reconsider next action"]
        sw = (w - 6 * 34) / 7
        out = []
        for i, s in enumerate(steps):
            x = i * (sw + 34)
            out.append(f'<rect x="{x:.0f}" y="8" width="{sw:.0f}" height="56" rx="10" fill="#e5f0fb" stroke="#1c5ea8" stroke-width="2.5"/>')
            out.append(text(int(x + 10), 30, f"{i+1}", 16, "700", "#124a87"))
            for k, ln in enumerate(wrap(s, sw - 16, 15)[:2]):
                out.append(text(int(x + 28 + (0 if k == 0 else -18)), 30 + k * 18 if k == 0 else 48, ln, 15, "600"))
            if i < 6:
                out.append(f'<path d="M{x+sw+4:.0f} 36 L{x+sw+28:.0f} 36" stroke="#1f2933" stroke-width="3"/><polygon points="{x+sw+30:.0f},36 {x+sw+22:.0f},30 {x+sw+22:.0f},42" fill="#1f2933"/>')
        out.append(f'<path d="M{w-sw/2:.0f} 66 L{w-sw/2:.0f} 84 L{sw/2:.0f} 84 L{sw/2:.0f} 68" fill="none" stroke="#1f2933" stroke-width="3" stroke-dasharray="8 5"/>')
        out.append(f'<polygon points="{sw/2:.0f},66 {sw/2-6:.0f},76 {sw/2+6:.0f},76" fill="#1f2933"/>')
        p.raw("".join(out), 94)
        p.p("Loop status: steps 1-2 are what this observatory performs (OBSERVED, local). Steps 3-5 (match, perform, verify) have no implemented human path in this repo: UNKNOWN. Steps 6-7 are manual or reconciliation-driven.", 13, MUTED)
        return p
    P["LOOP"] = ploop

    def phook(w):
        p = Panel(w)
        c1, c2 = 0, 230
        p.y += 6
        p.parts.append(text(c1, p.y + 12, "Stale-claim event", 13, "700", MUTED))
        p.parts.append(text(c2, p.y + 12, "Affected claims (recompute set) and existing event source", 13, "700", MUTED))
        p.y += 18
        for hk in m["hooks"]:
            p.y += 8
            p.parts.append(text(c1, p.y + 14, hk["event"], 14, "700"))
            p.parts.append(text(c2, p.y + 14, f"{hk['affected_count']} of {len(m['claims'])} claims", 14, "600"))
            svg, p.y = para(hk["source"], c2, p.y + 16, w - c2, 12, MUTED)
            p.parts.append(svg)
        p.gap(8)
        p.p("Table only: no monitor is activated by this document. Disabled workflow reuses GitHub events; rest need dispatch or reconciliation.", 13, MUTED)
        return p
    P["HOOK"] = phook

    def prec(w):
        p = Panel(w)
        p.h("Recompute / reuse / HOLD per section (this run)")
        p.y += 8
        for s in m["sections"]:
            p.parts.append(text(0, p.y + 14, f"Section {s['section']}", 14, "700"))
            p.parts.append(text(110, p.y + 14, f"claims {s['claims']}   recompute {s['recompute']}   reuse {s['reuse']}   HOLD {s['hold']}", 14))
            p.y += 20
        p.gap(6)
        p.p(f"Event type for this run: {m['event_type']}. Full regeneration is used for all rendering (cheap and deterministic); REUSE applies to claim evidence only when its input slice hash, revision and dependencies are unchanged.", 13, MUTED)
        return p
    P["REC"] = prec

    def pk(w):
        p = Panel(w)
        fr = m["freshness"]
        p.p(f"Disposition: {m['disposition']}", 15, INK, "700")
        p.gap(4)
        p.p(f"Freshness: {fr['status']} - {fr['reason']}", 14)
        p.p(f"Counts: {m['counts']['GREEN']} verified, {m['counts']['AMBER']} incomplete, {m['counts']['RED']} failed, {m['counts']['GRAY']} unknown, {m['counts']['BLUE']} informational; {m['n_stale']} stale, {m['n_hold']} HOLD, {m['n_conflict']} conflicting, {m['n_restricted']} withheld.", 14)
        p.gap(4)
        for t in ("Human usefulness: UNKNOWN (not measured).",
                  "Independent verification: none recorded; claims here are single-observer.",
                  "Cross-repo facts (operations) are cited at their own revision and were not re-run here.",
                  "Test failures were observed on one local environment; hosted CI did not cover them.",
                  "Visualization is not authority: no deployment, README or automation approval is implied."):
            p.p("- " + t, 13, MUTED)
        return p
    P["K"] = pk

    def pl(w):
        p = Panel(w)
        p.p("Primary recommendation: restore the hosted CI signal by repairing the three unparseable workflow files and reconciling the five failing local gate tests, then settle the #122 audit scope before any readiness claim. Proposal only: a human decides, reviews and merges.", 15, INK, "600")
        p.gap(4)
        p.p("Smallest human decision: approve (or decline) the repair PR scope for finding F1. Enabling this observatory's automation is a separate, optional decision.", 14, MUTED)
        return p
    P["L"] = pl
    return P


PANEL_TITLES = {
    "C": "C  Development and research progression", "D": "D  Architecture and dependency map (graph)",
    "E": "E  Repository and CI status (exact head)", "F": "F  Measured progress and experimental results",
    "G": "G  Existing resources vs missing requirements", "H": "H  Open findings and corrective priorities",
    "I": "I  Human-required vs agent-actionable work", "J": "J  Critical path to next verified outcome",
    "LOOP": "Loop: observe, match, perform, verify, update", "HOOK": "Hook table: events that stale claims",
    "REC": "Recompute / reuse / HOLD", "K": "K  Evidence limitations and overall disposition",
    "L": "L  Primary recommendation",
    "COV": "Observation coverage (bounded collection)", "MECH": "Mechanisms: local absence vs cross-repository availability",
}


def tiles(m):
    f, by = m["facts"], m["by_id"]
    ci = [c for c in m["public_claims"] if c["kind"] == "ci"]
    n_red = sum(1 for c in ci if c["status"] == "RED")
    n_gray = sum(1 for c in ci if c["status"] == "GRAY")
    n_green = sum(1 for c in ci if c["status"] == "GREEN")
    g, b = by.get("test-gates-local"), by.get("test-bridge-local")
    review = by.get("review-open")
    reached = sum(1 for lv in m["ladder"] if lv["all_green"])
    out = [
        (max((c["status"] for c in ci), key=lambda s: RANK[s]) if ci else "GRAY", "Hosted CI at exact head",
         f"{n_green} verified, {n_red} failed, {n_gray} unknown of {len(ci)} tracked workflows"),
        (max([g["status"], b["status"]], key=lambda s: RANK[s]) if g and b else "GRAY", "Local tests (one environment)",
         "; ".join(x["summary"] for x in (b, g) if x)),
        (review["status"] if review else "GRAY", "Open review threads", review["summary"] if review else "UNKNOWN"),
        (by["outcome-human"]["status"] if "outcome-human" in by else "GRAY", "Verified human outcomes", "UNKNOWN: no measured outcome record exists"),
        ("AMBER" if (m["n_conflict"] or m["n_hold"] or m["n_stale"]) else "GREEN", "Contradictions / HOLD / stale",
         f"{m['n_conflict']} conflicting, {m['n_hold']} on HOLD, {m['n_stale']} stale (all preserved, none hidden)"),
        ("RED" if reached < len(m["ladder"]) and m["counts"]["RED"] else "AMBER", "Truth ladder reached",
         f"{reached} of {len(m['ladder'])} levels fully verified; no level above Implemented is demonstrated"),
    ]
    return out


def render_svg(m, key):
    f = m["facts"]
    W, M, GAP = 2400, 40, 30
    colw = (W - 2 * M - 2 * GAP) / 3
    P = build_panels(m)
    body, y = [], 0
    # A header
    fr = m["freshness"]
    rv = dict(f.get("revisions") or {}, observed_source_sha=f["observed_sha"])
    col = f.get("collection") or {}
    fst = {"FRESH": "GREEN", "STALE": "AMBER", "UNKNOWN": "GRAY"}[fr["status"]]
    head = [f'<rect x="0" y="0" width="{W}" height="236" fill="#102a43"/>',
            text(M, 62, "HumanAIOS - Execution Observatory", 44, "700", "#ffffff"),
            text(M, 98, "Repository systems analysis E0 - evidence-grounded projection of the ACTUAL state - authority effect: NONE", 20, "400", "#d9e2ec"),
            text(M, 132, f"A  Identity: {f['repo']} ({f['visibility']}), branch {f.get('default_branch')}. Source revision observed: {f['observed_sha']}", 18, "400", "#ffffff"),
            text(M, 160, f"Observed {OBS}   Generated {GEN}   Generator {m['claims_doc'].get('schema', '')} / observatory-e0-gen/2   Idempotency key {key[:16]}", 16, "400", "#d9e2ec"),
            text(M, 190, f"Revisions - observed source {rv['observed_source_sha'][:12]} | collector {str(rv.get('collector_revision', 'UNKNOWN'))[:12]} | generated output UNASSIGNED (not self-referenced) | current repository head {str(rv.get('current_head', 'UNKNOWN'))[:12]}", 16, "400", "#d9e2ec"),
            text(M, 214, f"Collection {col.get('status', 'UNKNOWN')} | API requests {API} | TTL {fr.get('ttl_hours')} h from observation | status indicator is separate (observatory-status.svg)", 16, "400", "#d9e2ec"),
            f'<rect x="{W-640}" y="30" width="600" height="130" rx="10" fill="#ffffff" stroke="{COL[fst][0]}" stroke-width="4"' + (' stroke-dasharray="10 5"' if fr["status"] != "FRESH" else "") + "/>",
            icon(fst, W - 604, 62, 14), text(W - 580, 68, f"Freshness: {fr['status']}", 24, "700", COL[fst][2])]
    for k, ln in enumerate(wrap(fr["reason"], 560, 15)[:3]):
        head.append(text(W - 620, 98 + k * 20, ln, 15, "400", INK))
    body.append("".join(head))
    y = 236 + 24
    # legend
    leg = []
    x = M
    for st, desc in (("GREEN", "demonstrated / verified within scope"), ("AMBER", "incomplete, conditional, awaiting verification"),
                     ("RED", "observed failure / release blocker"), ("GRAY", "UNKNOWN, not run, deferred"), ("BLUE", "informational / proposed")):
        leg.append(chip(st, x, y + 16))
        leg.append(text(x + 118, y + 16, desc, 14, "400", MUTED))
        x += 118 + int(len(desc) * 7.6) + 40
    body.append("".join(leg))
    y += 40
    # B tiles
    tl = tiles(m)
    tw = (W - 2 * M - 5 * 20) / 6
    t_svg = [text(M, y + 18, "B  Executive summary - six indicators (no invented progress percentages)", 18, "700", MUTED)]
    ty = y + 30
    th = 0
    cells = []
    for i, (st, ttl, det) in enumerate(tl):
        x = M + i * (tw + 20)
        lines = wrap(det, tw - 24, 14)
        h = 108 + len(lines) * 18
        th = max(th, h)
        cells.append((x, st, ttl, lines))
    for x, st, ttl, lines in cells:
        s, fl, tx = COL[st]
        dash = ' stroke-dasharray="6 4"' if st == "GRAY" else ""
        t_svg.append(f'<rect x="{x:.0f}" y="{ty}" width="{tw:.0f}" height="{th}" rx="10" fill="{fl}" stroke="{s}" stroke-width="3"{dash}/>')
        t_svg.append(icon(st, int(x + 24), ty + 28, 12))
        t_svg.append(text(int(x + 44), ty + 34, WORD[st], 16, "700", tx))
        for k, ln in enumerate(wrap(ttl, tw - 24, 16)[:2]):
            t_svg.append(text(int(x + 12), ty + 58 + k * 18, ln, 16, "700"))
        for k, ln in enumerate(lines):
            t_svg.append(text(int(x + 12), ty + 98 + k * 18, ln, 14, "400", INK))
    body.append("".join(t_svg))
    y = ty + th + 36

    def place(row):
        nonlocal y
        built, x, hs = [], M, []
        for key_, span in row:
            w = colw * span + GAP * (span - 1)
            pnl = P[key_](w - 32)
            built.append((x, w, key_, pnl))
            hs.append(pnl.y)
            x += w + GAP
        h = max(hs) + 64
        for x, w, key_, pnl in built:
            body.append(f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{h}" rx="12" fill="#ffffff" stroke="{EDGE}" stroke-width="2"/>')
            body.append(f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="40" rx="12" fill="#d9e2ec"/>')
            body.append(text(int(x + 16), y + 27, PANEL_TITLES[key_], 18, "700", "#102a43"))
            body.append(f'<g transform="translate({x+16:.0f},{y+44})">' + "".join(pnl.parts) + "</g>")
        y += h + GAP

    place([("C", 1), ("D", 2)])
    place([("E", 1), ("F", 1), ("G", 1)])
    place([("H", 1), ("I", 1), ("J", 1)])
    place([("LOOP", 3)])
    place([("COV", 1), ("MECH", 2)])
    place([("HOOK", 1), ("REC", 1), ("K", 1)])
    place([("L", 3)])
    foot = [text(M, y + 14, "Public-safe projection. Restricted/private evidence is withheld. Candidate README graphic only; boundary review required before publication. Merged PR is not a verified outcome; passing test is not release acceptance.", 15, "400", MUTED),
            text(M, y + 38, f"Manifest content binds to source {f['observed_sha']} (observed); the commit storing this file is intentionally not referenced. Generation took {MS} ms.", 15, "400", MUTED)]
    body.append("".join(foot))
    H = y + 60
    title = "HumanAIOS Execution Observatory - repository systems analysis"
    desc = (f"Landscape dashboard for {f['repo']} at source revision {f['observed_sha']}, freshness {fr['status']}. "
            f"{m['disposition']}. Counts: {m['counts']['GREEN']} verified, {m['counts']['AMBER']} incomplete, {m['counts']['RED']} failed, "
            f"{m['counts']['GRAY']} unknown, {m['counts']['BLUE']} informational. Full text in SYSTEMS_ANALYSIS_REPORT.md.")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img" aria-labelledby="obs-t obs-d" preserveAspectRatio="xMidYMin meet">'
            f'<title id="obs-t">{esc(title)}</title><desc id="obs-d">{esc(desc)}</desc>'
            f'<rect x="0" y="0" width="{W}" height="{H}" fill="#f5f7fa"/>' + "".join(body) + "</svg>\n")


# ---------------------------------------------------------------- Markdown

def render_markdown(m, key):
    f, cd, by = m["facts"], m["claims_doc"], m["by_id"]
    fr = m["freshness"]
    L = []
    a = L.append
    a("# HumanAIOS - Execution Observatory: Repository Systems Analysis (E0)\n")
    a("> Authority effect: **NONE**. This is an evidence projection, not an approval, release decision or deployment authorization.\n")
    a("## A. Identity and observation\n")
    a(f"- Repository: `{md(f['repo'])}` ({md(f['visibility'])}), default branch `{md(f.get('default_branch'))}`")
    a(f"- **Observed source revision:** `{f['observed_sha']}` (commit time {md(f.get('observed_commit_time'))})")
    a(f"- Observation timestamp: {OBS}; generation timestamp: {GEN}; generation time: {MS} ms")
    rv = f.get("revisions") or {}
    col = f.get("collection") or {}
    a(f"- **Four revisions:** observed source `{f['observed_sha']}`; collector `{md(rv.get('collector_revision', 'UNKNOWN'))}` (trusted code that ran); generated output revision UNASSIGNED at generation (the commit storing this file is not self-referenced); current repository head `{md(rv.get('current_head', 'UNKNOWN'))}` (re-read at end of collection)")
    a(f"- **Freshness: {fr['status']}** - {md(fr['reason'])} (TTL {fr.get('ttl_hours')} h from the observation time)")
    a(f"- Collection: **{md(col.get('status', 'UNKNOWN'))}**, {API} API requests, reasons: {md(', '.join(col.get('reasons') or []) or 'none')}")
    a(f"- Event type for this run: `{m['event_type']}`; idempotency key `{key}`")
    a(f"- Disposition: **{md(m['disposition'])}**\n")
    a("Status semantics: GREEN = demonstrated/verified within scope; AMBER = incomplete/conditional; RED = observed failure/blocker; GRAY = UNKNOWN/not run/deferred; BLUE = informational/proposed. Every status is also written as text.\n")
    a("## B. Executive summary\n")
    a("| Indicator | Status | Detail |\n|---|---|---|")
    for st, ttl, det in tiles(m):
        a(f"| {md(ttl)} | {st} ({md(WORD[st])}) | {md(det)} |")
    a("\nNo progress percentages are shown: none can be derived from the evidence.\n")

    def table(ids, head="Claim"):
        a(f"| {head} | Status | Summary | Source (repo:ref @ revision) | Class | Uncertainty |\n|---|---|---|---|---|---|")
        for i in ids:
            c = by.get(i)
            if not c:
                continue
            a(f"| {md(c['text'])} | {c['status']}{md(label_of(c))} | {md(c['summary'])} | {md(c['source_ref'])} @ `{md(c['source_revision'][:12])}` | {md(c['classification'])} | {md(c['uncertainty'])} |")
        a("")

    a("## C. Development and research progression\n")
    a("| Date | Reference | Event | Claim status |\n|---|---|---|---|")
    for t in cd.get("timeline", []):
        c = by.get(t.get("claim")) if t.get("claim") else None
        a(f"| {md(t['date'])} | {md(t['ref'])} | {md(t['label'])} | {c['status'] if c else 'BLUE (informational)'} |")
    a("")
    a("## D. Architecture and dependency map\n")
    a("| From | To | Relation | Basis |\n|---|---|---|---|")
    labels = {n["id"]: n["label"] for n in cd["graph"]["nodes"]}
    for e in cd["graph"]["edges"]:
        a(f"| {md(labels.get(e['from'], e['from']))} | {md(labels.get(e['to'], e['to']))} | {md(e['relation'])} | **{md(e['basis'])}** |")
    a("\nOBSERVED edges are evidenced in the sources; PROPOSED edges are design intent only and are not wired.\n")
    a("Evidence chain (intention, requirements, resources, tasks, implementation, tests, findings, outcomes):\n")
    a("| Stage | Claims | Worst status |\n|---|---|---|")
    for st_name in ("intention", "requirements", "resources", "tasks", "implementation", "tests", "findings", "outcomes"):
        cs = [c for c in m["public_claims"] if c["chain"] == st_name]
        worst = max((c["status"] for c in cs), key=lambda s: RANK[s]) if cs else "GRAY (no claims)"
        a(f"| {st_name} | {len(cs)} | {worst} |")
    a("")
    a("## E. Repository and CI status\n")
    table([c["id"] for c in m["public_claims"] if c["section"] == "E"])
    a("## F. Measured progress and experimental results\n")
    table([c["id"] for c in m["public_claims"] if c["section"] == "F"])
    a("### Truth ladder\n")
    a("| Level | Status | Note |\n|---|---|---|")
    for lv in m["ladder"]:
        a(f"| {md(lv['level'])} | {lv['status']} | {'all supporting claims verified' if lv['all_green'] else 'not demonstrated'} |")
    a("")
    a("## G. Existing resources vs missing requirements\n")
    a("| Requirement | Existing resource | Resource status | Gap status | Gap detail |\n|---|---|---|---|---|")
    for r in cd.get("matrix", []):
        c, g = by[r["claim"]], by[r["gap_claim"]]
        a(f"| {md(r['requirement'])} | {md(r['resource'])} | {c['status']}{md(label_of(c))} | {g['status']}{md(label_of(g))} | {md(g['text'])} |")
    a("")
    a("Methods are labelled by what the repo implements: Resource Miner, On-Track Reflex, Witness and the existing observatory convention are *native in the `operations` repository, not in this repo*; Signal Router, Session Graph, Truth Maintenance and Resource Brokerage have no implementation here (proposed integration only).\n")
    a("## H. Open findings and corrective priorities\n")
    a("| Priority | Finding | Status | Evidence |\n|---|---|---|---|")
    for fd in cd.get("findings", []):
        c = by[fd["claim"]]
        a(f"| {fd['priority']} ({md(fd['id'])}) | {md(fd['text'])} | {c['status']}{md(label_of(c))} | {md(c['summary'])} |")
    a("")
    a("## I. Human-required vs agent-actionable work\n")
    a("| Item | Actor | Status | Note |\n|---|---|---|---|")
    for it in cd.get("work_items", []):
        c = by[it["claim"]]
        a(f"| {md(it['item'])} | {md(it['actor'])} | {c['status']} | {md(it['note'])} |")
    a("\nHuman-required workload for service delivery: UNKNOWN (no task/worker model).\n")
    a("## J. Critical path to next verified outcome\n")
    for s in cd.get("critical_path", []):
        c = by[s["claim"]]
        a(f"- {md(s['step'])} - current evidence: {c['status']}{md(label_of(c))}")
    a("")
    a("## Observation coverage (bounded collection)\n")
    a("| Collection | Total available | Inspected | Omitted | Inaccessible | Cap | Complete |\n|---|---|---|---|---|---|---|")
    for name, cv in sorted((f.get("coverage") or {}).items()):
        a(f"| {md(name)} | {cv.get('total_available')} | {cv.get('inspected')} | {cv.get('omitted')} | {cv.get('inaccessible')} | {cv.get('cap')} | {'YES' if cv.get('complete') else 'NO (PARTIAL)'} |")
    a("\nUnresolved current and unresolved outdated review threads are counted separately per PR in the manifest claims; resolved threads are not counted as findings. Each check run is judged by its own head_sha, never by the PR head.\n")
    a("## Mechanisms: local absence vs cross-repository availability\n")
    a("| Mechanism | Label | Path (operations) | Last touch | Maturity | Local (humanaios) | Cross-repo | Integration |\n|---|---|---|---|---|---|---|---|")
    for mech in cd.get("mechanisms", []):
        a(f"| {md(mech['name'])} | {md(mech['label'])} | {md(mech['path'])} | {md(mech['touch'])} | {md(mech['maturity'])} | {md(mech['local'])} | {md(mech['cross'])} | {md(mech['integration'])} |")
    a(f"\n{md(cd.get('mechanisms_note', ''))}\n")
    a("## Loop\n")
    a("Observe -> identify gap -> match resource -> perform work -> verify outcome -> update evidence -> reconsider next action -> (back to Observe).\n")
    a("Only the first two steps are performed by this tooling; matching, human work and outcome verification have no implemented path in this repo (UNKNOWN).\n")
    a("## Hook table (stale-claim events)\n")
    a("| Event | Existing event source | Claims affected (count) | Claim ids |\n|---|---|---|---|")
    for hk in m["hooks"]:
        a(f"| `{hk['event']}` | {md(hk['source'])} | {hk['affected_count']} | {md(', '.join(hk['affected_ids']))} |")
    a("\nNothing is monitored by this document. See the update mechanism section.\n")
    a("## Recompute / reuse / HOLD\n")
    a("| Section | Claims | Recompute | Reuse (validated) | HOLD |\n|---|---|---|---|---|")
    for s in m["sections"]:
        a(f"| {s['section']} | {s['claims']} | {s['recompute']} | {s['reuse']} | {s['hold']} |")
    a("\nIncremental vs full regeneration: rendering the whole dashboard is a single pass over about 40 claims and is cheaper than maintaining a cache. This design therefore regenerates everything and applies REUSE only to claim evidence whose input slice hash, source revision and dependencies are unchanged. HOLD marks unsupported or conflicting evidence, which is never promoted.\n")
    a("## K. Evidence limitations and overall disposition\n")
    a(f"Disposition: **{md(m['disposition'])}**\n")
    a(f"Counts: GREEN {m['counts']['GREEN']}, AMBER {m['counts']['AMBER']}, RED {m['counts']['RED']}, GRAY {m['counts']['GRAY']}, BLUE {m['counts']['BLUE']}; stale {m['n_stale']}; HOLD {m['n_hold']}; conflicting {m['n_conflict']}; withheld as restricted {m['n_restricted']}.\n")
    a("- Human usefulness: UNKNOWN (not measured). Independent verification: none recorded.")
    a("- Local test results come from one environment and are not hosted CI.")
    a("- Cross-repository facts are cited at their own revision and were not re-executed.")
    a("- Conflicts are preserved, e.g. census says 976 tracked paths vs 982 observed; PR #124 is MERGED but not on main.\n")
    a("## L. Primary recommendation\n")
    a("Restore the hosted CI signal (repair the three unparseable workflow files), reconcile the five failing local gate tests, then settle #122 audit scope before any readiness claim. This is a proposal; a human decides.\n")
    a("## Claim register\n")
    a("Every claim with its provenance. `verification` is the status text plus STALE/HOLD flags.\n")
    a("| Id | Chain | Status | Verification | Decision | Source | Revision | Observed | Depends on | Uncertainty |\n|---|---|---|---|---|---|---|---|---|---|")
    for c in m["public_claims"]:
        a(f"| {md(c['id'])} | {md(c['chain'])} | {c['status']} | {md(c['verification_status'])} | {c['decision']} | {md(c['source_repo'])}: {md(c['source_ref'])} | `{md(c['source_revision'][:12])}` | {OBS} | {md(', '.join(c['depends_on']) or '-')} | {md(c['uncertainty'])} |")
    a("")
    a("## Update mechanism (proposal; disabled by default)\n")
    a("See `docs/observatory/README.md` for commands, guards and the exact authorization steps. Summary:\n")
    a("- **Determination:** the repository has no Signal Router, Session Graph, Truth Maintenance or event bus; `operations` has an On-Track Reflex observer and a graph-freshness workflow, but they are scoped to that repository. GitHub Actions events already cover the needed triggers (push, pull_request, workflow_run, issues, review), so no new event system, database or monitoring service is added. Events with no native source (authorization change, resource availability, experiment result, human outcome) arrive via manual dispatch or periodic reconciliation.")
    a("- `.github/workflows/observatory-update.yml` ships INACTIVE: three INDEPENDENT gates, all unset: `OBSERVATORY_DRYRUN_ENABLED` (manual dispatch dry-run), `OBSERVATORY_EVENTS_ENABLED` (automatic event refresh, dry-run artifact only), `OBSERVATORY_PUBLISH_ENABLED` (publication; commented job behind a human-approval environment). `schedule:` is commented out. Collector code is checked out from the default branch for events (dispatch uses the dispatched ref); PR head content is data only; no pull_request_target.")
    a("- Guards: own-output `paths-ignore`, bot-actor and skip-marker checks, concurrency group with cancel-in-progress, idempotency key (source SHA + input hash), unchanged-content no-commit check excluding timestamps, exact-head CI validity.")
    a("- Failure handling: a failed, cancelled, skipped or unrecognised run can never leave a CURRENT indicator (CURRENT needs a successful run, FRESH snapshot, COMPLETE coverage and an unexpired TTL). The last valid snapshot is left untouched; `observatory-status.json` and `observatory-status.svg` are written by a separate step that does not depend on the generator, showing last valid SHA, time, failure class and a text/shape STALE marker.\n")
    a("### Proposed README snippet (NOT applied; README unchanged)\n")
    a("```markdown\n![HumanAIOS Execution Observatory](docs/observatory/humanaios-execution-observatory.svg)\n![Observatory freshness](docs/observatory/observatory-status.svg)\n```\n")
    a("Public/private boundary: the SVG is generated only from public-repository facts; a human must review before it is shown in the public README.\n")
    a("## Measurements\n")
    ms = build_measure_rows(m)
    a("| Measure | Value |\n|---|---|")
    for k, v in ms:
        a(f"| {md(k)} | {md(v)} |")
    a("")
    return "\n".join(L) + "\n"


def build_measure_rows(m):
    f = m["facts"]
    am = f.get("authoring_measurements")
    rows = [
        ("Source records inspected (CI runs / open PRs / open issues / workflows / cited paths)",
         f"{len(f.get('ci_runs', []))} / {len(f.get('open_prs', []))} / {len(f.get('open_issues', []))} / {len(f.get('workflows_registered', []))} / {len(f.get('paths_present', {}))}"),
        ("Tracked paths listed (not individually read)", f.get("tracked_file_count")),
        ("Claims total / machine-checked kinds", f"{len(m['public_claims'])}"),
        ("Stale claims detected in this run", m["n_stale"]),
        ("Contradictions preserved (conflict groups + merge-base conflicts)", m["n_conflict"] + sum(1 for c in m["public_claims"] if c["kind"] == "merged_base" and c["status"] != "GREEN")),
        ("Claims independently verified", "UNKNOWN (no independent review record)"),
        ("Generation time (this run)", f"{MS} ms"),
        ("Collection time / API requests (this observation)", f"{CSEC} s / {API}"),
        ("Collections complete / total", f"{sum(1 for v in (f.get('coverage') or {}).values() if v.get('complete'))} / {len(f.get('coverage') or {})}"),
        ("Human usefulness", "UNKNOWN (not measured)"),
        ("Dependencies introduced", "none beyond Python 3 stdlib (PyYAML optional for one test)"),
    ]
    if isinstance(am, dict):
        for k in sorted(am):
            rows.append((f"Authoring: {k}", am[k]))
    else:
        rows.append(("Authoring measurements", "UNKNOWN"))
    return rows
