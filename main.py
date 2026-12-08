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
        statusEl.style.display
