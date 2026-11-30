const header = document.querySelector('#header');
const menu = document.querySelector('.menu-toggle');
const nav = document.querySelector('.nav-links');
window.addEventListener('scroll', () => header.classList.toggle('scrolled', window.scrollY > 24));
menu.addEventListener('click', () => { const open = nav.classList.toggle('open'); menu.setAttribute('aria-expanded', open); });
document.querySelectorAll('.nav-links a').forEach(link => link.addEventListener('click', () => nav.classList.remove('open')));

const authTabs = document.querySelectorAll('[data-auth-tab]');
const loginForm = document.querySelector('#login-form');
const registerForm = document.querySelector('#register-form');
const authButtons = document.querySelectorAll('.auth-tab');

function showAuthTab(tab) {
  const registering = tab === 'register';
  loginForm.classList.toggle('hidden', registering);
  registerForm.classList.toggle('hidden', !registering);
  authButtons.forEach(button => button.classList.toggle('active', button.dataset.authTab === tab));
}

authTabs.forEach(button => button.addEventListener('click', () => showAuthTab(button.dataset.authTab)));
const roomsFilter = document.querySelector('#rooms-filter-form');
const roomDetail = document.querySelector('#room-detail');
let roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
let serverRooms = [];
let roomLocationRanking = null;
let locationPickerMap = null;
let locationPickerMarker = null;
const fieldsFilter = document.querySelector('#fields-filter-form');
const courtCards = document.querySelectorAll('.court-option');
const playersFilter = document.querySelector('#players-filter-form');
const playerCards = document.querySelectorAll('.player-card');
let fieldMap = null;
let fieldMapRequest = 0;
let photoViewer = null;
let bookingTimer = null;
let roomCreationContext = null;
const checkoutPage = document.querySelector('#checkout-page');
const currentUserEmail = (document.body.dataset.userEmail || '').trim().toLowerCase();
const currentUserName = document.body.dataset.userName || 'Player';
const currentUserId = document.body.dataset.userId || '';

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character]));
}

function openCheckout(context) {
  roomCreationContext = context;
  context.time = context.items.map(item => item.time).join(' · ');
  context.date = context.items[0]?.date || context.date;
  context.dateLabel = context.items[0]?.dateLabel || context.dateLabel;
  context.courts = [...new Set(context.items.map(item => item.court))].join(', ');
  context.courtCount = new Set(context.items.map(item => item.court)).size;
  document.querySelector('#checkout-venue-name').textContent = context.venueName;
  document.querySelector('#checkout-venue-address').textContent = context.address || context.place;
  const schedules = document.querySelector('#checkout-schedules');
  schedules.innerHTML = context.items.map((item, index) => `<div class="checkout-schedule" data-index="${index}"><div><strong>${escapeHtml(item.court)}</strong><span>${escapeHtml(item.dateLabel)} · ${escapeHtml(item.time)}</span></div><button type="button" class="checkout-remove" aria-label="Hapus jadwal">×</button></div>`).join('');
  document.querySelector('#checkout-item-count').textContent = `${context.courtCount} lapangan · ${context.items.length} jadwal`;
  document.querySelector('#checkout-total-price').textContent = context.price;
  schedules.querySelectorAll('.checkout-remove').forEach(button => button.addEventListener('click', () => {
    context.items.splice(Number(button.closest('.checkout-schedule').dataset.index), 1);
    if (!context.items.length) {
      window.location.hash = `#bikin-room/${encodeURIComponent(context.courtName)}`;
      return;
    }
    context.total = context.items.reduce((sum, item) => sum + item.amount, 0);
    context.price = money(context.total);
    openCheckout(context);
  }));
  window.location.hash = '#checkout';
}

function appendCreatedRoom(room) {
  if (room.completed) return;
  const grid = document.querySelector('#all-room-grid');
  const card = document.createElement('article');
  card.className = 'room-card all-room-card';
  card.dataset.createdRoom = 'true';
  card.dataset.roomId = room.id || room.serverId || '';
  card.dataset.venueId = room.venueId || '';
  card.dataset.venueName = room.venueName || room.place || '';
  card.dataset.address = room.address || '';
  card.dataset.title = room.title;
  card.dataset.location = room.place.toLowerCase();
  card.dataset.place = room.place;
  card.dataset.dateLabel = room.dateLabel || room.date;
  card.dataset.time = room.time;
  card.dataset.level = room.level;
  card.dataset.price = room.pricePerPerson || room.price;
  card.dataset.slots = room.slots;
  card.dataset.date = room.dateValue || room.date_value || room.date;
  card.dataset.requirement = room.requirement;
  card.dataset.mode = room.mode;
  card.dataset.capacity = room.capacity;
  card.dataset.ownerEmail = room.renter?.email || room.ownerEmail || '';
  card.innerHTML = `<div class="room-image ${room.tone}"><span class="court-label">BADMIMATE<br><b>OPEN PLAY</b></span><span class="level-pill">${escapeHtml(room.level)}</span></div><div class="room-content"><h3>${escapeHtml(room.title)}</h3><p>📍 ${escapeHtml(room.place)}</p><div class="room-meta"><span>◷ ${escapeHtml(room.dateLabel || room.date)}<br><small>${escapeHtml(room.time)}</small></span><strong>${escapeHtml(room.pricePerPerson || room.price)}<small>/orang</small></strong></div><div class="room-footer"><span class="mini-avatars">● ● ●</span><span class="slots">${escapeHtml(room.slots)}</span><span class="room-distance"></span><a href="#rooms/${encodeURIComponent(room.title)}">Gabung ↗</a></div></div>`;
  grid.prepend(card);
  const featuredCard = card.cloneNode(true);
  featuredCard.dataset.createdRoom = 'true';
  featuredCard.classList.remove('all-room-card');
  featuredCard.classList.add('created-featured-room');
  const featuredGrid = document.querySelector('#featured-rooms .room-grid');
  if (featuredGrid) featuredGrid.prepend(featuredCard);
  roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
  filterRooms();
}

function restoreCreatedRooms() {
  try { (JSON.parse(localStorage.getItem('badmimate-created-rooms') || '[]')).forEach(appendCreatedRoom); } catch (error) { /* storage unavailable */ }
}

async function loadDatabaseRooms() {
  try {
    const response = await fetch('/api/rooms');
    if (!response.ok) return;
    const data = await response.json();
    serverRooms = data.rooms || [];
    saveCreatedRooms(serverRooms);
    document.querySelectorAll('article[data-created-room="true"]').forEach(card => card.remove());
    serverRooms.forEach(appendCreatedRoom);
    roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
    filterRooms();
    renderOwnerRooms();
    if (window.location.hash.startsWith('#rooms/')) updatePageFromHash();
  } catch (error) { /* database service unavailable */ }
}

function getCreatedRooms() {
  try { return JSON.parse(localStorage.getItem('badmimate-created-rooms') || '[]'); } catch (error) { return []; }
}

function saveCreatedRooms(rooms) {
  try { localStorage.setItem('badmimate-created-rooms', JSON.stringify(rooms)); } catch (error) { /* storage unavailable */ }
}

function cacheRoom(room) {
  if (!room) return;
  const rooms = getCreatedRooms().filter(item => item.id !== room.id && item.title !== room.title);
  rooms.unshift(room);
  saveCreatedRooms(rooms);
  serverRooms = serverRooms.filter(item => item.id !== room.id && item.title !== room.title);
  serverRooms.unshift(room);
}

function findCreatedRoom(title) {
  return getCreatedRooms().find(room => room.title === title);
}

function profileMarkup(person) {
  const groups = Object.entries(person.groups || {});
  return `<div class="room-profile-detail"><strong>Profil ${escapeHtml(person.name)}</strong><span>Kategori: ${escapeHtml(person.level || 'Belum dinilai')} · Rating: ★ ${escapeHtml(person.rating || '—')}</span><span>${groups.length ? `Skill: ${groups.map(([name, value]) => `${escapeHtml(name)} (${Number(value).toFixed(1)}/5)`).join(', ')}` : 'Skill belum dilengkapi.'}</span></div>`;
}

function renderOwnerRooms() {
  const grid = document.querySelector('#owner-room-grid');
  const empty = document.querySelector('#owner-rooms-empty');
  const panel = document.querySelector('#created-rooms-panel');
  if (!grid || !empty || !panel) return;
  panel.hidden = !currentUserEmail;
  if (!currentUserEmail) return;
  const rooms = getCreatedRooms().filter(room =>
    !room.completed && (room.renter?.email || room.ownerEmail || '').trim().toLowerCase() === currentUserEmail
  );
  grid.innerHTML = rooms.map(room => {
    const completed = Boolean(room.completed);
    const pending = room.joinRequests || [];
    const participants = room.participants || [];
    const requestMarkup = pending.length ? `<div class="room-requests"><strong>Permintaan bergabung</strong>${pending.map(person => `<div class="room-person"><div><button type="button" class="room-profile-toggle">${escapeHtml(person.name)}</button><small>${escapeHtml(person.level || 'Belum dinilai')} · ★ ${escapeHtml(person.rating || '—')} · ${escapeHtml(person.email)}</small>${profileMarkup(person)}</div><div class="room-decisions"><button type="button" class="room-decision approve" title="Setujui player" aria-label="Setujui player" data-room-title="${escapeHtml(room.title)}" data-person-email="${escapeHtml(person.email)}">✓</button><button type="button" class="room-decision reject" title="Tolak player" aria-label="Tolak player" data-room-title="${escapeHtml(room.title)}" data-person-email="${escapeHtml(person.email)}">×</button></div></div>`).join('')}</div>` : '';
    const peopleMarkup = participants.length ? `<div class="room-people"><strong>Yang sudah bergabung (${participants.length})</strong>${participants.map(person => `<span>✓ ${escapeHtml(person.name)}</span>`).join('')}</div>` : '<p class="owner-room-muted">Belum ada player yang bergabung.</p>';
    const detailLink = completed ? '' : `<a href="#rooms/${encodeURIComponent(room.title)}" class="owner-room-detail">Lihat detail ↗</a>`;
    const completedLabel = completed ? '<span class="owner-room-completed">Room selesai</span>' : '';
    return `<article class="owner-room-card"><div><span class="level-pill">${escapeHtml(room.level || 'Semua level')}</span><h3>${escapeHtml(room.title)}</h3><p>📍 ${escapeHtml(room.place)}</p><small>${escapeHtml(room.dateLabel)} · ${escapeHtml(room.time)}</small></div>${detailLink}${completedLabel}${completed ? '' : requestMarkup}${peopleMarkup}</article>`;
  }).join('');
  empty.classList.toggle('visible', rooms.length === 0);
}

function closePhotoViewer() {
  if (photoViewer) {
    photoViewer.remove();
    photoViewer = null;
  }
}

function openPhotoViewer(source, alt) {
  closePhotoViewer();
  photoViewer = document.createElement('div');
  photoViewer.className = 'photo-viewer';
  photoViewer.setAttribute('role', 'dialog');
  photoViewer.setAttribute('aria-label', 'Tampilan foto detail');
  photoViewer.innerHTML = `<button class="photo-viewer-close" type="button" aria-label="Tutup foto">×</button><img src="${source}" alt="${alt}">`;
  document.body.appendChild(photoViewer);
  photoViewer.querySelector('.photo-viewer-close').addEventListener('click', closePhotoViewer);
  photoViewer.addEventListener('click', event => {
    if (event.target === photoViewer) closePhotoViewer();
  });
}

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') closePhotoViewer();
});

async function initializeFieldMap(court) {
  const mapElement = document.querySelector('#field-map');
  const statusElement = document.querySelector('#field-map-status');
  if (!mapElement || !statusElement || typeof L === 'undefined') return;

  fieldMapRequest += 1;
  const requestId = fieldMapRequest;
  if (fieldMap) {
    fieldMap.remove();
    fieldMap = null;
  }

  const showMap = (latitude, longitude, zoom, message) => {
    fieldMap = L.map(mapElement).setView([latitude, longitude], zoom);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19
    }).addTo(fieldMap);
    L.marker([latitude, longitude]).addTo(fieldMap).bindPopup(court.dataset.name).openPopup();
    statusElement.textContent = message;
    window.setTimeout(() => fieldMap && fieldMap.invalidateSize(), 0);
  };

  const latitude = Number(court.dataset.latitude);
  const longitude = Number(court.dataset.longitude);
  if (Number.isFinite(latitude) && Number.isFinite(longitude)) {
    showMap(latitude, longitude, 16, 'Lokasi venue berdasarkan data koordinat.');
    return;
  }

  statusElement.textContent = 'Mencari lokasi venue di OpenStreetMap...';
  const venueQuery = `${court.dataset.name}, ${court.dataset.address || court.dataset.place}`;
  const search = async query => {
    const params = new URLSearchParams({
      format: 'jsonv2',
      limit: '1',
      q: query,
      'accept-language': 'id'
    });
    const response = await fetch(`https://nominatim.openstreetmap.org/search?${params}`);
    if (!response.ok) throw new Error('Gagal menghubungi layanan peta.');
    return response.json();
  };

  try {
    let results = await search(venueQuery);
    let approximate = false;
    if (!results.length) {
      results = await search(court.dataset.place);
      approximate = true;
    }
    if (requestId !== fieldMapRequest || !results.length) {
      if (!results.length) statusElement.textContent = 'Lokasi belum ditemukan. Silakan tambahkan alamat atau koordinat nanti.';
      return;
    }

    const result = results[0];
    showMap(Number(result.lat), Number(result.lon), approximate ? 11 : 15, approximate
      ? `Lokasi venue belum ditemukan secara spesifik. Menampilkan area ${court.dataset.place}.`
      : 'Lokasi ditemukan berdasarkan data OpenStreetMap.');
  } catch (error) {
    if (requestId === fieldMapRequest) {
      statusElement.textContent = 'Peta belum dapat dimuat. Silakan coba lagi nanti.';
    }
  }
}

function filterRooms() {
  const location = roomLocationRanking ? '' : document.querySelector('#room-location').value.trim().toLowerCase();
  const cards = [...document.querySelectorAll('.all-room-card')];
  let visible = 0;
  cards.forEach(card => {
    const matches = !location || card.dataset.location.includes(location);
    card.hidden = !matches;
    const distance = roomLocationRanking?.get(card.dataset.venueId);
    const distanceElement = card.querySelector('.room-distance');
    if (distanceElement) distanceElement.textContent = distance === undefined ? '' : `${distance.toFixed(2)} km`;
    if (matches) visible += 1;
  });
  if (roomLocationRanking) {
    cards.sort((first, second) => (roomLocationRanking.get(first.dataset.venueId) ?? Number.POSITIVE_INFINITY) - (roomLocationRanking.get(second.dataset.venueId) ?? Number.POSITIVE_INFINITY));
    const grid = document.querySelector('#all-room-grid');
    cards.forEach(card => grid.appendChild(card));
  }
  document.querySelector('#room-count').textContent = `${visible} room tersedia`;
  document.querySelector('#rooms-empty').classList.toggle('visible', visible === 0);
}

function closeLocationPicker() {
  const modal = document.querySelector('#location-picker');
  if (locationPickerMap) {
    locationPickerMap.remove();
    locationPickerMap = null;
    locationPickerMarker = null;
  }
  if (modal) modal.remove();
}

function applyRoomLocation(latitude, longitude) {
  fetch(`/api/nearest-gors?latitude=${encodeURIComponent(latitude)}&longitude=${encodeURIComponent(longitude)}`)
    .then(async response => {
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Lokasi tidak dapat diproses.');
      roomLocationRanking = new Map((data.recommendations || []).map(item => [item.id, item.distance_km]));
      document.querySelector('#room-location').value = `Lokasi dipilih (${Number(latitude).toFixed(4)}, ${Number(longitude).toFixed(4)})`;
      filterRooms();
      closeLocationPicker();
    }).catch(error => alert(error.message));
}

function openLocationPicker() {
  if (document.querySelector('#location-picker')) return;
  const modal = document.createElement('div');
  modal.id = 'location-picker';
  modal.className = 'location-picker-overlay';
  modal.innerHTML = `<div class="location-picker-card"><div class="location-picker-head"><div><p class="eyebrow">Cari room terdekat</p><h2>Pilih lokasi kamu</h2></div><button type="button" class="location-picker-close" aria-label="Tutup">×</button></div><p class="location-picker-help">Gunakan lokasi perangkat atau klik titik pada peta.</p><div id="location-picker-map" class="location-picker-map"></div><div class="location-picker-actions"><button type="button" class="button location-use-gps">Gunakan lokasi saya</button><button type="button" class="button location-confirm" disabled>Pakai lokasi ini</button></div></div>`;
  document.body.appendChild(modal);
  modal.querySelector('.location-picker-close').addEventListener('click', closeLocationPicker);
  if (typeof L === 'undefined') {
    modal.querySelector('.location-picker-help').textContent = 'Peta belum tersedia. Silakan muat ulang halaman.';
    return;
  }
  locationPickerMap = L.map('location-picker-map').setView([-7.7956, 110.3695], 11);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; OpenStreetMap contributors' }).addTo(locationPickerMap);
  let selectedCoordinates = null;
  const setLocation = (latitude, longitude) => {
    selectedCoordinates = [latitude, longitude];
    if (locationPickerMarker) locationPickerMarker.setLatLng(selectedCoordinates);
    else locationPickerMarker = L.marker(selectedCoordinates).addTo(locationPickerMap);
    modal.querySelector('.location-confirm').disabled = false;
  };
  locationPickerMap.on('click', event => setLocation(event.latlng.lat, event.latlng.lng));
  modal.querySelector('.location-use-gps').addEventListener('click', () => {
    if (!navigator.geolocation) { alert('Browser tidak mendukung deteksi lokasi.'); return; }
    navigator.geolocation.getCurrentPosition(position => {
      const { latitude, longitude } = position.coords;
      locationPickerMap.setView([latitude, longitude], 14);
      setLocation(latitude, longitude);
    }, () => alert('Izin lokasi tidak diberikan. Silakan pilih titik di peta.'));
  });
  modal.querySelector('.location-confirm').addEventListener('click', () => {
    if (selectedCoordinates) applyRoomLocation(...selectedCoordinates);
  });
}

function parseClock(value) {
  const match = String(value || '').replace('.', ':').match(/(\d{1,2}):(\d{2})/);
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

function buildTimeSlots(hours) {
  const parts = String(hours || '').split('–').map(parseClock);
  if (parts.length !== 2 || parts.some(value => value === null)) return [];
  const [opening, closing] = parts;
  const end = closing === 0 ? 1440 : closing;
  const pad = value => `${String(Math.floor(value / 60) % 24).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
  const slots = [];
  for (let start = opening; start + 60 <= end; start += 60) {
    slots.push({ start: pad(start), end: pad(start + 60), label: `${pad(start)}–${pad(start + 60)}` });
  }
  return slots;
}

function localDateValue(date = new Date()) {
  const pad = value => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function money(value) {
  const amount = Number(value);
  return Number.isFinite(amount) ? `Rp${amount.toLocaleString('id-ID')}` : 'Hubungi pengelola';
}

function setupBooking(fieldDetail, venue, courts) {
  if (bookingTimer) window.clearInterval(bookingTimer);
  const today = new Date();
  const dateInput = fieldDetail.querySelector('#booking-date');
  const week = fieldDetail.querySelector('#booking-week');
  const calendarButton = fieldDetail.querySelector('#booking-calendar-button');
  const timeSelect = fieldDetail.querySelector('#booking-time');
  const courtSelect = fieldDetail.querySelector('#booking-court');
  const schedule = fieldDetail.querySelector('#court-schedule');
  const summary = fieldDetail.querySelector('#booking-summary');
  const slots = buildTimeSlots(venue.dataset.hours);
  let selectedDate = dateInput.value || localDateValue(today);
  let selectedCourtIds = courts[0]?.id ? [courts[0].id] : [];
  let selectedTimes = [];

  dateInput.min = localDateValue(today);
  dateInput.value = selectedDate;
  courtSelect.innerHTML = courts.map(court => `<option value="${court.id}">${court.name}</option>`).join('');
  [...courtSelect.options].forEach(option => { option.selected = selectedCourtIds.includes(option.value); });

  const dateLabel = value => new Date(`${value}T00:00:00`).toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const shortDate = value => new Date(`${value}T00:00:00`).toLocaleDateString('id-ID', { day: 'numeric', month: 'short' });
  const selectedCourts = () => courts.filter(court => selectedCourtIds.includes(court.id));
  const availableSlots = () => {
    if (selectedDate !== localDateValue()) return slots;
    const now = new Date();
    const currentMinutes = now.getHours() * 60 + now.getMinutes();
    return slots.filter(slot => parseClock(slot.start) > currentMinutes);
  };

  function renderTimeSelect() {
    const available = availableSlots();
    selectedTimes = selectedTimes.filter(time => available.some(slot => slot.start === time));
    timeSelect.innerHTML = available.map(slot => `<option value="${slot.start}"${selectedTimes.includes(slot.start) ? ' selected' : ''}>${slot.label}</option>`).join('') || '<option value="">Tidak ada waktu tersedia</option>';
  }

  function renderWeek() {
    const current = new Date(`${selectedDate}T00:00:00`);
    const day = current.getDay();
    const start = new Date(current);
    start.setDate(current.getDate() - day);
    week.innerHTML = Array.from({ length: 7 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      const value = localDateValue(date);
      const active = value === selectedDate ? ' active' : '';
      return `<button class="booking-day${active}" type="button" data-date="${value}"><b>${date.toLocaleDateString('id-ID', { weekday: 'short' })}</b><span>${shortDate(value)}</span></button>`;
    }).join('');
    week.querySelectorAll('.booking-day').forEach(button => button.addEventListener('click', () => {
      selectedDate = button.dataset.date;
      dateInput.value = selectedDate;
      renderTimeSelect();
      renderWeek();
      renderSchedule();
      renderSummary();
    }));
  }

  function renderSchedule() {
    const available = availableSlots();
    fieldDetail.querySelectorAll('.court-choice').forEach(button => button.classList.toggle('active', selectedCourtIds.includes(button.dataset.courtId)));
    schedule.innerHTML = available.length
      ? `<div class="schedule-heading"><div><h4>Jadwal tersedia</h4><span>Pilih satu atau beberapa jam sekaligus</span></div><b>${available.length} slot</b></div><div class="schedule-grid">${available.map(slot => `<button class="schedule-slot${selectedTimes.includes(slot.start) ? ' selected' : ''}" type="button" data-time="${slot.start}"><span>1 jam</span><strong>${slot.label}</strong><b>${money(selectedCourts()[0]?.price_min)}</b></button>`).join('')}</div>`
      : '<p class="court-detail-empty">Tidak ada slot tersisa untuk waktu hari ini. Pilih tanggal berikutnya.</p>';
    schedule.querySelectorAll('.schedule-slot').forEach(button => button.addEventListener('click', () => {
      selectedTimes = selectedTimes.includes(button.dataset.time)
        ? selectedTimes.filter(time => time !== button.dataset.time)
        : [...selectedTimes, button.dataset.time];
      renderSchedule();
      renderTimeSelect();
      renderSummary();
    }));
  }

  function renderSummary() {
    const chosenCourts = selectedCourts();
    const chosenSlots = slots.filter(slot => selectedTimes.includes(slot.start));
    if (!chosenCourts.length || !chosenSlots.length) {
      summary.classList.remove('visible');
      summary.innerHTML = '';
      return;
    }
     const items = chosenCourts.flatMap(court => chosenSlots.map(slot => ({
       court: court.name, time: slot.label, amount: Number(court.price_min) || 0,
       date: selectedDate, dateLabel: dateLabel(selectedDate)
     })));
     const total = items.reduce((sum, item) => sum + item.amount, 0);
    const price = total ? money(total) : 'Hubungi pengelola';
    summary.innerHTML = `<div class="booking-summary-head"><div><strong>${chosenCourts.length} lapangan · ${chosenSlots.length} jam dipilih</strong><span>${chosenCourts.map(court => court.name).join(', ')} · ${dateLabel(selectedDate)}</span></div><div class="booking-summary-total"><strong>${price}</strong><span>${chosenSlots.length} × 60 menit</span></div></div><div class="booking-summary-detail"><span>${chosenSlots.map(slot => slot.label).join(' · ')}</span><b>${price}</b></div><button class="button booking-payment" type="button">Bikin room <b>↗</b></button>`;
    summary.classList.add('visible');
     summary.querySelector('.booking-payment').addEventListener('click', () => openCheckout({
       place: venue.dataset.place,
       venueName: venue.dataset.name,
       address: venue.dataset.address,
       courtName: venue.dataset.name,
       date: selectedDate,
       dateLabel: dateLabel(selectedDate),
       time: chosenSlots.map(slot => slot.label).join(' · '),
       price,
       total,
       items,
       level: 'Semua level',
       courts: chosenCourts.map(court => court.name).join(', '),
        venueId: venue.dataset.id,
      }));
  }

  dateInput.addEventListener('change', () => {
    selectedDate = dateInput.value || localDateValue();
    dateInput.value = selectedDate;
    renderTimeSelect();
    renderWeek();
    renderSchedule();
    renderSummary();
  });
  calendarButton.addEventListener('click', () => dateInput.showPicker ? dateInput.showPicker() : dateInput.focus());
  timeSelect.addEventListener('change', () => {
    selectedTimes = [...timeSelect.selectedOptions].map(option => option.value).filter(Boolean);
    renderSchedule();
    renderSummary();
  });
  courtSelect.addEventListener('change', () => {
    selectedCourtIds = [...courtSelect.selectedOptions].map(option => option.value);
    renderSchedule();
    renderSummary();
  });
  fieldDetail.querySelectorAll('.court-choice').forEach(button => button.addEventListener('click', () => {
    selectedCourtIds = selectedCourtIds.includes(button.dataset.courtId)
      ? selectedCourtIds.filter(id => id !== button.dataset.courtId)
      : [...selectedCourtIds, button.dataset.courtId];
    [...courtSelect.options].forEach(option => { option.selected = selectedCourtIds.includes(option.value); });
    renderSchedule();
    renderSummary();
    button.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }));
  renderWeek();
  renderTimeSelect();
  renderSchedule();
  bookingTimer = window.setInterval(() => {
    renderTimeSelect();
    renderSchedule();
  }, 60000);
}

roomsFilter.addEventListener('submit', event => {
  event.preventDefault();
  if (!roomLocationRanking) {
    openLocationPicker();
    return;
  }
  filterRooms();
});

document.querySelector('#room-location').addEventListener('click', openLocationPicker);
document.querySelector('#room-location-button').addEventListener('click', openLocationPicker);

document.addEventListener('click', event => {
  const card = event.target.closest('.all-room-card');
  if (card && !event.target.closest('a')) window.location.hash = `#rooms/${encodeURIComponent(card.dataset.title)}`;
});

document.querySelector('#checkout-form').addEventListener('submit', event => {
  event.preventDefault();
  if (!roomCreationContext) return;
  const mode = document.querySelector('#new-room-mode').value;
  const room = {
    title: document.querySelector('#new-room-name').value.trim(),
    level: 'Semua level',
    requirement: document.querySelector('#new-room-requirement').value.trim() || 'Tidak ada syarat khusus.',
    capacity: Number(document.querySelector('#new-room-capacity').value), mode,
    venueId: roomCreationContext.venueId, date: roomCreationContext.date,
    dateLabel: roomCreationContext.dateLabel, time: roomCreationContext.time,
    total: roomCreationContext.total,
    pricePerPerson: money(Math.ceil(roomCreationContext.total / Number(document.querySelector('#new-room-capacity').value))),
    tone: ['purple', 'green', 'orange', 'blue'][Date.now() % 4],
  };
  if (!room.title || !room.capacity || !room.venueId) return;
  fetch('/api/rooms', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(room),
  }).then(async response => {
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Gagal menyimpan room.');
    const savedRoom = data.room;
    serverRooms.unshift(savedRoom);
    saveCreatedRooms(serverRooms);
    appendCreatedRoom(savedRoom);
    roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
    filterRooms();
    window.location.hash = `#rooms/${encodeURIComponent(savedRoom.title)}`;
  }).catch(error => alert(error.message));
});

fieldsFilter.addEventListener('submit', event => {
  event.preventDefault();
  const location = document.querySelector('#court-location').value.trim().toLowerCase();
  const name = document.querySelector('#court-name').value.trim().toLowerCase();
  const cards = document.querySelectorAll('.court-option');
  let visible = 0;
  cards.forEach(card => {
    const matches = (!location || card.dataset.location.includes(location)) && (!name || card.dataset.name.toLowerCase().includes(name));
    card.hidden = !matches;
    if (matches) visible += 1;
  });
  document.querySelector('#court-count').textContent = `${visible} lapangan tersedia`;
  document.querySelector('#fields-empty').classList.toggle('visible', visible === 0);
});

courtCards.forEach(card => {
  card.setAttribute('tabindex', '0');
  card.addEventListener('click', event => {
    if (!event.target.closest('a')) {
      window.location.hash = `#bikin-room/${encodeURIComponent(card.dataset.name)}`;
    }
  });
  card.addEventListener('keydown', event => {
    if ((event.key === 'Enter' || event.key === ' ') && !event.target.closest('a')) {
      event.preventDefault();
      window.location.hash = `#bikin-room/${encodeURIComponent(card.dataset.name)}`;
    }
  });
});

function filterPlayers() {
  const search = document.querySelector('#player-search').value.trim().toLowerCase();
  const level = document.querySelector('#player-level').value;
  let visible = 0;
  playerCards.forEach(card => {
    const matches = (!search || card.dataset.name.includes(search)) && (!level || card.dataset.level === level);
    card.hidden = !matches;
    if (matches) visible += 1;
  });
  document.querySelector('#player-count').textContent = `${visible} player tersedia`;
  document.querySelector('#players-empty').classList.toggle('visible', visible === 0);
}
playersFilter.addEventListener('submit', event => { event.preventDefault(); filterPlayers(); });

function joinRoom(title, actionElement) {
  if (!currentUserEmail) {
    window.location.hash = '#login';
    return;
  }
  const rooms = getCreatedRooms();
  const room = rooms.find(item => item.title === title);
  if (!room) return;
  const ownerEmail = (room.renter?.email || room.ownerEmail || '').trim().toLowerCase();
  if (ownerEmail === currentUserEmail) return;
  if (room.id || room.serverId) {
    fetch(`/api/rooms/${room.id || room.serverId}/join`, { method: 'POST' })
      .then(async response => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Gagal mengajukan bergabung.');
        cacheRoom(data.room);
        actionElement.outerHTML = data.status === 'approved'
          ? '<p class="room-join-status success">Kamu berhasil bergabung ke room.</p>'
          : '<p class="room-join-status">Mohon tunggu persetujuan pembuat room.</p>';
      }).catch(error => alert(error.message));
    return;
  }
  room.joinRequests = room.joinRequests || [];
  room.participants = room.participants || [];
  const currentPlayerCard = [...playerCards].find(card => {
    const player = JSON.parse(card.dataset.player);
    return player.id === Number(currentUserId) || player.name === currentUserName;
  });
  const currentProfile = currentPlayerCard ? JSON.parse(currentPlayerCard.dataset.player) : {};
  const person = { name: currentUserName, email: currentUserEmail, level: currentProfile.level || 'Belum dinilai', rating: currentProfile.rating || '—', groups: currentProfile.groups || {} };
  if (room.participants.some(item => item.email === currentUserEmail)) {
    actionElement.outerHTML = '<p class="room-join-status">Kamu sudah bergabung di room ini.</p>';
    return;
  }
  if (room.joinRequests.some(item => item.email === currentUserEmail)) {
    actionElement.outerHTML = '<p class="room-join-status">Mohon tunggu persetujuan pembuat room.</p>';
    return;
  }
  if (room.mode === 'approval') {
    room.joinRequests.push(person);
    saveCreatedRooms(rooms);
    actionElement.outerHTML = '<p class="room-join-status">Mohon tunggu persetujuan pembuat room.</p>';
  } else {
    room.participants.push(person);
    saveCreatedRooms(rooms);
    actionElement.outerHTML = '<p class="room-join-status success">Kamu berhasil bergabung ke room.</p>';
  }
  renderOwnerRooms();
}

function getMatchParticipants(room) {
  if (!room) return [];
  const people = [];
  if (room.renter) people.push({ ...room.renter, level: room.renter.level || room.level || 'Belum dinilai', rating: room.renter.rating || '—', groups: room.renter.groups || {} });
  (room.participants || []).forEach(person => {
    const personName = String(person.name || '').trim().toLowerCase();
    const duplicate = people.some(item => {
      const sameEmail = item.email && person.email && item.email.toLowerCase() === person.email.toLowerCase();
      const sameName = personName && String(item.name || '').trim().toLowerCase() === personName;
      return sameEmail || sameName;
    });
    if (!duplicate) people.push(person);
  });
  return people;
}

function renderMatchPage(title) {
  const app = document.querySelector('#match-app');
  if (!app) return;
  const room = findCreatedRoom(title);
  const participants = getMatchParticipants(room);
  if (!room) {
    app.innerHTML = '<div class="match-card match-empty">Data room tidak tersedia. Match hanya dapat dibuat dari room yang tersimpan.</div>';
    return;
  }
  if (participants.length < 2) {
    app.innerHTML = `<div class="match-card"><a class="room-detail-back" href="#rooms/${encodeURIComponent(title)}">← Kembali ke detail room</a><h2>${escapeHtml(title)}</h2><p class="match-empty">Minimal dua peserta diperlukan untuk membuat match.</p></div>`;
    return;
  }
  const options = participants.map((person, index) => `<option value="${index}">${escapeHtml(person.name || `Player ${index + 1}`)}</option>`).join('');
  app.innerHTML = `<div class="match-grid"><section class="match-card"><a class="room-detail-back" href="#rooms/${encodeURIComponent(title)}">← Kembali ke detail room</a><p class="eyebrow">${escapeHtml(room.place || '')}</p><h2>${escapeHtml(title)}</h2><form class="match-form" id="match-form"><label>Jenis match</label><div class="match-mode-choice"><button type="button" class="active" data-match-mode="single">Single</button><button type="button" data-match-mode="double">Double</button></div><div class="match-teams" id="match-teams"></div><div class="match-score-row"><div class="match-score-control"><label for="match-score-a">Poin Tim A</label><div><button type="button" data-score-target="a" data-score-change="-1" aria-label="Kurangi poin Tim A">−</button><input class="match-score" id="match-score-a" type="number" min="0" value="0" required><button type="button" data-score-target="a" data-score-change="1" aria-label="Tambah poin Tim A">+</button></div></div><span>vs</span><div class="match-score-control"><label for="match-score-b">Poin Tim B</label><div><button type="button" data-score-target="b" data-score-change="-1" aria-label="Kurangi poin Tim B">−</button><input class="match-score" id="match-score-b" type="number" min="0" value="0" required><button type="button" data-score-target="b" data-score-change="1" aria-label="Tambah poin Tim B">+</button></div></div></div><button class="button match-save" type="submit">Simpan hasil match <b>↗</b></button></form><div id="match-result"></div></section><aside class="match-card"><h3>Penilaian peserta</h3><p class="checkout-muted">Setelah hasil match disimpan, nilai pemain dari tim yang sama maupun tim lawan.</p><div id="match-ratings"><p class="match-empty">Simpan hasil match terlebih dahulu.</p></div></aside></div>`;
  const teams = app.querySelector('#match-teams');
  const setMode = mode => {
    app.querySelectorAll('[data-match-mode]').forEach(button => button.classList.toggle('active', button.dataset.matchMode === mode));
    const count = mode === 'double' ? 2 : 1;
    teams.innerHTML = ['A', 'B'].map(team => `<div class="match-team"><h4>Tim ${team}</h4>${Array.from({ length: count }, (_, index) => `<select class="match-select" id="match-team-${team.toLowerCase()}-${index + 1}" required><option value="">Pilih pemain</option>${options}</select>`).join('')}</div>`).join('');
    teams.querySelectorAll('select').forEach(select => select.addEventListener('change', () => {
      const selected = [...teams.querySelectorAll('select')].map(item => item.value).filter(Boolean);
      teams.querySelectorAll('option').forEach(option => { option.disabled = selected.includes(option.value) && option.value !== option.parentElement.value; });
    }));
    teams.querySelectorAll('select').forEach((select, index) => { if (participants[index]) select.value = String(index); });
  };
  setMode('single');
  app.querySelectorAll('[data-match-mode]').forEach(button => button.addEventListener('click', () => setMode(button.dataset.matchMode)));
  app.querySelectorAll('[data-score-target]').forEach(button => button.addEventListener('click', () => {
    const input = app.querySelector(`#match-score-${button.dataset.scoreTarget}`);
    input.value = Math.max(0, Number(input.value || 0) + Number(button.dataset.scoreChange));
  }));
  app.querySelector('#match-form').addEventListener('submit', event => {
    event.preventDefault();
    const selected = [...teams.querySelectorAll('select')].map(select => select.value);
    if (selected.some(value => !value) || new Set(selected).size !== selected.length) { alert('Pilih pemain yang berbeda untuk setiap posisi.'); return; }
    const selectedNames = selected.map(index => String(participants[Number(index)].name || '').trim().toLowerCase());
    if (new Set(selectedNames).size !== selectedNames.length) { alert('Satu nama hanya dapat dipilih satu kali dalam match.'); return; }
    const scoreA = Number(app.querySelector('#match-score-a').value);
    const scoreB = Number(app.querySelector('#match-score-b').value);
    if (scoreA === scoreB) { alert('Poin harus menghasilkan pemenang.'); return; }
    const playersPerTeam = selected.length / 2;
    const teamA = selected.slice(0, playersPerTeam).map(index => participants[Number(index)]);
    const teamB = selected.slice(playersPerTeam).map(index => participants[Number(index)]);
    const match = { id: Date.now(), mode: app.querySelector('[data-match-mode].active').dataset.matchMode, teamA, teamB, scoreA, scoreB, winner: scoreA > scoreB ? 'A' : 'B', createdAt: new Date().toISOString() };
    room.matches = room.matches || [];
    room.matches.push(match);
    saveCreatedRooms(getCreatedRooms().map(item => item.title === room.title ? room : item));
    saveMatchHistoryToProfile(room, match).then(data => {
      if (data?.matchId) match.serverId = data.matchId;
      saveCreatedRooms(getCreatedRooms().map(item => item.title === room.title ? room : item));
    }).catch(error => alert(error.message));
    app.querySelector('#match-result').innerHTML = `<div class="match-result">Tim ${match.winner} menang (${scoreA} - ${scoreB}). Silakan isi penilaian peserta.</div>`;
    renderMatchRatings(room, match, participants);
  });
}

function saveMatchHistoryToProfile(room, match) {
  return fetch('/match-history', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      room: { id: room.id || room.serverId, title: room.title, place: room.place },
      teamA: match.teamA,
      teamB: match.teamB,
      scoreA: match.scoreA,
      scoreB: match.scoreB,
      mode: match.mode,
      clientMatchId: String(match.id),
      createdAt: match.createdAt,
    }),
  }).then(async response => {
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Hasil match gagal disimpan.');
    return data;
  });
}

function renderMatchRatings(room, match, participants) {
  const target = document.querySelector('#match-ratings');
  if (!target) return;
  const matchAspects = ['Teknik pukulan', 'Footwork', 'Kondisi fisik', 'Pengalaman bermain', 'Taktik', 'Sikap di lapangan'];
  const matchHistoryMarkup = renderMatchHistory(room);
  const ratingHistoryMarkup = renderRatingHistory(room);
  const players = [...match.teamA, ...match.teamB].filter(person => {
    const isCurrentPlayer = currentUserEmail
      ? String(person.email || '').trim().toLowerCase() === currentUserEmail
      : person.name === currentUserName;
    return !isCurrentPlayer;
  });
  if (!players.length) {
    target.innerHTML = `<p class="match-empty">Tidak ada pemain lain yang dapat dinilai.</p>${matchHistoryMarkup}${ratingHistoryMarkup}`;
    return;
  }
  target.innerHTML = `<div class="match-rating-list">${players.map((person, index) => `<div class="match-rating-item"><span>${escapeHtml(person.name)} <small>(rating peserta)</small></span><select data-rating-index="${index}" aria-label="Rating ${escapeHtml(person.name)}"><option value="">Rating umum</option>${[1,2,3,4,5].map(value => `<option value="${value}">${value} ★</option>`).join('')}</select><div class="match-rating-aspects"><strong>Nilai kemampuan</strong>${matchAspects.map((aspect, aspectIndex) => `<label><span>${aspect}</span><select data-aspect-index="${index}" data-aspect-key="${aspectIndex}" aria-label="${aspect} ${escapeHtml(person.name)}"><option value="">Nilai</option>${[1,2,3,4,5].map(value => `<option value="${value}">${value}/5</option>`).join('')}</select></label>`).join('')}</div></div>`).join('')}</div><button type="button" class="button match-save" id="save-match-ratings">Simpan penilaian</button>${matchHistoryMarkup}${ratingHistoryMarkup}`;
  target.querySelector('#save-match-ratings').addEventListener('click', () => {
    const ratings = [...target.querySelectorAll('[data-rating-index]')];
    const aspectInputs = [...target.querySelectorAll('[data-aspect-index]')];
    if (ratings.some(input => !input.value) || aspectInputs.some(input => !input.value)) { alert('Lengkapi rating umum dan semua penilaian kemampuan peserta.'); return; }
    const updated = getCreatedRooms();
    const stored = updated.find(item => item.title === room.title);
    const result = stored.matches?.find(item => item.id === match.id);
    result.ratings = players.map((person, index) => ({
      email: person.email, name: person.name, rating: Number(ratings[index].value),
      skill: Number(ratings[index].value),
      aspects: Object.fromEntries(matchAspects.map((aspect, aspectIndex) => [
        aspect, Number(target.querySelector(`[data-aspect-index="${index}"][data-aspect-key="${aspectIndex}"]`).value),
      ])),
    }));
    result.ratedAt = new Date().toISOString();
    stored.participants = stored.participants || [];
    result.ratings.forEach(review => {
      const participant = [stored.renter, ...stored.participants].find(person => person && person.email === review.email);
      if (participant) { participant.rating = review.rating.toFixed(1); participant.skillRating = review.skill; }
    });
    const persistRating = (room.id || room.serverId) ? fetch('/match-ratings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ roomId: room.id || room.serverId, clientMatchId: String(match.id), ratings: result.ratings }),
    }).then(async response => {
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Penilaian gagal disimpan.');
      return data;
    }) : Promise.resolve();
    persistRating.then(() => {
      saveCreatedRooms(updated);
      target.innerHTML = `<div class="match-result">Penilaian berhasil disimpan. Rating dan skill peserta diperbarui.</div>${renderMatchHistory(stored)}${renderRatingHistory(stored)}`;
    }).catch(error => alert(error.message));
  });
}

function formatMatchDate(value) {
  if (!value) return 'Tanggal tidak tersedia';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
}

function renderMatchHistory(room) {
  const matches = room?.matches || [];
  if (!matches.length) return '<section class="match-history"><h4>Riwayat pertandingan</h4><p class="match-empty">Belum ada pertandingan tersimpan.</p></section>';
  return `<section class="match-history"><h4>Riwayat pertandingan</h4>${matches.slice().reverse().map(item => `<article class="match-history-item"><div><strong>${escapeHtml((item.teamA || []).map(person => person.name).join(', '))} vs ${escapeHtml((item.teamB || []).map(person => person.name).join(', '))}</strong><small>${formatMatchDate(item.createdAt)} · Tim ${item.winner} menang</small></div><b>${escapeHtml(item.scoreA)} - ${escapeHtml(item.scoreB)}</b></article>`).join('')}</section>`;
}

function renderRatingHistory(room) {
  const entries = (room?.matches || []).slice().reverse().flatMap(item => (item.ratings || []).map(review => ({ ...review, match: item })));
  if (!entries.length) return '<section class="rating-history"><h4>Riwayat penilaian</h4><p class="match-empty">Belum ada penilaian tersimpan.</p></section>';
  return `<section class="rating-history"><h4>Riwayat penilaian</h4>${entries.map(entry => `<article class="rating-history-item"><div><strong>${escapeHtml(entry.name)}</strong><small>${formatMatchDate(entry.match.createdAt)} · Match ${escapeHtml(entry.match.scoreA)} - ${escapeHtml(entry.match.scoreB)}</small></div><span>${entry.rating} ★ · Skill ${entry.skill}/5</span></article>`).join('')}</section>`;
}

document.addEventListener('click', event => {
  const joinButton = event.target.closest('.room-join-action');
  if (joinButton) joinRoom(joinButton.dataset.roomTitle, joinButton);
  const completeButton = event.target.closest('.owner-room-complete, .room-complete-action');
  if (completeButton) {
    const rooms = getCreatedRooms();
    const room = rooms.find(item => item.title === completeButton.dataset.roomTitle);
    if (!room) return;
    if (!window.confirm('Selesaikan room ini? Room akan dihapus dari pencarian, tetapi tetap tersimpan di riwayat profil.')) return;
    if (room.id || room.serverId) {
      fetch(`/api/rooms/${room.id || room.serverId}/complete`, { method: 'POST' })
        .then(async response => {
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || 'Gagal menyelesaikan room.');
          const completedRoom = { ...data.room, completed: true };
          cacheRoom(completedRoom);
          document.querySelectorAll('.all-room-card, .created-featured-room').forEach(card => {
            if (card.dataset.title === room.title) card.remove();
          });
          roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
          renderOwnerRooms();
          updatePageFromHash();
        }).catch(error => alert(error.message));
      return;
    }
    room.completed = true;
    room.completedAt = new Date().toISOString();
    saveCreatedRooms(rooms);
    document.querySelectorAll('.all-room-card, .created-featured-room').forEach(card => {
      if (card.dataset.title === room.title) card.remove();
    });
    roomCards = document.querySelectorAll('.all-room-card, .created-featured-room');
    renderOwnerRooms();
    updatePageFromHash();
    return;
  }
  const decision = event.target.closest('.room-decision');
  const profileToggle = event.target.closest('.room-profile-toggle');
  if (profileToggle) {
    const detail = profileToggle.parentElement.querySelector('.room-profile-detail');
    if (detail) detail.classList.toggle('visible');
    return;
  }
  if (!decision) return;
  const rooms = getCreatedRooms();
  const room = rooms.find(item => item.title === decision.dataset.roomTitle);
  if (!room) return;
  if (decision.dataset.roomId && decision.dataset.memberId) {
    const action = decision.classList.contains('approve') ? 'approve' : 'reject';
    fetch(`/api/rooms/${decision.dataset.roomId}/members/${decision.dataset.memberId}/${action}`, { method: 'POST' })
      .then(async response => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Gagal memperbarui persetujuan.');
        cacheRoom(data.room);
        updatePageFromHash();
      }).catch(error => alert(error.message));
    return;
  }
  const requestIndex = (room.joinRequests || []).findIndex(person => person.email === decision.dataset.personEmail);
  if (requestIndex < 0) return;
  const [person] = room.joinRequests.splice(requestIndex, 1);
  if (decision.classList.contains('approve')) {
    room.participants = room.participants || [];
    room.participants.push(person);
  }
  saveCreatedRooms(rooms);
  renderOwnerRooms();
  updatePageFromHash();
});

function updatePageFromHash() {
  closePhotoViewer();
  const auth = window.location.hash === '#login';
  const checkout = window.location.hash === '#checkout';
  const matchHash = window.location.hash.match(/^#match\/(.*)$/);
  const match = Boolean(matchHash);
  const roomHash = window.location.hash.match(/^#rooms(?:\/(.*))?$/);
  const rooms = Boolean(roomHash);
  const fieldHash = window.location.hash.match(/^#bikin-room(?:\/(.*))?$/);
  const fields = Boolean(fieldHash);
  const playerHash = window.location.hash.match(/^#players(?:\/(.*))?$/);
  const players = Boolean(playerHash);
  const playerName = playerHash && playerHash[1] ? decodeURIComponent(playerHash[1]) : '';
  const selectedPlayer = playerName && [...playerCards].find(card => JSON.parse(card.dataset.player).name === playerName);
  const fieldName = fieldHash && fieldHash[1] ? decodeURIComponent(fieldHash[1]) : '';
  const selectedCourt = fieldName && [...courtCards].find(card => card.dataset.name === fieldName);
  const roomName = roomHash && roomHash[1] ? decodeURIComponent(roomHash[1]) : '';
  const selectedRoom = roomName && [...roomCards].find(card => card.dataset.title === roomName);
  document.body.classList.toggle('auth-mode', auth);
  document.body.classList.toggle('checkout-mode', checkout);
  document.body.classList.toggle('match-mode', match);
  document.body.classList.toggle('rooms-mode', rooms);
  document.body.classList.toggle('fields-mode', fields);
  document.body.classList.toggle('players-mode', players);
  document.body.classList.toggle('field-detail-mode', Boolean(selectedCourt));
  document.body.classList.toggle('room-detail-mode', Boolean(selectedRoom));
  document.body.classList.toggle('player-detail-mode', Boolean(selectedPlayer));
  const playerDetail = document.querySelector('#player-detail');
  if (selectedPlayer) {
    const player = JSON.parse(selectedPlayer.dataset.player);
    const groups = Object.entries(player.groups || {});
    playerDetail.innerHTML = `<a class="player-back" href="#players">← Kembali ke daftar player</a><div class="player-detail-head"><div class="player-avatar large">${player.name.slice(0, 1).toUpperCase()}</div><div><div class="eyebrow">Profil player</div><h2>${player.name}</h2><span class="level-pill">${player.level}</span></div></div><div class="player-stats"><div><strong>${Number(player.score).toFixed(2)}</strong><span>Skor kemampuan</span></div><div><strong>${player.matches}</strong><span>Total match</span></div><div><strong>${player.wins}</strong><span>Menang</span></div><div><strong>${player.losses}</strong><span>Kalah</span></div><div><strong>★ ${player.rating || '—'}</strong><span>${player.reviews} rating</span></div></div><h3>Kemampuan bermain</h3><div class="ability-list">${groups.length ? groups.map(([name, value]) => `<div><span>${name}</span><b>${Number(value).toFixed(1)} / 5</b><i><em style="width:${Number(value) / 5 * 100}%"></em></i></div>`).join('') : '<p class="court-detail-empty">Player belum mengisi penilaian kemampuan.</p>'}</div>`;
  } else playerDetail.innerHTML = '';
  if (selectedRoom) {
      const roomRequirement = selectedRoom.dataset.requirement || 'Room open play untuk pemain badminton yang ingin bermain bersama dengan level yang sesuai.';
      const roomCapacity = selectedRoom.dataset.capacity ? `${selectedRoom.dataset.capacity} orang` : selectedRoom.dataset.slots;
      const venueName = selectedRoom.dataset.venueName || selectedRoom.dataset.place || 'Informasi GOR belum tersedia';
      const venueAddress = selectedRoom.dataset.address || selectedRoom.dataset.place || 'Alamat belum tersedia';
     const storedRoom = findCreatedRoom(selectedRoom.dataset.title);
     const isRoomOwner = currentUserEmail && selectedRoom.dataset.ownerEmail && currentUserEmail === selectedRoom.dataset.ownerEmail.trim().toLowerCase();
      const currentPending = storedRoom?.joinRequests?.some(person => person.email === currentUserEmail);
      const currentParticipant = storedRoom?.participants?.some(person => person.email === currentUserEmail);
      const roomIdAttribute = selectedRoom.dataset.roomId ? `data-room-id="${escapeHtml(selectedRoom.dataset.roomId)}"` : '';
       const roomAction = isRoomOwner
         ? `<div class="room-owner-action"><button type="button" class="room-complete-action" ${roomIdAttribute} data-room-title="${escapeHtml(selectedRoom.dataset.title)}">Selesaikan room</button></div>`
       : currentPending ? '<p class="room-join-status">Mohon tunggu persetujuan pembuat room.</p>'
       : currentParticipant ? '<p class="room-join-status success">Kamu sudah bergabung di room ini.</p>'
        : storedRoom ? `<button type="button" class="button room-join-action" ${roomIdAttribute} data-room-title="${escapeHtml(selectedRoom.dataset.title)}">Gabung ke room <b>↗</b></button>` : '<a class="button" href="#login">Gabung ke room <b>↗</b></a>';
      const participants = storedRoom?.participants?.length ? storedRoom.participants : (storedRoom?.renter ? [{ ...storedRoom.renter, level: storedRoom.level, rating: '—', groups: {} }] : []);
     const participantInfo = `<div class="room-detail-participants"><strong>Peserta (${participants.length}/${escapeHtml(roomCapacity)})</strong>${participants.length ? participants.map(person => {
       const skill = person.level || selectedRoom.dataset.level || 'Belum dinilai';
       return `<div class="room-detail-person"><span class="room-person-avatar">${escapeHtml((person.name || 'P').slice(0, 1).toUpperCase())}</span><span><b>${escapeHtml(person.name || 'Player')}</b><small>Level: ${escapeHtml(person.level || 'Belum dinilai')} · Skill: ${escapeHtml(skill)} · ★ ${escapeHtml(person.rating || '—')}</small></span></div>`;
      }).join('') : '<span>Belum ada peserta lain yang bergabung.</span>'}</div>`;
      const pendingMarkup = isRoomOwner && storedRoom?.joinRequests?.length
        ? `<div class="room-requests room-detail-requests"><strong>Permintaan bergabung</strong>${storedRoom.joinRequests.map(person => `<div class="room-person"><div><b>${escapeHtml(person.name)}</b><small>${escapeHtml(person.level || 'Belum dinilai')} · ${escapeHtml(person.email)}</small></div><div class="room-decisions"><button type="button" class="room-decision approve" ${roomIdAttribute} data-member-id="${escapeHtml(person.id)}" data-room-title="${escapeHtml(selectedRoom.dataset.title)}" data-person-email="${escapeHtml(person.email)}">✓</button><button type="button" class="room-decision reject" ${roomIdAttribute} data-member-id="${escapeHtml(person.id)}" data-room-title="${escapeHtml(selectedRoom.dataset.title)}" data-person-email="${escapeHtml(person.email)}">×</button></div></div>`).join('')}</div>` : '';
       const matchBox = isRoomOwner || currentParticipant
         ? `<div class="room-match-box"><div><p class="eyebrow">Siap bertanding?</p><h3>Catat hasil match di room ini</h3><p>Pilih pemain, masukkan skor, dan beri penilaian setelah pertandingan.</p></div><a class="button room-match-link" href="#match/${encodeURIComponent(selectedRoom.dataset.title)}">Buka Match <b>↗</b></a></div>`
         : '';
     const pricePerPerson = storedRoom?.pricePerPerson || selectedRoom.dataset.price;
      const totalPrice = storedRoom?.total ? money(storedRoom.total) : pricePerPerson;
      const venueInfo = `<section class="room-detail-venue"><p class="eyebrow">Informasi lapangan</p><h3>${escapeHtml(venueName)}</h3><p>📍 ${escapeHtml(venueAddress)}</p></section>`;
          roomDetail.innerHTML = `<div class="room-detail-grid"><div class="room-detail-main"><a class="room-detail-back" href="#rooms">← Kembali ke daftar room</a><div class="eyebrow">Detail room</div><h2>${escapeHtml(selectedRoom.dataset.title)}</h2><p class="room-detail-place">📍 ${escapeHtml(selectedRoom.dataset.place)}</p><div class="room-detail-info"><span>◷ ${escapeHtml(selectedRoom.dataset.dateLabel)}<small>${escapeHtml(selectedRoom.dataset.time)}</small></span><span>◉ Level ${escapeHtml(selectedRoom.dataset.level)}</span><span>👥 Kapasitas<small>${escapeHtml(roomCapacity)}</small></span><strong>${escapeHtml(pricePerPerson)}<small>/orang</small></strong></div><div class="room-detail-requirement"><strong>Deskripsi / syarat</strong><p>${escapeHtml(roomRequirement)}</p></div>${participantInfo}${pendingMarkup}${roomAction}</div><aside class="room-detail-fee">${venueInfo}<div class="room-fee-heading"><p class="eyebrow">Biaya room</p><h3>Rincian Biaya</h3></div><div class="room-fee-line"><span>Biaya main bareng</span><b>${escapeHtml(pricePerPerson)}</b></div><div class="room-fee-line"><span>Jumlah peserta</span><b>1 orang</b></div><div class="room-fee-total"><span>Total bayar</span><strong>${escapeHtml(pricePerPerson)}</strong></div><small class="room-fee-note">Harga dihitung per orang. Total booking lapangan: ${escapeHtml(totalPrice)}</small></aside></div>${matchBox}`;
          const roomBackLink = roomDetail.querySelector('.room-detail-back');
          if (roomBackLink) roomBackLink.remove();
  } else {
    roomDetail.innerHTML = '';
  }
  if (match) renderMatchPage(decodeURIComponent(matchHash[1]));
  const fieldDetail = document.querySelector('#field-detail');
  if (selectedCourt) {
    let courtDetails = [];
    try {
      courtDetails = JSON.parse(selectedCourt.dataset.courtDetails || '[]');
    } catch (error) {
      courtDetails = [];
    }
    const courtList = courtDetails.length
      ? `<div class="court-choice-list">${courtDetails.map(court => `<button class="court-choice" type="button" data-court-id="${court.id}"><span><strong>${court.name}</strong><small>${court.floor} · ${court.status}</small></span><b>${court.price}</b></button>`).join('')}</div>`
      : '<p class="court-detail-empty">Detail lapangan individual belum tersedia.</p>';
    const address = selectedCourt.dataset.address ? `<p class="field-detail-address">${selectedCourt.dataset.address}</p>` : '';
    const mapLink = selectedCourt.dataset.googleMaps ? `<a class="field-map-link" href="${selectedCourt.dataset.googleMaps}" target="_blank" rel="noopener">Buka di Google Maps ↗</a>` : '';
    const verification = selectedCourt.dataset.verification ? `<span class="field-verification">${selectedCourt.dataset.verification}</span>` : '';
    let photos = [];
    try {
      photos = JSON.parse(selectedCourt.dataset.photos || '[]');
    } catch (error) {
      photos = [];
    }
    const gallery = photos.length
      ? photos.map((photo, index) => `<div><img src="${photo}" alt="Foto Gor Sadewa ${index + 1}" loading="lazy"></div>`).join('')
      : '<div></div><div></div><div></div>';
     fieldDetail.innerHTML = `<div class="field-gallery">${gallery}</div><div class="eyebrow">Detail lapangan</div><h2>${selectedCourt.dataset.name}</h2><p class="field-detail-location">📍 ${selectedCourt.dataset.place}</p>${address}${mapLink}${verification}<div class="field-map-wrap"><div id="field-map-status" class="field-map-status" role="status">Memuat lokasi venue...</div><div id="field-map" class="field-map"></div></div><div class="field-detail-grid"><div><h3>Deskripsi venue</h3><p>${selectedCourt.dataset.description}</p></div><div><h3>Harga sewa</h3><strong>${selectedCourt.dataset.price}<small>/jam</small></strong></div><div><h3>Jam operasional</h3><p>${selectedCourt.dataset.hours}</p></div><div><h3>Fasilitas</h3><p>${selectedCourt.dataset.facilities}</p></div></div><section class="booking-panel"><div class="booking-panel-heading"><div><h3>Pilih lapangan</h3><span>Kamu bisa memilih beberapa lapangan dan jam</span></div><span>${selectedCourt.dataset.courts}</span></div><div class="booking-toolbar"><div id="booking-week" class="booking-week"></div><button id="booking-calendar-button" class="booking-calendar" type="button" aria-label="Pilih tanggal">📅</button><input id="booking-date" class="booking-date-hidden" type="date" aria-label="Pilih tanggal dalam kalender"><label><span>Pilih waktu</span><select id="booking-time" multiple></select></label><label><span>Pilih lapangan</span><select id="booking-court" multiple></select></label></div><div class="field-courts">${courtList}</div><div id="court-schedule" class="court-schedule"></div><div id="booking-summary" class="booking-summary" aria-live="polite"></div></section>`;
    fieldDetail.querySelectorAll('.field-gallery img').forEach(image => image.addEventListener('click', () => openPhotoViewer(image.src, image.alt)));
    setupBooking(fieldDetail, selectedCourt, courtDetails);
    initializeFieldMap(selectedCourt);
  } else {
    if (bookingTimer) {
      window.clearInterval(bookingTimer);
      bookingTimer = null;
    }
    fieldMapRequest += 1;
    if (fieldMap) {
      fieldMap.remove();
      fieldMap = null;
    }
    fieldDetail.innerHTML = '';
  }
  if (checkout) {
    checkoutPage.scrollIntoView({ behavior: 'auto', block: 'start' });
  } else if (rooms) {
    document.querySelector('#rooms').scrollIntoView({ behavior: 'auto', block: 'start' });
  } else if (fields) {
    document.querySelector('#bikin-room').scrollIntoView({ behavior: 'auto', block: 'start' });
  } else if (players) {
    document.querySelector('#players').scrollIntoView({ behavior: 'auto', block: 'start' });
  } else if (window.location.hash === '#beranda') {
    document.querySelector('#beranda').scrollIntoView({ behavior: 'auto', block: 'start' });
  }
}

playerCards.forEach(card => card.addEventListener('click', () => { window.location.hash = `#players/${encodeURIComponent(JSON.parse(card.dataset.player).name)}`; }));

loadDatabaseRooms();
renderOwnerRooms();
window.addEventListener('storage', event => {
  if (event.key !== 'badmimate-created-rooms') return;
  renderOwnerRooms();
  if (window.location.hash.startsWith('#rooms/')) updatePageFromHash();
});
window.addEventListener('hashchange', updatePageFromHash);
updatePageFromHash();
