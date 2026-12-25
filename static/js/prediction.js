(function () {
  const initialEl = document.getElementById("predictionInitialData");
  if (!initialEl || typeof Chart === "undefined") return;

  let data;
  try {
    data = JSON.parse(initialEl.textContent);
  } catch (e) {
    return;
  }

  if (!data || data.status === "insufficient_empty") return;

  const currency = document.body.dataset.currency || "₹";
  const fmt = (v) => window.FINZO.formatMoney(v, currency);

  const tooltipStyle = {
    backgroundColor: "#101C2C",
    titleColor: "#FFFFFF",
    bodyColor: "#E2E8F0",
    borderColor: "rgba(255, 255, 255, 0.08)",
    borderWidth: 1,
    padding: 11,
    cornerRadius: 10,
  };

  const legendStyle = {
    position: "top",
    labels: {
      usePointStyle: true,
      pointStyle: "circle",
      boxWidth: 10,
      padding: 16,
      color: "#172B4D",
      font: { size: 12, weight: "600" },
    },
  };

  const axisScales = {
    y: {
      beginAtZero: true,
      border: { display: false },
      grid: { color: "#E2E8F0", tickLength: 0 },
      ticks: { color: "#718096", font: { size: 11 }, callback: (v) => fmt(v) },
    },
    x: {
      border: { display: false },
      grid: { display: false },
      ticks: { color: "#718096", font: { size: 11 } },
    },
  };

  const catBarCanvas = document.getElementById("predictionCategoryChart");
  const trendLineCanvas = document.getElementById("predictionTrendChart");

  const cats = data.category_predictions || [];
  if (catBarCanvas && cats.length > 0) {
    const datasets = [];
    if (data.previous_ym) {
      datasets.push({
        label: `${data.previous_label} (Previous Actual)`,
        data: cats.map((c) => c.previous_actual),
        backgroundColor: "#94A3B8",
        borderRadius: 6,
      });
    }
    datasets.push({
      label: `${data.current_label} (Current Actual)`,
      data: cats.map((c) => c.current_actual),
      backgroundColor: "#14B8A6",
      borderRadius: 6,
    });
    datasets.push({
      label: `${data.target_label} (Predicted)`,
      data: cats.map((c) => c.predicted),
      backgroundColor: "#172B4D",
      borderRadius: 6,
    });

    new Chart(catBarCanvas, {
      type: "bar",
      data: {
        labels: cats.map((c) => c.name),
        datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: legendStyle,
          tooltip: {
            ...tooltipStyle,
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${fmt(ctx.raw)}` },
          },
        },
        scales: axisScales,
      },
    });
  }

  const hist = data.history_series || [];
  if (trendLineCanvas && hist.length > 0) {
    const labels = [...hist.map((h) => h.label), `${data.target_label} (Forecast)`];
    const actualPoints = [...hist.map((h) => h.actual_expense), null];
    const forecastPoints = hist.map((_, idx) =>
      idx === hist.length - 1 ? hist[hist.length - 1].actual_expense : null
    );
    forecastPoints.push(data.predicted_total);

    new Chart(trendLineCanvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Actual Monthly Expenses",
            data: actualPoints,
            borderColor: "#14B8A6",
            backgroundColor: "rgba(20, 184, 166, 0.14)",
            tension: 0.28,
            fill: true,
            pointRadius: 5,
            pointBackgroundColor: "#14B8A6",
          },
          {
            label: "Predicted Next Month",
            data: forecastPoints,
            borderColor: "#4F46E5",
            backgroundColor: "rgba(79, 70, 229, 0.12)",
            borderDash: [7, 5],
            tension: 0.22,
            pointRadius: 6,
            pointBackgroundColor: "#4F46E5",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: legendStyle,
          tooltip: {
            ...tooltipStyle,
            callbacks: {
              label: (ctx) => (ctx.raw !== null ? ` ${ctx.dataset.label}: ${fmt(ctx.raw)}` : ""),
            },
          },
        },
        scales: axisScales,
      },
    });
  }
})();
