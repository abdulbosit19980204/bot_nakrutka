/* global Chart */

async function fetchSummary() {
  try {
    const response = await fetch("/dashboard/api/summary/", {
      headers: {
        "X-Requested-With": "XMLHttpRequest",
      },
      credentials: "include",
    });
    if (!response.ok) {
      throw new Error(`Failed to load summary: ${response.status}`);
    }
    const data = await response.json();
    updateSummary(data);
    return data;
  } catch (error) {
    console.error(error);
  }
}

function updateSummary(data) {
  document
    .querySelectorAll("[data-metric]")
    .forEach((element) => {
      const metric = element.dataset.metric;
      element.textContent =
        typeof data[metric] !== "undefined" ? data[metric] : "-";
    });

  const invitesList = document.getElementById("recent-invites");
  invitesList.innerHTML = "";
  if (!data.recent_invites || data.recent_invites.length === 0) {
    const li = document.createElement("li");
    li.className = "list__empty";
    li.textContent = "No recent invites";
    invitesList.appendChild(li);
  } else {
    data.recent_invites.forEach((invite) => {
      const li = document.createElement("li");
      li.innerHTML = `
        <span>
          <strong>${invite.member_username || invite.member_id}</strong>
          <small style="display:block;color:rgba(226,232,240,0.6);">${invite.job}</small>
        </span>
        <span>${invite.status}</span>
      `;
      invitesList.appendChild(li);
    });
  }
}

function initChart(data) {
  const ctx = document.getElementById("jobs-chart");
  if (!ctx || typeof Chart === "undefined") {
    return;
  }
  return new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: ["Active", "Pending"],
      datasets: [
        {
          data: [data.active_jobs, data.pending_jobs],
          backgroundColor: ["#3b82f6", "#f97316"],
          borderWidth: 0,
        },
      ],
    },
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  const summary = await fetchSummary();
  initChart(summary || { active_jobs: 0, pending_jobs: 0 });

  setInterval(fetchSummary, 60_000);
});

