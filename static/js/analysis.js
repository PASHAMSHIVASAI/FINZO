(function () {
  const initialEl = document.getElementById("analysisInitialData");
  if (!initialEl || typeof Chart === "undefined") return;

  let data;
  try {
    data = JSON.parse(initialEl.textContent);
  } catch (e) {
    return;
  }

  if (!data || !data.has_data) return;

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

  const pieCanvas = document.getElementById("analysisPieChart");
  const incExpCanvas = document.getElementById("analysisIncExpChart");
  const trendCanvas = document.getElementById("analysisSavingsTrendChart");
  const compareCanvas = document.getElementById("analysisCompareChart");

  const activeCats = (data.category_totals || []).filter((c) => c.amount > 0);
  if (pieCanvas && activeCats.length > 0) {
    new Chart(pieCanvas, {
      type: "doughnut",
      data: {
        labels: activeCats.map((c) => c.name),
        datasets: [
          {
            data: activeCats.map((c) => c.amount),
            backgroundColor: activeCats.map((c) => c.color),
            borderColor: "#FFFFFF",
            borderWidth: 2.5,
            hoverOffset: 8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "58%",
        plugins: {
          legend: { ...legendStyle, position: "bottom" },
          tooltip: {
            ...tooltipStyle,
            callbacks: {
              label: (ctx) => {
                const c = activeCats[ctx.dataIndex];
                return ` ${c.name}: ${fmt(c.amount)} (${c.percentage}%)`;
              },
            },
          },
        },
      },
    });
  }

  const series = data.monthly_series || [];
  if (incExpCanvas && series.length > 0) {
    new Chart(incExpCanvas, {
      type: "bar",
      data: {
        labels: series.map((m) => m.label),
        datasets: [
          {
            label: "Income",
            data: series.map((m) => m.income),
            backgroundColor: "#16A34A",
            borderRadius: 7,
          },
          {
            label: "Expenses",
            data: series.map((m) => m.expenses),
            backgroundColor: "#EF4444",
            borderRadius: 7,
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
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${fmt(ctx.raw)}` },
          },
        },
        scales: axisScales,
      },
    });
  }

  if (trendCanvas && series.length > 0) {
    new Chart(trendCanvas, {
      type: "line",
      data: {
        labels: series.map((m) => m.label),
        datasets: [
          {
            label: "Monthly Expenses",
            data: series.map((m) => m.expenses),
            borderColor: "#EF4444",
            backgroundColor: "rgba(239, 68, 68, 0.08)",
            tension: 0.32,
            fill: true,
            pointRadius: 4.5,
            pointBackgroundColor: "#EF4444",
          },
          {
            label: "Monthly Savings",
            data: series.map((m) => m.savings),
            borderColor: "#14B8A6",
            backgroundColor: "rgba(20, 184, 166, 0.12)",
            tension: 0.32,
            fill: true,
            pointRadius: 4.5,
            pointBackgroundColor: "#14B8A6",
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
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${fmt(ctx.raw)}` },
          },
        },
        scales: axisScales,
      },
    });
  }

  const cmp = data.comparison;
  if (compareCanvas && cmp && cmp.categories) {
    new Chart(compareCanvas, {
      type: "bar",
      data: {
        labels: cmp.categories.map((c) => c.name),
        datasets: [
          {
            label: cmp.month_a.label,
            data: cmp.categories.map((c) => c.month_a_amount),
            backgroundColor: "#94A3B8",
            borderRadius: 6,
          },
          {
            label: cmp.month_b.label,
            data: cmp.categories.map((c) => c.month_b_amount),
            backgroundColor: "#172B4D",
            borderRadius: 6,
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
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${fmt(ctx.raw)}` },
          },
        },
        scales: axisScales,
      },
    });
  }
})();
