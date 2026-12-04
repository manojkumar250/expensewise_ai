const reportFilterForm = document.querySelector("#report-filters");
if (reportFilterForm) {
    reportFilterForm.querySelectorAll("select").forEach((select) => {
        select.addEventListener("change", () => reportFilterForm.requestSubmit());
    });
}

const chartDataElement = document.querySelector("#report-chart-data");
if (chartDataElement) {
    const reportData = JSON.parse(chartDataElement.textContent);
    if (typeof Chart === "undefined") {
        const chartGrid = document.querySelector(".chart-grid");
        const notice = document.createElement("p");
        notice.className = "message message-error";
        notice.setAttribute("role", "alert");
        notice.textContent = "Charts could not load. Check your internet connection and reload the report.";
        chartGrid.prepend(notice);
    } else {
        Chart.defaults.font.family = "Inter, ui-sans-serif, system-ui, sans-serif";
        Chart.defaults.color = "#718096";

        const currencyAxis = {
            ticks: {
                callback(value) {
                    return `$${Number(value).toLocaleString()}`;
                },
            },
            grid: { color: "#edf1f2" },
        };
        const commonOptions = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "bottom", labels: { usePointStyle: true, padding: 18 } },
            },
        };

        new Chart(document.querySelector("#income-expense-chart"), {
            type: "bar",
            data: {
                labels: reportData.months,
                datasets: [
                    {
                        label: "Income",
                        data: reportData.income,
                        backgroundColor: "#32a879",
                        borderRadius: 5,
                    },
                    {
                        label: "Expenses",
                        data: reportData.expenses,
                        backgroundColor: "#df7278",
                        borderRadius: 5,
                    },
                ],
            },
            options: {
                ...commonOptions,
                scales: { y: currencyAxis, x: { grid: { display: false } } },
            },
        });

        new Chart(document.querySelector("#category-chart"), {
            type: "doughnut",
            data: {
                labels: reportData.categories,
                datasets: [{
                    data: reportData.categoryExpenses,
                    backgroundColor: [
                        "#32a879", "#e9a23b", "#5588c8", "#bd76bd",
                        "#e27664", "#64a9a7", "#7d8bd1", "#a9b356",
                    ],
                    borderWidth: 2,
                    borderColor: "#fff",
                }],
            },
            options: {
                ...commonOptions,
                cutout: "64%",
                plugins: {
                    ...commonOptions.plugins,
                    legend: { position: "right", labels: { usePointStyle: true, padding: 14 } },
                },
            },
        });

        new Chart(document.querySelector("#spending-trend-chart"), {
            type: "line",
            data: {
                labels: reportData.months,
                datasets: [{
                    label: "Expenses",
                    data: reportData.expenses,
                    borderColor: "#df7278",
                    backgroundColor: "rgba(223, 114, 120, .12)",
                    fill: true,
                    tension: 0.32,
                    pointRadius: 3,
                }],
            },
            options: {
                ...commonOptions,
                scales: { y: currencyAxis, x: { grid: { display: false } } },
            },
        });

        new Chart(document.querySelector("#monthly-comparison-chart"), {
            type: "bar",
            data: {
                labels: ["Income", "Expenses", "Savings"],
                datasets: [{
                    label: reportData.selectedMonth,
                    data: [
                        reportData.selectedIncome,
                        reportData.selectedExpenses,
                        reportData.selectedSavings,
                    ],
                    backgroundColor: ["#32a879", "#df7278", "#5588c8"],
                    borderRadius: 6,
                }],
            },
            options: {
                ...commonOptions,
                indexAxis: "y",
                plugins: { legend: { display: false } },
                scales: { x: currencyAxis, y: { grid: { display: false } } },
            },
        });
    }
}
