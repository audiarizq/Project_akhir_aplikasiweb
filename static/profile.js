const joinedRoomGrid = document.querySelector('#joined-room-grid');

function profileEscapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character]));
}

function renderJoinedRooms(databaseRooms = null) {
  if (!joinedRoomGrid) return;

  const email = (document.body.dataset.userEmail || '').trim().toLowerCase();
  const empty = document.querySelector('#joined-rooms-empty');
  const count = document.querySelector('#joined-room-count');
  let rooms = databaseRooms;

  if (!Array.isArray(rooms)) {
    try {
      rooms = JSON.parse(localStorage.getItem('badmimate-created-rooms') || '[]');
    } catch (error) {
      rooms = [];
    }
  }

  const joinedRooms = rooms.filter(room => (room.participants || []).some(person =>
    String(person.email || '').trim().toLowerCase() === email
  ));

  count.textContent = `${joinedRooms.length} room`;
  empty.classList.toggle('visible', joinedRooms.length === 0);
  joinedRoomGrid.innerHTML = joinedRooms.map(room => `<article class="joined-room-card ${room.completed ? 'completed' : ''}">
    <span class="level-pill">${profileEscapeHtml(room.level || 'Semua level')}</span>
    <h3>${profileEscapeHtml(room.title)}</h3>
    <p>📍 ${profileEscapeHtml(room.place)}</p>
    <small>◷ ${profileEscapeHtml(room.dateLabel || room.date || '')} · ${profileEscapeHtml(room.time || '')}</small>
    ${room.completed ? '<span class="joined-room-completed">Room selesai dan tersimpan di riwayat</span>' : `<a href="${profileEscapeHtml(document.body.dataset.indexUrl)}#rooms/${encodeURIComponent(room.title)}">Lihat detail room ↗</a>`}
  </article>`).join('');
}

function profileDate(value) {
  if (!value) return 'Tanggal tidak tersedia';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
}

function renderProfileMatchRatings(databaseEntries = null) {
  const target = document.querySelector('#profile-match-ratings');
  if (!target) return;
  const trend = document.querySelector('#profile-rating-trend');
  const empty = document.querySelector('#profile-rating-empty');
  const count = document.querySelector('#profile-rating-count');
  const email = (document.body.dataset.userEmail || '').trim().toLowerCase();
  let entries = databaseEntries;
  if (!Array.isArray(entries)) {
    let rooms = [];
    try {
      rooms = JSON.parse(localStorage.getItem('badmimate-created-rooms') || '[]');
    } catch (error) {
      rooms = [];
    }
    entries = rooms.flatMap(room => (room.matches || []).filter(match => {
      const players = [...(match.teamA || []), ...(match.teamB || [])];
      return players.some(person => String(person.email || '').trim().toLowerCase() === email);
    }).filter(match => (match.ratings || []).length).map(match => ({ room, match })));
  }

  const orderedEntries = entries.slice().reverse().map((entry, index) => ({ ...entry, matchNumber: index + 1 }));
  count.textContent = `${orderedEntries.length} match`;
  empty.classList.toggle('visible', orderedEntries.length === 0);
  if (!orderedEntries.length) {
    trend.innerHTML = '';
    target.innerHTML = '';
    return;
  }
  trend.innerHTML = `<div class="profile-rating-trend"><div class="profile-rating-trend-head"><strong>Grafik perkembangan rating</strong><small>Semakin tinggi batang, semakin tinggi rating match</small></div><div class="profile-rating-bars">${orderedEntries.map(entry => {
    const average = entry.match.ratings.reduce((sum, item) => sum + Number(item.rating || 0), 0) / entry.match.ratings.length;
    return `<button type="button" class="profile-rating-bar" data-trend-match="${entry.matchNumber}" title="Match ${entry.matchNumber}: ${average.toFixed(1)}/5"><i style="height:${average / 5 * 100}%"></i><small>${entry.matchNumber}</small></button>`;
  }).join('')}</div></div>`;
  target.innerHTML = orderedEntries.map(({ room, match, matchNumber }) => {
    const averageRating = match.ratings.reduce((sum, item) => sum + Number(item.rating || 0), 0) / match.ratings.length;
    const currentTeam = (match.teamA || []).some(person => String(person.email || '').trim().toLowerCase() === email) ? 'A' : 'B';
    const ownScore = match.ownScore ?? (currentTeam === 'A' ? match.scoreA : match.scoreB);
    const opponentScore = match.opponentScore ?? (currentTeam === 'A' ? match.scoreB : match.scoreA);
    const result = match.result || ((currentTeam === match.winner) ? 'Menang' : 'Kalah');
    const maxScore = Math.max(Number(ownScore) || 0, Number(opponentScore) || 0, 1);
    return `<article class="profile-match-rating" data-profile-match="${matchNumber}" role="button" tabindex="0"><div class="profile-match-rating-head"><div><strong>${profileEscapeHtml(room.title)}</strong><small>Match ${matchNumber} · ${profileDate(match.createdAt)} · ${result}</small></div><b>${ownScore} - ${opponentScore}</b></div><div class="rating-graph-row"><span>Rating</span><div class="rating-graph"><i style="width:${averageRating / 5 * 100}%"></i></div><b>${averageRating.toFixed(1)}/5</b><small>${match.ratings.length} rating</small></div><div class="profile-match-rating-detail"><div class="rating-detail-stat"><span>Hasil</span><b>${result}</b></div><div class="rating-detail-stat"><span>Poin kamu</span><div class="rating-detail-bar"><i style="width:${(Number(ownScore) || 0) / maxScore * 100}%"></i></div><b>${ownScore}</b></div><div class="rating-detail-stat"><span>Poin lawan</span><div class="rating-detail-bar opponent"><i style="width:${(Number(opponentScore) || 0) / maxScore * 100}%"></i></div><b>${opponentScore}</b></div><div class="rating-detail-stat"><span>Pertandingan ke-</span><b>${matchNumber}</b></div></div></article>`;
  }).join('');
  target.querySelectorAll('.profile-match-rating').forEach(card => {
    const toggleDetail = () => card.classList.toggle('expanded');
    card.addEventListener('click', toggleDetail);
    card.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); toggleDetail(); }
    });
  });
  trend.querySelectorAll('[data-trend-match]').forEach(button => button.addEventListener('click', () => {
    const card = target.querySelector(`[data-profile-match="${button.dataset.trendMatch}"]`);
    if (!card) return;
    card.classList.add('expanded');
    card.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }));
}

renderJoinedRooms();
renderProfileMatchRatings();
fetch('/api/profile/rooms').then(response => response.ok ? response.json() : null).then(data => {
  if (data) renderJoinedRooms(data.rooms);
}).catch(() => null);
fetch('/api/profile/match-ratings').then(response => response.ok ? response.json() : null).then(data => {
  if (data) renderProfileMatchRatings(data.entries);
}).catch(() => null);
