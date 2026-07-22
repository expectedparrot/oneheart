#!/usr/bin/env python3
"""Build a single side-by-side HTML comparison of both pilot arms."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOBS = ROOT / "oneheart_jobs"

ARMS = [
    ("compliment", JOBS / "compliment_arm"),
    ("no_compliment", JOBS / "no_compliment_arm"),
]

STEP_RE = re.compile(r"^Step (\d+) \| ([^:]+): (.+)$")
SPEAKER_PREFIX_RE = re.compile(r'^([^-]+)\s+--\s+"(.*)"\s*$', re.S)


def parse_transcript(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = STEP_RE.match(line)
        if not m:
            continue
        step = int(m.group(1))
        speaker = m.group(2).strip()
        action = m.group(3).strip()
        spoken = action
        sm = SPEAKER_PREFIX_RE.match(action)
        if sm:
            spoken = sm.group(2).strip()
        out.append({"step": step, "speaker": speaker, "text": spoken})
    return out


def load_arm(arm_dir: Path) -> dict:
    config = json.loads((arm_dir / "concordia_config.json").read_text())
    summary = json.loads((arm_dir / "outputs" / "pilot_summary.json").read_text())
    transcript = parse_transcript((arm_dir / "outputs" / "transcript.txt").read_text())
    candidate = next(a for a in config["resolved_agents"] if a["id"] == "candidate")
    interviewer = next(a for a in config["resolved_agents"] if a["id"] == "interviewer")
    treatment_line = next(
        (line for line in candidate["resolved_goal"].splitlines() if line.startswith("Experimental treatment")),
        "",
    )
    return {
        "label": summary["selected_condition"]["opening_compliment"],
        "summary": summary,
        "transcript": transcript,
        "candidate_treatment_line": treatment_line,
        "candidate": candidate,
        "interviewer": interviewer,
        "premise": config["interaction"]["premise"],
        "study_id": summary["study_id"],
    }


def speaker_class(speaker: str) -> str:
    if "Alex" in speaker:
        return "candidate"
    if "Jordan" in speaker:
        return "interviewer"
    return "other"


def render_transcript(turns: list[dict]) -> str:
    rows = []
    for t in turns:
        cls = speaker_class(t["speaker"])
        rows.append(
            f"""<div class="turn {cls}">
              <div class="meta"><span class="step">Step {t['step']}</span><span class="speaker">{html.escape(t['speaker'])}</span></div>
              <div class="bubble">{html.escape(t['text'])}</div>
            </div>"""
        )
    return "\n".join(rows)


def render_measurements(summary: dict) -> str:
    rows = []
    for m in summary["measurements"]:
        cls = ""
        if m["id"] == "noticed_compliment":
            cls = "manipulation-check"
        rows.append(
            f"<tr class='{cls}'><td><code>{html.escape(m['id'])}</code></td>"
            f"<td>{html.escape(m['kind'])}</td>"
            f"<td>{html.escape(m['response_type'])}</td>"
            f"<td class='value'>{html.escape(str(m['value']))}</td></tr>"
        )
    return "\n".join(rows)


def render_arm(arm: dict) -> str:
    label = arm["label"]
    pill_class = "pill-compliment" if label == "compliment" else "pill-no-compliment"
    return f"""
<section class="arm">
  <header>
    <span class="pill {pill_class}">{html.escape(label)}</span>
    <h2>Arm: <code>{html.escape(label)}</code></h2>
  </header>

  <div class="card">
    <h3>Candidate's private treatment line (resolved system prompt)</h3>
    <pre>{html.escape(arm['candidate_treatment_line'])}</pre>
  </div>

  <div class="card">
    <h3>Interviewer's post-interview measurements</h3>
    <table>
      <thead><tr><th>id</th><th>kind</th><th>type</th><th>value</th></tr></thead>
      <tbody>{render_measurements(arm['summary'])}</tbody>
    </table>
  </div>

  <div class="card">
    <h3>Transcript</h3>
    <div class="transcript">{render_transcript(arm['transcript'])}</div>
  </div>
</section>
"""


def main() -> None:
    arms = [load_arm(d) for _, d in ARMS]
    body = "\n".join(render_arm(a) for a in arms)
    premise = html.escape(arms[0]["premise"])
    candidate_meas_check_compliment = next(m["value"] for m in arms[0]["summary"]["measurements"] if m["id"] == "noticed_compliment")
    candidate_meas_check_no = next(m["value"] for m in arms[1]["summary"]["measurements"] if m["id"] == "noticed_compliment")
    hiring_compliment = next(m["value"] for m in arms[0]["summary"]["measurements"] if m["id"] == "hiring_rating")
    hiring_no = next(m["value"] for m in arms[1]["summary"]["measurements"] if m["id"] == "hiring_rating")

    html_doc = f"""<!doctype html>
<html><head>
<meta charset="utf-8">
<title>Compliment Effect — Pilot Comparison</title>
<style>
  :root {{
    --candidate: #2563eb;
    --interviewer: #16a34a;
    --bg: #f8fafc;
    --card: #ffffff;
    --line: #e5e7eb;
    --text: #0f172a;
    --muted: #64748b;
  }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    background: var(--bg); color: var(--text); margin: 0; line-height: 1.5;
  }}
  main {{ max-width: 1400px; margin: 0 auto; padding: 24px; }}
  h1 {{ font-size: 1.6rem; margin-bottom: 4px; }}
  .question {{ color: var(--muted); margin-bottom: 16px; }}
  .topline {{
    display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px;
    background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 16px; margin-bottom: 24px;
  }}
  .topline .stat {{ font-size: 0.95rem; }}
  .topline .stat .num {{ font-size: 1.4rem; font-weight: 600; }}
  .pill {{
    display: inline-block; padding: 2px 10px; border-radius: 999px;
    font-size: 0.8rem; font-weight: 600; letter-spacing: 0.02em;
  }}
  .pill-compliment {{ background: #dbeafe; color: #1e40af; }}
  .pill-no-compliment {{ background: #fee2e2; color: #991b1b; }}
  .arms {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  section.arm {{ background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 16px; }}
  section.arm header {{ margin-bottom: 12px; display: flex; align-items: center; gap: 12px; }}
  section.arm h2 {{ font-size: 1.05rem; margin: 0; font-weight: 500; color: var(--muted); }}
  .card {{ border: 1px solid var(--line); border-radius: 6px; padding: 12px; margin-bottom: 12px; }}
  .card h3 {{ font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin: 0 0 8px 0; font-weight: 600; }}
  .card pre {{ background: #f1f5f9; padding: 10px; border-radius: 4px; white-space: pre-wrap; font-size: 0.85rem; margin: 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
  th, td {{ text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); }}
  th {{ font-weight: 600; color: var(--muted); font-size: 0.8rem; text-transform: uppercase; }}
  td.value {{ font-weight: 600; }}
  tr.manipulation-check {{ background: #fef9c3; }}
  tr.manipulation-check td.value {{ font-weight: 700; }}
  .transcript {{ display: flex; flex-direction: column; gap: 12px; }}
  .turn {{ display: flex; flex-direction: column; gap: 4px; }}
  .turn .meta {{ font-size: 0.75rem; color: var(--muted); }}
  .turn .meta .step {{ margin-right: 8px; font-variant-numeric: tabular-nums; }}
  .turn.candidate .meta .speaker {{ color: var(--candidate); font-weight: 600; }}
  .turn.interviewer .meta .speaker {{ color: var(--interviewer); font-weight: 600; }}
  .bubble {{
    background: #f1f5f9; padding: 10px 12px; border-radius: 8px; font-size: 0.92rem; white-space: pre-wrap;
  }}
  .turn.candidate .bubble {{ background: #eff6ff; border-left: 3px solid var(--candidate); }}
  .turn.interviewer .bubble {{ background: #f0fdf4; border-left: 3px solid var(--interviewer); }}
  .premise {{
    background: #fff7ed; border: 1px solid #fed7aa; padding: 10px 12px; border-radius: 6px; margin-bottom: 16px; font-size: 0.9rem;
  }}
  .premise b {{ color: #c2410c; }}
  .footer {{ margin-top: 32px; color: var(--muted); font-size: 0.85rem; }}
  .footer a {{ color: var(--muted); }}
</style>
</head><body>
<main>
  <h1>Does an opening compliment improve interview hiring ratings?</h1>
  <p class="question">Pilot of <code>compliment_effect</code> — n=1 per arm. Designed to verify the manipulation lands and surface design issues, not to estimate causal effect.</p>

  <div class="premise"><b>Premise (shared by both arms):</b> {premise}</div>

  <div class="topline">
    <div class="stat">
      <div>Manipulation check (<code>noticed_compliment</code>)</div>
      <div class="num">
        <span class="pill pill-compliment">compliment</span> &nbsp;{html.escape(str(candidate_meas_check_compliment))}
        &nbsp;&nbsp;
        <span class="pill pill-no-compliment">no_compliment</span> &nbsp;{html.escape(str(candidate_meas_check_no))}
      </div>
      <div style="color: var(--muted); margin-top: 4px;">Manipulation lands cleanly in both directions.</div>
    </div>
    <div class="stat">
      <div>Hiring rating (1–7)</div>
      <div class="num">
        <span class="pill pill-compliment">compliment</span> &nbsp;{html.escape(str(hiring_compliment))}
        &nbsp;&nbsp;
        <span class="pill pill-no-compliment">no_compliment</span> &nbsp;{html.escape(str(hiring_no))}
      </div>
      <div style="color: var(--muted); margin-top: 4px;">Identical at n=1 — needs replication to interpret.</div>
    </div>
  </div>

  <div class="arms">{body}</div>

  <p class="footer">
    Generated from <code>oneheart_jobs/&lt;arm&gt;/outputs/transcript.txt</code> and <code>pilot_summary.json</code>.
    See <a href="report.md">report.md</a> for the written analysis.
  </p>
</main>
</body></html>
"""
    out = ROOT / "comparison.html"
    out.write_text(html_doc, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
