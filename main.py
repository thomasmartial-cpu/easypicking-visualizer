import io
import csv
import base64
from collections import deque
from flask import Flask, request, jsonify, render_template_string
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.lines import Line2D

app = Flask(__name__)

TYPE_COLORS = {
    "Passable": "#f0f0f0",
    "Basket": "#ffe5b4",
    "Inventory": "#d4edda",
    "Wall": "#bdc3c7",
    "Ramp": "#aed6f1",
}

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>EasyPicking Layout Visualizer</title>
  <style>
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { margin: 0; padding: 32px 16px; background: #f6f8fa; color: #1f2328; }
    .container { max-width: 960px; margin: 0 auto; background: #fff; padding: 32px; border-radius: 12px; box-shadow: 0 2px 12px rgba(0,0,0,0.08); }
    h1 { margin: 0 0 8px; font-size: 24px; }
    .subtitle { margin: 0 0 24px; color: #57606a; font-size: 15px; }
    .dropzone {
      border: 2px dashed #0969da; border-radius: 10px; padding: 40px 20px;
      text-align: center; background: #f0f6ff; cursor: pointer; transition: 0.2s;
    }
    .dropzone.dragover { background: #dbeafe; border-color: #0550ae; }
    .dropzone p { margin: 0; font-size: 16px; font-weight: 500; color: #0969da; }
    .dropzone small { display: block; margin-top: 6px; color: #57606a; }
    input[type="file"] { display: none; }
    #status { margin-top: 16px; font-weight: 500; color: #0969da; display: none; }
    #error { margin-top: 16px; padding: 12px; border-radius: 8px; background: #ffebe9; color: #cf222e; display: none; }
    #result { margin-top: 28px; display: none; }
    .schema-box { text-align: center; border: 1px solid #d0d7de; border-radius: 8px; padding: 16px; background: #fff; }
    .schema-box img { max-width: 100%; height: auto; border-radius: 4px; }
    .actions { margin-top: 14px; }
    .btn {
      display: inline-block; padding: 10px 18px; background: #0969da; color: #fff;
      text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 14px;
    }
    .btn:hover { background: #0550ae; }
    .report {
      margin-top: 20px; padding: 16px 20px; background: #f6f8fa; border: 1px solid #d0d7de;
      border-radius: 8px; white-space: pre-wrap; line-height: 1.6; font-size: 14px;
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>EasyPicking Layout Visualizer</h1>
    <p class="subtitle">Hello, welcome to the EasyPicking Layout Visualizer: please put your layout.csv file</p>

    <div class="dropzone" id="dropzone">
      <p>Drag & drop your <strong>layout.csv</strong> here, or click to browse</p>
      <small>Generates a 2D grid schema PNG + 4-part layout validation report</small>
      <input type="file" id="fileInput" accept=".csv" />
    </div>

    <div id="status">Generating 2D grid schema and running validation checks...</div>
    <div id="error"></div>

    <div id="result">
      <div class="schema-box">
        <img id="schemaImg" alt="2D Grid Schema" />
        <div class="actions">
          <a id="downloadBtn" class="btn" download="layout_schema.png">Download PNG</a>
        </div>
      </div>
      <div class="report" id="reportBox"></div>
    </div>
  </div>

  <script>
    const dropzone = document.getElementById("dropzone");
    const fileInput = document.getElementById("fileInput");
    const statusEl = document.getElementById("status");
    const errorEl = document.getElementById("error");
    const resultEl = document.getElementById("result");
    const schemaImg = document.getElementById("schemaImg");
    const downloadBtn = document.getElementById("downloadBtn");
    const reportBox = document.getElementById("reportBox");

    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) handleFile(e.dataTransfer.files[0]);
    });
    fileInput.addEventListener("change", () => {
      if (fileInput.files.length) handleFile(fileInput.files[0]);
    });

    async function handleFile(file) {
      errorEl.style.display = "none";
      resultEl.style.display = "none";
      statusEl.style.display = "block";

      try {
        const csvText = await file.text();
        const res = await fetch("/visualize", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ csv_text: csvText, filename: file.name })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to process CSV.");

        const imgSrc = "data:image/png;base64," + data.image_base64;
        schemaImg.src = imgSrc;
        downloadBtn.href = imgSrc;
        downloadBtn.download = data.filename || "layout_schema.png";
        reportBox.textContent = data.report.replace(/\\*/g, "");
        resultEl.style.display = "block";
      } catch (err) {
        errorEl.textContent = "Error: " + err.message;
        errorEl.style.display = "block";
      } finally {
        statusEl.style.display = "none";
      }
    }
  </script>
</body>
</html>
"""


def parse_and_validate(csv_text: str):
    reader = csv.reader(io.StringIO(csv_text))
    rows_raw = list(reader)
    if not rows_raw:
        raise ValueError("The CSV file is empty.")

    raw_headers = rows_raw[0]
    formatting_issues = [f"Header '{h}' has extra spaces" for h in raw_headers if h != h.strip()]

    headers = [h.strip().upper() for h in raw_headers]
    required = ["ROW", "COLUMN", "TYPE", "CAPTION", "LEFT", "RIGHT", "TOP", "BOTTOM"]
    missing = [c for c in required if c not in headers]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    idx = {col: headers.index(col) for col in required}
    cells, max_r, max_c = {}, 0, 0

    for raw_row in rows_raw[1:]:
        if not any(cell.strip() for cell in raw_row):
            continue
        r = int(raw_row[idx["ROW"]].strip())
        c = int(raw_row[idx["COLUMN"]].strip())
        max_r, max_c = max(max_r, r), max(max_c, c)

        raw_type, raw_caption = raw_row[idx["TYPE"]], raw_row[idx["CAPTION"]]
        if raw_type != raw_type.strip():
            formatting_issues.append(f"R{r}, C{c}: TYPE '{raw_type}' has extra spaces")
        if raw_caption != raw_caption.strip():
            formatting_issues.append(f"R{r}, C{c}: CAPTION '{raw_caption}' has extra spaces")

        to_bool = lambda v: v.strip().upper() == "TRUE"
        cells[(r, c)] = {
            "type": raw_type.strip(),
            "caption": raw_caption.strip(),
            "left": to_bool(raw_row[idx["LEFT"]]),
            "right": to_bool(raw_row[idx["RIGHT"]]),
            "top": to_bool(raw_row[idx["TOP"]]),
            "bottom": to_bool(raw_row[idx["BOTTOM"]]),
        }

    # 1. Connectivity
    walkable = {pos for pos, d in cells.items() if d["type"] in ("Passable", "Ramp")}
    visited = set()
    if walkable:
        q = deque([next(iter(walkable))])
        visited.add(q[0])
        while q:
            r, c = q.popleft()
            for nr, nc in [(r-1, c), (r+1, c), (r, c-1), (r, c+1)]:
                if (nr, nc) in walkable and (nr, nc) not in visited:
                    visited.add((nr, nc))
                    q.append((nr, nc))
    isolated = sorted(walkable - visited)

    # 2. Target Accessibility
    inaccessible = []
    offsets = {"top": (-1, 0), "bottom": (1, 0), "left": (0, -1), "right": (0, 1)}
    for (r, c), d in sorted(cells.items()):
        if d["type"] in ("Basket", "Inventory"):
            if not any(d[s] and (r+dr, c+dc) in visited for s, (dr, dc) in offsets.items()):
                inaccessible.append(f"R{r}, C{c}")

    # 3. Stray Access Flags
    stray = [
        f"R{r}, C{c}" for (r, c), d in sorted(cells.items())
        if d["type"] in ("Passable", "Wall", "Ramp") and any(d[s] for s in ("left", "right", "top", "bottom"))
    ]

    report = "\n".join([
        "*Layout Validation Report*",
        f"1. *Connectivity:* {'✅ PASS' if not isolated else '❌ FAIL — ' + ', '.join(f'R{r}, C{c}' for r, c in isolated)}",
        f"2. *Target Accessibility:* {'✅ PASS' if not inaccessible else '❌ FAIL — ' + ', '.join(inaccessible)}",
        f"3. *Stray Access Flags:* {'✅ PASS' if not stray else '❌ FAIL — ' + ', '.join(stray)}",
        f"4. *Formatting:* {'✅ PASS' if not formatting_issues else '❌ FAIL — ' + '; '.join(formatting_issues[:10])}",
    ])
    return cells, max_r, max_c, report


def render_grid_png(cells, max_r, max_c, filename: str) -> bytes:
    fig, ax = plt.subplots(figsize=(max(6, max_c * 0.9), max(5, max_r * 0.9 + 1.2)), dpi=150)
    type_counts = {}

    for (r, c), d in cells.items():
        t = d["type"]
        type_counts[t] = type_counts.get(t, 0) + 1
        ax.add_patch(patches.Rectangle((c-1, r-1), 1, 1, facecolor=TYPE_COLORS.get(t, "#ffffff"), edgecolor="#888888", linewidth=0.8))

        if d["top"]:    ax.plot([c-1, c], [r-1, r-1], color="#e74c3c", linewidth=4)
        if d["bottom"]: ax.plot([c-1, c], [r, r], color="#e74c3c", linewidth=4)
        if d["left"]:   ax.plot([c-1, c-1], [r-1, r], color="#e74c3c", linewidth=4)
        if d["right"]:  ax.plot([c, c], [r-1, r], color="#e74c3c", linewidth=4)

        label = d["caption"] or (t if t in ("Wall", "Ramp") else "")
        if label:
            ax.text(c-0.5, r-0.5, label, ha="center", va="center", fontsize=8,
                    fontstyle="italic" if not d["caption"] else "normal", color="#222222")

    ax.set_xlim(0, max_c)
    ax.set_ylim(max_r, 0)
    ax.set_aspect("equal")
    ax.set_xticks([i + 0.5 for i in range(max_c)])
    ax.set_xticklabels([f"C{i+1}" for i in range(max_c)])
    ax.set_yticks([i + 0.5 for i in range(max_r)])
    ax.set_yticklabels([f"R{i+1}" for i in range(max_r)])
    ax.xaxis.tick_top()
    ax.set_title(f"{filename} ({max_r} x {max_c})", pad=20, fontsize=12, fontweight="bold")

    handles = [patches.Patch(facecolor=TYPE_COLORS.get(t, "#ffffff"), edgecolor="#888888", label=f"{t} ({cnt})") for t, cnt in type_counts.items() if cnt > 0]
    handles.append(Line2D([0], [0], color="#e74c3c", linewidth=4, label="Access Point"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.05), ncol=min(len(handles), 4), frameon=False)

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


@app.route("/", methods=["GET"])
def index():
    return render_template_string(HTML_PAGE)


@app.route("/visualize", methods=["POST"])
def visualize():
    data = request.get_json(silent=True) or {}
    csv_text = data.get("csv_text", "")
    filename = data.get("filename", "layout.csv")

    if not csv_text:
        return jsonify({"error": "No CSV content provided."}), 400

    try:
        cells, max_r, max_c, report = parse_and_validate(csv_text)
        png_bytes = render_grid_png(cells, max_r, max_c, filename)
        return jsonify({
            "report": report,
            "image_base64": base64.b64encode(png_bytes).decode("utf-8"),
            "filename": f"{filename}_schema.png"
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400
