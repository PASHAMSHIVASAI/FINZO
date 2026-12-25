(function () {
  const pieCanvas = document.getElementById("dashboardPieChart");
  const barCanvas = document.getElementById("dashboardBarChart");
  if (!pieCanvas || !barCanvas || typeof Chart === "undefined") return;

  let pieChart = null;
  let barChart = null;
  const currency = document.body.dataset.currency || "₹";

  const tooltipStyle = {
    backgroundColor: "#101C2C",
    titleColor: "#FFFFFF",
    bodyColor: "#E2E8F0",
    borderColor: "rgba(255, 255, 255, 0.08)",
    borderWidth: 1,
    padding: 11,
    cornerRadius: 10,
  };

  function renderCharts(data) {
    const cats = data.category_breakdown || [];
    const activeCats = cats.filter((c) => c.amount > 0);
    const pieEmpty = document.getElementById("pieEmptyState");

    if (pieChart) pieChart.destroy();
    if (barChart) barChart.destroy();

    if (activeCats.length === 0) {
      pieCanvas.style.display = "none";
      if (pieEmpty) pieEmpty.style.display = "block";
    } else {
      pieCanvas.style.display = "block";
      if (pieEmpty) pieEmpty.style.display = "none";
      pieChart = new Chart(pieCanvas, {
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
          cutout: "62%",
          plugins: {
            legend: {
              position: "bottom",
              labels: {
                usePointStyle: true,
                pointStyle: "circle",
                boxWidth: 10,
                padding: 16,
                color: "#172B4D",
                font: { size: 12, weight: "600" },
              },
            },
            tooltip: {
              ...tooltipStyle,
              callbacks: {
                label: (ctx) => {
                  const item = activeCats[ctx.dataIndex];
                  return ` ${item.name}: ${window.FINZO.formatMoney(item.amount, currency)} (${item.percentage}%)`;
                },
              },
            },
          },
        },
      });
    }

    barChart = new Chart(barCanvas, {
      type: "bar",
      data: {
        labels: cats.map((c) => c.name),
        datasets: [
          {
            label: `Expenses (${data.period_label})`,
            data: cats.map((c) => c.amount),
            backgroundColor: cats.map((c) => c.color),
            borderRadius: 8,
            maxBarThickness: 38,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            ...tooltipStyle,
            callbacks: {
              label: (ctx) => ` ${window.FINZO.formatMoney(ctx.raw, currency)}`,
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            border: { display: false },
            grid: { color: "#E2E8F0", tickLength: 0 },
            ticks: {
              color: "#718096",
              font: { size: 11 },
              callback: (val) => window.FINZO.formatMoney(val, currency),
            },
          },
          x: {
            border: { display: false },
            grid: { display: false },
            ticks: { color: "#718096", font: { size: 11 } },
          },
        },
      },
    });
  }

  function updateDom(data) {
    const fmt = (v) => window.FINZO.formatMoney(v, currency);
    const esc = window.FINZO.escapeHtml;

    const setText = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };

    setText("dashPeriodBadge", data.period_label);
    setText("kpiIncome", fmt(data.total_income));
    setText("kpiIncomeMeta", `${data.income_count} income entries`);
    setText("kpiExpenses", fmt(data.total_expenses));
    setText("kpiExpensesMeta", `${data.expense_count} expense transactions`);

    const balEl = document.getElementById("kpiBalance");
    if (balEl) {
      balEl.textContent = fmt(data.remaining_balance);
      balEl.className = "kpi-value tabular-nums " + (data.remaining_balance < 0 ? "text-danger" : "");
    }
    setText("kpiBalanceMeta", data.remaining_balance >= 0 ? "Available surplus" : "Monthly deficit");
    setText("kpiSavings", fmt(data.total_savings));
    setText("kpiSavingsRate", `${data.savings_percentage}%`);

    // Monthly Summary block
    setText("sumIncome", fmt(data.total_income));
    setText("sumExpenses", fmt(data.total_expenses));
    setText("sumBalance", fmt(data.remaining_balance));
    setText("sumSavings", `${fmt(data.total_savings)} (${data.savings_percentage}%)`);

    const sumCatBody = document.getElementById("summaryCategoryBody");
    if (sumCatBody) {
      sumCatBody.innerHTML = data.category_breakdown
        .map(
          (c) => `
          <tr>
            <td><span class="cat-dot" style="background:${esc(c.color)}"></span>${esc(c.name)}</td>
            <td class="text-right tabular-nums">${c.percentage}%</td>
            <td class="text-right tabular-nums"><strong>${fmt(c.amount)}</strong></td>
          </tr>`
        )
        .join("");
    }

    const recentBody = document.getElementById("recentTxBody");
    const recentEmpty = document.getElementById("recentTxEmpty");
    const recentTableWrap = document.getElementById("recentTxTableWrap");
    if (recentBody && recentEmpty && recentTableWrap) {
      if (!data.recent_transactions || data.recent_transactions.length === 0) {
        recentTableWrap.style.display = "none";
        recentEmpty.style.display = "block";
      } else {
        recentTableWrap.style.display = "block";
        recentEmpty.style.display = "none";
        recentBody.innerHTML = data.recent_transactions
          .map((tx) => {
            const isInc = tx.tx_type === "income";
            const badgeCls = isInc ? "badge-success" : "badge-neutral";
            const amtCls = isInc ? "text-success" : "text-danger";
            const prefix = isInc ? "+" : "-";
            return `
              <tr>
                <td class="tabular-nums">${esc(tx.tx_date)}</td>
                <td><span class="badge ${badgeCls}">${esc(tx.label)}</span></td>
                <td>${esc(tx.description || "—")}</td>
                <td class="text-muted">${esc(tx.detail)}</td>
                <td class="text-right tabular-nums ${amtCls}"><strong>${prefix}${fmt(tx.amount)}</strong></td>
              </tr>`;
          })
          .join("");
      }
    }

    renderCharts(data);
  }

  // Initial render from embedded server data
  const initialScript = document.getElementById("dashboardInitialData");
  if (initialScript) {
    try {
      renderCharts(JSON.parse(initialScript.textContent));
    } catch (err) {
      console.error("Failed to parse dashboard data", err);
    }
  }

  // Month & year dynamic selector
  const monthSelect = document.getElementById("dashMonthSelect");
  const yearSelect = document.getElementById("dashYearSelect");

  async function loadSelectedMonth() {
    if (!monthSelect || !yearSelect) return;
    const m = monthSelect.value;
    const y = yearSelect.value;
    const url = `/api/dashboard?month=${encodeURIComponent(m)}&year=${encodeURIComponent(y)}`;
    try {
      const resp = await fetch(url);
      if (!resp.ok) return;
      const payload = await resp.json();
      updateDom(payload);
      const nextUrl = `${window.location.pathname}?month=${encodeURIComponent(m)}&year=${encodeURIComponent(y)}`;
      window.history.replaceState({}, "", nextUrl);
    } catch (err) {
      console.error("Dashboard refresh failed", err);
    }
  }

  if (monthSelect) monthSelect.addEventListener("change", loadSelectedMonth);
  if (yearSelect) yearSelect.addEventListener("change", loadSelectedMonth);
})();
