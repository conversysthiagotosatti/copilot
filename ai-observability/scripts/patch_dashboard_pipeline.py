from pathlib import Path

p = Path(__file__).resolve().parents[1] / "app" / "dashboard" / "live.html"
text = p.read_text(encoding="utf-8")

marker = """    <section class="panel" style="margin-bottom: 1rem;">
      <h2>Latência — P95 / P99 (última hora)</h2>
      <div class="latency-grid" id="latency"></motion>
    </section>""".replace("</motion>", "</div>")

pipeline_section = """    <section class="panel" style="margin-bottom: 1rem;">
      <h2>Pipeline do copilot — tempo por etapa (última hora)</h2>
      <p class="status" style="margin: 0 0 0.5rem;" id="pipeline-note">Decomposicao passo a passo: RAG → LLM → persistencia e telemetria.</p>
      <div class="pipeline-toggle">
        <button type="button" class="active" data-metric="p50_ms">P50 (mediana)</button>
        <button type="button" data-metric="p95_ms">P95</button>
      </div>
      <div class="pipeline-wrap">
        <div class="pipeline-legend" id="pipeline-legend"></div>
        <canvas id="pipeline-chart" class="pipeline-chart" width="800" height="120"></canvas>
        <div class="pipeline-scale" id="pipeline-scale"></div>
        <table class="pipeline-table">
          <thead>
            <tr>
              <th>Etapa</th>
              <th>P50</th>
              <th>P95</th>
              <th>P99</th>
              <th>Amostras</th>
            </tr>
          </thead>
          <tbody id="pipeline-table"></tbody>
        </table>
      </div>
    </section>
"""

if "pipeline-chart" not in text:
    if marker not in text:
        raise SystemExit("marker not found in live.html")
    text = text.replace(marker, pipeline_section + "\n" + marker, 1)

js_marker = "    function renderLatency(block) {"
js_add = """    let pipelineMetric = "p50_ms";
    let lastPipeline = null;

    function renderPipeline(block) {
      lastPipeline = block;
      const phases = (block && block.phases) || [];
      const metric = pipelineMetric;
      const legend = document.getElementById("pipeline-legend");
      const table = document.getElementById("pipeline-table");
      const note = document.getElementById("pipeline-note");
      if (block && block.metric_note) note.textContent = block.metric_note;

      legend.innerHTML = phases.map(p => `
        <span><i style="background:${p.color}"></i>${p.label}</span>
      `).join("") || '<span class="status">Sem dados de pipeline na ultima hora</span>';

      table.innerHTML = phases.length ? phases.map(p => `
        <tr>
          <td>${p.label}</td>
          <td>${fmtLatency(p.p50_ms)}</td>
          <td>${fmtLatency(p.p95_ms)}</td>
          <td>${fmtLatency(p.p99_ms)}</td>
          <td>${p.samples || 0}</td>
        </tr>
      `).join("") : '<tr><td colspan="5">Envie chats pelo cloud-copilot para popular rag_latency_ms e llm_latency_ms.</td></tr>';

      drawPipelineChart(phases, metric, block);
    }

    function drawPipelineChart(phases, metric, block) {
      const canvas = document.getElementById("pipeline-chart");
      const ctx = canvas.getContext("2d");
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, w, h);

      const values = phases.map(p => (p[metric] != null ? Number(p[metric]) : 0));
      const totalKey = metric === "p50_ms" ? "total_p50_ms" : "total_p95_ms";
      const total = values.reduce((a, b) => a + b, 0) || (block && block[totalKey]) || 0;
      if (!total || !phases.length) {
        ctx.fillStyle = "#8b9cb3";
        ctx.font = "14px sans-serif";
        ctx.fillText("Sem amostras para o grafico de pipeline", 16, h / 2);
        document.getElementById("pipeline-scale").textContent = "";
        return;
      }

      const padX = 16;
      const barY = 36;
      const barH = 44;
      const usable = w - padX * 2;
      let x = padX;

      phases.forEach((p, i) => {
        const v = values[i];
        const segW = Math.max(4, (v / total) * usable);
        ctx.fillStyle = p.color || "#3d8bfd";
        ctx.fillRect(x, barY, segW, barH);
        ctx.strokeStyle = "rgba(0,0,0,0.25)";
        ctx.strokeRect(x, barY, segW, barH);
        ctx.fillStyle = "#e8eef7";
        ctx.font = "11px sans-serif";
        ctx.textAlign = "center";
        const label = v >= 1000 ? (v / 1000).toFixed(1) + "s" : Math.round(v) + "ms";
        if (segW > 36) ctx.fillText(label, x + segW / 2, barY + barH / 2 + 4);
        x += segW;
      });

      const scaleEl = document.getElementById("pipeline-scale");
      const totalLabel = total >= 1000 ? (total / 1000).toFixed(2) + " s total" : Math.round(total) + " ms total";
      scaleEl.textContent = `0 → ${totalLabel} (${metric === "p50_ms" ? "P50" : "P95"})`;

      ctx.strokeStyle = "#1e2a3a";
      ctx.beginPath();
      ctx.moveTo(padX, barY + barH + 8);
      ctx.lineTo(w - padX, barY + barH + 8);
      ctx.stroke();
    }

"""

if "drawPipelineChart" not in text:
    text = text.replace(js_marker, js_add + "\n" + js_marker, 1)
    text = text.replace(
        "        renderLatency(data.latency_1h);",
        "        renderLatency(data.latency_1h);\n        renderPipeline(data.pipeline_latency_1h);",
    )
    text = text.replace(
        '    document.getElementById("refreshBtn").addEventListener("click", () => { countdown = 60; load(); });',
        """    document.querySelectorAll(".pipeline-toggle button").forEach(btn => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".pipeline-toggle button").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        pipelineMetric = btn.dataset.metric || "p50_ms";
        if (lastPipeline) renderPipeline(lastPipeline);
      });
    });

    document.getElementById("refreshBtn").addEventListener("click", () => { countdown = 60; load(); });""",
    )

p.write_text(text, encoding="utf-8")
print("patched ok")
