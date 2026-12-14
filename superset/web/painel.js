const guest = async () => (await fetch('/seduc/guest')).json();

await supersetEmbeddedSdk.embedDashboard({
  id: (await guest()).embedId,
  supersetDomain: location.origin,
  mountPoint: document.getElementById('dashboard'),
  fetchGuestToken: async () => (await guest()).token,
  dashboardUiConfig: { hideTitle: true, hideChartControls: true, filters: { visible: false } },
});
