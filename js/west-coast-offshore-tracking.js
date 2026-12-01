(() => {
  const byId = id => document.getElementById(id);
  const chart = byId('lipton-dev-chart');
  const map = L.map(chart).setView([-33.55, 18.15], 9);
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Esri'
  }).addTo(map);
  const tracks = L.layerGroup().addTo(map);
  const scrub = byId('lipton-dev-scrub');
  const play = byId('lipton-dev-play');
  const rows = byId('lipton-dev-tbody');
  const status = byId('tracking-dev2-sailfish-meta');
  const fmt = new Intl.DateTimeFormat('en-ZA', {
    timeZone: 'Africa/Johannesburg', dateStyle: 'short', timeStyle: 'medium'
  });
  const colors = ['#62dcff','#ffd576','#f487b7','#ade37d','#b3a4ff','#ff9a6d'];
  let race, fleet = '', selected = '', rate = 30, timer;

  function render() {
    if (!race) return;
    const cursor = Math.round(race.start + (race.end - race.start) * Number(scrub.value) / 1000);
    byId('lipton-dev-map-hud-clock').textContent = fmt.format(cursor);
    tracks.clearLayers();
    rows.replaceChildren();
    race.boats.forEach((boat, i) => {
      if (fleet && boat.fleet !== fleet) return;
      const seen = boat.fixes.filter(fix => fix[0] <= cursor);
      const last = seen.at(-1);
      const color = colors[i % colors.length];
      if (last) {
        const line = L.polyline(seen.map(fix => fix.slice(1)), {color, weight: selected === boat.name ? 4 : 2});
        tracks.addLayer(line);
        tracks.addLayer(L.circleMarker(last.slice(1), {
          radius: selected === boat.name ? 8 : 5, color, fillOpacity: 1
        }).bindTooltip(boat.name));
      }
      const row = rows.insertRow();
      row.insertCell().textContent = boat.sail;
      const label = document.createElement('button');
      label.type = 'button';
      label.textContent = boat.name;
      label.addEventListener('click', () => {
        selected = boat.name;
        if (last) map.panTo(last.slice(1));
        render();
      });
      row.insertCell().append(label);
      row.insertCell().textContent = boat.fleet;
      row.insertCell().textContent = last ? fmt.format(last[0]) : '—';
    });
  }

  function fit() {
    if (!race) return;
    const points = race.boats.filter(boat => !fleet || boat.fleet === fleet).flatMap(boat => boat.fixes.map(fix => fix.slice(1)));
    if (points.length) map.fitBounds(points, {padding: [28,28], maxZoom: 14});
  }
  function pause() {
    clearInterval(timer);
    timer = undefined;
    play.setAttribute('aria-label', 'Play');
    play.classList.remove('is-playing');
  }
  play.onclick = () => {
    if (timer) return pause();
    if (scrub.value === '1000') scrub.value = 0;
    play.setAttribute('aria-label', 'Pause');
    play.classList.add('is-playing');
    timer = setInterval(() => {
      const delta = 1000 * rate * 0.25 / ((race.end - race.start) / 1000);
      scrub.value = Math.min(1000, Number(scrub.value) + Math.max(1, delta));
      render();
      if (scrub.value === '1000') pause();
    }, 250);
  };
  const updateRate = () => byId('lipton-dev-rate').textContent = rate + '×';
  byId('lipton-dev-slower').onclick = () => { rate = Math.max(1, Math.round(rate / 2)); updateRate(); };
  byId('lipton-dev-faster').onclick = () => { rate = Math.min(480, rate * 2); updateRate(); };
  byId('tracking-dev2-cam-btn').onclick = fit;
  const board = byId('tracking-dev2-ranking');
  byId('tracking-dev2-ranking-hide').onclick = () => { board.hidden = true; };
  const showBoard = document.createElement('button');
  showBoard.textContent = 'Fleet board';
  showBoard.onclick = () => { board.hidden = false; };
  byId('lipton-dev-race-boxes').append(showBoard);
  scrub.oninput = () => { pause(); render(); };
  for (const name of ['', 'A / B / Multihull', 'Class C']) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'lipton-dev-race-box';
    button.textContent = name || 'All boats';
    button.onclick = () => { fleet = name; render(); fit(); };
    byId('lipton-dev-race-boxes').append(button);
  }
  fetch('/data/west-coast-offshore-gps.json', {cache: 'no-store'}).then(response => {
    if (!response.ok) throw new Error('GPS snapshot unavailable');
    return response.json();
  }).then(data => {
    race = data;
    scrub.value = 1000;
    play.disabled = race.end <= race.start;
    status.textContent = 'YB snapshot · ' + fmt.format(race.end) + ' SAST';
    byId('lipton-dev-race-label').textContent = 'Tracked fleet';
    byId('lipton-dev-map-hud-name').textContent = 'West Coast Offshore';
    updateRate();
    fit();
    render();
  }).catch(error => { status.textContent = error.message; });
})();
