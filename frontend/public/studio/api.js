/* StudyMate v9 studio ↔ backend (ADR 0022).
 *
 * The v9 file keeps its own look and logic and reads everything from `window.SM.state`. This file
 * fills that state from the API (`SMApi.boot`, `SMApi.reload*`) and saves what the student changes
 * (`SMApi.save.*`). Ids from the API become strings ("12"), because v9 compares ids with `===`
 * against values read from `data-*` attributes. The Unsorted Course keeps v9's id "c_unsorted".
 */
(function () {
  'use strict';

  const API_ORIGIN = String(window.SM_API_ORIGIN || '').replace(/\/+$/, '');
  const BASE = API_ORIGIN + '/api/v1';
  const CREDENTIALS = API_ORIGIN ? 'include' : 'same-origin';
  const SHELF_KEY = 'sm.v9.shelf'; // the API has no shelf position: kept per device (as in ADR 0021)
  const api = (window.SMApi = {
    live: false,
    user: null,
    ids: { unsorted: null },
    apiOrigin: API_ORIGIN,
    base: BASE,
    fileUrl: (id, inline) =>
      BASE + '/files/' + encodeURIComponent(id) + '/download' + (inline ? '?inline=true' : ''),
  });

  // --- HTTP ---------------------------------------------------------------------------------

  async function req(method, path, body, opts = {}) {
    const init = { method, credentials: CREDENTIALS, headers: {} };
    if (body instanceof FormData) init.body = body;
    else if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    const res = await fetch(BASE + path, init);
    if (res.status === 401 && !opts.quiet401) {
      showSignIn();
      throw new Error('signed out');
    }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const msg = (data && data.error && data.error.message) || res.statusText;
      const err = new Error(msg);
      err.status = res.status;
      err.code = data && data.error && data.error.code;
      err.details = data && data.error && data.error.details;
      throw err;
    }
    return data;
  }
  api.req = req;
  api.get = (p) => req('GET', p);
  api.post = (p, b) => req('POST', p, b === undefined ? {} : b);
  api.patch = (p, b) => req('PATCH', p, b);
  api.put = (p, b) => req('PUT', p, b);
  api.del = (p) => req('DELETE', p);

  /** Run a save; on failure tell the student and reload the truth from the server.
   *  `reload(saved)` runs both times: show a success message only when `saved` is true. */
  api.run = function (promise, reload) {
    return Promise.resolve(promise)
      .then((value) => {
        if (reload) return Promise.resolve(reload(true)).then(() => value);
        return value;
      })
      .catch((err) => {
        if (err && err.message === 'signed out') return null;
        if (err && err.code === 'AI_UNAVAILABLE') {
          const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
          toast(
            disabled
              ? tr(
                  'AI is turned off. Please enable AI in Settings.',
                  'AI đang tắt. Hãy bật AI trong Cài đặt.'
                )
              : tr(
                  'AI timed out or is temporarily busy. Please try again.',
                  'AI phản hồi chậm hoặc đang bận. Vui lòng thử bấm lại.'
                ),
            false
          );
          return Promise.resolve(reload ? reload(false) : null).then(() => null);
        }
        toast((err && err.message) || 'Error', false);
        return Promise.resolve(reload ? reload(false) : null).then(() => null);
      });
  };

  function SM() {
    return window.SM;
  }
  function tr(en, vi) {
    const sm = SM();
    return sm && sm.state && sm.state.lang === 'vi' ? vi : en;
  }
  function toast(text, star) {
    const sm = SM();
    if (sm && sm._showToast) sm._showToast(text, !!star);
  }
  api.toast = toast;
  /** A short note with an "Undo" button, for actions that can be taken back (Book to the trash). */
  function undoToast(text, onUndo) {
    const old = document.getElementById('smUndoToast');
    if (old) old.remove();
    const box = document.createElement('div');
    box.id = 'smUndoToast';
    box.setAttribute('role', 'status');
    box.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:9999;display:flex;gap:12px;align-items:center;' +
      'background:#3B2416;color:#FFF7EE;padding:10px 14px;border-radius:10px;font:13px/1.4 system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.25);max-width:92vw;';
    const span = document.createElement('span');
    span.textContent = text;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = tr('Undo', 'Hoàn tác');
    btn.style.cssText = 'background:#E86F24;color:#fff;border:0;border-radius:6px;padding:5px 10px;font-weight:600;cursor:pointer;';
    btn.addEventListener('click', () => { box.remove(); onUndo(); });
    box.append(span, btn);
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 8000);
  }
  api.notSupported = function () {
    toast(tr('Not supported yet', 'Chưa hỗ trợ'), false);
  };
  function rerender() {
    const sm = SM();
    if (sm && sm.rerender) sm.rerender();
  }

  // --- Ids ----------------------------------------------------------------------------------

  const sid = (id) => (id === null || id === undefined ? null : String(id));
  api.num = function (id) {
    if (id === 'c_unsorted') return api.ids.unsorted;
    const n = Number(id);
    return Number.isFinite(n) ? n : null;
  };
  api.isReal = (id) => api.num(id) !== null;
  const courseSid = (id) => (id === api.ids.unsorted ? 'c_unsorted' : sid(id));
  const day = (iso) => (iso ? String(iso).slice(0, 10) : '');
  function daysUntil(iso) {
    if (!iso) return null;
    return Math.ceil((new Date(iso) - new Date()) / 86400000);
  }

  // --- Mapping API → v9 ---------------------------------------------------------------------

  function mapCourse(c, readiness, exams) {
    return {
      id: courseSid(c.id),
      code: c.unsorted ? 'UNSORTED' : c.code,
      name: c.unsorted ? tr('Unsorted', 'Chưa phân loại') : c.name,
      color: c.color,
      credits: c.unsorted ? 0 : c.credits,
      archived: c.archived,
      readiness: readiness[c.id] != null ? Math.round(readiness[c.id]) : 0,
      nextExamDays: exams[c.id] != null ? exams[c.id] : null,
    };
  }

  function contentIn(fmt, c) {
    c = c || {};
    switch (fmt) {
      case 'text':
        return { markdown: c.markdown || '' };
      case 'quiz':
        return {
          items: (c.items || []).map((it) => ({ question: it.question, answer: it.answer || '' })),
        };
      case 'comparison':
        return {
          referencePanel: typeof c.reference_panel === 'number' ? c.reference_panel : null,
          referenceIndex: typeof c.reference_panel === 'number' ? c.reference_panel : null,
          panels: (c.panels || []).map((p) => ({
            title: p.title || '',
            imageLabel: '',
            diagram: '',
            details: (p.details || []).join('\n'),
            _fileId: p.image_file_id || null,
          })),
        };
      case 'flashcard': {
        const cards = c.cards || [];
        const first = cards[0] || { front: '', back: '' };
        return { front: first.front, back: first.back, _cards: cards };
      }
      case 'image':
        return {
          imageType: c.image_type || 'photo',
          readBy: c.read_by || 'ocr',
          ocrConfidence: c.read_confidence == null ? null : c.read_confidence,
          ocrText: c.ocr_text || '',
          diagramLines: c.diagram_lines || [],
          _fileId: c.file_id || null,
        };
      case 'video':
        return {
          sourceType: c.file_id ? 'upload' : 'url',
          fileName: '',
          notes: '',
          url: c.url || '',
          durationMin: c.duration_s ? Math.round(c.duration_s / 60) : 0,
          caption: '',
          _fileId: c.file_id || null,
        };
      case 'links': {
        const links = (c.links || []).map((l, i) => ({ id: 'lnk' + i, title: l.title, url: l.url }));
        return { links, items: links };
      }
      case 'file':
        return {
          _fileId: c.file_id || null,
          fileName: c.filename || '',
          fileType: c.file_type || '',
          sizeBytes: c.size_bytes == null ? null : Number(c.size_bytes),
          description: c.description || '',
        };
      default:
        return c;
    }
  }

  /** v9 content → the API's AssetContent. */
  api.contentOut = function (fmt, c, src) {
    c = c || {};
    src = src || {};
    switch (fmt) {
      case 'text':
        return { format: 'text', markdown: typeof c === 'string' ? c : c.markdown || '' };
      case 'quiz': {
        const items = c.items
          ? c.items
          : [{ question: c.question, answer: c.answer }].concat((src.items || []).slice(1));
        return {
          format: 'quiz',
          items: items
            .filter((it) => (it.question || '').trim())
            .map((it) => ({ question: it.question, answer: it.answer || '' })),
        };
      }
      case 'comparison': {
        const panels = (c.panels || []).map((p) => ({
          title: p.title || '',
          image_file_id: p._fileId || null,
          details: String(p.details || '')
            .split('\n')
            .map((x) => x.trim())
            .filter(Boolean),
        }));
        while (panels.length < 2) panels.push({ title: '', details: [] });
        const ref = c.referenceIndex ?? c.referencePanel ?? null;
        return { format: 'comparison', panels: panels.slice(0, 4), reference_panel: ref };
      }
      case 'flashcard': {
        let cards = Array.isArray(c._cards)
          ? c._cards.map((x) => ({ front: String((x && x.front) || ''), back: String((x && x.back) || '') }))
          : (src.cards || []).slice();
        if (!cards.length) {
          cards = [{ front: c.term ?? c.front ?? ' ', back: c.explanation ?? c.back ?? '' }];
        } else if (!c._cardsEdited && (c.term !== undefined || c.explanation !== undefined)) {
          cards[0] = { front: c.term ?? cards[0].front ?? ' ', back: c.explanation ?? cards[0].back ?? '' };
        }
        return { format: 'flashcard', cards: cards.filter((x) => String(x.front).trim()) };
      }
      case 'image':
        return {
          format: 'image',
          file_id: c._fileId || src.file_id || null,
          ocr_text: c.ocrText || '',
          diagram_lines: c.diagramLines || [],
          image_type: c.imageType || null,
        };
      case 'video':
        return {
          format: 'video',
          file_id: c._fileId || src.file_id || null,
          url: c.url || null,
          duration_s: c.durationMin ? Math.round(c.durationMin * 60) : null,
        };
      case 'links':
        return {
          format: 'links',
          links: (c.items || c.links || []).filter((l) => l.url).map((l) => ({ url: l.url, title: l.title || '' })),
        };
      case 'file':
        return {
          format: 'file',
          file_id: c._fileId || src.file_id || null,
          filename: c.fileName || '',
          file_type: c.fileType || '',
          size_bytes: c.sizeBytes == null ? null : Number(c.sizeBytes),
          description: c.description || '',
        };
      default:
        return { format: 'text', markdown: '' };
    }
  };

  function mapAsset(a, positions, index) {
    const m = a.measure || {};
    const r = a.user_rating || {};
    const pos = positions[a.id] || positions[String(a.id)];
    return {
      id: sid(a.id),
      format: a.format,
      title: a.title,
      x: pos ? pos.x : 40 + (index % 3) * 290,
      y: pos ? pos.y : 40 + Math.floor(index / 3) * 230,
      w: pos && pos.w ? Number(pos.w) : null,
      h: pos && pos.h ? Number(pos.h) : null,
      protected: a.protected,
      scheduled: a.schedule,
      done: a.done,
      measuredMin: Math.round((m.completion_minutes || 0) * 10) / 10, // under 1 shows as "<1", not 0
      measuredLevel: m.difficulty_level || 3,
      userHard: r.hard || m.difficulty_level || 3,
      userLong: r.long || m.length_level || 3,
      content: contentIn(a.format, a.content),
      aiNotes: (a.ai_notes || [])
        .filter((n) => !n.accepted)
        .map((n) => ({ id: n.id, source: 'StudyMate', text: n.text })),
      versions: [{ id: 'v' + a.version, by: a.created_by === 'user' ? 'You' : a.created_by, time: day(a.updated_at), summary: 'v' + a.version }],
      _version: a.version,
      _src: a.content,
      _notes: a.ai_notes || [],
    };
  }

  function mapArrow(l) {
    return {
      id: sid(l.id),
      from: sid(l.from_asset_id),
      to: sid(l.to_asset_id),
      label: l.label || '',
      byAi: l.by !== 'user',
    };
  }

  function shelf() {
    try {
      return JSON.parse(localStorage.getItem(SHELF_KEY) || '{}');
    } catch (e) {
      return {};
    }
  }
  api.saveShelf = function () {
    const out = {};
    (SM().state.books || []).forEach((b) => {
      if (api.isReal(b.id)) out[b.id] = [b.deck || 0, b.bay, b.slot];
    });
    try {
      localStorage.setItem(SHELF_KEY, JSON.stringify(out));
    } catch (e) {
      /* private mode */
    }
  };

  /** Persist multi-wing (deck, bay, slot) placements to backend PATCH /books/shelf. */
  api.persistShelf = function (booksList) {
    api.saveShelf();
    if (!api.live) return Promise.resolve(null);
    const list = (booksList && booksList.length ? booksList : (SM().state.books || []))
      .filter((b) => b && api.isReal(b.id) && b.bay !== undefined && b.slot !== undefined)
      .map((b) => ({
        book_id: api.num(b.id),
        deck: Math.max(0, Math.min(11, Number(b.deck) || 0)),
        bay: Math.max(0, Math.min(4, Number(b.bay) || 0)),
        slot: Math.max(0, Math.min(4, Number(b.slot) || 0)),
      }));
    if (!list.length) return Promise.resolve(null);
    return api.patch('/books/shelf', { placements: list }).catch(() => null);
  };

  function mapBook(card) {
    const b = card.book;
    return {
      id: sid(b.id),
      courseId: courseSid(b.course_id),
      code: card.course_code,
      title: b.name,
      desc: b.description || '',
      createdAt: day(b.created_at),
      deadline: day(b.deadline),
      status: b.status,
      scheduled: card.scheduled,
      starsTotal: Math.round(card.stars),
      estMinutes: Math.round(card.minutes_left),
      theme: b.id % 6,
      sourceFile: '',
      sharedMembers: [],
      shared: false, // sharing Books was removed (2026-12-13)
      assets: [],
      arrows: [],
      _board: b.board || { positions: {}, clusters: [] },
      _loaded: false,
    };
  }

  function placeBooks(books, serverShelf) {
    const saved = Object.assign({}, shelf(), serverShelf || {});
    const taken = new Set();
    books.forEach((b) => {
      const p = saved[b.id];
      if (p && !taken.has(p.join(':'))) {
        [b.deck, b.bay, b.slot] = p;
        taken.add(p.join(':'));
      }
    });
    let n = 0;
    books.forEach((b) => {
      if (b.bay !== undefined) return;
      while (taken.has([Math.floor(n / 25), Math.floor((n % 25) / 5), n % 5].join(':'))) n++;
      b.deck = Math.floor(n / 25);
      b.bay = Math.floor((n % 25) / 5);
      b.slot = n % 5;
      taken.add([b.deck, b.bay, b.slot].join(':'));
    });
  }

  function hoursLeft(t) {
    return Math.max(0, Math.round((t.est_hours - t.hours_done) * 10) / 10);
  }

  function mapTask(t) {
    return {
      id: sid(t.id),
      courseId: courseSid(t.course_id),
      title: t.title,
      desc: t.description || '',
      type: t.type,
      priority: t.priority === 'normal' ? 'normal' : t.priority,
      deadline: String(t.deadline).slice(0, 16).replace('T', ' '),
      hoursLeft: hoursLeft(t),
      linkedBookId: sid(t.book_id),
      userLinked: t.link_status === 'user',
      unlinked: t.link_status === 'unlinked',
      done: t.status === 'done',
    };
  }

  const KIND = { task: 'task', book: 'book', review: 'review', lecture: 'lecture', cards: 'review', lesson: 'lecture' };

  // B22: the planner writes its reason in English ("deadline in 1 days, normal priority, 2.0 h
  // left"); the student reads it in their language, with the right plural.
  function reasonText(reason) {
    const r = String(reason || '');
    const m = r.match(/^(?:deadline in (\d+) days?, (\w+) priority(?:, (\d+) credits)?|no deadline, after the other work), ([\d.]+) h left$/);
    if (!m) return r;
    const days = m[1] == null ? null : Number(m[1]);
    const hours = Number(m[4]);
    const cr = m[3] ? tr(`, ${m[3]}-credit course`, `, môn ${m[3]} tín chỉ`) : '';
    const pr = { low: ['low', 'thấp'], normal: ['normal', 'bình thường'], high: ['high', 'cao'] }[m[2]] || [m[2], m[2]];
    const h = (n) => (n < 0.1 ? tr('under 0.1 h', 'dưới 0,1 giờ') : tr(n.toFixed(1) + ' h', String(n.toFixed(1)).replace('.', ',') + ' giờ'));
    if (days == null) return tr(`No deadline, after the other work; ${h(hours)} left`, `Không có hạn, làm sau các việc khác; còn ${h(hours)}`);
    const when =
      days === 0
        ? tr('Due today', 'Hạn hôm nay')
        : tr(`Due in ${days} day${days === 1 ? '' : 's'}`, `Còn ${days} ngày đến hạn`);
    return tr(`${when}, ${pr[0]} priority${cr}, ${h(hours)} left`, `${when}, ưu tiên ${pr[1]}${cr}, còn ${h(hours)}`);
  }

  function mapMission(s, tasks, books) {
    const task = tasks.find((t) => t.id === s.task_id);
    const book = books.find((b) => b.id === sid(s.book_id || (task && task.book_id)));
    const start = String(s.start).slice(0, 5);
    const end = String(s.end).slice(0, 5);
    const [sh, sm] = start.split(':').map(Number);
    const [eh, em] = end.split(':').map(Number);
    const title = (book ? book.title : '') + (task ? (book ? ' — ' : '') + task.title : '');
    return {
      id: sid(s.id),
      time: start + '–' + end,
      durationMin: eh * 60 + em - (sh * 60 + sm),
      title: title || tr('Study session', 'Phiên học'),
      courseId: task ? courseSid(task.course_id) : book ? book.courseId : null,
      bookId: book ? book.id : null,
      taskId: sid(s.task_id),
      kind: KIND[s.kind] || 'task',
      reason: reasonText(s.reason),
      status: s.status === 'done' ? 'done' : s.status === 'missed' ? 'missed' : 'pending',
      locked: s.locked,
      date: s.on_date,
      _api: s,
    };
  }

  const NOTE_ROUTE = {
    reminder: 'schedule',
    session_reminder: 'schedule',
    deadline: 'schedule',
    deadline_alert: 'schedule',
    deadline_risk: 'schedule',
    replan: 'schedule',
    plan_changed: 'schedule',
    low_day: 'schedule',
    lecture: 'lecture',
    rebuild: 'lecture',
    review_due: 'quiz',
    exam: 'exam',
    weekly_report: 'progress',
    file_ready: 'courses',
  };
  const NOTE_META = {
    deadline: { tag: 'Deadline', tagVi: 'Hạn nộp', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    deadline_alert: { tag: 'Deadline', tagVi: 'Hạn nộp', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    deadline_risk: { tag: 'Deadline Risk', tagVi: 'Nguy cơ trễ hạn', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    replan: { tag: 'Auto-Replan', tagVi: 'Tự xếp lịch', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    plan_changed: { tag: 'Auto-Replan', tagVi: 'Tự xếp lịch', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    session_reminder: { tag: 'Reminder', tagVi: 'Nhắc lịch', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    reminder: { tag: 'Reminder', tagVi: 'Nhắc lịch', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    low_day: { tag: 'Daily Pace', tagVi: 'Nhịp độ ngày', act: 'Open Schedule', actVi: 'Mở Lịch học' },
    review_due: { tag: 'Quiz Review', tagVi: 'Ôn tập Đố vui', act: 'Open Quiz Game', actVi: 'Mở Đố vui' },
    lecture: { tag: 'Lecture', tagVi: 'Bài giảng', act: 'Open Lecture', actVi: 'Mở Bài giảng' },
    rebuild: { tag: 'Lecture Rebuild', tagVi: 'Cập nhật Bài giảng', act: 'Open Lecture', actVi: 'Mở Bài giảng' },
    exam: { tag: 'Exam', tagVi: 'Kiểm tra', act: 'Open Exams', actVi: 'Mở Kiểm tra' },
    weekly_report: { tag: 'Weekly Report', tagVi: 'Báo cáo tuần', act: 'Open Progress', actVi: 'Mở Tiến độ' },
    file_ready: { tag: 'Material Ready', tagVi: 'Tài liệu sẵn sàng', act: 'Open Courses', actVi: 'Mở Môn học' },
  };
  const ROUTE_LABELS = {
    schedule: ['Open Schedule', 'Mở Lịch học'],
    lecture: ['Open Lecture', 'Mở Bài giảng'],
    quiz: ['Open Quiz Game', 'Mở Đố vui'],
    exam: ['Open Exams', 'Mở Kiểm tra'],
    progress: ['Open Progress', 'Mở Tiến độ'],
    courses: ['Open Courses', 'Mở Môn học'],
    dashboard: ['Open Dashboard', 'Mở Tổng quan'],
  };

  function ago(iso) {
    const min = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
    if (min < 1) return tr('Just now', 'Vừa xong');
    if (min < 60) return min + 'm ago';
    if (min < 1440) return Math.round(min / 60) + 'h ago';
    return Math.round(min / 1440) + 'd ago';
  }

  function mapNotification(n) {
    const route = NOTE_ROUTE[n.type] || (n.link && n.link.split('/')[1]) || 'schedule';
    const meta = NOTE_META[n.type] || {};
    const rLbl = ROUTE_LABELS[route] || ['Open ' + route, 'Mở ' + route];
    const headline = String(n.text || '').split('. ')[0] || meta.tag || 'Notification';
    return {
      id: sid(n.id),
      kind: n.type,
      category: n.type,
      tag: meta.tag || '',
      tagVi: meta.tagVi || meta.tag || '',
      title: headline,
      titleVi: headline,
      text: n.text,
      textVi: n.text,
      details: n.text,
      detailsVi: n.text,
      actionRoute: route,
      actionLabel: meta.act || rLbl[0],
      actionLabelVi: meta.actVi || rLbl[1],
      time: ago(n.created_at),
      unread: !n.read,
      read: !!n.read,
    };
  }

  const NTF_DEL_KEY = 'sm.v9.notif.deleted';
  const NTF_UNREAD_KEY = 'sm.v9.notif.unread';
  function readIdSet(key) {
    try {
      const raw = JSON.parse(localStorage.getItem(key) || '[]');
      return new Set(Array.isArray(raw) ? raw.map(String) : []);
    } catch (e) {
      return new Set();
    }
  }
  function writeIdSet(key, set) {
    try {
      localStorage.setItem(key, JSON.stringify(Array.from(set).slice(-200)));
    } catch (e) {
      /* private mode */
    }
  }

  function mapTopic(t, books) {
    return {
      id: 'w' + t.asset_id,
      topic: t.title,
      courseId: courseSid(t.course_id),
      bookId: sid(t.book_id),
      assetId: sid(t.asset_id),
      mastery: Math.round(t.mastery * 100),
      answersCount: t.answers,
    };
  }

  // --- Loading ------------------------------------------------------------------------------

  const ok = (p, fallback) => p.catch(() => fallback);

  api.reloadCourses = async function () {
    const [courses, readiness, tasks] = await Promise.all([
      api.get('/courses?include_archived=true'),
      ok(api.get('/progress/readiness'), []),
      ok(api.get('/tasks'), []),
    ]);
    const unsorted = courses.find((c) => c.unsorted);
    api.ids.unsorted = unsorted ? unsorted.id : null;
    const ready = {};
    readiness.forEach((r) => (ready[r.course_id] = r.percent));
    const exams = {};
    tasks
      .filter((t) => t.type === 'exam' && t.status !== 'done')
      .forEach((t) => {
        const d = daysUntil(t.deadline);
        if (d !== null && d >= 0 && (exams[t.course_id] == null || d < exams[t.course_id])) exams[t.course_id] = d;
      });
    SM().state.courses = courses.map((c) => mapCourse(c, ready, exams));
    SM().state.tasks = tasks.map(mapTask);
    api._tasks = tasks;
    courseExams();
  };

  api.reloadBooks = async function () {
    if (api.live && !syncing) await api.sync(); // keep unsaved whiteboard edits
    const [cards, trash, files, shelfLayout] = await Promise.all([
      api.get('/books/cards'),
      ok(api.get('/books?trash=true'), []),
      ok(api.get('/files'), []),
      ok(api.get('/books/shelf'), null),
    ]);
    const serverShelf = {};
    if (shelfLayout && Array.isArray(shelfLayout.placements)) {
      shelfLayout.placements.forEach((p) => {
        serverShelf[sid(p.book_id)] = [Number(p.deck) || 0, Number(p.bay) || 0, Number(p.slot) || 0];
      });
    }
    // the newest kept file of each Book is its "source file" (whiteboard button)
    const fileOf = new Map();
    files.forEach((f) => {
      if (f.book_id && (!fileOf.has(f.book_id) || f.id > fileOf.get(f.book_id).id)) fileOf.set(f.book_id, f);
    });
    const old = new Map((SM().state.books || []).map((b) => [b.id, b]));
    const books = cards.map(mapBook);
    books.forEach((b) => {
      const file = fileOf.get(api.num(b.id));
      b._fileId = file ? file.id : null;
      b.sourceFile = file ? file.name : tr('No source file', 'Không có tệp gốc');
      const was = old.get(b.id);
      if (was) {
        if (!serverShelf[b.id]) {
          b.deck = was.deck;
          b.bay = was.bay;
          b.slot = was.slot;
        }
        if (was._loaded) {
          b.assets = was.assets;
          b.arrows = was.arrows;
          b._loaded = true;
        }
      }
    });
    placeBooks(books, serverShelf);
    SM().state.books = books;
    if (typeof SM().syncWingSwitcherDOM === 'function') SM().syncWingSwitcherDOM();
    if (typeof SM().refreshShelfViews === 'function') SM().refreshShelfViews();
    books.forEach((b) => remember(b));
    SM().state.trashedBooks = (trash || [])
      .filter((b) => b.deleted_at)
      .map((b) => ({
        id: sid(b.id),
        code: '',
        title: b.name,
        deletedDaysAgo: Math.max(0, Math.round((Date.now() - new Date(b.deleted_at)) / 86400000)),
        assetsCount: 0,
      }));
    api.saveShelf();
    await Promise.all(books.map((b) => api.loadBook(b.id)));
  };

  const _linkPreviews = new Map();
  /** Fetch OpenGraph metadata for a Whiteboard link card (cached in-memory). */
  api.linkPreview = function (url) {
    const key = String(url || '').trim();
    if (!key) return null;
    if (_linkPreviews.has(key)) {
      const hit = _linkPreviews.get(key);
      return hit === 'pending' ? { _pending: true, url: key, domain: '', title: '', description: '', image: '', favicon: '' } : hit;
    }
    _linkPreviews.set(key, 'pending');
    api
      .get('/books/link-preview?url=' + encodeURIComponent(key))
      .then((res) => {
        _linkPreviews.set(key, res || { url: key, domain: '', title: '', description: '', image: '', favicon: '' });
        rerender();
      })
      .catch(() => {
        _linkPreviews.set(key, { url: key, domain: '', title: '', description: '', image: '', favicon: '' });
        rerender();
      });
    return { _pending: true, url: key, domain: '', title: '', description: '', image: '', favicon: '' };
  };

  /** "Organize" (A02): the server adds arrows from the content, groups and places the assets;
   *  then the board is read again. Resolves to { added } or null. */
  api.organize = function (book) {
    if (!api.isReal(book.id)) return Promise.resolve(null);
    return api.run(
      (async () => {
        await api.sync().catch(() => null); // save moves made just before, so they are not lost
        const res = await api.post('/books/' + api.num(book.id) + '/organize?suggest_arrows=false');
        book._board = res.board;
        await api.loadBook(book.id);
        return { added: (res.added || []).length };
      })()
    );
  };

  /** Undo "Organize": the server puts the old board and arrows back. */
  api.organizeUndo = function (book) {
    if (!api.isReal(book.id)) return Promise.resolve(null);
    return api.run(
      (async () => {
        book._board = await api.post('/books/' + api.num(book.id) + '/organize/undo');
        await api.loadBook(book.id);
        return true;
      })()
    );
  };

  const _PENDING_CH = '_Đang biên soạn nội dung chương bằng AI…_';
  const _QUEUED_CH = '_Đang chờ đến lượt AI biên soạn (sau khi xong chương trước)…_';
  function _assetTextOf(a) {
    const c = a && a.content;
    if (typeof c === 'string') return c;
    if (c && typeof c.markdown === 'string') return c.markdown;
    return '';
  }
  function _isAiChapterBusy(a) {
    const txt = _assetTextOf(a);
    return txt.indexOf(_PENDING_CH) >= 0 || txt.indexOf(_QUEUED_CH) >= 0;
  }

  /** Assets and arrows of one Book. */
  api.loadBook = async function (bookId) {
    const book = (SM().state.books || []).find((b) => b.id === sid(bookId));
    if (!book || !api.isReal(book.id)) return;
    const [assets, links] = await Promise.all([
      api.get('/books/' + book.id + '/assets'),
      ok(api.get('/books/' + book.id + '/links'), []),
    ]);
    const positions = (book._board && book._board.positions) || {};
    book.assets = assets.map((a, i) => mapAsset(a, positions, i));
    book.arrows = links.map(mapArrow);
    book._loaded = true;
    remember(book);
    if (book.assets.some(_isAiChapterBusy)) {
      pollBookPending(book.id, 0);
    }
  };

  // --- Saving the whiteboard: compare with what the server has, send only the changes --------
  // v9 edits its objects in place. Instead of patching every handler, `sync` runs shortly after
  // any input, click or drag and sends what differs from the last saved snapshot (ADR 0022).

  const snaps = { books: new Map(), assets: new Map(), arrows: new Map(), deleted: new Set() };

  function assetBody(a) {
    return {
      title: (a.title || '').trim() || 'Untitled',
      content: api.contentOut(a.format, a.content, a._src),
      protected: !!a.protected,
      schedule: a.scheduled !== false,
      user_rating: { hard: Number(a.userHard) || 3, long: Number(a.userLong) || 3 },
    };
  }
  function bookBody(b) {
    return {
      name: b.title,
      description: b.desc || '',
      deadline: b.deadline ? day(b.deadline) : null,
      schedule: !!b.scheduled,
      course_id: api.num(b.courseId),
    };
  }
  function positionsOf(b) {
    const out = {};
    (b.assets || []).forEach((a) => {
      if (!api.isReal(a.id)) return;
      const p = { x: Math.round(a.x || 0), y: Math.round(a.y || 0) };
      if (a.w != null && Number.isFinite(Number(a.w))) p.w = Math.round(Number(a.w));
      if (a.h != null && Number.isFinite(Number(a.h))) p.h = Math.round(Number(a.h));
      out[a.id] = p;
    });
    return out;
  }
  function remember(b) {
    snaps.books.set(b.id, { body: JSON.stringify(bookBody(b)), pos: JSON.stringify(positionsOf(b)), assets: new Set(), arrows: new Set() });
    const s = snaps.books.get(b.id);
    (b.assets || []).forEach((a) => {
      s.assets.add(a.id);
      snaps.assets.set(a.id, JSON.stringify(assetBody(a)));
    });
    (b.arrows || []).forEach((r) => {
      s.arrows.add(r.id);
      snaps.arrows.set(r.id, JSON.stringify([r.from, r.to, r.label || '']));
    });
  }

  async function syncBook(b) {
    const s = snaps.books.get(b.id);
    if (!s) return;
    const ids = new Map(); // local id → server id, for new assets
    // Book fields (title, description, deadline, schedule, Course)
    const body = bookBody(b);
    const was = JSON.parse(s.body);
    const patch = {};
    Object.keys(body).forEach((k) => {
      if (JSON.stringify(body[k]) !== JSON.stringify(was[k])) patch[k] = k === 'deadline' && body[k] ? iso(body[k]) : body[k];
    });
    if (Object.keys(patch).length) {
      s.body = JSON.stringify(body);
      await api.patch('/books/' + b.id, patch);
    }
    if (!b._loaded) return;
    const live = new Set((b.assets || []).map((a) => a.id));
    // Deleted assets (they go to the 30-day trash on the server)
    for (const id of Array.from(s.assets)) {
      if (!live.has(id)) {
        s.assets.delete(id);
        snaps.deleted.add(id);
        await api.del('/assets/' + id);
      }
    }
    for (const a of b.assets || []) {
      if (!api.isReal(a.id)) {
        // A new or copied asset
        const made = await api.post('/books/' + b.id + '/assets', assetBody(a));
        const old = a.id;
        a.id = sid(made.id);
        a._src = made.content;
        a._version = made.version;
        ids.set(old, a.id);
        if (SM().state.activeAssetId === old) SM().state.activeAssetId = a.id;
        if (typeof SM()._onWbAssetIdSynced === 'function') SM()._onWbAssetIdSynced(old, a.id);
        s.assets.add(a.id);
        snaps.assets.set(a.id, JSON.stringify(assetBody(a)));
        continue;
      }
      if (!s.assets.has(a.id)) {
        // Back from the trash
        s.assets.add(a.id);
        if (snaps.deleted.has(a.id)) {
          snaps.deleted.delete(a.id);
          await api.post('/assets/' + a.id + '/restore');
        }
      }
      const now = JSON.stringify(assetBody(a));
      if (now !== snaps.assets.get(a.id)) {
        const before = snaps.assets.get(a.id) ? JSON.parse(snaps.assets.get(a.id)) : {};
        const next = JSON.parse(now);
        const p = {};
        Object.keys(next).forEach((k) => {
          if (JSON.stringify(next[k]) !== JSON.stringify(before[k])) p[k] = next[k];
        });
        snaps.assets.set(a.id, now);
        const saved = await api.patch('/assets/' + a.id, p);
        a._src = saved.content;
        a._version = saved.version;
      }
    }
    // Arrows
    (b.arrows || []).forEach((r) => {
      if (ids.has(r.from)) r.from = ids.get(r.from);
      if (ids.has(r.to)) r.to = ids.get(r.to);
    });
    const arrowIds = new Set((b.arrows || []).map((r) => r.id));
    for (const id of Array.from(s.arrows)) {
      if (!arrowIds.has(id)) {
        s.arrows.delete(id);
        await api.del('/links/' + id).catch(() => null);
      }
    }
    for (const r of b.arrows || []) {
      const key = JSON.stringify([r.from, r.to, r.label || '']);
      if (api.isReal(r.id) && snaps.arrows.get(r.id) === key) continue;
      if (!api.isReal(r.from) || !api.isReal(r.to) || r.from === r.to) continue;
      if (api.isReal(r.id)) await api.del('/links/' + r.id).catch(() => null); // a new label: replace it
      s.arrows.delete(r.id);
      const made = await api.post('/books/' + b.id + '/links', {
        from_asset_id: api.num(r.from),
        to_asset_id: api.num(r.to),
        label: (r.label || '').slice(0, 60) || null,
        kind: /prereq|trước/i.test(r.label || '') ? 'prerequisite' : 'related',
      });
      const oldArrowId = r.id;
      r.id = sid(made.id);
      r.byAi = false;
      s.arrows.add(r.id);
      snaps.arrows.set(r.id, key);
      if (typeof SM()._onWbArrowIdSynced === 'function') SM()._onWbArrowIdSynced(oldArrowId, r.id);
    }
    // Where the cards sit on the board
    const pos = positionsOf(b);
    if (JSON.stringify(pos) !== s.pos) {
      s.pos = JSON.stringify(pos);
      const board = Object.assign({ clusters: [] }, b._board || {});
      board.positions = Object.assign({}, board.positions || {});
      Object.keys(pos).forEach((id) => {
        board.positions[id] = Object.assign({}, board.positions[id] || {}, pos[id]);
      });
      Object.keys(board.positions).forEach((id) => {
        if (!pos[id]) delete board.positions[id];
      });
      b._board = board;
      await api.patch('/books/' + b.id, { board });
    }
  }

  let syncing = null;
  let again = false;
  api.sync = async function () {
    if (!api.live) return;
    if (syncing) {
      again = true;
      return syncing;
    }
    syncing = (async () => {
      const st = SM().state;
      api.saveShelf();
      let restored = false;
      for (const b of st.books || []) {
        if (!api.isReal(b.id)) continue;
        if (!snaps.books.has(b.id)) {
          // A Book brought back from the trash
          await api.post('/books/' + b.id + '/restore').catch(() => null);
          restored = true;
          continue;
        }
        await syncBook(b);
      }
      if (restored) {
        await api.reloadBooks();
        rerender();
      }
      await syncSchedule();
      await syncAccount();
    })()
      .catch((e) => {
        toast(e.message || tr('Could not save', 'Không lưu được'), false);
        return Promise.all([api.loadBook(SM().state.activeBookId), api.reloadMissions()]).then(rerender);
      })
      .finally(() => {
        syncing = null;
        if (again) {
          again = false;
          api.later('sync', api.sync, 300);
        }
      });
    return syncing;
  };
  /** The AI column's "accept": the server moves the note into the Text box (Text only). */
  api.acceptNote = async function (book, asset, noteId) {
    await api.sync();
    await api.run(api.post('/assets/' + asset.id + '/ai-notes/' + noteId + '/accept'));
    await api.loadBook(book.id);
    rerender();
  };

  const _bookPollers = {};

  function _bookAssetsSig(bk) {
    if (!bk || !Array.isArray(bk.assets)) return '';
    return bk.assets
      .map((a) => {
        const body = typeof a.content === 'string' ? a.content : JSON.stringify(a.content || '');
        return a.id + ':' + (a._version || 0) + ':' + body;
      })
      .join('\u0001');
  }

  function pollBookPending(bookId, attempt = 0) {
    const numId = api.num(bookId);
    if (!numId || attempt >= 120) {
      delete _bookPollers[numId];
      return;
    }
    if (attempt === 0 && _bookPollers[numId]) return;
    const delayMs = attempt < 24 ? 2500 : 4000;
    _bookPollers[numId] = setTimeout(async () => {
      _bookPollers[numId] = 'running';
      try {
        const prevBk = (SM().state.books || []).find((b) => api.num(b.id) === numId);
        const prevSig = _bookAssetsSig(prevBk);
        await api.loadBook(numId);
        const bk = (SM().state.books || []).find((b) => api.num(b.id) === numId);
        const nextSig = _bookAssetsSig(bk);
        if (nextSig !== prevSig) rerender();
        const stillPending = bk && (bk.assets || []).some(_isAiChapterBusy);
        if (stillPending) {
          pollBookPending(numId, attempt + 1);
        } else {
          delete _bookPollers[numId];
        }
      } catch (e) {
        delete _bookPollers[numId];
      }
    }, delayMs);
  }

  /** Build/rebuild a Book's whiteboard chapters (mode='rebuild') or supplement cards (mode='append'). */
  api.aiBuildBook = async function (book, opts) {
    if (!book || !api.isReal(book.id)) return { ok: false, error: '' };
    const options = opts && typeof opts === 'object' ? opts : {};
    const mode = options.mode === 'append' ? 'append' : 'rebuild';
    const instruction = typeof options.instruction === 'string' ? options.instruction.trim() : '';
    book._aiBuildError = '';
    if (SM() && SM().state && SM().state.noAiMode) {
      const msg = tr(
        'AI is turned off. Please enable AI in Settings to build this whiteboard.',
        'AI đang tắt. Hãy bật AI trong Cài đặt để tạo nội dung bảng trắng.'
      );
      book._aiBuildError = msg;
      toast(msg, false);
      return { ok: false, error: msg };
    }
    try {
      if (mode === 'append' && typeof api.sync === 'function') {
        await api.sync();
      }
      const payload = mode === 'append'
        ? { mode: 'append', instruction: instruction }
        : { mode: 'rebuild', instruction: '' };
      const created = await api.post('/books/' + api.num(book.id) + '/ai-build', payload);
      await api.loadBook(book.id);
      book._aiBuildError = '';
      rerender();
      if (mode === 'append') {
        toast(
          tr(
            'Added ' + (created || []).length + ' complementary AI card(s) to the whiteboard.',
            'Đã bổ sung ' + (created || []).length + ' thẻ kiến thức mới bằng AI vào bảng trắng.'
          ),
          false
        );
      } else {
        toast(
          tr(
            'Planned ' + (created || []).length + ' chapter card(s) · AI is writing chapters one by one in the background (starting with Chapter 1).',
            'Đã chia ' + (created || []).length + ' chương · AI đang viết lần lượt từng chương ở nền (bắt đầu từ Chương 1).'
          ),
          false
        );
        pollBookPending(book.id, 0);
      }
      return { ok: true, error: '', created: created || [] };
    } catch (err) {
      if (err && err.message === 'signed out') return { ok: false, error: '' };
      let msg = (err && err.message) || tr('Could not build whiteboard with AI.', 'Không thể tạo bảng trắng bằng AI.');
      if (err && err.code === 'AI_UNAVAILABLE') {
        const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
        const detail = err.details && err.details.detail ? ' (' + String(err.details.detail) + ')' : '';
        msg = disabled
          ? tr(
              'AI is turned off. Please enable AI in Settings to build this whiteboard.',
              'AI đang tắt. Hãy bật AI trong Cài đặt để tạo nội dung bảng trắng.'
            )
          : tr(
              'AI timed out or is rate-limited. Please try again in a moment.',
              'AI bị giới hạn tốc độ hoặc quá tải. Hãy đợi một lát rồi thử lại.'
            ) + detail;
      }
      book._aiBuildError = msg;
      toast(msg, false);
      return { ok: false, error: msg };
    }
  };

  /** Re-run Step 2 AI formatting & enrichment for one chapter card. */
  api.aiRewriteAsset = async function (book, asset) {
    if (!book || !asset || !api.isReal(asset.id)) return null;
    if (SM() && SM().state && SM().state.noAiMode) {
      toast(
        tr(
          'AI is turned off. Please enable AI in Settings to rewrite this card.',
          'AI đang tắt. Hãy bật AI trong Cài đặt để tạo lại thẻ này.'
        ),
        false
      );
      return null;
    }
    try {
      await api.sync();
      const updated = await api.post('/assets/' + api.num(asset.id) + '/ai-rewrite', {});
      await api.loadBook(book.id);
      toast(
        tr('Rewrote "' + updated.title + '" with AI.', 'Đã tạo lại nội dung "' + updated.title + '" bằng AI.'),
        false
      );
      return updated;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      let msg = (err && err.message) || tr('Could not rewrite card with AI.', 'Không thể tạo lại thẻ này bằng AI.');
      if (err && err.code === 'AI_UNAVAILABLE') {
        const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
        const detail = err.details && err.details.detail ? ' (' + String(err.details.detail) + ')' : '';
        msg = disabled
          ? tr(
              'AI is turned off. Please enable AI in Settings to rewrite this card.',
              'AI đang tắt. Hãy bật AI trong Cài đặt để tạo lại thẻ này.'
            )
          : tr(
              'AI timed out or is rate-limited while rewriting this card. Please try again.',
              'AI bị giới hạn tốc độ hoặc quá tải khi tạo lại thẻ. Hãy thử lại.'
            ) + detail;
      }
      toast(msg, false);
      return null;
    }
  };

  /** Expand a thin note or slide into a new [AI] Text card linked to the original. */
  api.expandAsset = async function (book, asset) {
    if (!book || !asset || !api.isReal(asset.id)) return null;
    if (SM() && SM().state && SM().state.noAiMode) {
      toast(
        tr(
          'AI is turned off. Please enable AI in Settings to expand this note.',
          'AI đang tắt. Hãy bật AI trong Cài đặt để mở rộng ghi chú này.'
        ),
        false
      );
      return null;
    }
    try {
      await api.sync();
      const created = await api.post('/assets/' + api.num(asset.id) + '/expand', {});
      await api.loadBook(book.id);
      toast(
        tr(
          'Created expanded note "' + created.title + '" next to the original.',
          'Đã tạo ghi chú mở rộng "' + created.title + '" bên cạnh bản gốc.'
        ),
        false
      );
      return created;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      let msg = (err && err.message) || tr('Could not expand note. Please try again.', 'Không thể mở rộng ghi chú. Vui lòng thử lại.');
      if (err && err.code === 'AI_UNAVAILABLE') {
        const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
        msg = disabled
          ? tr(
              'AI is turned off. Please enable AI in Settings to expand this note.',
              'AI đang tắt. Hãy bật AI trong Cài đặt để mở rộng ghi chú này.'
            )
          : tr(
              'AI timed out or is temporarily busy while expanding this note. Please try again.',
              'AI phản hồi chậm hoặc đang bận khi mở rộng ghi chú. Hãy thử lại.'
            );
      }
      toast(msg, false);
      return null;
    }
  };

  /** Re-run OCR / Vision reading on a picture asset (POST /assets/{id}/read, A03). */
  api.readPicture = async function (book, asset) {
    if (!book || !asset || !api.isReal(asset.id)) return null;
    try {
      await api.sync();
      const updated = await api.post('/assets/' + api.num(asset.id) + '/read', {});
      asset.content = contentIn(updated.format, updated.content);
      asset._src = updated.content;
      asset._version = updated.version;
      if (snaps && snaps.assets) snaps.assets.set(asset.id, JSON.stringify(assetBody(asset)));
      toast(tr('Image re-read completed.', 'Đã đọc lại văn bản từ hình ảnh.'), false);
      return updated;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      const msg = (err && err.message) || tr('Could not read text from this image.', 'Không thể đọc văn bản từ hình ảnh này.');
      toast(msg, false);
      return null;
    }
  };

  /** Load saved 30-day versions for an asset (GET /assets/{id}/versions). */
  api.listAssetVersions = async function (asset) {
    if (!asset || !api.isReal(asset.id)) return [];
    try {
      const list = await api.get('/assets/' + api.num(asset.id) + '/versions');
      const mapped = (Array.isArray(list) ? list : []).slice().reverse().map((v) => ({
        id: 'v' + v.version,
        version: v.version,
        by: v.changed_by === 'user' ? tr('You', 'Bạn') : v.changed_by === 'ai' ? 'AI' : String(v.changed_by || 'System'),
        time: day(v.created_at) + (v.created_at ? ' ' + String(v.created_at).slice(11, 16) : ''),
        summary: (v.title || '') + ' (v' + v.version + ')',
      }));
      asset.versions = mapped;
      return mapped;
    } catch (err) {
      if (err && err.message === 'signed out') return [];
      toast((err && err.message) || tr('Could not load version history.', 'Không tải được lịch sử phiên bản.'), false);
      return [];
    }
  };

  /** Restore a previous asset version (POST /assets/{id}/versions/{version}/restore). */
  api.restoreAssetVersion = async function (book, asset, versionNum) {
    if (!book || !asset || !api.isReal(asset.id) || !versionNum) return null;
    try {
      const updated = await api.post('/assets/' + api.num(asset.id) + '/versions/' + Number(versionNum) + '/restore', {});
      asset.title = updated.title;
      asset.content = contentIn(updated.format, updated.content);
      asset._src = updated.content;
      asset._version = updated.version;
      if (snaps && snaps.assets) snaps.assets.set(asset.id, JSON.stringify(assetBody(asset)));
      await api.listAssetVersions(asset);
      toast(tr('Restored version v' + versionNum + '.', 'Đã khôi phục về phiên bản v' + versionNum + '.'), false);
      return updated;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      toast((err && err.message) || tr('Could not restore that version.', 'Không thể khôi phục phiên bản này.'), false);
      return null;
    }
  };

  /** Grade comparison panels against reference panel (POST /assets/{id}/grade, A16). */
  api.gradeComparison = async function (book, asset) {
    if (!book || !asset || !api.isReal(asset.id)) return null;
    try {
      await api.sync();
      const res = await api.post('/assets/' + api.num(asset.id) + '/grade', {});
      const refIdx = typeof asset.content.referenceIndex === 'number'
        ? asset.content.referenceIndex
        : (typeof asset.content.referencePanel === 'number' ? asset.content.referencePanel : null);
      const out = {};
      if (refIdx !== null) {
        out[refIdx] = {
          score: 100,
          matched: 0,
          total: 0,
          aiNote: tr('Reference baseline panel.', 'Cột chuẩn để đối chiếu.'),
        };
      }
      (res.panels || []).forEach((p) => {
        const score = Math.round((Number(p.credit) || 0) * 100);
        const missing = Array.isArray(p.missing) ? p.missing : [];
        const note = p.reason
          ? p.reason
          : missing.length
            ? tr('Missing: ', 'Còn thiếu: ') + missing.slice(0, 6).join(', ')
            : (score >= 70 ? tr('Strong alignment with reference.', 'Khớp tốt với cột chuẩn.') : tr('Needs more key points from reference.', 'Cần bổ sung thêm ý chính từ cột chuẩn.'));
        out[p.panel] = {
          score,
          matched: 0,
          total: missing.length,
          aiNote: (p.graded_by === 'ai' ? '[AI] ' : '') + note,
        };
      });
      return out;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      toast((err && err.message) || tr('Could not grade comparison panels.', 'Không thể chấm điểm thẻ so sánh.'), false);
      return null;
    }
  };

  /** Record focus timer duration on the backend (POST /study-time, A22). */
  api.logStudyTime = async function (startedAtIso, endedAtIso, opts) {
    try {
      const body = {
        started_at: startedAtIso,
        ended_at: endedAtIso,
      };
      if (opts && api.isReal(opts.sessionId)) body.session_id = api.num(opts.sessionId);
      if (opts && api.isReal(opts.bookId)) body.book_id = api.num(opts.bookId);
      if (opts && api.isReal(opts.assetId)) body.asset_id = api.num(opts.assetId);
      await api.post('/study-time', body);
      await Promise.all([api.reloadProgress(), api.reloadStars()]);
      return true;
    } catch (err) {
      if (err && err.message === 'signed out') return false;
      toast((err && err.message) || tr('Could not save study time.', 'Không lưu được thời gian học.'), false);
      return false;
    }
  };

  /** Notify backend when focus timer starts for a mission (POST /study-time/timer-start). */
  api.notifyTimerStart = function (sessionId) {
    if (!api.isReal(sessionId)) return;
    api.post('/study-time/timer-start', { session_id: api.num(sessionId) }).catch(() => null);
  };

  api.syncSoon = () => api.later('sync', api.sync, 700);

  const localDay = (d) =>
    d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const hours = (hhmm) => {
    const [h, m] = String(hhmm).split(':').map(Number);
    return h + (m || 0) / 60;
  };
  const hhmm = (h) => {
    const min = Math.round(h * 60);
    return String(Math.floor(min / 60)).padStart(2, '0') + ':' + String(min % 60).padStart(2, '0');
  };
  function monday() {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return d;
  }
  /** The Monday of the week the Schedule calendar shows (weekOffset weeks from this one). */
  api.weekOffset = 0;
  function viewMonday() {
    const d = monday();
    d.setDate(d.getDate() + 7 * api.weekOffset);
    return d;
  }
  api.viewMonday = viewMonday;
  /** Show another week in the calendar: load its sessions and draw it again. */
  api.setWeekOffset = async function (n) {
    api.weekOffset = n;
    await api.reloadMissions();
    rerender();
  };
  const CAL_KIND = { task: 'task', book: 'book', asset: 'book', lesson: 'book', review: 'review', weak_review: 'review', cram: 'review' };

  /** The calendar's blocks for this week (Mon = 0): study sessions and exams. v9 moves them in place. */
  api.calEvents = [];
  const calSnap = new Map();
  const missionSnap = new Map();

  /** Tasks and Books the plan could not fit, with the hours missing (SCH-05, R45; B10). */
  function shortfallsOf(plan, tasks, books) {
    if (!plan) return [];
    const round = (h) => Math.round(h * 10) / 10;
    const out = [];
    Object.entries(plan.shortfalls || {}).forEach(([id, h]) => {
      const task = tasks.find((x) => String(x.id) === String(id));
      if (h > 0) out.push({ title: task ? task.title : tr('Task ', 'Bài ') + id, hours: round(h) });
    });
    Object.entries(plan.book_shortfalls || {}).forEach(([id, h]) => {
      const book = books.find((x) => String(x.id) === String(id));
      if (h > 0) out.push({ title: book ? book.title : tr('Book ', 'Sổ ') + id, hours: round(h) });
    });
    return out;
  }

  api.reloadMissions = async function () {
    const today = new Date();
    const mon = viewMonday(); // the calendar's week; today's missions come from the same list
    const first = new Date(Math.min(mon.getTime(), monday().getTime()));
    const sun = new Date(mon.getTime() + 6 * 86400000);
    const end = new Date(Math.max(sun.getTime(), today.getTime() + 6 * 86400000));
    const [sessions, tasks, slots, plan] = await Promise.all([
      ok(api.get('/sessions?start=' + localDay(first) + '&end=' + localDay(end)), []),
      api._tasks ? Promise.resolve(api._tasks) : ok(api.get('/tasks'), []),
      ok(api.get('/free-slots'), []),
      ok(api.get('/plans/current'), null),
    ]);
    const books = SM().state.books || [];
    // B11: a session of a task made elsewhere (Butler, another tab) must still show the task's name
    if (sessions.some((s) => s.task_id && !tasks.some((t) => t.id === s.task_id))) {
      const fresh = await ok(api.get('/tasks'), null);
      if (fresh) tasks.splice(0, tasks.length, ...fresh);
    }
    SM().state.planShortfalls = shortfallsOf(plan, tasks, books);
    const all = sessions.map((s) => mapMission(s, tasks, books));
    api._sessions = sessions;
    api._slots = slots;
    api._examTasks = tasks.filter((t) => t.type === 'exam' && t.status !== 'done');
    SM().state.allMissions = all;
    SM().state.missions = all.filter((m) => m.date === localDay(today));
    missionSnap.clear();
    all.forEach((m) => missionSnap.set(m.id, m.status));

    const dayOf = (dateStr) => Math.round((new Date(dateStr + 'T00:00:00') - mon) / 86400000);
    const schMod = window.SM_MODULES && window.SM_MODULES.schedule;
    const lockedMap = schMod && schMod.ui && schMod.ui.lockedSessions ? schMod.ui.lockedSessions : null;
    if (lockedMap) {
      Object.keys(lockedMap).forEach((k) => {
        if (k.startsWith('ses-')) delete lockedMap[k];
      });
    }
    const events = [];
    sessions.forEach((s) => {
      if (lockedMap) lockedMap['ses-' + s.id] = !!s.locked;
      const day = dayOf(s.on_date);
      if (day < 0 || day > 6) return;
      const m = all.find((x) => x.id === sid(s.id));
      const start = hours(s.start);
      events.push({
        id: 'ses-' + s.id,
        _sid: s.id,
        locked: !!s.locked,
        day,
        start,
        dur: Math.max(0.25, hours(s.end) - start),
        kind: CAL_KIND[s.kind] || 'task',
        courseId: m ? m.courseId : null,
        title: m ? m.title : tr('Study session', 'Phiên học'),
        room: '',
        score: s.score == null ? 80 : Math.round(s.score <= 1 ? s.score * 100 : s.score),
        rules: [reasonText(s.reason) || tr('Planned by StudyMate', 'StudyMate xếp')]
          .concat((s.rules_broken || []).includes('rest_time') ? [tr('Uses rest time to make the deadline', 'Dùng giờ nghỉ để kịp hạn')] : [])
          .concat(s.locked ? [tr('Locked', 'Đã khóa')] : []),
        inRest: (s.rules_broken || []).includes('rest_time'),
      });
    });
    tasks
      .filter((t) => t.type === 'exam' && t.status !== 'done')
      .forEach((t) => {
        const at = new Date(t.deadline);
        const day = Math.floor((at - mon) / 86400000);
        if (day < 0 || day > 6) return;
        events.push({
          id: 'exm-' + t.id,
          day,
          start: at.getHours() + at.getMinutes() / 60,
          dur: 1.5,
          kind: 'exam',
          courseId: courseSid(t.course_id),
          title: t.title,
          room: '',
          score: 100,
          rules: [tr('Exam date', 'Ngày thi')],
        });
      });
    // classes and busy times from the timetable (weekly, or one date in this week)
    const courses = SM().state.courses || [];
    slots
      .filter((s) => s.kind === 'class' || s.kind === 'busy')
      .forEach((s) => {
        const day = s.weekday != null ? s.weekday : s.on_date ? dayOf(s.on_date) : -1;
        if (day < 0 || day > 6) return;
        const course = s.course_id != null ? courses.find((c) => c.id === courseSid(s.course_id)) : null;
        const start = hours(s.start);
        events.push({
          id: 'slot-' + s.id,
          _slotId: s.id,
          _slotKind: s.kind,
          _courseId: s.course_id != null ? courseSid(s.course_id) : '',
          _label: s.label || '',
          _weekday: s.weekday,
          _onDate: s.on_date || '',
          day,
          start,
          dur: Math.max(0.25, hours(s.end) - start),
          kind: s.kind === 'busy' ? 'busy' : 'class',
          courseId: course ? course.id : null,
          title: s.kind === 'busy' ? s.label || tr('Busy', 'Bận') : course ? course.name : tr('Class', 'Lớp học'),
          room: s.kind === 'class' ? s.label || '' : '',
          score: 100,
          rules: [s.kind === 'busy' ? tr('Busy time', 'Giờ bận') : tr('Timetable', 'Thời khóa biểu'), s.weekday != null ? tr('Every week', 'Mỗi tuần') : s.on_date],
        });
      });
    api.calEvents = events;
    calSnap.clear();
    events.forEach((e) => calSnap.set(e.id, JSON.stringify([e.day, e.start, e.dur])));
  };

  /** Language and the AI switch (Account, Butler drawer) and read notifications. */
  async function syncAccount() {
    const st = SM().state;
    const now = JSON.stringify([st.lang, st.noAiMode]);
    if (prefSnap !== null && now !== prefSnap) {
      prefSnap = now;
      api.user = await api.patch('/auth/me', { language: st.lang === 'en' ? 'en' : 'vi', ai_enabled: !st.noAiMode });
    }
    const unreadBefore = api._unread || new Set();
    const read = (st.notifications || []).filter((n) => unreadBefore.has(n.id) && (n.read === true || n.unread === false));
    if (read.length && read.length === unreadBefore.size && unreadBefore.size > 1) {
      await api.post('/notifications/read-all');
    } else {
      for (const n of read) await api.post('/notifications/' + n.id + '/read').catch(() => null);
    }
    read.forEach((n) => unreadBefore.delete(n.id));
  }

  /** "Save key" in Account → AI: the student's own key (IDEA-005); empty removes it. */
  api.reloadAiKey = async function () {
    const info = await ok(api.get('/settings/ai-key'), undefined);
    if (info === undefined) return undefined; // not reachable: keep what the page shows
    const ai = (SM().state && SM().state.aiConfig) || {};
    ai.customKeySaved = !!info;
    ai.customKeyHint = info ? info.provider + ' (' + (info.key_hint || '') + ')' : '';
    return info;
  };

  api.saveKey = async function (key) {
    if (!key) {
      await api.del('/settings/ai-key'); // a failure reaches api.run, which tells the student
      await api.reloadAiKey();
      return false;
    }
    const provider = /^sk-ant-/.test(key)
      ? 'anthropic'
      : /^sk-or-/.test(key)
        ? 'openrouter'
        : /^AIza/.test(key)
          ? 'gemini'
          : /^gsk_/.test(key)
            ? 'groq'
            : /^(ghp_|github_pat_)/.test(key)
              ? 'github'
              : /^sk-/.test(key)
                ? 'openai'
                : 'anthropic';
    await api.put('/settings/ai-key', { provider, api_key: key });
    await api.reloadAiKey();
    return true;
  };

  /** "Export": the server's zip of everything the student owns (R7). */
  api.downloadExport = function () {
    const a = document.createElement('a');
    a.href = BASE + '/account/export';
    a.download = 'studymate-export.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
  };
  api.exportData = async function () {
    api.downloadExport();
    return tr(
      'studymate-export.zip is downloading: your Books, assets, files, tasks, plans, exams and chats.',
      'Đang tải studymate-export.zip: Sổ, tài nguyên, tệp, bài tập, lịch, đề thi và trò chuyện của bạn.'
    );
  };

  api.deleteAccount = async function () {
    await api.post('/account/delete', { confirm: 'DELETE' });
    location.reload();
  };

  /** Butler action history → POST /butler/plans/{id}/undo. */
  api.undoPlan = async function (planId) {
    await api.post('/butler/plans/' + planId + '/undo');
    await api.reloadAll();
    await Promise.all([api.reloadButlerActions(), api.reloadAiKey()]);
    rerender();
  };

  api.reloadButlerActions = async function () {
    const list = await ok(api.get('/butler/actions'), []);
    const plans = new Map();
    list.forEach((a) => {
      if (!plans.has(a.plan_id)) plans.set(a.plan_id, []);
      plans.get(a.plan_id).push(a);
    });
    SM().state.butlerActions = Array.from(plans.entries())
      .filter(([, acts]) => acts.some((a) => a.status === 'applied' || a.status === 'undone'))
      .map(([planId, acts]) => {
        const labels = acts.map((a) => (a.result && a.result.label) || a.action);
        return {
          id: planId,
          chatId: 'chat_main',
          title: labels.length === 1 ? labels[0] : labels.length + tr(' edits applied (', ' thay đổi (') + labels[0] + ')',
          stepsDone: labels,
          timestamp: day(acts[0].created_at),
          undone: acts.every((a) => a.status === 'undone'),
          sharedBook: false,
          undoData: { kind: 'server' },
        };
      });
  };

  /** Mission buttons and calendar drags → PATCH /sessions (the server replans and gives stars). */
  async function syncSchedule() {
    let changed = false;
    for (const m of SM().state.allMissions || []) {
      const was = missionSnap.get(m.id);
      if (was === undefined || was === m.status || !api.isReal(m.id)) continue;
      missionSnap.set(m.id, m.status);
      await api.patch('/sessions/' + m.id, { status: m.status === 'pending' ? 'planned' : m.status });
      changed = true;
    }
    const mon = viewMonday();
    for (const e of api.calEvents) {
      const key = JSON.stringify([e.day, e.start, e.dur]);
      if (!e._sid || calSnap.get(e.id) === key) continue;
      calSnap.set(e.id, key);
      const on = new Date(mon.getTime() + e.day * 86400000);
      await api.patch('/sessions/' + e._sid, { on_date: localDay(on), start: hhmm(e.start), end: hhmm(e.start + e.dur) });
      changed = true;
    }
    if (changed) {
      await api.reloadMissions();
      await Promise.all([api.reloadStars(), api.reloadProgress()]);
      rerender();
    }
  }

  /** Today's exam for the schedule's exam card, if there is one. */
  api.examToday = function () {
    const today = localDay(new Date()); // from the tasks: the calendar may show another week
    const t = (api._examTasks || []).find((x) => localDay(new Date(x.deadline)) === today);
    if (!t) return null;
    const at = new Date(t.deadline);
    const start = at.getHours() + at.getMinutes() / 60;
    return { time: hhmm(start) + '–' + hhmm(start + 1.5), title: t.title, courseId: courseSid(t.course_id) };
  };

  /** The replan banner: v9's own notice after a button press, else the newest replan note. */
  api.replanNotice = function (ui) {
    if (api._seedNotice === undefined) api._seedNotice = ui.replanNotice;
    if (ui.replanNotice !== api._seedNotice) return ui.replanNotice;
    const n = (SM().state.notifications || []).find((x) => x.kind === 'replan' && x.unread);
    if (!n) return null;
    ui.replanNotice = { en: n.text, vi: n.text };
    return ui.replanNotice;
  };

  // --- Exams (A10, A16): the server writes, checks and grades the questions ------------------

  const Q_TYPE_OUT = {
    MCQ: 'multiple_choice',
    'True/False': 'true_false',
    'Short Answer': 'short_answer',
    'Essay w/ Rubric': 'essay',
  };
  const Q_TYPE_IN = {};
  Object.keys(Q_TYPE_OUT).forEach((k) => (Q_TYPE_IN[Q_TYPE_OUT[k]] = k));
  const CERTAINTY = { sure: 'sure', 'not-sure': 'not_sure', 'dont-know': 'dont_know' };
  const REV_CERTAINTY = { sure: 'sure', not_sure: 'not-sure', dont_know: 'dont-know' };

  function buildExamAnswerStr(q, a) {
    const certainty = (a && a.certainty) || 'dont-know';
    if (certainty === 'dont-know' || !a) return '';
    if (q.multiTf) {
      const picked = Array.isArray(a.value) ? a.value : [];
      const normalized = (q.statements || []).map((_, i) => (picked[i] === 'true' || picked[i] === 'false' ? picked[i] : ''));
      return normalized.some(Boolean) ? normalized.join('|') : '';
    }
    if (q.type === 'MCQ' || q.type === 'True/False') {
      return typeof a.value === 'number' && q._values[a.value] != null ? q._values[a.value] : '';
    }
    const combined = (String(a.value || '') + (a.handwrittenPhoto && a.ocrText ? '\n\n' + a.ocrText : '')).trim();
    return combined.slice(0, 8000);
  }

  function decodeSavedAnswer(q, saved) {
    if (!saved) return null;
    const certainty = REV_CERTAINTY[saved.certainty] || 'sure';
    const raw = String(saved.answer || '');
    if (certainty === 'dont-know' && !raw) return { value: undefined, certainty: 'dont-know' };
    if (q.multiTf) {
      const parts = raw.split('|').map((s) => s.trim().toLowerCase());
      return { value: (q.statements || []).map((_, i) => (parts[i] === 'true' || parts[i] === 'false' ? parts[i] : '')), certainty };
    }
    if (q.type === 'MCQ' || q.type === 'True/False') {
      const idx = (q._values || []).findIndex((v) => String(v).toLowerCase() === raw.toLowerCase());
      return { value: idx >= 0 ? idx : undefined, certainty };
    }
    return { value: raw, certainty };
  }

  function isSingleTfValues(values) {
    return (
      !values.length ||
      (values.length === 2 &&
        /^true$/i.test(String(values[0] || '').trim()) &&
        /^false$/i.test(String(values[1] || '').trim()))
    );
  }

  function formatTfVal(val) {
    if (/^t/i.test(String(val || '').trim())) return tr('True', 'Đúng');
    if (/^f/i.test(String(val || '').trim())) return tr('False', 'Sai');
    return '—';
  }

  function examQuestion(q, exam) {
    const type = Q_TYPE_IN[q.type] || 'Short Answer';
    const rawValues = Array.isArray(q.options) ? q.options : [];
    const tf = q.type === 'true_false';
    const multiTf = tf && !isSingleTfValues(rawValues);
    const values = tf && !rawValues.length ? ['true', 'false'] : rawValues;
    const choice = (tf && !multiTf) || q.type === 'multiple_choice';
    const books = SM().state.books || [];
    const book = books.find((b) => b.id === sid(q.book_id)) || books.find((b) => (exam.source_book_ids || []).map(sid).includes(b.id));
    const course = (SM().state.courses || []).find((c) => c.id === courseSid(exam.course_id));
    return {
      id: sid(q.id),
      _qid: q.id,
      type,
      multiTf,
      statements: multiTf ? values.slice() : undefined,
      difficulty: (exam.settings.difficulty || 'medium').replace(/^./, (x) => x.toUpperCase()),
      topic: q.topic || '',
      isWeakTopic: false,
      bookId: book ? book.id : null,
      bookName: book ? book.title : '',
      courseName: course ? course.name : '',
      assetTitle: q.topic || '',
      sourcePassage: '',
      prompt: q.text,
      options: tf && !multiTf ? values.map((v) => (/^t/i.test(v) ? tr('True', 'Đúng') : tr('False', 'Sai'))) : choice ? values : undefined,
      _values: values,
      correctIndex: choice ? -1 : undefined,
      correctParts: multiTf ? [] : undefined,
      acceptedKeywords: [],
      modelAnswer: '',
      explanation: '',
      rubric: Array.isArray(q.rubric)
        ? q.rubric.map((r) => ({ label: r.name, weight: r.weight, keywords: [] }))
        : [],
    };
  }

  /** "Start exam": make the exam from the chosen sources, publish it and open an attempt. */
  api.startExam = async function (ex) {
    const body = {
      title: '',
      source_book_ids: [],
      source_asset_ids: [],
      source_lecture_id: null,
      source_unit_ids: [],
      source_lesson_ids: [],
      whole_course: false,
      settings: {
        num_questions: Math.max(1, Math.min(50, Number(ex.questionCount) || 10)),
        types: (ex.types || []).map((x) => Q_TYPE_OUT[x]).filter(Boolean),
        difficulty: String(ex.difficulty || 'Medium').toLowerCase(),
        target_level: ex.targetStars || null,
        personalized: !!ex.weakPersonalize,
      },
    };
    const books = SM().state.books || [];
    const lectures = SM().state.lectures || [];
    if (ex.sourceMode === 'lecture') {
      const lec = lectures.find((l) => l.id === ex.selectedLectureId) || lectures[0];
      const allIds = [];
      ((lec && lec.units) || []).forEach((u) => {
        ((u && u.lessons) || []).forEach((ls) => {
          if (ls && ls.id !== undefined && ls.id !== null) allIds.push(api.num(ls.id));
        });
      });
      const picked = (ex.selectedLessonIds || []).map(api.num).filter((x) => x !== null);
      body.source_lecture_id = api.num(lec ? lec.id : ex.selectedLectureId);
      body.source_unit_ids = (ex.selectedUnitIds || []).map(api.num).filter((x) => x !== null);
      body.source_lesson_ids = allIds.length && picked.length >= allIds.length ? [] : picked;
    } else if (ex.sourceMode === 'one-book') body.source_book_ids = [api.num(ex.selectedBookId || (books[0] || {}).id)];
    else if (ex.sourceMode === 'multi-book') body.source_book_ids = (ex.selectedBookIds || []).map(api.num);
    else if (ex.sourceMode === 'course') {
      body.whole_course = true;
      body.course_id = api.num(ex.selectedCourseId);
    } else body.source_asset_ids = (ex.selectedAssetIds || []).map(api.num);
    body.source_book_ids = body.source_book_ids.filter((x) => x !== null);
    body.source_asset_ids = body.source_asset_ids.filter((x) => x !== null);
    if (!body.settings.types.length) body.settings.types = ['multiple_choice'];
    const lecObj = body.source_lecture_id ? lectures.find((l) => api.num(l.id) === body.source_lecture_id) : null;
    const first = books.find((b) => b.id === sid(body.source_book_ids[0]));
    const course = (SM().state.courses || []).find((c) => c.id === courseSid(body.course_id));
    body.title = (lecObj ? lecObj.title : first ? first.title : course ? course.name : tr('Selected assets', 'Tài nguyên đã chọn')) + ' — ' + (ex.targetStars || 3) + '★';
    let exam;
    try {
      exam = await api.post('/exams', body);
    } catch (err) {
      if (err.code === 'AI_UNAVAILABLE') {
        const reason = err.details && err.details.reason;
        throw new Error(
          reason === 'disabled'
            ? tr(
                'AI is turned off. Turn on AI in Settings to generate an exam from your study materials.',
                'AI đang tắt. Hãy bật AI trong Cài đặt để tạo đề kiểm tra từ tài liệu của bạn.'
              )
            : tr(
                'AI could not generate questions right now. Please try again in a moment.',
                'AI tạm thời không tạo được câu hỏi. Vui lòng thử lại sau giây lát.'
              )
        );
      }
      if (err.code === 'NOT_ENOUGH_CONTENT') {
        const d = err.details || {};
        const n = d.words != null ? d.words : 0;
        const need = d.needed || 40;
        throw new Error(
          tr(
            'These sources only have ' + n + ' words (at least ' + need + ' needed). Add more text to the Book, pick more Books, or choose the whole course.',
            'Nguồn này mới có ' + n + ' từ (cần ít nhất ' + need + ' từ). Hãy thêm nội dung vào Sổ, chọn thêm Sổ, hoặc chọn Toàn khóa học.'
          )
        );
      }
      throw err;
    }
    await api.post('/exams/' + exam.id + '/publish');
    const attempt = await api.post('/exams/' + exam.id + '/attempts', {});
    const questions = await api.get('/attempts/' + attempt.id + '/questions');
    if (!questions.length) throw new Error(tr('No questions could be made from these sources', 'Không tạo được câu hỏi từ nguồn này'));
    api.reloadExams().catch(() => null);
    return {
      id: 'exm-' + exam.id,
      _examId: exam.id,
      _attemptId: attempt.id,
      title: exam.title,
      scopeLabel: exam.title.split(' — ')[0],
      difficulty: ex.difficulty,
      targetStars: ex.targetStars,
      starValue: Math.round(exam.star_value || 0),
      weakPersonalize: ex.weakPersonalize,
      configuredCount: questions.length,
      questions: questions.map((q) => examQuestion(q, exam)),
      answers: {},
      startedAt: Date.now(),
    };
  };

  /** Read an uploaded handwritten photo or essay answer file into editable text. */
  api.uploadExamPhoto = async function (attemptId, questionId, file) {
    const body = new FormData();
    body.append('question_id', String(questionId));
    body.append('file', file);
    try {
      return await api.post('/attempts/' + api.num(attemptId) + '/photo', body);
    } catch (err) {
      if (err && err.code === 'AI_UNAVAILABLE') {
        throw new Error(
          tr(
            'Reading handwriting from photos requires AI to be turned on in Settings.',
            'Đọc chữ từ ảnh cần bật AI trong Cài đặt.'
          )
        );
      }
      if (err && err.code === 'FILE_TOO_LARGE') {
        throw new Error(tr('Photo is too large (max 8 MB).', 'Ảnh quá lớn (tối đa 8 MB).'));
      }
      if (err && err.code === 'UNSUPPORTED_FILE') {
        throw new Error(tr('Use a PNG, JPG, or WEBP image.', 'Hãy dùng ảnh PNG, JPG hoặc WEBP.'));
      }
      throw err;
    }
  };

  api.uploadExamFile = async function (attemptId, questionId, file) {
    const body = new FormData();
    body.append('question_id', String(questionId));
    body.append('file', file);
    try {
      return await api.post('/attempts/' + api.num(attemptId) + '/file', body);
    } catch (err) {
      if (err && err.code === 'FILE_TOO_LARGE') {
        throw new Error(tr('File is too large (max 8 MB).', 'File quá lớn (tối đa 8 MB).'));
      }
      if (err && err.code === 'UNSUPPORTED_FILE') {
        throw new Error(
          tr(
            'Unsupported or unreadable file format.',
            'Định dạng file chưa hỗ trợ hoặc không đọc được.'
          )
        );
      }
      throw err;
    }
  };

  /** "Submit": send every answer, let the server grade (rules first, AI only for open answers). */
  api.gradeExam = async function (ex, settings) {
    const starsBefore = SM().state.starsToday || 0;
    for (const q of ex.questions) {
      const a = ex.answers[q.id] || {};
      const certainty = a.certainty || 'dont-know';
      const answer = buildExamAnswerStr(q, a);
      await api.put('/attempts/' + ex._attemptId + '/answers', {
        question_id: q._qid,
        answer,
        certainty: CERTAINTY[certainty] || null,
      });
    }
    const result = await api.post('/attempts/' + ex._attemptId + '/submit');
    const answers = new Map((result.attempt.answers || []).map((a) => [a.question_id, a]));
    const full = new Map((result.questions || []).map((q) => [q.id, q]));
    const reviewed = ex.questions.map((q) => {
      const a = answers.get(q._qid) || {};
      const f = full.get(q._qid) || {};
      const local = ex.answers[q.id] || {};
      if (q.multiTf) {
        const expectedParts = String(f.correct_answer || '').toLowerCase().split('|').map((s) => s.trim());
        q.correctParts = expectedParts;
        q.modelAnswer = (q.statements || []).map((_, i) => String.fromCharCode(97 + i) + ') ' + formatTfVal(expectedParts[i])).join(' · ');
      } else {
        if (q.options) q.correctIndex = (q._values || []).findIndex((v) => String(v).toLowerCase() === String(f.correct_answer || '').toLowerCase());
        q.modelAnswer = f.correct_answer || '';
      }
      q.acceptedKeywords = String(f.correct_answer || '').toLowerCase().split('|');
      q.explanation = f.explanation || '';
      q.rubric = (f.rubric || []).map((r) => ({ label: r.name, weight: r.weight, keywords: [] }));
      const credit = Number(a.credit || 0);
      const certainty = local.certainty || 'dont-know';
      let status = credit >= 0.999 ? 'correct' : credit > 0 ? 'partial' : 'wrong';
      if (certainty === 'dont-know') status = 'dont-know';
      let shown = a.answer || '';
      const userIndex = (!q.multiTf && (q.type === 'MCQ' || q.type === 'True/False') && certainty !== 'dont-know' && typeof local.value === 'number')
        ? local.value
        : -1;
      const userParts = (q.multiTf && certainty !== 'dont-know' && Array.isArray(local.value))
        ? local.value.slice()
        : [];
      if (q.multiTf) {
        const localParts = Array.isArray(local.value) ? local.value : [];
        shown = localParts.some(Boolean)
          ? (q.statements || []).map((_, i) => String.fromCharCode(97 + i) + ') ' + formatTfVal(localParts[i])).join(' · ')
          : '';
      } else if (q.type === 'MCQ' || q.type === 'True/False') {
        shown = typeof local.value === 'number' ? q.options[local.value] || '' : '';
      }
      return {
        q,
        certainty,
        userIndex,
        userParts,
        userDisplay: certainty === 'dont-know'
          ? tr("Marked 'Don't know' (no penalty — scheduled for review)", "Chọn 'Không biết' (không phạt — lên lịch ôn)")
          : shown || tr('No answer', 'Chưa trả lời'),
        handwrittenUsed: !!local.handwrittenPhoto,
        earnedRatio: credit,
        status,
        rubricResults: q.rubric.length
          ? q.rubric.map((r, i) => {
              const got = (a.rubric_scores || [])[i];
              const earned = typeof got === 'number' ? got : got && typeof got.score === 'number' ? got.score : 0;
              return { label: r.label, weight: r.weight, earned, met: earned >= r.weight * 0.5 };
            })
          : null,
        disputed: false,
        disputeReason: '',
        _gradeReason: a.grade_reason || '',
      };
    });
    const scorePct = Math.round((reviewed.reduce((s, r) => s + r.earnedRatio, 0) / Math.max(1, reviewed.length)) * 100);
    const weak = (result.topic_scores || []).slice().sort((x, y) => x.correct / x.total - y.correct / y.total)[0];
    const weakTopic = weak && weak.correct < weak.total ? weak.topic : null;
    // Stars for this exam only: read them before the wrong-answers card is saved (B15).
    await api.reloadStars();
    const starsEarned = Math.max(0, (SM().state.starsToday || 0) - starsBefore);
    let pushedAssetTitle = null;
    if (settings && settings.autoMistakeAssets && reviewed.some((r) => r.status !== 'correct')) {
      const made = await api
        .post('/attempts/' + ex._attemptId + '/mistakes', { format: 'flashcard', book_id: api.num(ex.questions[0].bookId) })
        .catch(() => null);
      if (made) pushedAssetTitle = made.title;
    }
    await Promise.all([api.reloadStars(), api.reloadProgress(), api.reloadQuizRecords(), api.reloadMissions(), api.reloadExams()]);
    if (pushedAssetTitle) await api.reloadBooks();
    return {
      id: ex.id,
      _examId: ex._examId,
      _attemptId: ex._attemptId,
      title: ex.title,
      scopeLabel: ex.scopeLabel,
      targetStars: ex.targetStars,
      starValue: ex.starValue,
      scorePct,
      starsEarned,
      feltDifficulty: null,
      detectedWeakTopic: weakTopic || (reviewed[0] ? reviewed[0].q.topic : ''),
      pushedAssetTitle,
      pushedMissionTitle: weakTopic ? tr('Review Weak Topic: ', 'Ôn phần yếu: ') + weakTopic : null,
      reviewed,
      completedAt: String(new Date().getHours()).padStart(2, '0') + ':' + String(new Date().getMinutes()).padStart(2, '0'),
    };
  };

  api.saveExamAnswer = function (ex, q, a) {
    if (!ex || !ex._attemptId || !q || !q._qid) return Promise.resolve(null);
    const certainty = (a && a.certainty) || 'dont-know';
    return api
      .put('/attempts/' + ex._attemptId + '/answers', {
        question_id: q._qid,
        answer: buildExamAnswerStr(q, a),
        certainty: CERTAINTY[certainty] || null,
      })
      .catch(() => null);
  };

  api.reloadExams = async function () {
    const [exams, attempts] = await Promise.all([ok(api.get('/exams'), []), ok(api.get('/attempts'), [])]);
    const examById = new Map((exams || []).map((e) => [e.id, e]));
    SM().state.savedExams = (exams || [])
      .slice()
      .sort((a, b) => Number(b.id) - Number(a.id))
      .map((e) => ({
        id: e.id,
        title: e.title,
        status: e.status,
        courseId: e.course_id ? courseSid(e.course_id) : null,
        level: e.level || 3,
        starValue: Math.round(e.star_value || 0),
        numQuestions: (e.settings && e.settings.num_questions) || 10,
        createdAt: day(e.created_at),
        _raw: e,
      }));
    SM().state.examAttempts = (attempts || [])
      .slice()
      .sort((a, b) => Number(b.id) - Number(a.id))
      .map((att) => {
        const ex = examById.get(att.exam_id);
        const rawScore = Number(att.score || 0);
        const scorePct = Math.round(rawScore > 1 ? rawScore : rawScore * 100);
        return {
          id: att.id,
          examId: att.exam_id,
          title: ex ? ex.title : tr('Exam #', 'Đề #') + att.exam_id,
          starValue: ex ? Math.round(ex.star_value || 0) : 0,
          targetStars: ex && ex.level ? ex.level : 3,
          submittedAt: att.submitted_at || null,
          startedAt: att.started_at || null,
          date: day(att.submitted_at || att.started_at),
          scorePct: att.submitted_at ? scorePct : null,
          answeredCount: Array.isArray(att.answers) ? att.answers.length : 0,
          totalCount: Array.isArray(att.questions) ? att.questions.length : (ex && ex.settings && ex.settings.num_questions) || 0,
          _raw: att,
          _exam: ex || null,
        };
      });
  };

  api.resumeExamAttempt = async function (attEntry) {
    const att = (attEntry && attEntry._raw) || attEntry;
    if (!att || !att.id) return null;
    const exam = (attEntry && attEntry._exam) || (await api.get('/exams/' + att.exam_id).catch(() => null)) || { id: att.exam_id, title: tr('Exam #', 'Đề #') + att.exam_id };
    const questions = await api.get('/attempts/' + att.id + '/questions');
    const mappedQs = (questions || []).map((q) => examQuestion(q, exam));
    const savedMap = new Map(((att.answers) || []).map((a) => [a.question_id, a]));
    const restored = {};
    mappedQs.forEach((q) => {
      const dec = decodeSavedAnswer(q, savedMap.get(q._qid));
      if (dec) restored[q.id] = dec;
    });
    return {
      id: 'exm-' + exam.id,
      _examId: exam.id,
      _attemptId: att.id,
      title: exam.title,
      scopeLabel: String(exam.title || '').split(' — ')[0],
      difficulty: 'Mixed',
      targetStars: exam.level || 3,
      starValue: Math.round(exam.star_value || 0),
      weakPersonalize: true,
      configuredCount: mappedQs.length,
      questions: mappedQs,
      answers: restored,
      startedAt: att.started_at ? new Date(att.started_at).getTime() : Date.now(),
    };
  };

  api.renameExam = async function (examEntry, title) {
    const exam = (examEntry && examEntry._raw) || examEntry;
    if (!exam || !exam.id) return null;
    const updated = await api.patch('/exams/' + exam.id, { title: String(title || '').trim() });
    if (examEntry && examEntry._raw) examEntry._raw.title = updated.title;
    if (examEntry) examEntry.title = updated.title;
    await api.refresh(api.reloadExams);
    return updated;
  };

  api.previewExam = async function (examEntry) {
    const exam = (examEntry && examEntry._raw) || examEntry;
    if (!exam || !exam.id) return [];
    const questions = await api.get('/exams/' + exam.id + '/questions');
    return (questions || []).map((q) => examQuestion(q, exam));
  };

  api.retakeExam = async function (examEntry) {
    const exam = (examEntry && examEntry._raw) || examEntry;
    if (!exam || !exam.id) return null;
    if (exam.status !== 'published') {
      await api.post('/exams/' + exam.id + '/publish').catch(() => null);
    }
    const attempt = await api.post('/exams/' + exam.id + '/attempts', {});
    const questions = await api.get('/attempts/' + attempt.id + '/questions');
    if (!questions.length) throw new Error(tr('No questions found in this exam', 'Không có câu hỏi trong đề này'));
    api.reloadExams().catch(() => null);
    return {
      id: 'exm-' + exam.id,
      _examId: exam.id,
      _attemptId: attempt.id,
      title: exam.title,
      scopeLabel: String(exam.title || '').split(' — ')[0],
      difficulty: 'Mixed',
      targetStars: exam.level || 3,
      starValue: Math.round(exam.star_value || 0),
      weakPersonalize: true,
      configuredCount: questions.length,
      questions: questions.map((q) => examQuestion(q, exam)),
      answers: {},
      startedAt: Date.now(),
    };
  };

  api.loadExamResult = async function (attEntry) {
    const attId = (attEntry && attEntry.id) || attEntry;
    if (!attId) return null;
    const result = await api.get('/attempts/' + attId + '/result');
    const exam = (attEntry && attEntry._exam) || (await api.get('/exams/' + result.attempt.exam_id).catch(() => null)) || { id: result.attempt.exam_id, title: (attEntry && attEntry.title) || tr('Exam', 'Bài kiểm tra') };
    const answers = new Map(((result.attempt && result.attempt.answers) || []).map((a) => [a.question_id, a]));
    const full = new Map((result.questions || []).map((q) => [q.id, q]));
    const reviewed = (result.questions || []).map((f) => {
      const q = examQuestion(f, exam);
      const a = answers.get(f.id) || {};
      if (q.multiTf) {
        const expectedParts = String(f.correct_answer || '').toLowerCase().split('|').map((s) => s.trim());
        q.correctParts = expectedParts;
        q.modelAnswer = (q.statements || []).map((_, i) => String.fromCharCode(97 + i) + ') ' + formatTfVal(expectedParts[i])).join(' · ');
      } else {
        if (q.options) q.correctIndex = (q._values || []).findIndex((v) => String(v).toLowerCase() === String(f.correct_answer || '').toLowerCase());
        q.modelAnswer = f.correct_answer || '';
      }
      q.acceptedKeywords = String(f.correct_answer || '').toLowerCase().split('|');
      q.explanation = f.explanation || '';
      q.rubric = (f.rubric || []).map((r) => ({ label: r.name, weight: r.weight, keywords: [] }));
      const credit = Number(a.credit || 0);
      const certainty = REV_CERTAINTY[a.certainty] || 'dont-know';
      let status = credit >= 0.999 ? 'correct' : credit > 0 ? 'partial' : 'wrong';
      if (certainty === 'dont-know') status = 'dont-know';
      const rawAns = String(a.answer || '');
      let userIndex = -1;
      let userParts = [];
      let shown = rawAns;
      if (q.multiTf && certainty !== 'dont-know') {
        userParts = rawAns.split('|').map((s) => s.trim().toLowerCase());
        shown = userParts.some(Boolean)
          ? (q.statements || []).map((_, i) => String.fromCharCode(97 + i) + ') ' + formatTfVal(userParts[i])).join(' · ')
          : '';
      } else if ((q.type === 'MCQ' || q.type === 'True/False') && certainty !== 'dont-know') {
        userIndex = (q._values || []).findIndex((v) => String(v).toLowerCase() === rawAns.toLowerCase());
        shown = userIndex >= 0 ? (q.options[userIndex] || rawAns) : rawAns;
      }
      return {
        q,
        certainty,
        userIndex,
        userParts,
        userDisplay: certainty === 'dont-know'
          ? tr("Marked 'Don't know' (no penalty — scheduled for review)", "Chọn 'Không biết' (không phạt — lên lịch ôn)")
          : shown || tr('No answer', 'Chưa trả lời'),
        handwrittenUsed: false,
        earnedRatio: credit,
        status,
        rubricResults: q.rubric.length
          ? q.rubric.map((r, i) => {
              const got = (a.rubric_scores || [])[i];
              const earned = typeof got === 'number' ? got : got && typeof got.score === 'number' ? got.score : 0;
              return { label: r.label, weight: r.weight, earned, met: earned >= r.weight * 0.5 };
            })
          : null,
        disputed: false,
        disputeReason: '',
        _gradeReason: a.grade_reason || '',
      };
    });
    const rawScore = Number((result.attempt && result.attempt.score) || 0);
    const scorePct = Math.round(rawScore > 1 ? rawScore : rawScore * 100);
    const weak = (result.topic_scores || []).slice().sort((x, y) => x.correct / x.total - y.correct / y.total)[0];
    const weakTopic = weak && weak.correct < weak.total ? weak.topic : null;
    return {
      id: 'exm-' + exam.id,
      _examId: exam.id,
      _attemptId: attId,
      title: exam.title,
      scopeLabel: String(exam.title || '').split(' — ')[0],
      targetStars: exam.level || 3,
      starValue: Math.round(exam.star_value || 0),
      scorePct,
      starsEarned: 0,
      feltDifficulty: exam.felt_level || null,
      detectedWeakTopic: weakTopic || (reviewed[0] ? reviewed[0].q.topic : ''),
      pushedAssetTitle: null,
      pushedMissionTitle: null,
      reviewed,
      completedAt: day(result.attempt && result.attempt.submitted_at),
    };
  };

  api.feltLevel = (res) =>
    res && res._examId && api.run(api.put('/exams/' + res._examId + '/felt-level', { felt_level: res.feltDifficulty }));

  api.reportQuestion = (res, item, why) =>
    api.run(
      api.post('/questions/' + item.q._qid + '/report', {
        reason: /source|nguồn/i.test(why) ? 'not_in_source' : /rubric|tiêu chí/i.test(why) ? 'unclear' : 'wrong_answer',
        attempt_id: res._attemptId,
      })
    );

  // --- Quiz game (A14): one question at a time from the server -------------------------------

  api._quiz = { sessionId: null, nextId: null, finished: false };

  function quizItem(q) {
    const books = SM().state.books || [];
    const book = q ? books.find((b) => b.id === sid(q.book_id)) : null;
    const course = book ? (SM().state.courses || []).find((c) => c.id === book.courseId) : null;
    const rawValues = (q && q.options) || [];
    const tf = q && q.type === 'true_false';
    const multiTf = tf && !isSingleTfValues(rawValues);
    const values = tf && !rawValues.length ? ['true', 'false'] : rawValues;
    const asset = book && q ? (book.assets || []).find((a) => a.id === sid(q.asset_id)) : null;
    return {
      id: q ? 'qz-' + q.id : 'qz-wait',
      _qid: q ? q.id : null,
      type: q ? q.type : 'multiple_choice',
      multiTf,
      statements: multiTf ? values.slice() : undefined,
      bookId: book ? book.id : null,
      bookName: book ? book.title : '',
      courseId: book ? book.courseId : null,
      courseName: course ? course.name : '',
      assetTitle: asset ? asset.title : '',
      passage: '',
      prompt: q ? q.text : tr('Preparing questions…', 'Đang chuẩn bị câu hỏi…'),
      options: tf && !multiTf ? values.map((v) => (/^t/i.test(v) ? tr('True', 'Đúng') : tr('False', 'Sai'))) : values,
      _values: values,
      correctIndex: -1,
      correctParts: multiTf ? [] : undefined,
    };
  }

  function quizFill(qs, view) {
    api._quiz.sessionId = view.session.id;
    api._quiz.nextId = view.next_session_id || null;
    api._quiz.finished = view.session.status === 'finished';
    const q = view.question;
    const total = q ? q.total : 1;
    if (qs.sessionQuestions.length !== total) {
      qs.sessionQuestions = Array.from({ length: total }, (_, i) => qs.sessionQuestions[i] || quizItem(null));
    }
    if (q) {
      qs.currentIndex = Math.max(0, q.number - 1);
      qs.sessionQuestions[qs.currentIndex] = quizItem(q);
    } else {
      toast(tr('No questions yet: add study material to a Book first', 'Chưa có câu hỏi: hãy thêm tài liệu vào Sổ trước'), false);
    }
  }

  /** A new sitting, or the session the server prepared during the breather. */
  api.quizWaiting = () => quizItem(null);

  api.quizStart = async function (qs, fromBreather) {
    let view;
    if (fromBreather && api._quiz.nextId) {
      view = await api.post('/quiz/sessions/' + api._quiz.nextId + '/start').catch(() => null);
    }
    if (!view) {
      view = await api.post('/quiz', {
        mode: qs.poolMode === 'book' ? 'one_book' : 'all_books',
        book_id: qs.poolMode === 'book' ? api.num(qs.selectedBookId) : null,
        timer: false,
      });
    }
    qs.sessionQuestions = [];
    quizFill(qs, view);
  };

  /** Check one answer; the server grades it and gives the stars. */
  api.quizAnswer = async function (q, optIndex, certainty) {
    let answer = '';
    if (certainty !== 'dont-know' && optIndex != null) {
      if (q.multiTf && Array.isArray(optIndex)) {
        answer = (q.statements || []).map((_, i) => (optIndex[i] === 'true' || optIndex[i] === 'false' ? optIndex[i] : '')).join('|');
      } else {
        answer = q._values[optIndex] != null ? q._values[optIndex] : '';
      }
    }
    const fb = await api.post('/quiz/sessions/' + api._quiz.sessionId + '/answer', {
      question_id: q._qid,
      answer,
      certainty: CERTAINTY[certainty] || null,
    });
    if (q.multiTf) {
      q.correctParts = String(fb.correct_answer || '').toLowerCase().split('|').map((s) => s.trim());
    } else {
      q.correctIndex = (q._values || []).findIndex((v) => String(v).toLowerCase() === String(fb.correct_answer).toLowerCase());
    }
    q.passage = fb.explanation || fb.correct_answer || '';
    if (fb.next_session_id) api._quiz.nextId = fb.next_session_id;
    api._quiz.finished = fb.finished;
    api.reloadStars();
    return fb;
  };

  /** The next question of this session. */
  api.quizNext = async function (qs) {
    quizFill(qs, await api.get('/quiz/sessions/' + api._quiz.sessionId));
  };

  /** "Leave & save": the server keeps the records (S7) and counts the minutes (A22). */
  api.quizLeave = async function () {
    if (!api._quiz.sessionId) return { rows: [], answered: 0 };
    const sum = await api.post('/quiz/sessions/' + api._quiz.sessionId + '/leave');
    api._quiz = { sessionId: null, nextId: null, finished: false };
    await Promise.all([api.reloadQuizRecords(), api.reloadProgress(), api.reloadCourses(), api.reloadStars()]);
    const courses = SM().state.courses || [];
    return {
      rows: (sum.courses || []).map((c) => {
        const course = courses.find((x) => x.id === courseSid(c.course_id));
        return { courseId: courseSid(c.course_id), courseName: course ? course.name : '', total: c.answered, correct: c.correct };
      }),
      answered: sum.session.answered,
    };
  };

  // --- Lecture page (A12, A14, A15): lectures, lessons, unit quiz, cram, guided, quiz game ---
  // v9 keeps a lecture as { units: [{ lessons: [{ paragraphs, aiNotes, done }], quiz }] }. The API
  // has lessons that point at assets, so a lesson's paragraphs are read from those assets.

  const ACK_KEY = 'sm.v9.lectureAck'; // "Dismiss" on a rebuild notice: kept per device
  const LQ_CERT = { sure: 'sure', unsure: 'not_sure', idk: 'dont_know' };

  function acks() {
    try {
      return JSON.parse(localStorage.getItem(ACK_KEY) || '{}');
    } catch (e) {
      return {};
    }
  }

  function assetById(id) {
    for (const b of SM().state.books || []) {
      const a = (b.assets || []).find((x) => x.id === sid(id));
      if (a) return { asset: a, book: b };
    }
    return null;
  }

  /** The text blocks of one asset; `_sel` is the part the server finds in the asset (explain). */
  function assetParagraphs(a) {
    const c = a._src || {};
    const out = [];
    const add = (text, sel) => {
      text = String(text || '').trim();
      if (text) out.push({ text, sel: String(sel || text).trim() });
    };
    switch (a.format) {
      case 'text':
        String(c.markdown || '')
          .split(/\n\s*\n/)
          .forEach((block) => {
            const plain = block.replace(/^\s*(#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s*)/gm, '').trim();
            add(plain, plain.split('\n')[0]);
          });
        break;
      case 'quiz':
        (c.items || []).forEach((it) => add(it.question + (it.answer ? ' → ' + it.answer : ''), it.question));
        break;
      case 'flashcard':
        (c.cards || []).forEach((x) => add(x.front + ' — ' + x.back));
        break;
      case 'comparison':
        (c.panels || []).forEach((p) => add([p.title].concat(p.details || []).filter(Boolean).join(' · '), p.title || (p.details || [])[0]));
        break;
      case 'image':
        add(c.ocr_text);
        (c.diagram_lines || []).forEach((l) => add(l));
        break;
      case 'video':
        add(c.url);
        break;
      case 'links':
        (c.links || []).forEach((l) => add(((l.title || '') + ' ' + (l.url || '')).trim()));
        break;
      default:
        break;
    }
    if (!out.length) add(a.title);
    return out;
  }

  /** Split AI-written Markdown into readable blocks while keeping clean plain text for selection matching. */
  function markdownBlocks(md, lessonId, updated) {
    const blocks = [];
    const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
    let buf = [];
    let inCode = false;
    const flush = () => {
      const raw = buf.join('\n').trim();
      buf = [];
      if (!raw) return;
      const plain = raw
        .replace(/```[a-zA-Z0-9_-]*\n?|```/g, '')
        .replace(/^\s*(#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s*)/gm, '')
        .replace(/\*\*|__|`/g, '')
        .trim();
      const firstLine = plain.split('\n')[0] || plain;
      blocks.push({
        id: 'lp-' + sid(lessonId) + '-' + blocks.length,
        text: plain,
        markdown: raw,
        updated: !!updated,
        _sel: firstLine.slice(0, 400),
        _isAiBlock: true,
      });
    };
    for (const line of lines) {
      if (/^\s*```/.test(line)) {
        if (!inCode && buf.length) flush();
        inCode = !inCode;
        buf.push(line);
        if (!inCode) flush();
        continue;
      }
      if (inCode) {
        buf.push(line);
        continue;
      }
      if (/^\s*#{1,4}\s+/.test(line)) {
        if (buf.length) flush();
        buf.push(line);
        flush();
        continue;
      }
      if (!line.trim()) {
        if (buf.length) flush();
      } else {
        buf.push(line);
      }
    }
    if (buf.length) flush();
    return blocks;
  }

  function foldMatch(s) {
    return String(s || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .replace(/Đ/g, 'd')
      .replace(/[*_`#>~]+/g, ' ')
      .toLowerCase()
      .split(/\s+/)
      .join(' ');
  }

  function mapLessonNotes(ls, paragraphs) {
    const notes = [];
    const highlighted = [];
    (ls.ai_notes || []).forEach((n) => {
      if (!n || !n.text) return;
      const hl = String(n.highlight || '').trim();
      const para = hl
        ? paragraphs.find((p) => {
            const pt = foldMatch(p.text);
            const h = foldMatch(hl);
            return h && (pt.includes(h) || h.includes(foldMatch(p._sel || p.text)));
          })
        : null;
      if (para && !highlighted.includes(para.id)) highlighted.push(para.id);
      notes.push({
        id: n.id,
        paragraphId: para ? para.id : null,
        quote: hl.length > 96 ? hl.slice(0, 93) + '…' : hl,
        rawHighlight: hl,
        question: n.question || '',
        text: n.text,
        isBookFallback: false,
      });
    });
    return { notes: notes.reverse(), highlighted };
  }

  const BOOK_PLACEHOLDER_RE = /^_(?:Đang biên soạn nội dung chương bằng AI|Đang chờ đến lượt AI biên soạn|Chưa biên soạn chi tiết)/i;

  function assetToMarkdown(asset) {
    const c = (asset && asset._src) || {};
    switch (asset && asset.format) {
      case 'text': {
        const md = String(c.markdown || '').trim();
        if (!md || BOOK_PLACEHOLDER_RE.test(md)) return { md: '', placeholder: Boolean(md) };
        return { md, placeholder: false };
      }
      case 'quiz': {
        const items = (c.items || []).filter((it) => it && (it.question || it.answer));
        if (!items.length) return { md: '', placeholder: false };
        return {
          md: items
            .map((it, idx) => `- **Q${idx + 1}:** ${it.question || ''}${it.answer ? `\n  - **${tr('Answer', 'Đáp án')}:** ${it.answer}` : ''}`)
            .join('\n\n'),
          placeholder: false,
        };
      }
      case 'flashcard': {
        const cards = (c.cards || []).filter((x) => x && (x.front || x.back));
        if (!cards.length) return { md: '', placeholder: false };
        return {
          md: cards.map((x) => `- **${x.front || ''}** — ${x.back || ''}`).join('\n'),
          placeholder: false,
        };
      }
      case 'comparison': {
        const panels = (c.panels || []).filter((p) => p && (p.title || (p.details && p.details.length)));
        if (!panels.length) return { md: '', placeholder: false };
        return {
          md: panels
            .map((p) => {
              const head = p.title ? `#### ${p.title}\n` : '';
              const rows = (p.details || []).map((d) => `- ${d}`).join('\n');
              return head + rows;
            })
            .join('\n\n'),
          placeholder: false,
        };
      }
      case 'image': {
        const parts = [c.ocr_text].concat(c.diagram_lines || []).map((s) => String(s || '').trim()).filter(Boolean);
        return { md: parts.join('\n\n'), placeholder: false };
      }
      case 'video':
        return { md: c.url ? `- **Video:** ${c.url}` : '', placeholder: false };
      case 'links': {
        const links = (c.links || []).filter((l) => l && (l.title || l.url));
        return {
          md: links.map((l) => `- [${l.title || l.url}](${l.url || ''})`).join('\n'),
          placeholder: false,
        };
      }
      case 'file':
        return { md: c.filename ? `**${tr('File', 'Tệp')}:** ${c.filename}` : '', placeholder: false };
      default:
        return { md: '', placeholder: false };
    }
  }

  function buildBookLessonMarkdown(found) {
    const sections = [];
    let placeholderCount = 0;
    found.forEach(({ asset }) => {
      const res = assetToMarkdown(asset);
      if (res.placeholder) placeholderCount += 1;
      if (!res.md) return;
      const startsWithHeading = /^\s*#{1,4}\s+/.test(res.md);
      const needsTitle = found.length > 1 && asset.title && !startsWithHeading;
      sections.push(needsTitle ? `### ${asset.title}\n\n${res.md}` : res.md);
    });
    return { markdown: sections.join('\n\n'), placeholderCount };
  }

  function applyLessonPayload(lesson, ls) {
    const hasAi = Boolean(ls.content_markdown && String(ls.content_markdown).trim());
    const hasSup = Boolean(ls.ai_supplement_markdown && String(ls.ai_supplement_markdown).trim());
    const activeMd = hasAi
      ? ls.content_markdown
      : [lesson.bookContentMarkdown || '', hasSup ? ls.ai_supplement_markdown : ''].filter(Boolean).join('\n\n');
    const blocks = activeMd ? markdownBlocks(activeMd, ls.id, ls.changed) : [];
    const mapped = mapLessonNotes(ls, blocks);
    lesson.contentMarkdown = hasAi ? ls.content_markdown : null;
    lesson.aiSupplementMarkdown = hasSup ? ls.ai_supplement_markdown : null;
    lesson.generatedAt = ls.generated_at || null;
    lesson.changed = !!ls.changed;
    lesson.assetType = hasAi ? 'ai_lesson' : hasSup ? 'ai_supplement' : 'reused';
    lesson.paragraphs = blocks;
    lesson.aiNotes = mapped.notes;
    lesson.highlightedIds = mapped.highlighted;
    return lesson;
  }

  function mapLesson(ls, view) {
    const found = (ls.asset_ids || []).map(assetById).filter(Boolean);
    const bookSrc = buildBookLessonMarkdown(found);

    const sourceAssets = found.map(({ asset, book }) => ({
      id: asset.id,
      bookId: book.id,
      bookTitle: book.title,
      title: asset.title,
      format: asset.format,
      excerpt: assetParagraphs(asset)
        .map((p) => p.text)
        .join('\n')
        .slice(0, 400),
    }));

    const minutes = found.reduce((s, x) => s + (x.asset.measuredMin || 0), 0);
    const lesson = {
      id: sid(ls.id),
      title: ls.title,
      objective: ls.objective || '',
      missingConcepts: Array.isArray(ls.missing_concepts) ? ls.missing_concepts.slice() : [],
      contentMarkdown: null,
      aiSupplementMarkdown: null,
      bookContentMarkdown: bookSrc.markdown,
      bookPlaceholderCount: bookSrc.placeholderCount,
      generatedAt: ls.generated_at || null,
      changed: !!ls.changed,
      done: ls.status === 'done',
      assetType: 'reused',
      sourceBookId: found[0] ? found[0].book.id : null,
      sourceAssets,
      bookAssets: found.map((x) => x.asset),
      estMin: ls.estimated_minutes || (minutes > 0 ? Math.max(1, Math.round(minutes)) : 15),
      paragraphs: [],
      highlightedIds: [],
      aiNotes: [],
      _assetIds: (ls.asset_ids || []).slice(),
      _generating: false,
      _generatingMode: '',
      _aiRequired: false,
    };
    return applyLessonPayload(lesson, ls);
  }

  function mapLecture(view) {
    const l = view.lecture;
    const changes = l.changes || [];
    const outdated = !!l.outdated;
    const lec = {
      id: sid(l.id),
      courseId: courseSid(l.course_id),
      bookIds: (l.book_ids || []).map(sid),
      title: l.title,
      shared: l.scope === 'shared',
      scheduled: !!l.schedule,
      aiStructured: l.ai_structured !== false,
      outdated,
      changes,
      rebuiltNotice: outdated
        ? tr('Source Book changed', 'Sách nguồn đã thay đổi') +
          (changes.length ? ': ' + changes.join(' · ') : '')
        : null,
      units: (view.units || []).map((u) => ({
        id: sid(u.unit.id),
        title: u.unit.title,
        summary: u.unit.summary || '',
        lessons: u.lessons.map((ls) => mapLesson(ls, view)),
        quiz: [],
        _quizLoaded: false,
        _attemptId: null,
        _needsPractice: u.needs_practice,
      })),
      cramQuestions: [],
      _cramAttemptId: null,
      _builtAt: l.built_at || '',
      _rebuilding: false,
    };
    return lec;
  }

  /** Refill the objects v9 already holds (a quiz being made keeps writing into them). */
  function refill(obj, fresh, keep) {
    Object.keys(obj).forEach((k) => delete obj[k]);
    return Object.assign(obj, fresh, keep);
  }

  function mergeLecture(old, fresh) {
    if (!old) return fresh;
    const units = fresh.units.map((u) => {
      const was = (old.units || []).find((x) => x.id === u.id);
      if (!was) return u;
      const lessons = u.lessons.map((ls) => {
        const oldLs = (was.lessons || []).find((x) => x.id === ls.id);
        if (!oldLs) return ls;
        return refill(oldLs, ls, {
          _generating: !!oldLs._generating,
          _generatingMode: oldLs._generatingMode || '',
          _aiRequired: !!oldLs._aiRequired && !ls.contentMarkdown && !ls.aiSupplementMarkdown,
        });
      });
      return refill(was, u, {
        lessons,
        quiz: was.quiz,
        _all: was._all,
        _quizLoaded: was._quizLoaded,
        _attemptId: was._attemptId,
        _quizBusy: was._quizBusy,
      });
    });
    const keepCram = old._cramAttemptId || old._cramBusy;
    return refill(old, fresh, {
      units,
      cramQuestions: keepCram ? old.cramQuestions : [],
      _cramAttemptId: old._cramAttemptId || null,
      _cramBusy: old._cramBusy,
      _rebuilding: !!old._rebuilding,
    });
  }

  /** Upcoming exams of each Course, for the cram drill's exam picker. */
  function courseExams() {
    const tasks = (api._tasks || []).filter((t) => t.type === 'exam' && t.status !== 'done');
    (SM().state.courses || []).forEach((c) => {
      c.exams = tasks
        .filter((t) => courseSid(t.course_id) === c.id)
        .map((t) => {
          const d = daysUntil(t.deadline);
          return t.title + (d !== null && d >= 0 ? tr(' (in ' + d + ' days)', ' (còn ' + d + ' ngày)') : '');
        });
    });
  }

  api.reloadLectures = async function () {
    const list = await ok(api.get('/lectures'), []);
    const views = await Promise.all(list.map((l) => ok(api.get('/lectures/' + l.id), null)));
    const old = new Map((SM().state.lectures || []).map((l) => [l.id, l]));
    SM().state.lectures = views.filter(Boolean).map((v) => mergeLecture(old.get(sid(v.lecture.id)), mapLecture(v)));
    courseExams();
  };

  async function reloadLecture(lectureId) {
    const view = await api.get('/lectures/' + api.num(lectureId));
    const list = SM().state.lectures || (SM().state.lectures = []);
    const i = list.findIndex((l) => l.id === sid(view.lecture.id));
    const lec = mergeLecture(i >= 0 ? list[i] : null, mapLecture(view));
    if (i >= 0) list[i] = lec;
    else list.unshift(lec);
    return lec;
  }

  /** "Create Lecture": AI outline (`useAi=true`) or flat Book text list (`useAi=false`). */
  api.createLecture = async function (draft) {
    if (draft) draft._error = '';
    const useAi = !draft || draft.useAi !== false;
    if (useAi && SM() && SM().state && SM().state.noAiMode) {
      const msg = tr(
        'AI is turned off. Turn off "Use AI to organize" or enable AI in Settings.',
        'AI đang tắt. Hãy tắt tùy chọn "Dùng AI xếp nhóm" hoặc bật AI trong Cài đặt.'
      );
      if (draft) draft._error = msg;
      toast(msg, false);
      return null;
    }
    const body = {
      book_ids: draft.bookIds.map(api.num).filter((x) => x !== null),
      title: (draft.title || '').trim() || null,
      scope: 'personal',
      use_ai: useAi,
    };
    try {
      const view = await api.post('/lectures', body);
      const lec = await reloadLecture(view.lecture.id);
      toast(
        useAi
          ? tr(
              'Created lecture "' + lec.title + '" · Quiz Game is preparing in the background.',
              'Đã tạo bài giảng "' + lec.title + '" · Đang chuẩn bị sẵn Đố vui ở nền.'
            )
          : tr(
              'Created lecture "' + lec.title + '" from your Book text cards.',
              'Đã tạo bài giảng "' + lec.title + '" từ các thẻ text trong Sổ.'
            ),
        false
      );
      api.reloadMissions().catch(() => null);
      return lec;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      let msg = (err && err.message) || tr('Could not create lecture. Please try again.', 'Không thể tạo bài giảng. Vui lòng thử lại.');
      if (err && err.code === 'AI_UNAVAILABLE') {
        const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
        msg = disabled
          ? tr(
              'AI is turned off. Please enable AI in Settings to create an AI-organized lecture.',
              'AI đang tắt. Hãy bật AI trong Cài đặt để tạo bài giảng bằng AI.'
            )
          : tr(
              'AI timed out or is temporarily busy while creating the lecture. Please try again.',
              'AI phản hồi chậm hoặc đang bận khi tạo bài giảng. Hãy bấm thử lại.'
            );
      }
      if (draft) draft._error = msg;
      toast(msg, false);
      return null;
    }
  };

  /** Create a manual Group (Unit) on a lecture without AI. */
  api.createLectureUnit = function (lecture, title) {
    if (!lecture || !api.isReal(lecture.id)) return Promise.resolve(null);
    const clean = String(title || '').trim();
    if (!clean) return Promise.resolve(null);
    return api.run(
      api.post('/lectures/' + api.num(lecture.id) + '/units', { title: clean }).then((view) => {
        const list = SM().state.lectures || [];
        const i = list.findIndex((l) => l.id === sid(view.lecture.id));
        const lec = mergeLecture(i >= 0 ? list[i] : null, mapLecture(view));
        if (i >= 0) list[i] = lec;
        rerender();
        return lec;
      })
    );
  };

  /** Rename or reorder a Group (Unit) on a lecture. */
  api.updateLectureUnit = function (lecture, unitId, patch) {
    if (!lecture || !api.isReal(unitId)) return Promise.resolve(null);
    return api.run(
      api.patch('/units/' + api.num(unitId), patch).then((view) => {
        const list = SM().state.lectures || [];
        const i = list.findIndex((l) => l.id === sid(view.lecture.id));
        const lec = mergeLecture(i >= 0 ? list[i] : null, mapLecture(view));
        if (i >= 0) list[i] = lec;
        api.reloadMissions().catch(() => null);
        rerender();
        return lec;
      })
    );
  };

  /** Delete a Group (Unit) and move its lessons to the first remaining group. */
  api.deleteLectureUnit = function (lecture, unitId) {
    if (!lecture || !api.isReal(unitId)) return Promise.resolve(null);
    return api.run(
      api.del('/units/' + api.num(unitId)).then((view) => {
        const list = SM().state.lectures || [];
        const i = list.findIndex((l) => l.id === sid(view.lecture.id));
        const lec = mergeLecture(i >= 0 ? list[i] : null, mapLecture(view));
        if (i >= 0) list[i] = lec;
        api.reloadMissions().catch(() => null);
        rerender();
        return lec;
      })
    );
  };

  /** Move a lesson into another Group (Unit) or reorder/rename it. */
  api.moveLectureLesson = function (lecture, lessonId, patch) {
    if (!lecture || !api.isReal(lessonId)) return Promise.resolve(null);
    const body = Object.assign({}, patch || {});
    if (body.unit_id !== undefined && body.unit_id !== null) body.unit_id = api.num(body.unit_id);
    if (Array.isArray(body.asset_ids)) body.asset_ids = body.asset_ids.map((id) => api.num(id));
    return api.run(
      api.patch('/lessons/' + api.num(lessonId), body).then(async () => {
        const fresh = await reloadLecture(lecture.id);
        api.reloadMissions().catch(() => null);
        rerender();
        return fresh;
      })
    );
  };

  /** Move one Book card from one lesson to another within the same lecture. */
  api.moveLessonAsset = function (lecture, lessonId, assetId, targetLessonId, position) {
    if (!lecture || !api.isReal(lessonId) || !api.isReal(assetId) || !api.isReal(targetLessonId)) {
      return Promise.resolve(null);
    }
    const body = { asset_id: api.num(assetId), target_lesson_id: api.num(targetLessonId) };
    if (position != null) body.position = Number(position);
    return api.run(
      api.post('/lessons/' + api.num(lessonId) + '/move-asset', body).then(async () => {
        const fresh = await reloadLecture(lecture.id);
        api.reloadMissions().catch(() => null);
        rerender();
        return fresh;
      })
    );
  };

  /** Delete a lecture on the server (source Books and notes stay intact). */
  api.deleteLecture = async function (lecture) {
    if (!lecture || !api.isReal(lecture.id)) return false;
    try {
      await api.del('/lectures/' + api.num(lecture.id));
      SM().state.lectures = (SM().state.lectures || []).filter((l) => l.id !== lecture.id);
      api.mqReset(false);
      api.reloadMissions().catch(() => null);
      toast(
        tr('Deleted lecture "' + lecture.title + '".', 'Đã xóa bài giảng "' + lecture.title + '".'),
        false
      );
      return true;
    } catch (err) {
      if (err && err.message === 'signed out') return false;
      toast((err && err.message) || tr('Could not delete lecture.', 'Không thể xóa bài giảng.'), false);
      return false;
    }
  };

  /** Update when source Books changed: AI outline rebuild or zero-AI text-card sync. */
  api.rebuildLecture = function (lecture) {
    if (!lecture || !api.isReal(lecture.id) || lecture._rebuilding) return Promise.resolve(null);
    if (lecture.aiStructured !== false && SM() && SM().state && SM().state.noAiMode) {
      toast(
        tr(
          'AI is turned off. Please enable AI in Settings to update this lecture.',
          'AI đang tắt. Hãy bật AI trong Cài đặt để cập nhật bài giảng.'
        ),
        false
      );
      return Promise.resolve(null);
    }
    lecture._rebuilding = true;
    rerender();
    return api
      .run(
        (async () => {
          await api.post('/lectures/' + api.num(lecture.id) + '/rebuild');
          const fresh = await reloadLecture(lecture.id);
          api.reloadMissions().catch(() => null);
          toast(tr('Lecture updated from latest Books.', 'Đã cập nhật bài giảng từ Sách mới nhất.'), false);
          return fresh;
        })()
      )
      .finally(() => {
        lecture._rebuilding = false;
        rerender();
      });
  };

  /** Generate AI Markdown content (`mode='rewrite'`) or an AI supplement (`mode='supplement'`) for one lesson. */
  api.generateLesson = function (lesson, force, mode) {
    if (!lesson || !api.isReal(lesson.id) || lesson._generating) return Promise.resolve(null);
    const genMode = mode === 'supplement' ? 'supplement' : 'rewrite';
    if (SM() && SM().state && SM().state.noAiMode) {
      lesson._aiRequired = true;
      toast(
        tr(
          'AI is turned off. Please enable AI in Settings to use AI on this lesson.',
          'AI đang tắt. Hãy bật AI trong Cài đặt để dùng AI cho bài giảng này.'
        ),
        false
      );
      rerender();
      return Promise.resolve(null);
    }
    lesson._generating = true;
    lesson._generatingMode = genMode;
    lesson._aiRequired = false;
    lesson._aiError = '';
    rerender();
    return api
      .post('/lessons/' + api.num(lesson.id) + '/generate', { force: !!force, mode: genMode })
      .then((ls) => {
        applyLessonPayload(lesson, ls);
        lesson._aiRequired = false;
        lesson._aiError = '';
        toast(
          genMode === 'supplement'
            ? tr('Added AI supplement below your Book notes.', 'Đã thêm phần bổ sung AI bên dưới nội dung Sổ.')
            : tr('Lesson written with AI.', 'Đã biên soạn bài giảng bằng AI.'),
          true
        );
        return lesson;
      })
      .catch((err) => {
        if (err && err.message === 'signed out') return null;
        if (err && err.code === 'AI_UNAVAILABLE') {
          const disabled = (err.details && err.details.reason === 'disabled') || (SM() && SM().state && SM().state.noAiMode);
          lesson._aiRequired = disabled;
          const msg = disabled
            ? tr(
                'AI is turned off. Please enable AI in Settings to write this lesson.',
                'AI đang tắt. Hãy bật AI trong Cài đặt để soạn bài giảng này.'
              )
            : tr(
                'AI timed out or is temporarily busy while writing this lesson. Click to retry.',
                'AI phản hồi chậm hoặc đang bận khi soạn bài. Hãy bấm thử lại.'
              );
          lesson._aiError = disabled ? '' : msg;
          toast(msg, false);
        } else {
          const msg = (err && err.message) || tr('Could not generate lesson', 'Không thể soạn bài giảng');
          lesson._aiError = msg;
          toast(msg, false);
        }
        return null;
      })
      .finally(() => {
        lesson._generating = false;
        lesson._generatingMode = '';
        rerender();
      });
  };

  /** Reset AI-generated rewrite or supplement so the lesson falls back to its Book content. */
  api.resetLessonAi = function (lesson, part) {
    if (!lesson || !api.isReal(lesson.id)) return Promise.resolve(null);
    const targetPart = part === 'supplement' || part === 'all' ? part : 'rewrite';
    return api.run(
      api.del('/lessons/' + api.num(lesson.id) + '/generated?part=' + encodeURIComponent(targetPart)).then((ls) => {
        applyLessonPayload(lesson, ls);
        lesson._aiError = '';
        toast(
          targetPart === 'supplement'
            ? tr('Removed AI supplement.', 'Đã xóa phần bổ sung AI.')
            : tr('Switched back to original Book content.', 'Đã quay lại nội dung gốc từ Sổ.'),
          false
        );
        rerender();
        return lesson;
      })
    );
  };

  const LECTURE_MIN_WORDS = 30; // star_rules.ASSET_MIN_LENGTH: shorter earns no stars either

  /** "Mark Done" / "Undo" on a lesson (stars for the lesson and the finished unit, A15). */
  api.lessonDone = function (lesson, done) {
    if (!api.isReal(lesson.id)) return Promise.resolve(null);
    const before = SM().state.starsToday || 0;
    return api.run(api.patch('/lessons/' + api.num(lesson.id), { status: done ? 'done' : 'todo' }), async (saved) => {
      await api.reloadStars();
      await api.reloadMissions().catch(() => null);
      // B16: say what the server really gave; a lesson too short to measure earns nothing
      if (saved && done) {
        const got = Math.round(((SM().state.starsToday || 0) - before) * 10) / 10;
        toast(
          got > 0
            ? tr(`Lesson done: +${got} ★.`, `Đã xong bài: +${got} ★.`)
            : tr('Lesson done. It is too short to earn stars.', 'Đã xong bài. Bài quá ngắn nên không được sao.'),
          got > 0,
        );
      }
      rerender();
    });
  };

  api.lectureSchedule = (lecture, on) =>
    api.run(api.patch('/lectures/' + api.num(lecture.id), { schedule: !!on }), () => api.refresh(api.reloadMissions));

  api.ackRebuild = function (lecture) {
    const all = acks();
    all[api.num(lecture.id)] = lecture._builtAt || '';
    try {
      localStorage.setItem(ACK_KEY, JSON.stringify(all));
    } catch (e) {
      /* private mode */
    }
  };

  /** Highlight-to-ask directly on the AI-written lesson content (saved in `lesson.ai_notes`). */
  api.explainLesson = function (lesson, selection, question, paraId) {
    if (!lesson || !api.isReal(lesson.id)) return Promise.resolve(null);
    if (SM() && SM().state && SM().state.noAiMode) {
      toast(
        tr(
          'AI is turned off. Please enable AI in Settings to explain highlighted text.',
          'AI đang tắt. Hãy bật AI trong Cài đặt để giải thích đoạn bôi đen.'
        ),
        false
      );
      return Promise.resolve(null);
    }
    const sel = String(selection || '').trim().slice(0, 2000);
    if (!sel) return Promise.resolve(null);
    return api.run(
      (async () => {
        const ls = await api.post('/lessons/' + api.num(lesson.id) + '/explain', {
          selection: sel,
          question: String(question || '').trim().slice(0, 500),
        });
        const mapped = mapLessonNotes(ls, lesson.paragraphs || []);
        lesson.aiNotes = mapped.notes;
        lesson.highlightedIds = mapped.highlighted;
        if (paraId && !lesson.highlightedIds.includes(paraId)) lesson.highlightedIds.push(paraId);
        return lesson.aiNotes[0] || null;
      })()
    );
  };

  api.deleteLessonNote = function (lesson, noteId) {
    if (!lesson || !api.isReal(lesson.id) || !noteId) return Promise.resolve(null);
    return api.run(
      (async () => {
        const ls = await api.del('/lessons/' + api.num(lesson.id) + '/notes/' + encodeURIComponent(noteId));
        const mapped = mapLessonNotes(ls, lesson.paragraphs || []);
        lesson.aiNotes = mapped.notes;
        lesson.highlightedIds = mapped.highlighted;
        return lesson;
      })()
    );
  };

  /** "Explain this spot": uses lesson-level explain for AI lessons, or asset-level explain otherwise. */
  api.explainPara = function (lesson, para) {
    const full = (lesson.paragraphs || []).find((p) => p.id === para.id) || para || {};
    if (full._isAiBlock || lesson.contentMarkdown) {
      return api.explainLesson(lesson, full._sel || full.text, '', full.id);
    }
    if (!full._assetId) return Promise.resolve(null);
    return api.run(
      (async () => {
        const asset = await api.post('/lectures/explain', { asset_id: api.num(full._assetId), selection: String(full._sel || full.text).slice(0, 2000), question: '' });
        const note = (asset.ai_notes || []).filter((n) => n.highlight).slice(-1)[0];
        if (!note) return null;
        const found = assetById(full._assetId);
        if (found) found.asset._notes = asset.ai_notes;
        if (!Array.isArray(lesson.highlightedIds)) lesson.highlightedIds = [];
        if (!lesson.highlightedIds.includes(para.id)) lesson.highlightedIds.push(para.id);
        if (!Array.isArray(lesson.aiNotes)) lesson.aiNotes = [];
        const quote = full.text.length > 78 ? full.text.slice(0, 75) + '…' : full.text;
        lesson.aiNotes.unshift({ id: note.id, paragraphId: para.id, quote, text: note.text, isBookFallback: false });
        return note;
      })()
    );
  };

  // Unit quiz and cram drill are practice exams on the server (A07, A08).
  function lectureQuestion(q) {
    const values = q.options || [];
    const tf = q.type === 'true_false';
    return {
      q: q.text,
      options: tf ? values.map((v) => (/^t/i.test(v) ? tr('True', 'Đúng') : tr('False', 'Sai'))) : values,
      answer: -1, // unknown until the server grades it
      topic: q.topic || '',
      explanation: '',
      _qid: q.id,
      _values: values,
    };
  }

  async function practiceExam(exam) {
    if (exam.status !== 'published') await api.post('/exams/' + exam.id + '/publish').catch(() => null);
    const attempt = await api.post('/exams/' + exam.id + '/attempts', {});
    const questions = await api.get('/attempts/' + attempt.id + '/questions');
    // v9's unit quiz and cram drill only have choice buttons: fill-in questions are left out there
    const all = questions.map(lectureQuestion);
    return { attemptId: attempt.id, all, questions: all.filter((q) => q.options.length) };
  }

  function revealFrom(item, question) {
    item.answer = (item._values || []).findIndex((v) => String(v).toLowerCase() === String(question.correct_answer || '').toLowerCase());
    item.explanation = question.explanation || '';
  }

  /** "Unit Quiz": made by the server from the unit's assets; it never blocks the unit. */
  api.unitQuiz = function (lecture, unitId, again) {
    const unit = (lecture.units || []).find((u) => u.id === sid(unitId));
    if (!unit || !api.isReal(unit.id) || unit._quizBusy || (unit._quizLoaded && !again)) return Promise.resolve(null);
    unit._quizBusy = true;
    return api
      .run(
        (async () => {
          const made = await practiceExam(await api.post('/units/' + api.num(unit.id) + '/quiz'));
          unit.quiz = made.questions;
          unit._all = made.all;
          unit._attemptId = made.attemptId;
          unit._quizLoaded = true;
          if (!made.questions.length) toast(tr('No questions could be made from this unit', 'Không tạo được câu hỏi từ Unit này'), false);
        })()
      )
      .finally(() => (unit._quizBusy = false));
  };

  /** "Grade Quiz": every answer goes to the server, which grades by rules. */
  api.unitQuizSubmit = function (unit, qs) {
    if (!unit || !unit._attemptId || qs.submitted) return Promise.resolve(null);
    return api.run(
      (async () => {
        const questions = unit.quiz || [];
        for (let i = 0; i < questions.length; i++) {
          const q = questions[i];
          const cert = qs.certainty[i] || (typeof qs.answers[i] === 'number' ? 'sure' : 'idk');
          const answer = cert === 'idk' || typeof qs.answers[i] !== 'number' ? '' : q._values[qs.answers[i]] || '';
          await api.put('/attempts/' + unit._attemptId + '/answers', { question_id: q._qid, answer, certainty: LQ_CERT[cert] || null });
        }
        const result = await api.post('/attempts/' + unit._attemptId + '/submit');
        const full = new Map((result.questions || []).map((q) => [q.id, q]));
        const credit = new Map(((result.attempt && result.attempt.answers) || []).map((a) => [a.question_id, Number(a.credit || 0)]));
        let score = 0;
        questions.forEach((q, i) => {
          if (full.get(q._qid)) revealFrom(q, full.get(q._qid));
          if (qs.certainty[i] !== 'idk' && (credit.get(q._qid) || 0) >= 0.999) score += 1;
        });
        qs.submitted = true;
        qs.score = score;
        qs.total = questions.length;
        const hidden = (unit._all || []).length - questions.length;
        const saved = Number((result.attempt && result.attempt.score) || 0);
        const pct = Math.round(saved > 1 ? saved : saved * 100);
        toast(
          tr('Quiz graded: ', 'Đã chấm Quiz: ') + score + '/' + questions.length +
            (hidden > 0
              ? tr(' · saved score ' + pct + '% (includes ' + hidden + ' fill-in question(s) not shown here)',
                   ' · điểm lưu ' + pct + '% (tính cả ' + hidden + ' câu điền từ không hiện ở đây)')
              : ''),
          false
        );
        await Promise.all([api.reloadStars(), api.reloadProgress(), api.reloadQuizRecords()]);
      })()
    );
  };

  /** "Cram": a fast practice exam before the Course's next exam (weak assets first). */
  api.cramDrill = function (lecture, again) {
    if (!api.isReal(lecture.id) || lecture._cramBusy || (lecture._cramAttemptId && !again)) return Promise.resolve(null);
    lecture._cramBusy = true;
    lecture.cramQuestions = [{ q: tr('Preparing questions…', 'Đang chuẩn bị câu hỏi…'), options: [], answer: -1 }];
    return api
      .run(
        (async () => {
          const made = await practiceExam(await api.post('/lectures/' + api.num(lecture.id) + '/cram'));
          lecture.cramQuestions = made.questions.length
            ? made.questions
            : [{ q: tr('No questions could be made from this lecture', 'Không tạo được câu hỏi từ bài giảng này'), options: [], answer: -1 }];
          lecture._cramAttemptId = made.attemptId;
        })()
      )
      .then((v) => {
        if (!lecture._cramAttemptId) lecture.cramQuestions = [{ q: tr('No questions yet', 'Chưa có câu hỏi'), options: [], answer: -1 }];
        return v;
      })
      .finally(() => (lecture._cramBusy = false));
  };

  /** One cram answer, graded now (practice mode): right / wrong and the correct answer. */
  api.cramCheck = function (lecture, cs, idx, optIdx, cert) {
    const q = (lecture.cramQuestions || [])[idx];
    if (!q || !q._qid || !lecture._cramAttemptId || cs.revealed[idx]) return Promise.resolve(null);
    if (optIdx !== null && optIdx !== undefined) cs.answers[idx] = optIdx;
    const skip = cert === 'idk' || typeof cs.answers[idx] !== 'number';
    return api.run(
      (async () => {
        const fb = await api.post('/attempts/' + lecture._cramAttemptId + '/check', {
          question_id: q._qid,
          answer: skip ? '' : q._values[cs.answers[idx]] || '',
          certainty: LQ_CERT[skip ? 'idk' : cert || 'sure'],
        });
        revealFrom(q, fb.question);
        cs.revealed[idx] = true;
        await api.reloadStars();
      })()
    );
  };

  /** The last cram question: close the attempt so the result is kept. */
  api.cramFinish = function (lecture) {
    if (!lecture._cramAttemptId) return Promise.resolve(null);
    const id = lecture._cramAttemptId;
    return api.run(api.post('/attempts/' + id + '/submit'), () => Promise.all([api.reloadProgress(), api.reloadQuizRecords()]));
  };

  // The quiz game in the Lecture tab ("Luyện liên tục", A14, v2.21): AI-authored MC/TF only.
  // Starts only when the student explicitly clicks Start / Refresh (never auto-calls AI on tab open).
  const lqCache = Object.create(null);
  const lq = {
    key: null,
    sessionId: null,
    total: 1,
    items: [],
    started: false,
    loading: false,
    loadingKind: 'ai',
    error: '',
    errorKind: '',
    finished: false,
    busy: false,
    shownAt: 0,
    pendingRefresh: false,
  };

  function lqSaveToCache(mq) {
    if (!lq.key || !lq.started || !lq.items.length || lq.error) return;
    lqCache[lq.key] = {
      lq: {
        key: lq.key,
        sessionId: lq.sessionId,
        total: lq.total,
        items: lq.items.slice(),
        started: lq.started,
        finished: lq.finished,
        shownAt: lq.shownAt,
      },
      mq: mq ? {
        idx: mq.idx,
        selectedOpt: mq.selectedOpt,
        selectedTf: Array.isArray(mq.selectedTf) ? mq.selectedTf.slice() : [],
        certainty: mq.certainty,
        revealed: mq.revealed,
        showSource: mq.showSource,
        combo: mq.combo,
        stars: mq.stars,
        answered: Array.isArray(mq.answered) ? mq.answered.slice() : [],
        finished: mq.finished,
      } : null,
    };
  }

  function lqRestoreFromCache(key, mq) {
    const snap = lqCache[key];
    if (!snap || !snap.lq || !snap.lq.started || !snap.lq.items.length) return false;
    Object.assign(lq, {
      key: snap.lq.key,
      sessionId: snap.lq.sessionId,
      total: snap.lq.total,
      items: snap.lq.items.slice(),
      started: true,
      loading: false,
      loadingKind: 'cache',
      error: '',
      errorKind: '',
      finished: snap.lq.finished,
      busy: false,
      shownAt: snap.lq.shownAt || Date.now(),
      pendingRefresh: false,
    });
    if (mq && snap.mq) {
      Object.assign(mq, {
        idx: snap.mq.idx,
        selectedOpt: snap.mq.selectedOpt,
        selectedTf: Array.isArray(snap.mq.selectedTf) ? snap.mq.selectedTf.slice() : [],
        certainty: snap.mq.certainty,
        revealed: snap.mq.revealed,
        showSource: snap.mq.showSource,
        combo: snap.mq.combo,
        stars: snap.mq.stars,
        answered: Array.isArray(snap.mq.answered) ? snap.mq.answered.slice() : [],
        finished: snap.mq.finished,
      });
    }
    return true;
  }

  function lqWait(text) {
    return { q: text || tr('Preparing questions…', 'Đang chuẩn bị câu hỏi…'), options: [], answer: -1, source: '', num: 1 };
  }

  function lqItem(q) {
    const it = quizItem(q);
    return {
      q: it.prompt,
      options: it.options,
      multiTf: it.multiTf,
      statements: it.statements,
      answer: -1,
      correctParts: it.correctParts,
      source: [it.bookName, it.assetTitle].filter(Boolean).join(' · '),
      explanation: '',
      courseId: it.courseId,
      bookId: it.bookId,
      num: q.number,
      _qid: q.id,
      _values: it._values,
    };
  }

  function lqPool(pool, lecture, unit, lesson) {
    const lecId = lecture && api.isReal(lecture.id) ? api.num(lecture.id) : null;
    if (pool === 'unit' && unit && api.isReal(unit.id)) {
      return { mode: 'all_books', book_id: null, lecture_id: lecId, unit_id: api.num(unit.id), lesson_id: null };
    }
    if (lesson && api.isReal(lesson.id)) {
      return { mode: 'all_books', book_id: null, lecture_id: lecId, unit_id: null, lesson_id: api.num(lesson.id) };
    }
    if (unit && api.isReal(unit.id)) {
      return { mode: 'all_books', book_id: null, lecture_id: lecId, unit_id: api.num(unit.id), lesson_id: null };
    }
    return { mode: 'all_books', book_id: null, lecture_id: lecId, unit_id: null, lesson_id: null };
  }

  api.mqStatus = function () {
    return {
      started: !!lq.started,
      loading: lq.loading,
      loadingKind: lq.loadingKind || 'ai',
      error: lq.error,
      errorKind: lq.errorKind,
    };
  };

  function lqFill(mq, view) {
    lq.sessionId = view.session.id;
    lq.finished = view.session.status === 'finished';
    const q = view.question;
    if (!q) {
      if (!lq.items.length) lq.error = tr('No questions right now', 'Chưa có câu hỏi lúc này');
      return;
    }
    lq.total = q.total;
    while (lq.items.length < q.total) lq.items.push(lqWait());
    lq.items.length = q.total;
    lq.items[q.number - 1] = lqItem(q);
    lq.shownAt = Date.now();
    mq.idx = q.number - 1;
    mq.selectedOpt = null;
    mq.selectedTf = [];
    mq.certainty = 'sure';
    mq.revealed = false;
    mq.showSource = false;
  }

  /** Explicitly start (or refresh) a Quiz Game session on user click. */
  api.mqStart = function (mq, lecture, refresh, unit, lesson, reuseCached, loadingKind) {
    if (lq.loading) return Promise.resolve(null);
    const pool = lqPool(mq.pool, lecture, unit, lesson);
    const key = pool.mode + ':' + pool.book_id + ':' + pool.lecture_id + ':' + pool.unit_id + ':' + pool.lesson_id;
    const prevId = lq.key === key ? lq.sessionId : null;
    if (prevId) {
      api.post('/quiz/sessions/' + prevId + '/leave').catch(() => null);
    }
    delete lqCache[key];
    Object.assign(lq, {
      key,
      sessionId: null,
      total: 1,
      items: [],
      started: true,
      loading: true,
      loadingKind: loadingKind || (reuseCached ? 'cache' : 'ai'),
      error: '',
      errorKind: '',
      finished: false,
      pendingRefresh: false,
    });
    if (!reuseCached && SM() && SM().state && SM().state.noAiMode) {
      lq.loading = false;
      lq.errorKind = 'disabled';
      lq.error = tr(
        'AI is turned off. Please enable AI in Settings to generate Quiz Game questions.',
        'AI đang tắt. Hãy bật AI trong Cài đặt để tạo câu hỏi Đố vui.'
      );
      rerender();
      return Promise.resolve(null);
    }
    rerender();
    return api
      .post('/quiz', {
        mode: pool.mode,
        book_id: pool.book_id,
        lecture_id: pool.lecture_id,
        unit_id: pool.unit_id,
        lesson_id: pool.lesson_id,
        timer: false,
        refresh: !!refresh,
        reuse_cached: !!reuseCached,
      })
      .then((view) => {
        if (lq.key !== key) return null;
        lqFill(mq, view);
        lqSaveToCache(mq);
        return view;
      })
      .catch((err) => {
        if (lq.key !== key) return null;
        if (err && err.code === 'AI_UNAVAILABLE') {
          const disabled = err.details && err.details.reason === 'disabled';
          lq.errorKind = disabled ? 'disabled' : 'error';
          lq.error = disabled
            ? tr(
                'AI is turned off. Please enable AI in Settings to generate Quiz Game questions.',
                'AI đang tắt. Hãy bật AI trong Cài đặt để tạo câu hỏi Đố vui.'
              )
            : tr(
                'AI timed out or is temporarily busy while creating quiz questions. Click Retry.',
                'AI phản hồi chậm hoặc đang bận khi tạo câu hỏi. Hãy bấm Thử lại.'
              );
        } else {
          lq.errorKind = 'error';
          lq.error = (err && err.message) || tr('Could not load questions', 'Không tải được câu hỏi');
        }
        return null;
      })
      .finally(() => {
        if (lq.key !== key) return;
        lq.loading = false;
        rerender();
      });
  };

  /** Check cached Quiz Game readiness (zero AI calls): auto-load if ready, poll if generating in background, else wait for click. */
  api.mqBank = function (mq, lecture, unit, lesson) {
    const pool = lqPool(mq.pool, lecture, unit, lesson);
    const key = pool.mode + ':' + pool.book_id + ':' + pool.lecture_id + ':' + pool.unit_id + ':' + pool.lesson_id;
    if (lq.key !== key) {
      lqSaveToCache(mq);
      if (lqRestoreFromCache(key, mq)) {
        return lq.items;
      }
      Object.assign(lq, {
        key,
        sessionId: null,
        total: 1,
        items: [],
        started: false,
        loading: false,
        loadingKind: 'cache',
        error: '',
        errorKind: '',
        finished: false,
        pendingRefresh: false,
      });
      const qs = new URLSearchParams({ mode: pool.mode });
      if (pool.book_id != null) qs.set('book_id', String(pool.book_id));
      if (pool.lecture_id != null) qs.set('lecture_id', String(pool.lecture_id));
      if (pool.unit_id != null) qs.set('unit_id', String(pool.unit_id));
      if (pool.lesson_id != null) qs.set('lesson_id', String(pool.lesson_id));
      const checkReady = function (attempt) {
        api
          .get('/quiz/ready?' + qs.toString())
          .then((st) => {
            if (lq.key !== key || lq.started) return;
            if (st && st.ready) {
              api.mqStart(mq, lecture, false, unit, lesson, false, 'cache');
              return;
            }
            if (st && st.generating && attempt < 20) {
              if (!lq.loading) {
                lq.loading = true;
                rerender();
              }
              setTimeout(() => checkReady(attempt + 1), 2000);
              return;
            }
            if (lq.loading) {
              lq.loading = false;
              rerender();
            }
          })
          .catch(() => {
            if (lq.key !== key) return;
            if (lq.loading) {
              lq.loading = false;
              rerender();
            }
          });
      };
      checkReady(0);
    }
    if (!lq.items.length) return [lqWait(lq.error || null)];
    return lq.items;
  };

  /** "Check" or "Skip": the server grades the answer and gives the stars. */
  api.mqCheck = function (mq, cert) {
    const item = lq.items[mq.idx];
    if (!item || !item._qid || !lq.sessionId || mq.revealed || lq.busy) return Promise.resolve(null);
    const skip = cert === 'idk';
    const before = SM().state.starsToday || 0;
    lq.busy = true;
    return api
      .run(
        (async () => {
          let answerStr = '';
          if (!skip) {
            if (item.multiTf) {
              const picked = Array.isArray(mq.selectedTf) ? mq.selectedTf : [];
              const norm = (item.statements || []).map((_, i) => (picked[i] === 'true' || picked[i] === 'false' ? picked[i] : ''));
              answerStr = norm.some(Boolean) ? norm.join('|') : '';
            } else if (mq.selectedOpt !== null) {
              answerStr = item._values[mq.selectedOpt] || '';
            }
          }
          const fb = await api.post('/quiz/sessions/' + lq.sessionId + '/answer', {
            question_id: item._qid,
            answer: answerStr,
            certainty: LQ_CERT[cert] || null,
            time_ms: Math.max(0, Date.now() - lq.shownAt),
          });
          if (item.multiTf) {
            item.correctParts = String(fb.correct_answer || '').toLowerCase().split('|').map((s) => s.trim());
          } else {
            item.answer = (item._values || []).findIndex((v) => String(v).toLowerCase() === String(fb.correct_answer).toLowerCase());
          }
          item.explanation = fb.explanation || '';
          const right = !skip && fb.correct;
          mq.certainty = cert;
          mq.revealed = true;
          mq.combo = right ? mq.combo + 1 : 0;
          mq.answered.push({ courseId: item.courseId, correct: right });
          lq.finished = fb.finished;
          await api.reloadStars();
          mq.stars += Math.max(0, (SM().state.starsToday || 0) - before);
        })()
      )
      .finally(() => (lq.busy = false));
  };

  /** "Next": the next question of this session, or the end card. */
  api.mqNext = function (mq) {
    if (lq.finished || mq.idx + 1 >= lq.total) {
      mq.finished = true;
      return Promise.resolve(null);
    }
    return api.run(api.get('/quiz/sessions/' + lq.sessionId).then((view) => lqFill(mq, view)));
  };

  function lqLeave() {
    const id = lq.sessionId;
    lq.key = null;
    lq.sessionId = null;
    lq.items = [];
    lq.started = false;
    lq.loading = false;
    lq.error = '';
    lq.errorKind = '';
    lq.finished = false;
    if (!id) return Promise.resolve(null);
    return api.post('/quiz/sessions/' + id + '/leave');
  }

  /** "Save": leave the session; the server keeps the record under its Course (S7). */
  api.mqSave = function (mq) {
    return api.run(
      (async () => {
        const sum = await lqLeave();
        await Promise.all([api.reloadQuizRecords(), api.reloadProgress(), api.reloadCourses(), api.reloadStars()]);
        const answered = sum ? sum.session.answered : 0;
        const right = sum ? Math.round(sum.session.correct) : 0;
        toast(tr('Saved Quiz progress (', 'Đã lưu kết quả Đố vui (') + right + '/' + Math.max(1, answered) + ')', false);
        Object.assign(mq, { idx: 0, selectedOpt: null, certainty: 'sure', revealed: false, combo: 0, stars: 0, answered: [], finished: false });
      })()
    );
  };

  /** "Reset", "Play again" or another pool: leave this session; the next draw starts a new one. */
  api.mqReset = function (refresh) {
    lq.pendingRefresh = !!refresh;
    lqLeave().catch(() => null);
  };

  /** "Study today" on a rest day: the server pulls tomorrow's sessions in (R7). */
  api.studyToday = () =>
    api.run(api.post('/plans/study-today', {}), () => api.refresh(api.reloadMissions, api.reloadProgress));

  api.reloadStars = async function () {
    const st = SM().state;
    const before = st.starsToday;
    const stars = await ok(api.get('/progress/stars'), null);
    if (!stars) return;
    st.starsToday = Math.round(stars.today.stars);
    st.streakDays = stars.streak;
    st.starProgress = stars;
    if (api.live && before != null && st.starsToday > before) {
      toast('+' + (st.starsToday - before) + ' ★', true);
    }
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
  };

  api.reloadProgress = async function () {
    const st = SM().state;
    const [daily, weekly, topics] = await Promise.all([
      ok(api.get('/progress/daily'), null),
      ok(api.get('/progress/weekly'), null),
      ok(api.get('/progress/mastery'), []),
    ]);
    if (daily) {
      st.hoursToday = Math.round((daily.minutes / 60) * 10) / 10;
      st.daily = daily;
    }
    const topicAcc = await ok(api.get('/progress/topics'), []);
    st.topicAccuracy = topicAcc;
    if (weekly) {
      st.weeklyHoursDone = Math.round((weekly.minutes / 60) * 10) / 10;
      const planned = (st.allMissions || []).reduce((sum, m) => sum + m.durationMin, 0) / 60;
      const target = Number((api.user && api.user.weekly_target_hours) || 0);
      st.weeklyHoursPlanned = Math.round(Math.max(st.weeklyHoursDone, target || planned) * 10) / 10;
      st.weekly = weekly;
    }
    const books = st.books || [];
    st.weakTopics = topics.filter((t) => t.weak).map((t) => mapTopic(t, books));
    st.strongTopics = topics.filter((t) => t.strong).map((t) => mapTopic(t, books));
  };

  /** The Progress page's numbers from the server (A04, A15, A22); v9's layout stays. */
  api.progressData = function (base) {
    const st = SM().state;
    const daily = st.daily || {};
    const weekly = st.weekly || {};
    const sp = st.starProgress || { days: [] };
    const books = st.books || [];
    const out = Object.assign({}, base, { _live: true });
    out.starEvents = [
      {
        source: tr('Today', 'Hôm nay'),
        detail:
          (daily.questions || 0) + tr(' questions · ', ' câu hỏi · ') +
          (daily.assets_made || 0) + tr(' assets · ', ' tài liệu · ') +
          (daily.tests_done || 0) + tr(' tests', ' bài thi'),
        time: tr('So far', 'Đến giờ'),
        stars: st.starsToday || 0,
      },
    ];
    out.doneLeftList = (daily.done || []).concat(daily.left || []).map((x, i) => ({
      id: x.kind + '-' + (x.id || i),
      title: x.title,
      done: !!x.done,
      tag: x.kind === 'mission' ? tr('Mission', 'Nhiệm vụ') : tr('Task', 'Bài tập'),
    }));
    out.weakTopics = (st.weakTopics || []).map((w) => ({
      id: w.id,
      name: w.topic,
      course: ((st.courses || []).find((c) => c.id === w.courseId) || {}).code || '',
      mastery: w.mastery,
      severity: w.mastery < 42 ? 'critical' : 'focus',
      answers: w.answersCount,
      bookId: w.bookId,
    }));
    out.strongTopics = (st.strongTopics || []).map((s) => ({
      id: s.id,
      name: s.topic,
      course: ((st.courses || []).find((c) => c.id === s.courseId) || {}).code || '',
      mastery: s.mastery,
      answers: s.answersCount,
    }));
    out.flaggedBooks = (weekly.flagged_book_ids || [])
      .map((id) => books.find((b) => b.id === sid(id)))
      .filter(Boolean)
      .map((b) => ({ id: b.id, title: b.title, stars: b.starsTotal || 0, late: b.status === 'late' }));
    out.courseGains = (st.courses || [])
      .filter((c) => c.id !== 'c_unsorted' && !c.archived)
      .slice(0, 4)
      .map((c) => ({ code: c.code, name: c.name, before: c.readiness || 0, after: c.readiness || 0 }));
    const acc = st.topicAccuracy || [];
    const total = acc.reduce((s, t) => s + t.total, 0);
    out.questionsToday = daily.questions || 0;
    out.accuracyPct = total ? Math.round((acc.reduce((s, t) => s + t.correct, 0) / total) * 100) : 0;
    out.assetsToday = daily.assets_made || 0;
    const todayIso = localDay(new Date());
    out.weekDays = (sp.days || []).map((d) => ({
      stars: Math.round(d.stars),
      rest: d.rest_day,
      today: d.on_date === todayIso,
      hit: d.label !== 'low',
    }));
    out.planKeptPct = weekly.keep_rate == null ? 0 : Math.round(weekly.keep_rate * 100);
    out.restDays = (sp.days || []).filter((d) => d.rest_day).length;
    const LABEL = { low: tr('Not Focused', 'Chưa tập trung'), normal: tr('Normal', 'Bình thường'), good: tr('Good', 'Tốt'), excellent: tr('Excellent', 'Xuất sắc') };
    out.weekLabel = tr('Milestone: ', 'Mốc: ') + (LABEL[sp.week_label] || LABEL.low);
    return out;
  };

  // --- Butler (A20, ADR 0020): the server answers, plans and runs; v9 shows it ---------------

  function butlerMsg(chat, m) {
    const now = new Date();
    const hhmm24 = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
    chat.messages.push(Object.assign({ id: 'm_' + Date.now() + Math.random().toString(36).slice(2, 6), role: 'butler', time: hhmm24, rating: null }, m));
  }

  function cites(response) {
    const books = SM().state.books || [];
    const seen = new Set();
    return ((response && response.sources) || [])
      .map((s) => {
        const book = books.find((b) => b.id === sid(s.book_id));
        const asset = book ? (book.assets || []).find((a) => a.id === sid(s.asset_id)) : null;
        return { bookId: book ? book.id : null, bookTitle: book ? book.title : s.file_name || '', assetTitle: asset ? asset.title : s.page ? 'p. ' + s.page : '' };
      })
      .filter((c) => {
        const k = c.bookId + c.assetTitle;
        if (seen.has(k)) return false;
        seen.add(k);
        return c.bookTitle;
      });
  }

  /** One Butler turn. `refresh` redraws the chat panes. */
  const BUTLER_MAX_CHARS = 4000; // the server's limit on one message
  api.butler = async function (chat, text, page, refresh) {
    const redraw = () => (refresh ? refresh() : rerender());
    if (String(text || '').length > BUTLER_MAX_CHARS) {
      butlerMsg(chat, { text: tr('That message is too long (' + text.length + ' characters, at most ' + BUTLER_MAX_CHARS + '). Send it in parts, or add it to a Book as a file.', 'Tin nhắn quá dài (' + text.length + ' ký tự, tối đa ' + BUTLER_MAX_CHARS + '). Hãy gửi từng phần, hoặc đưa nó vào Sổ dưới dạng tệp.') });
      redraw();
      return;
    }
    const typingId = 'bt_typing_' + Date.now();
    chat.messages = chat.messages || [];
    chat.messages.push({ id: typingId, role: 'butler', kind: 'typing', time: '', text: '' });
    redraw();
    let reply;
    try {
      reply = await api.post('/butler', { text, conversation_id: chat._convId || null, page: page || null });
    } catch (err) {
      chat.messages = chat.messages.filter((m) => m.id !== typingId);
      butlerMsg(chat, { text: tr('The message was not sent: ', 'Chưa gửi được tin nhắn: ') + ((err && err.message) || '') });
      redraw();
      return;
    }
    chat.messages = chat.messages.filter((m) => m.id !== typingId);
    if (reply.conversation_id) chat._convId = reply.conversation_id;
    await showReply(chat, reply, refresh);
  };

  async function showReply(chat, reply, refresh) {
    if (reply.kind === 'plan') {
      const plan = {
        id: reply.plan_id,
        sourceText: reply.text,
        noAiRule: !!SM().state.noAiMode,
        steps: (reply.actions || []).map((a) => ({ type: a.action, label: (a.result && a.result.label) || a.args.label || a.action })),
      };
      chat.pendingPlan = plan;
      butlerMsg(chat, { kind: 'plan', plan, text: reply.text });
    } else if (reply.kind === 'running') {
      chat.pendingPlan = null;
      butlerMsg(chat, { text: reply.text });
      refresh();
      let step = reply;
      for (let i = 0; i < 20 && step.kind === 'running'; i++) {
        step = await api.post('/butler/plans/' + reply.plan_id + '/step');
      }
      butlerMsg(chat, { text: step.text });
      await api.reloadAll();
      await api.reloadButlerActions();
      rerender();
    } else if (reply.kind === 'answer') {
      chat.pendingPlan = null;
      const c = cites(reply.response);
      const qrs = (reply.response && Array.isArray(reply.response.quick_replies)) ? reply.response.quick_replies : [];
      const isStudy = c.length > 0 || (reply.response && reply.response.route === 'retrieval');
      butlerMsg(chat, {
        kind: isStudy ? 'study' : undefined,
        fromBooks: c.length > 0,
        text: reply.text,
        citations: c,
        quickReplies: qrs,
        learnNudge: false,
      });
    } else {
      if (reply.kind === 'cancelled') chat.pendingPlan = null;
      butlerMsg(chat, { kind: reply.kind === 'off' ? 'forbidden' : undefined, text: reply.text });
    }
    refresh();
  }

  api.reloadNotifications = async function () {
    const list = await ok(api.get('/notifications'), []);
    const delSet = readIdSet(NTF_DEL_KEY);
    const unreadSet = readIdSet(NTF_UNREAD_KEY);
    const mapped = list
      .map(mapNotification)
      .filter((n) => !delSet.has(n.id))
      .map((n) => {
        if (unreadSet.has(n.id)) {
          n.read = false;
          n.unread = true;
        }
        return n;
      });
    SM().state.notifications = mapped;
    api._unread = new Set(mapped.filter((n) => n.unread).map((n) => n.id));
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    if (window.SM_MODULES && window.SM_MODULES.butler_settings && window.SM_MODULES.butler_settings.updateGlobals) {
      window.SM_MODULES.butler_settings.updateGlobals(SM());
    }
  };

  /** Mark one notification as read (POST /notifications/{id}/read). */
  api.markNotificationRead = function (id) {
    const sidVal = sid(id);
    const st = SM().state;
    const n = (st.notifications || []).find((x) => x.id === sidVal);
    if (n) {
      n.read = true;
      n.unread = false;
    }
    const unreadSet = readIdSet(NTF_UNREAD_KEY);
    if (unreadSet.delete(sidVal)) writeIdSet(NTF_UNREAD_KEY, unreadSet);
    if (api._unread) api._unread.delete(sidVal);
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    if (api.live && api.isReal(sidVal)) {
      return api.post('/notifications/' + sidVal + '/read').catch(() => null);
    }
    return Promise.resolve(null);
  };

  /** Mark every notification as read (POST /notifications/read-all). */
  api.markAllNotificationsRead = function () {
    const st = SM().state;
    (st.notifications || []).forEach((n) => {
      n.read = true;
      n.unread = false;
    });
    writeIdSet(NTF_UNREAD_KEY, new Set());
    if (api._unread) api._unread.clear();
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    if (api.live) {
      return api.post('/notifications/read-all').catch(() => null);
    }
    return Promise.resolve(null);
  };

  /** Mark one notification as unread. Uses POST /notifications/{id}/unread when backend adds it,
   *  and falls back cleanly to localStorage override on 404/405 without error toasts. */
  api.markNotificationUnread = function (id) {
    const sidVal = sid(id);
    const st = SM().state;
    const n = (st.notifications || []).find((x) => x.id === sidVal);
    if (n) {
      n.read = false;
      n.unread = true;
    }
    if (!api._unread) api._unread = new Set();
    api._unread.add(sidVal);
    const unreadSet = readIdSet(NTF_UNREAD_KEY);
    unreadSet.add(sidVal);
    writeIdSet(NTF_UNREAD_KEY, unreadSet);
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    if (api.live && api.isReal(sidVal)) {
      return api
        .post('/notifications/' + sidVal + '/unread')
        .then(() => {
          const s = readIdSet(NTF_UNREAD_KEY);
          if (s.delete(sidVal)) writeIdSet(NTF_UNREAD_KEY, s);
        })
        .catch((err) => {
          if (err && (err.status === 404 || err.status === 405)) return null;
          return null;
        });
    }
    return Promise.resolve(null);
  };

  /** Delete one notification. Uses DELETE /notifications/{id} when backend adds it,
   *  and falls back cleanly to localStorage hide-list on 404/405 without error toasts. */
  api.deleteNotification = function (id) {
    const sidVal = sid(id);
    const st = SM().state;
    st.notifications = (st.notifications || []).filter((x) => x.id !== sidVal);
    if (api._unread) api._unread.delete(sidVal);
    const unreadSet = readIdSet(NTF_UNREAD_KEY);
    if (unreadSet.delete(sidVal)) writeIdSet(NTF_UNREAD_KEY, unreadSet);
    const delSet = readIdSet(NTF_DEL_KEY);
    delSet.add(sidVal);
    writeIdSet(NTF_DEL_KEY, delSet);
    if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    if (api.live && api.isReal(sidVal)) {
      return api
        .del('/notifications/' + sidVal)
        .then(() => {
          const s = readIdSet(NTF_DEL_KEY);
          if (s.delete(sidVal)) writeIdSet(NTF_DEL_KEY, s);
        })
        .catch((err) => {
          if (err && (err.status === 404 || err.status === 405)) return null;
          return null;
        });
    }
    return Promise.resolve(null);
  };

  /** Persist notification preferences to PATCH /settings/notification-preferences (SET-04). */
  api.updateNotificationPrefs = function (prefs) {
    if (!api.live || !prefs) return Promise.resolve(null);
    return api
      .patch('/settings/notification-preferences', {
        deadline_alert: !!prefs.deadlineWarnings,
        session_reminder: !!prefs.autoReplan,
      })
      .catch(() => null);
  };

  api.reloadQuizRecords = async function () {
    const list = await ok(api.get('/quiz/records'), []);
    const courses = SM().state.courses || [];
    SM().state.quizRecords = list.map((r) => {
      const course = courses.find((c) => c.id === courseSid(r.course_id));
      return {
        id: 'qr' + r.session_id,
        sessionId: r.session_id,
        courseId: courseSid(r.course_id),
        bookTitle: course ? course.name : tr('Quiz game', 'Quiz game'),
        score: Math.round(r.score),
        count: r.answered,
        date: day(r.finished_at),
        stars: 0,
      };
    });
  };

  api.getQuizRecordDetail = async function (sessionId, courseId) {
    const sidNum = api.num(sessionId);
    if (!sidNum) return null;
    const cidNum = api.num(courseId);
    const qs = cidNum ? ('?course_id=' + cidNum) : '';
    return ok(api.get('/quiz/records/' + sidNum + qs), null);
  };

  /** Everything the pages show. */
  api.reloadAll = async function () {
    await api.reloadCourses();
    await api.reloadBooks();
    await api.reloadMissions();
    await Promise.all([
      api.reloadPrefs(),
      api.reloadLectures(),
      api.reloadStars(),
      api.reloadProgress(),
      api.reloadExams(),
      api.reloadNotifications(),
      api.reloadQuizRecords(),
    ]);
  };

  /** Planner settings (SET-02): the Schedule drawer and the rest days read them (R6). */
  api.prefs = null;
  const hm = (t) => (t ? String(t).slice(0, 5) : null);
  api.reloadPrefs = async function () {
    const p = await ok(api.get('/settings/study-preferences'), null);
    if (!p) return;
    api.prefs = p;
    const mod = window.SM_MODULES && window.SM_MODULES.schedule;
    if (mod && mod.ui) {
      const s = mod.ui.settings;
      if (p.preferred_start) s.windowStart = hm(p.preferred_start);
      if (p.preferred_end) s.windowEnd = hm(p.preferred_end);
      s.maxHoursPerDay = p.max_hours_per_day;
      s.sessionLengthMin = p.session_minutes;
      s.breakLengthMin = p.break_minutes;
      s.classBufferHours = p.class_buffer_hours;
      s.spareRoomPct = Math.round((p.spare_share || 0) * 100);
      s.restWeekdays = (p.rest_weekdays || []).slice();
      s.restDates = (p.rest_dates || []).slice();
      // B11: the calendar draws the student's real rest hours, the ones the planner keeps free
      s.restIntervals = (p.daily_rest_intervals || []).map((r) => ({ start: hm(r.start), end: hm(r.end) }));
    }
    const today = localDay(new Date());
    const wd = (new Date().getDay() + 6) % 7;
    SM().state.isRestDay =
      !(p.study_dates || []).includes(today) && ((p.rest_weekdays || []).includes(wd) || (p.rest_dates || []).includes(today));
  };
  const SETTING_FIELD = {
    windowStart: (v) => ({ preferred_start: v }),
    windowEnd: (v) => ({ preferred_end: v }),
    maxHoursPerDay: (v) => ({ max_hours_per_day: Number(v) }),
    sessionLengthMin: (v) => ({ session_minutes: Number(v) }),
    breakLengthMin: (v) => ({ break_minutes: Math.min(30, Number(v)) }),
    classBufferHours: (v) => ({ class_buffer_hours: Number(v) }),
    spareRoomPct: (v) => ({ spare_share: Number(v) / 100 }),
  };
  /** One setting from the Schedule drawer; the server fits the plan again (R44). */
  api.saveScheduleSetting = function (key, value) {
    const make = SETTING_FIELD[key];
    if (!make) return Promise.resolve(null);
    return api.save.prefs(make(value), tr('Setting saved. The plan was fitted again.', 'Đã lưu cài đặt. Lịch đã được xếp lại.'));
  };
  /** "+ Create" on the calendar: class or busy slot (weekly multi-day or one-off date), or study session. */
  api.calendarCreate = function (d) {
    if (d.kind === 'session') {
      const body = { task_id: api.num(d.taskId), on_date: d.date, start: d.start, end: d.end, locked: true };
      return api.run(api.post('/sessions', body), async (saved) => {
        await api.refresh(api.reloadMissions);
        if (saved) toast(tr('Added study session to the calendar.', 'Đã thêm giờ học vào lịch.'), false);
      });
    }
    const kind = d.kind === 'busy' ? 'busy' : 'class';
    const courseId = kind === 'class' && d.courseId ? api.num(d.courseId) : null;
    const label = (d.label || '').trim() || null;
    const isOnce = d.repeat === 'once';
    const days = isOnce
      ? [null]
      : (Array.isArray(d.weekdays) && d.weekdays.length ? d.weekdays : [Number(d.weekday) || 0]).slice().sort((a, b) => a - b);
    const payloads = days.map((wd) =>
      isOnce
        ? { kind, on_date: d.date, start: d.start, end: d.end, course_id: courseId, label }
        : { kind, weekday: Number(wd) || 0, start: d.start, end: d.end, course_id: courseId, label }
    );
    const clashes = [];
    payloads.forEach((body) => {
      const clash = (api._slots || []).find((s) => {
        if (s.kind === 'free') return false;
        const sameWhen = body.on_date ? s.on_date === body.on_date : s.weekday === body.weekday;
        return sameWhen && String(s.start).slice(0, 5) < body.end && String(s.end).slice(0, 5) > body.start;
      });
      if (clash) clashes.push(clash);
    });
    return api.run(
      (async () => {
        const created = [];
        for (const body of payloads) {
          created.push(await api.post('/free-slots', body));
        }
        return created;
      })(),
      async (saved) => {
        await api.refresh(api.reloadMissions);
        if (!saved) return;
        if (clashes.length) {
          const clash = clashes[0];
          const what = clash.label || (SM().state.courses.find((c) => c.id === courseSid(clash.course_id)) || {}).code || '';
          const when = String(clash.start).slice(0, 5) + '–' + String(clash.end).slice(0, 5);
          toast(tr(`Added, but it overlaps ${what} ${when}.`, `Đã thêm, nhưng trùng giờ với ${what} ${when}.`).replace(/\s+/g, ' '), false);
        } else {
          toast(
            payloads.length > 1
              ? tr(`Added ${payloads.length} slots to the calendar.`, `Đã thêm ${payloads.length} khung giờ vào lịch.`)
              : tr('Added to the calendar.', 'Đã thêm vào lịch.'),
            false
          );
        }
      }
    );
  };
  /** Edit an existing class or busy slot (PATCH course/label if same time, else replace slot). */
  api.calendarUpdateSlot = function (slotId, d) {
    const old = (api._slots || []).find((s) => s.id === slotId);
    const kind = d.kind === 'busy' ? 'busy' : 'class';
    const courseId = kind === 'class' && d.courseId ? api.num(d.courseId) : null;
    const label = (d.label || '').trim() || null;
    const isOnce = d.repeat === 'once';
    const nextWd = isOnce ? null : Number(Array.isArray(d.weekdays) && d.weekdays.length ? d.weekdays[0] : d.weekday || 0);
    const nextDate = isOnce ? d.date : null;
    const sameTiming =
      old &&
      old.kind === kind &&
      (old.weekday ?? null) === nextWd &&
      (old.on_date || null) === nextDate &&
      String(old.start).slice(0, 5) === d.start &&
      String(old.end).slice(0, 5) === d.end;
    if (sameTiming) {
      return api.run(api.patch('/free-slots/' + slotId, { course_id: courseId, label }), async (saved) => {
        await api.refresh(api.reloadMissions);
        if (saved) toast(tr('Updated calendar slot.', 'Đã cập nhật khung giờ.'), false);
      });
    }
    const days = isOnce
      ? [null]
      : (Array.isArray(d.weekdays) && d.weekdays.length ? d.weekdays : [Number(d.weekday) || 0]).slice().sort((a, b) => a - b);
    const payloads = days.map((wd) =>
      isOnce
        ? { kind, on_date: d.date, start: d.start, end: d.end, course_id: courseId, label }
        : { kind, weekday: Number(wd) || 0, start: d.start, end: d.end, course_id: courseId, label }
    );
    return api.run(
      (async () => {
        for (const body of payloads) {
          await api.post('/free-slots', body);
        }
        await api.del('/free-slots/' + slotId);
        return true;
      })(),
      async (saved) => {
        await api.refresh(api.reloadMissions);
        if (saved) toast(tr('Updated calendar slot.', 'Đã cập nhật khung giờ.'), false);
      }
    );
  };
  /** "Make plan": fill the free time with study sessions (SCH-04). */
  api.makePlan = function () {
    return api.run((async () => {
      const plan = await api.post('/plans/generate', {});
      await api.refresh(api.reloadMissions, api.reloadProgress);
      const n = plan && plan.sessions ? plan.sessions.length : 0;
      const short = SM().state.planShortfalls || [];
      if (n && short.length) {
        const list = short.map((s) => '“' + s.title + '” ' + tr(s.hours + ' h short', 'thiếu ' + s.hours + ' giờ')).join(', ');
        toast(tr('Plan made: ' + n + ' sessions, but not everything fits: ' + list + '.', 'Đã xếp ' + n + ' phiên, nhưng không kịp hết: ' + list + '.'), false);
        return plan;
      }
      toast(n ? tr('Plan made: ' + n + ' study sessions.', 'Đã xếp lịch: ' + n + ' phiên học.') : tr('Nothing to plan yet: add a task with a deadline or a Book to the schedule.', 'Chưa có gì để xếp: hãy thêm bài tập có hạn nộp hoặc đưa một Sổ vào lịch.'), false);
      return plan;
    })());
  };
  api.deleteSlot = (slotId) => api.run(api.del('/free-slots/' + slotId), () => api.refresh(api.reloadMissions));
  api.deleteSession = (sessionId) => api.run(api.del('/sessions/' + sessionId), () => api.refresh(api.reloadMissions, api.reloadProgress));
  api.toggleSessionLock = (sessionId, locked) =>
    api.run(api.patch('/sessions/' + sessionId, { locked: !!locked }), () => api.refresh(api.reloadMissions));

  /** Reload, then draw again. */
  api.refresh = async function (...parts) {
    const fns = parts.length ? parts : [api.reloadAll];
    for (const fn of fns) await fn();
    rerender();
  };

  // --- Saving: Books, Courses, tasks -------------------------------------------------------

  const iso = (d) => (d ? new Date(d + (String(d).length <= 10 ? 'T23:59:00' : '')).toISOString() : null);

  function placeNew(bookId, pos) {
    const book = (SM().state.books || []).find((b) => b.id === sid(bookId));
    if (book && pos) {
      book.deck = pos.deck;
      book.bay = pos.bay;
      book.slot = pos.slot;
      api.persistShelf([book]);
    }
  }

  /** The browser's file picker; resolves to the chosen File, or null when cancelled. */
  function pickFile(accept) {
    return new Promise((resolve) => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = accept || '';
      input.addEventListener('change', () => resolve((input.files && input.files[0]) || null));
      input.addEventListener('cancel', () => resolve(null));
      input.click();
    });
  }

  /** The whiteboard's "picture" tool: pick a picture and add it to the Book as a real asset; the
   * server reads its text (A03) right after the upload. Resolves to true when one was added. */
  api.addPicture = function (book) {
    if (!api.isReal(book.id)) return Promise.resolve(false);
    return pickFile('image/png,image/jpeg,image/webp').then((file) => {
      if (!file) return false;
      return api.run(
        (async () => {
          const body = new FormData();
          body.append('file', file);
          body.append('mode', 'into_book');
          body.append('book_id', api.num(book.id));
          await req('POST', '/books/upload', body);
          await api.loadBook(book.id);
          rerender();
          toast(tr('Reading the text in the picture…', 'Đang đọc chữ trong ảnh…'), false);
          const again = (ms) => setTimeout(() => api.loadBook(book.id).then(rerender).catch(() => null), ms);
          again(5000);
          again(15000);
          return true;
        })()
      );
    });
  };

  /** Whiteboard "File" card tool: upload a study document as one downloadable card (no A13 split). */
  api.addFileCard = function (book, coords) {
    if (!api.isReal(book.id)) return Promise.resolve(false);
    return pickFile('.pdf,.docx,.pptx,.odt,.odp,.xlsx,.csv,.ipynb,.txt,.md').then((file) => {
      if (!file) return false;
      if (!/\.(pdf|docx|pptx|odt|odp|xlsx|csv|ipynb|txt|md)$/i.test(file.name)) {
        toast(tr('Choose a study document (PDF, DOCX, PPTX, ODT, ODP, XLSX, CSV, IPYNB, TXT, MD)', 'Chỉ hỗ trợ tệp tài liệu học (PDF, DOCX, PPTX, ODT, ODP, XLSX, CSV, IPYNB, TXT, MD)'), false);
        return false;
      }
      if (file.size > VIDEO_MAX_MB * 1024 * 1024) {
        toast(tr('File is larger than ' + VIDEO_MAX_MB + ' MB', 'Tệp vượt quá giới hạn ' + VIDEO_MAX_MB + ' MB'), false);
        return false;
      }
      return api.run(
        (async () => {
          const body = new FormData();
          body.append('file', file);
          const created = await req('POST', '/books/' + api.num(book.id) + '/files', body);
          await api.loadBook(book.id);
          const liveBook = (SM().state.books || []).find((b) => b.id === sid(book.id));
          if (liveBook && created && created.id != null && coords && coords.x != null) {
            const added = (liveBook.assets || []).find((a) => a.id === sid(created.id));
            if (added) {
              added.x = Math.max(12, Math.round(coords.x));
              added.y = Math.max(12, Math.round(coords.y));
              api.later('wb-file-pos-' + added.id, () => api.sync(), 150);
            }
          }
          rerender();
          toast(tr('Added downloadable file card', 'Đã thêm thẻ tệp tài liệu'), true);
          return true;
        })()
      );
    });
  };

  const VIDEO_MAX_MB = 20; // the server's upload limit (MAX_FILE_MB)
  /** A video file from the computer (MP4 or WEBM, up to 20 MB) → a video asset that plays from
   * the server. `bookId` null = a new Book. Returns the upload reply, or null. */
  api.uploadVideo = async function (file, bookId, title, courseId) {
    if (!file) return null;
    if (!/\.(mp4|webm)$/i.test(file.name)) {
      toast(tr('Choose an MP4 or WEBM video', 'Hãy chọn video MP4 hoặc WEBM'), false);
      return null;
    }
    if (file.size > VIDEO_MAX_MB * 1024 * 1024) {
      toast(tr('This video is over ' + VIDEO_MAX_MB + ' MB. Upload it to YouTube or Drive and add the link instead.', 'Video lớn hơn ' + VIDEO_MAX_MB + ' MB. Hãy đưa lên YouTube hoặc Drive rồi thêm đường dẫn.'), false);
      return null;
    }
    const body = new FormData();
    body.append('file', file);
    body.append('mode', bookId ? 'into_book' : 'new_book');
    if (bookId) body.append('book_id', api.num(bookId));
    else if (courseId) body.append('course_id', courseId);
    const made = await req('POST', '/books/upload', body);
    const name = (title || '').trim();
    if (name && made.assets && made.assets[0]) await api.patch('/assets/' + made.assets[0].id, { title: name.slice(0, 200) });
    return made;
  };
  /** The whiteboard's video box, "file" side: upload into this Book and show it. */
  api.addVideoFile = function (book, file, title) {
    if (!api.isReal(book.id)) return Promise.resolve(false);
    return api.run(
      (async () => {
        const made = await api.uploadVideo(file, book.id, title);
        if (!made) return false;
        await api.loadBook(book.id);
        rerender();
        return true;
      })()
    );
  };

  /** First visit of an empty account: what to do first, in v9's own dialog style. Shown once per
   * browser session until the student has a Course or a Book. */
  api.welcome = function (force) {
    const st = SM().state;
    const courses = (st.courses || []).filter((c) => c.id !== 'c_unsorted');
    const empty = !courses.length && !(st.books || []).length;
    const key = 'sm.v9.welcome.' + ((st.accountProfile && st.accountProfile.email) || '');
    if (!force && (!empty || sessionStorage.getItem(key))) return;
    sessionStorage.setItem(key, '1');
    document.getElementById('sm-welcome-modal')?.remove();
    const overlay = document.createElement('div');
    overlay.id = 'sm-welcome-modal';
    overlay.className = 'sm-modal-backdrop';
    const step = (n, title, text, btn, act) =>
      '<div class="sm-set-card" style="display:flex;gap:12px;align-items:flex-start;">' +
      '<div class="sm-dash-big-num" style="font-size:22px;min-width:26px;">' + n + '</div>' +
      '<div style="flex:1;"><div class="sm-set-title">' + title + '</div><div style="margin:4px 0 8px;font-size:12.5px;line-height:1.5;color:#6B4226;">' + text + '</div>' +
      (btn ? '<button type="button" class="sm-btn-secondary" data-welcome="' + act + '">' + btn + '</button>' : '') + '</div></div>';
    overlay.innerHTML =
      '<div class="sm-ingest-modal sm-panel-spring" role="dialog" aria-modal="true" aria-labelledby="smWelcomeTitle">' +
      '<div class="sm-ingest-header"><div><h2 class="sm-ingest-title" id="smWelcomeTitle">' + tr('Welcome to <em>StudyMate</em>', 'Chào mừng đến <em>StudyMate</em>') + '</h2>' +
      '<div class="sm-set-sub">' + tr('Three steps and the app plans your studying for you.', 'Làm 3 bước, app sẽ tự lên lịch học cho bạn.') + '</div></div>' +
      '<button type="button" class="sm-dash-icon-btn" data-welcome="close" aria-label="' + tr('Close', 'Đóng') + '">✕</button></div>' +
      '<div class="sm-set-group" style="display:flex;flex-direction:column;gap:10px;">' +
      step(1, tr('Add your courses', 'Thêm môn học'), tr('Name, code, credits and the next exam date of each course you take.', 'Tên môn, mã môn, số tín chỉ và ngày thi tới của từng môn bạn học.'), tr('Add a course', 'Thêm môn học'), 'course') +
      step(2, tr('Add your study material', 'Thêm tài liệu'), tr('Upload notes or slides (PDF, Word, PowerPoint, text). Each file becomes a Book on your shelf, split into parts you can study.', 'Tải lên ghi chú hoặc slide (PDF, Word, PowerPoint, văn bản). Mỗi tệp thành một Sổ trên kệ, chia sẵn thành từng phần để học.'), tr('Add material', 'Thêm tài liệu'), 'ingest') +
      step(3, tr('Study what the app plans', 'Học theo lịch app xếp'), tr('Open Schedule to see today\'s missions. Practise in Exams and Lecture, track yourself in Progress, and ask the Butler (bottom right) anything about your files.', 'Mở Lịch học để xem nhiệm vụ hôm nay. Luyện tập ở Kiểm tra và Bài giảng, xem tiến bộ ở Tiến độ, và hỏi Butler (góc dưới phải) bất cứ điều gì về tài liệu của bạn.'), '', '') +
      '</div></div>';
    const close = () => overlay.remove();
    overlay.addEventListener('click', (e) => {
      const act = e.target.closest('[data-welcome]');
      if (e.target === overlay || (act && act.dataset.welcome === 'close')) return close();
      if (!act) return;
      close();
      if (act.dataset.welcome === 'course') {
        SM().navigate('courses');
        setTimeout(() => document.querySelector('[data-crs-add-first], [data-crs-import-tt]')?.click(), 150);
      } else if (act.dataset.welcome === 'ingest') {
        const dash = window.SM_MODULES && window.SM_MODULES.dashboard;
        if (dash && dash.openIngestModal) dash.openIngestModal(null, null, SM());
      }
    });
    document.addEventListener('keydown', function esc(e) { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', esc); } });
    document.body.appendChild(overlay);
  };

  /** Whiteboard "download source file": the Book's kept upload (LIB-*). */
  api.downloadSource = function (bookId) {
    const book = (SM().state.books || []).find((b) => b.id === sid(bookId));
    if (!book || !book._fileId) {
      toast(tr('This Book was not made from a file', 'Sổ này không tạo từ tệp nào'), false);
      return;
    }
    const a = document.createElement('a');
    a.href = api.fileUrl(book._fileId);
    a.download = book.sourceFile || '';
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  /** Schedule "Import timetable": pick a CSV (weekday, start, end, course, room) and send it to
   * POST /timetable, which makes the class slots and any missing Courses (D18). */
  api.importTimetable = function () {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.csv,text/csv,text/plain';
    input.addEventListener('change', () => {
      const file = input.files && input.files[0];
      if (!file) return;
      api.run(
        (async () => {
          const res = await api.post('/timetable', { rows: [], csv: await file.text() });
          await Promise.all([api.reloadCourses(), api.reloadMissions()]);
          toast(
            tr('Timetable imported: ', 'Đã nhập thời khoá biểu: ') + (res.slots || []).length +
              tr(' class slots, ', ' tiết học, ') + (res.created_courses || []).length + tr(' new Courses', ' môn mới') +
              ((res.skipped || []).length ? tr(', skipped ', ', bỏ qua ') + res.skipped.length : ''),
            false
          );
          rerender();
        })()
      );
    });
    input.click();
  };

  /** A readable name for a video link: "YouTube video aircAruvnKk", else the site and path. */
  function videoName(url) {
    try {
      const u = new URL(url);
      const host = u.hostname.replace(/^www\.|^m\./, '');
      const yt = host === 'youtu.be' ? u.pathname.slice(1) : /youtube\.com$/.test(host) ? u.searchParams.get('v') : null;
      if (yt) return tr('YouTube video ', 'Video YouTube ') + yt;
      const tail = decodeURIComponent(u.pathname.split('/').filter(Boolean).pop() || '').replace(/[-_]+/g, ' ').replace(/\.[a-z0-9]{2,4}$/i, '');
      return tr('Video', 'Video') + ' · ' + host + (tail ? ' · ' + tail : '');
    } catch (e) {
      return tr('Video', 'Video');
    }
  }

  api.videoName = videoName;

  /** The "Add material / Book" dialog (A13 + v2.23 AI 2-step upload). Returns the new Book's title, or null. */
  api.ingest = async function (form, pos, courseId) {
    if (form) form._error = '';
    const course = api.num(courseId);
    let bookId = null;
    let aiUploadNote = '';
    const fk = form.fileKind || 'doc';
    try {
    if (form.tab === 'file' && fk === 'doc') {
      if (!form._file) {
        const msg = tr('Choose a file first', 'Hãy chọn tệp trước');
        if (form) form._error = msg;
        toast(msg, false);
        return null;
      }
      const body = new FormData();
      body.append('file', form._file);
      const mode = { new_book: 'new_book', new_asset: 'into_book', merge_asset: 'merge_asset' }[form.fileMode] || 'new_book';
      body.append('mode', mode);
      if (mode === 'new_book') body.append('ai_build', form.fileUseAi ? 'true' : 'false');
      if (mode !== 'new_book' && form.targetBookId) body.append('book_id', api.num(form.targetBookId));
      if (mode === 'merge_asset' && form.targetAssetId) body.append('asset_id', api.num(form.targetAssetId));
      if (course) body.append('course_id', course);
      const made = await req('POST', '/books/upload', body);
      bookId = made.book.id;
      if (mode === 'new_book') {
        const patch = { schedule: !!form.scheduled };
        if ((form.bookTitle || '').trim()) patch.name = form.bookTitle.trim();
        if (form.deadline) patch.deadline = iso(form.deadline);
        await api.patch('/books/' + bookId, patch);
        if (form.fileUseAi && made.assets && made.assets.length > 0) {
          aiUploadNote = tr(
            'Planned ' + made.assets.length + ' chapter card(s) · AI is writing them one by one in the background (starting with Chapter 1).',
            'Đã chia ' + made.assets.length + ' chương · AI đang viết lần lượt từng chương ở nền (bắt đầu từ Chương 1).'
          );
        } else if (form.fileUseAi && (!made.assets || made.assets.length === 0)) {
          aiUploadNote = tr(
            'File saved with an empty whiteboard (AI is off or busy — you can build it with AI inside the Book).',
            'Đã lưu tài liệu với Bảng trắng trống (AI đang tắt hoặc bận — bạn có thể bấm Tạo bằng AI bên trong Sổ).'
          );
        } else if (!form.fileUseAi) {
          aiUploadNote = tr(
            'File saved with an empty whiteboard. Open the Book whenever you want AI to build chapters.',
            'Đã lưu tài liệu với Bảng trắng trống. Mở Sổ khi bạn muốn dùng AI chia chương.'
          );
        }
      }
    } else if (form.tab === 'file' && fk === 'video' && form.videoSource === 'file') {
      const file = await pickFile('video/mp4,video/webm,.mp4,.webm');
      if (!file) return null;
      const into = form.fileMode !== 'new_book' && form.targetBookId;
      const made = await api.uploadVideo(file, into ? form.targetBookId : null, (form.bookTitle || '').trim(), course);
      if (!made) return null;
      bookId = made.book.id;
      if (!into) {
        const patch = { schedule: !!form.scheduled, deadline: form.deadline ? iso(form.deadline) : null };
        if ((form.bookTitle || '').trim()) patch.name = form.bookTitle.trim().slice(0, 120);
        await api.patch('/books/' + bookId, patch);
      }
    } else if (form.tab === 'file' && fk === 'video' && (form.videoUrl || '').trim()) {
      const url = form.videoUrl.trim();
      if (!/^https?:\/\/[^\s/]+\.[^\s]+$/i.test(url)) {
        toast(tr('Paste a full video link that starts with https://', 'Hãy dán đường dẫn video đầy đủ, bắt đầu bằng https://'), false);
        return null;
      }
      const name = (form.bookTitle || '').trim() || videoName(url);
      if (form.fileMode !== 'new_book' && form.targetBookId) {
        bookId = api.num(form.targetBookId); // one more asset in a Book the student has
      } else {
        const book = await api.post('/books', {
          name: name.slice(0, 120),
          course_id: course,
          schedule: !!form.scheduled,
          deadline: form.deadline ? iso(form.deadline) : null,
        });
        bookId = book.id;
      }
      await api.post('/books/' + bookId + '/assets', { title: name.slice(0, 200), content: { format: 'video', url } });
    } else if (form.tab === 'file' && ['image', 'code', 'excel'].indexOf(fk) >= 0) {
      const accept = { image: 'image/*', code: '.py,.cpp,.c,.h,.hpp,.java,.js,.ts,.cs,.go,.rs,.sql,.txt,.md', excel: '.csv,text/csv' }[fk];
      const file = await pickFile(accept);
      if (!file) return null;
      if (fk === 'excel') {
        const book = await api.post('/books', {
          name: file.name.replace(/\.[^.]+$/, '').slice(0, 120),
          course_id: course,
          schedule: !!form.scheduled,
          deadline: form.deadline ? iso(form.deadline) : null,
        });
        bookId = book.id;
        await api.post('/books/' + bookId + '/assets/import-csv', { title: file.name, text: await file.text() });
      } else {
        const into = fk === 'image' && form.fileMode !== 'new_book' && form.targetBookId;
        const body = new FormData();
        body.append('file', file);
        body.append('mode', into ? 'into_book' : 'new_book');
        if (into) body.append('book_id', api.num(form.targetBookId));
        else if (course) body.append('course_id', course);
        const made = await req('POST', '/books/upload', body);
        bookId = made.book.id;
        const name = (form.specialName || '').trim();
        if (into) {
          // the picture's own name, when the student gave one
          if (name && made.assets && made.assets[0]) await api.patch('/assets/' + made.assets[0].id, { title: name.slice(0, 200) });
        } else {
          const patch = { schedule: !!form.scheduled, deadline: form.deadline ? iso(form.deadline) : null };
          if (name) patch.name = name.slice(0, 120);
          await api.patch('/books/' + bookId, patch);
        }
        if (fk === 'image') {
          // the server reads the picture right after the upload (OCR, else AI): show the text once it is there
          toast(tr('Reading the text in the picture…', 'Đang đọc chữ trong ảnh…'), false);
          const again = (ms) => setTimeout(() => api.loadBook(bookId).then(rerender).catch(() => null), ms);
          again(5000);
          again(15000);
        }
      }
    } else if (form.tab === 'no_file' && !form.useAi) {
      const book = await api.post('/books', {
        name: (form.bookTitle || '').trim() || tr('Untitled Book', 'Sổ mới'),
        course_id: course,
        schedule: !!form.scheduled,
        deadline: form.deadline ? iso(form.deadline) : null,
      });
      bookId = book.id;
    } else if ((form.tab === 'no_file' && form.useAi) || (form.tab === 'ai' && (form.aiTopic || '').trim())) {
      const topic = (form.aiTopic || '').trim() || (form.bookTitle || '').trim();
      if (!topic) {
        toast(tr('Enter a topic for AI first', 'Hãy nhập chủ đề để AI tạo nội dung'), false);
        return null;
      }
      const chapters = Number(form.aiChapters) || 3;
      toast(tr('Writing the course… this can take a minute', 'Đang soạn nội dung… có thể mất một phút'), false);
      // the comma ends the subject, so the web search is "Cấu trúc dữ liệu", not "... gồm 3 chương"
      const reply = await api.post('/butler', {
        text: tr('Write a concise course on ' + topic + ', with ' + chapters + ' chapters', 'Soạn giáo trình ngắn gọn môn ' + topic + ', gồm ' + chapters + ' chương'),
        conversation_id: null,
        page: 'library',
      });
      const card = reply.response && reply.response.action;
      if (!card || card.type !== 'course_save' || !card.payload || !card.payload.markdown) {
        // say why in plain words instead of the chat's general answer
        const checks = (reply.response && reply.response.checks_passed) || [];
        const why =
          reply.kind === 'off'
            ? tr('AI is switched off (Settings, or this server has no AI key).', 'AI đang tắt (trong Cài đặt, hoặc server chưa có key AI).')
            : checks.includes('web_off')
              ? tr('Web search is not set up on this server, so a course cannot be written.', 'Server chưa bật tìm kiếm web nên chưa soạn được giáo trình.')
              : checks.includes('web_limit')
                ? tr('Today\'s web searches are used up. Try again tomorrow.', 'Đã hết lượt tìm web hôm nay. Hãy thử lại ngày mai.')
                : checks.includes('web_failed') || checks.includes('web_none')
                  ? tr('The web search found nothing usable. Try again or change the topic.', 'Tìm trên mạng không ra kết quả dùng được. Hãy thử lại hoặc đổi chủ đề.')
                  : checks.includes('fallback_links')
                    ? tr('The AI could not write the course right now. Try again in a minute.', 'AI chưa viết được giáo trình lúc này. Hãy thử lại sau một phút.')
                    : tr('Could not generate now: ', 'Chưa tạo được nội dung: ') + String(reply.text || '').slice(0, 140);
        toast(why, false);
        return null;
      }
      const title = (form.bookTitle || '').trim() || card.payload.title || topic;
      const made = await api.post('/books/from-course', { title, markdown: card.payload.markdown, course_id: course });
      bookId = made.book.id;
      const patch = { schedule: !!form.scheduled };
      if (form.deadline) patch.deadline = iso(form.deadline);
      await api.patch('/books/' + bookId, patch);
    } else {
      api.notSupported();
      return null;
    }
    await api.reloadCourses(); // a Book sent to "Unsorted" may have just made that Course
    await api.reloadBooks();
    if (form.tab !== 'file' || form.fileMode === 'new_book') placeNew(bookId, pos);
    await api.reloadStars();
    if (bookId) {
      const createdBook = (SM().state.books || []).find((b) => api.num(b.id) === api.num(bookId));
      if (createdBook && (createdBook.assets || []).some(_isAiChapterBusy)) {
        pollBookPending(createdBook.id, 0);
      }
    }
    if (aiUploadNote) toast(aiUploadNote, false);
    const book = (SM().state.books || []).find((b) => b.id === sid(bookId));
    return book ? book.title : null;
    } catch (err) {
      if (err && err.message === 'signed out') return null;
      const msg = (err && err.message) || tr('Could not create Book. Please try again.', 'Không thể tạo Sổ. Vui lòng thử lại.');
      if (form) form._error = msg;
      toast(msg, false);
      return null;
    }
  };

  const timers = {};
  /** Run `fn` once the student stops changing something for a moment (sliders, colour pickers). */
  api.later = function (key, fn, ms = 600) {
    clearTimeout(timers[key]);
    timers[key] = setTimeout(fn, ms);
  };

  api.save = {
    bookDone: (bookId) => api.run(api.post('/books/' + api.num(bookId) + '/done'), () => api.refresh(api.reloadBooks, api.reloadStars)),
    book: (bookId, patch) => api.run(api.patch('/books/' + api.num(bookId), patch), () => api.refresh(api.reloadBooks)),
    trashBook: (bookId) => api.run(api.del('/books/' + api.num(bookId)), () => api.refresh(api.reloadBooks)),
    /** Planner settings; the server fits the plan again on its own (R44). */
    prefs: (patch, done) =>
      api.run(api.patch('/settings/study-preferences', patch), async (saved) => {
        await api.refresh(api.reloadPrefs, api.reloadMissions);
        if (saved && done) toast(done, false);
      }),
    restoreBook: (bookId) => api.run(api.post('/books/' + api.num(bookId) + '/restore'), () => api.refresh(api.reloadBooks)),
    /** The trash button on a Book card: the Book goes to the trash; the toast offers Undo. */
    bookDelete: (bookId, title) =>
      api.run(api.del('/books/' + api.num(bookId)), async (saved) => {
        await api.refresh(api.reloadBooks, api.reloadMissions);
        if (saved) undoToast(tr('Deleted "' + title + '".', 'Đã xóa "' + title + '".'), () => api.save.restoreBook(bookId));
      }),
    /** "Delete" on a course: its Books move to Unsorted, its tasks and classes go (DELETE /courses). */
    courseDelete: (courseId, name) =>
      api.run(api.del('/courses/' + api.num(courseId)), async (saved) => {
        const st = SM().state;
        if (st.activeCourseId === courseId) st.activeCourseId = null;
        await api.refresh(api.reloadCourses, api.reloadBooks, api.reloadMissions);
        if (!st.activeCourseId) st.activeCourseId = ((st.courses || []).find((c) => !c.archived && c.id !== 'c_unsorted') || {}).id || null;
        if (saved) toast(tr('Deleted the course "' + name + '". Its Books are in Unsorted.', 'Đã xóa môn "' + name + '". Các Sổ của môn nằm trong Chưa phân loại.'), true);
        rerender();
      }),
    course: (c) =>
      api.run(
        api.post('/courses', { code: c.code, name: c.name, credits: Math.max(1, Number(c.credits) || 3), color: c.color }),
        () => api.refresh(api.reloadCourses)
      ),
    /** The one-Course form of "Import timetable": the Course, and its next exam as a task. */
    newCourse: async (c) => {
      const made = await api.run(
        api.post('/courses', { code: c.code, name: c.name, credits: Math.min(10, Math.max(1, Number(c.credits) || 3)), color: c.color })
      );
      if (!made) return null;
      if (c.examDate) {
        const when = new Date(c.examDate + 'T07:00'); // the exam day, in the morning: study goes before it
        await api.run(api.post('/tasks', { course_id: made.id, title: tr('Exam ', 'Thi ') + c.code, type: 'exam', deadline: when.toISOString() }));
      }
      await api.refresh(api.reloadCourses, api.reloadMissions);
      return sid(made.id);
    },
    courseUpdate: (courseId, patch) => api.run(api.patch('/courses/' + api.num(courseId), patch), () => api.refresh(api.reloadCourses)),
    task: (t) =>
      api.run(
        api.post('/tasks', {
          course_id: api.num(t.courseId),
          title: t.title,
          type: ['assignment', 'exam', 'lab', 'project', 'reading', 'other'].includes(t.type) ? t.type : 'assignment',
          deadline: iso(t.deadline),
          priority: t.priority === 'high' ? 'high' : 'normal',
          description: t.desc || '',
          book_id: t.linkedBookId ? api.num(t.linkedBookId) : null,
          est_hours: t.estHours ? Math.min(100, Math.max(0.5, Number(t.estHours))) : null,
        }),
        () => api.refresh(api.reloadCourses, api.reloadMissions)
      ),
    taskUpdate: (taskId, patch) =>
      api.run(api.patch('/tasks/' + api.num(taskId), patch), () => api.refresh(api.reloadCourses, api.reloadMissions, api.reloadStars)),
    taskDelete: (taskId) => api.run(api.del('/tasks/' + api.num(taskId)), () => api.refresh(api.reloadCourses, api.reloadMissions)),
  };

  // --- Signing in ---------------------------------------------------------------------------

  function clearDemo() {
    const st = SM().state;
    Object.assign(st, {
      books: [],
      trashedBooks: [],
      courses: [],
      tasks: [],
      missions: [],
      lectures: [],
      quizRecords: [],
      weakTopics: [],
      strongTopics: [],
      notifications: [],
      starsToday: 0,
      streakDays: 0,
      hoursToday: 0,
      weeklyHoursDone: 0,
      weeklyHoursPlanned: 0,
      activeBookId: null,
      activeCourseId: null,
      manualWingCount: 1,
      butlerChats: [
        { id: 'chat_main', title: 'New Chat', pinned: false, updatedAt: '', attachments: [], pendingPlan: null, messages: [] },
      ],
      activeChatId: 'chat_main',
      butlerActions: [],
    });
  }

  function applyUser(user) {
    api.user = user;
    const st = SM().state;
    st.lang = user.language === 'en' ? 'en' : 'vi';
    st.noAiMode = user.ai_enabled === false;
    st.user = { name: user.name, email: user.email };
    st.accountProfile = {
      name: user.name,
      email: user.email,
      program: user.study_goal || '',
      year: user.school_year ? tr('Year ', 'Năm ') + user.school_year : '',
      weeklyTargetHours: user.weekly_target_hours || 0,
      studyStyle: user.learner_level || '',
    };
    st.aiConfig = {
      provider: 'StudyMate',
      model: '',
      customKey: '',
      customKeySaved: false,
      customKeyHint: '',
      usageLog: [],
    };
    prefSnap = JSON.stringify([st.lang, st.noAiMode]);
  }
  let prefSnap = null;

  function readResetToken() {
    const search = new URLSearchParams(location.search);
    if (location.pathname.replace(/\/+$/, '') === '/reset-password' && search.get('token')) {
      return (search.get('token') || '').trim();
    }
    const h = location.hash || '';
    const m = h.match(/^#\/?reset-password\?(.+)$/);
    if (m) {
      return (new URLSearchParams(m[1]).get('token') || '').trim();
    }
    return '';
  }

  let signInEl = null;
  function showSignIn(initialMode, initialResetToken) {
    if (signInEl) return;
    // B01: before sign-in the app does not know the student's language yet; unless the
    // last session on this browser was in Vietnamese, English is shown.
    const lastLang = localStorage.getItem('sm-lang') || 'en';
    const vi = lastLang === 'vi';
    const t = (en, v) => (vi ? v : en);
    let resetToken = initialResetToken || readResetToken();
    signInEl = document.createElement('div');
    signInEl.className = 'sm-ac-modal-backdrop';
    signInEl.style.zIndex = '9999';
    signInEl.innerHTML = `
      <form class="sm-ac-modal" data-mode="signin" novalidate>
        <h3 class="serif-display">StudyMate</h3>
        <p class="sm-ac-muted" data-role="hint">${t('Sign in to your study studio.', 'Đăng nhập vào góc học tập của bạn.')}</p>
        <label class="sm-ac-field" data-only="signup" style="display:none"><span>${t('Name', 'Tên')}</span>
          <input class="sm-ac-del-inp" name="name" autocomplete="name" /></label>
        <label class="sm-ac-field" data-only="email"><span>Email</span>
          <input class="sm-ac-del-inp" name="email" type="email" autocomplete="email" required /></label>
        <label class="sm-ac-field" data-only="password"><span data-role="pw-label">${t('Password', 'Mật khẩu')}</span>
          <input class="sm-ac-del-inp" name="password" type="password" autocomplete="current-password" required /></label>
        <label class="sm-ac-field" data-only="confirm" style="display:none"><span>${t('Confirm password', 'Nhập lại mật khẩu')}</span>
          <input class="sm-ac-del-inp" name="confirm" type="password" autocomplete="new-password" /></label>
        <div data-only="forgot-link" style="display:flex;justify-content:flex-end;margin-top:-4px">
          <button type="button" data-role="forgot" style="background:none;border:0;padding:0;font:inherit;font-size:12px;color:var(--accent,#2563EB);cursor:pointer;text-decoration:underline">${t('Forgot password?', 'Quên mật khẩu?')}</button>
        </div>
        <p class="sm-ac-muted" data-role="info" role="status" style="color:#15803D"></p>
        <p class="sm-ac-muted" data-role="error" role="alert" style="color:#B3261E"></p>
        <div class="sm-ac-modal-foot">
          <button type="button" class="sm-ac-btn-secondary" data-role="switch">${t('Create an account', 'Tạo tài khoản')}</button>
          <button type="submit" class="sm-ac-btn-primary" data-role="go">${t('Sign in', 'Đăng nhập')}</button>
        </div>
      </form>`;
    document.body.appendChild(signInEl);
    const form = signInEl.querySelector('form');
    const err = form.querySelector('[data-role="error"]');
    const info = form.querySelector('[data-role="info"]');
    const goBtn = form.querySelector('[data-role="go"]');
    const switchBtn = form.querySelector('[data-role="switch"]');
    const hintEl = form.querySelector('[data-role="hint"]');
    const pwLabel = form.querySelector('[data-role="pw-label"]');
    const setVisible = (sel, show) =>
      form.querySelectorAll(sel).forEach((el) => (el.style.display = show ? '' : 'none'));

    function setMode(mode, keepInfo) {
      form.dataset.mode = mode;
      setVisible('[data-only="signup"]', mode === 'signup');
      setVisible('[data-only="email"]', mode !== 'reset');
      setVisible('[data-only="password"]', mode !== 'forgot');
      setVisible('[data-only="confirm"]', mode === 'signup' || mode === 'reset');
      setVisible('[data-only="forgot-link"]', mode === 'signin');
      form.elements.password.autocomplete = mode === 'signin' ? 'current-password' : 'new-password';
      pwLabel.textContent = mode === 'reset' ? t('New password', 'Mật khẩu mới') : t('Password', 'Mật khẩu');
      if (mode === 'signin') {
        switchBtn.textContent = t('Create an account', 'Tạo tài khoản');
        goBtn.textContent = t('Sign in', 'Đăng nhập');
        hintEl.textContent = t('Sign in to your study studio.', 'Đăng nhập vào góc học tập của bạn.');
      } else if (mode === 'signup') {
        switchBtn.textContent = t('I have an account', 'Tôi đã có tài khoản');
        goBtn.textContent = t('Create account', 'Tạo tài khoản');
        hintEl.textContent = t('Create your study studio. The password needs at least 8 characters.', 'Tạo góc học tập của bạn. Mật khẩu cần ít nhất 8 ký tự.');
      } else if (mode === 'forgot') {
        switchBtn.textContent = t('Back to sign in', 'Quay lại đăng nhập');
        goBtn.textContent = t('Send reset link', 'Gửi liên kết đặt lại');
        hintEl.textContent = t('Enter your email and we will send a password reset link.', 'Nhập email của bạn để nhận liên kết đặt lại mật khẩu.');
      } else if (mode === 'reset') {
        switchBtn.textContent = t('Back to sign in', 'Quay lại đăng nhập');
        goBtn.textContent = t('Reset password', 'Đặt lại mật khẩu');
        hintEl.textContent = t('Choose a new password (at least 8 characters).', 'Nhập mật khẩu mới (ít nhất 8 ký tự).');
      }
      err.textContent = '';
      if (!keepInfo) info.textContent = '';
    }

    switchBtn.addEventListener('click', () => {
      const m = form.dataset.mode;
      if (m === 'reset') {
        resetToken = '';
        history.replaceState(null, '', '/');
      }
      setMode(m === 'signin' ? 'signup' : 'signin');
    });
    form.querySelector('[data-role="forgot"]').addEventListener('click', () => setMode('forgot'));

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      err.textContent = '';
      info.textContent = '';
      const f = form.elements;
      const mode = form.dataset.mode;
      // B01: say which field is wrong instead of the server's "Invalid input"
      const problem = (() => {
        if (mode !== 'reset') {
          const email = f.email.value.trim();
          if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return t('Enter a valid email.', 'Hãy nhập email hợp lệ.');
        }
        if (mode === 'forgot') return '';
        if (!f.password.value) return t('Enter your password.', 'Hãy nhập mật khẩu.');
        if (mode === 'signin') return '';
        if (mode === 'signup') {
          const name = f.name.value.trim();
          if (!name) return t('Enter your name.', 'Hãy nhập tên của bạn.');
          if (name.length > 80) return t('The name can have at most 80 characters.', 'Tên dài tối đa 80 ký tự.');
        }
        if (f.password.value.length < 8) return t('The password needs at least 8 characters.', 'Mật khẩu cần ít nhất 8 ký tự.');
        if (f.password.value.length > 128) return t('The password can have at most 128 characters.', 'Mật khẩu dài tối đa 128 ký tự.');
        if (f.password.value !== f.confirm.value) return t('The two passwords are not the same.', 'Hai mật khẩu không giống nhau.');
        if (mode === 'reset' && !resetToken) return t('This link is invalid or has expired.', 'Liên kết này không hợp lệ hoặc đã hết hạn.');
        return '';
      })();
      if (problem) {
        err.textContent = problem;
        return;
      }
      goBtn.disabled = true;
      try {
        if (mode === 'forgot') {
          await req('POST', '/auth/password/forgot', { email: f.email.value.trim() }, { quiet401: true });
          info.textContent = t(
            'If this email has an account, a reset link was sent. Check your inbox.',
            'Nếu email này có tài khoản, liên kết đặt lại mật khẩu đã được gửi. Hãy kiểm tra hộp thư.'
          );
          return;
        }
        if (mode === 'reset') {
          await req('POST', '/auth/password/reset', { token: resetToken, password: f.password.value }, { quiet401: true });
          resetToken = '';
          f.password.value = '';
          f.confirm.value = '';
          history.replaceState(null, '', '/');
          info.textContent = t(
            'Password updated. Sign in with your new password.',
            'Đã cập nhật mật khẩu. Hãy đăng nhập bằng mật khẩu mới.'
          );
          setMode('signin', true);
          return;
        }
        const user =
          mode === 'signin'
            ? await req('POST', '/auth/signin', { email: f.email.value, password: f.password.value, remember_me: true }, { quiet401: true })
            : await req('POST', '/auth/signup', { name: f.name.value, email: f.email.value, password: f.password.value, confirm_password: f.confirm.value }, { quiet401: true });
        localStorage.setItem('sm-lang', user && user.language === 'en' ? 'en' : 'vi');
        // B12: start from a clean page, so nothing of an earlier account stays in memory
        location.reload();
      } catch (ex) {
        const known = {
          EMAIL_TAKEN: t('This email already has an account. Sign in instead.', 'Email này đã có tài khoản. Hãy đăng nhập.'),
          INVALID_TOKEN: t('This link is invalid or has expired.', 'Liên kết này không hợp lệ hoặc đã hết hạn.'),
          RATE_LIMITED: t('Too many tries. Wait a minute and try again.', 'Thử quá nhiều lần. Đợi một phút rồi thử lại.'),
        };
        err.textContent = ex.status === 401 ? t('Wrong email or password.', 'Sai email hoặc mật khẩu.') : known[ex.code] || ex.message;
      } finally {
        goBtn.disabled = false;
      }
    });

    setMode(initialMode === 'reset' && resetToken ? 'reset' : 'signin');
    setTimeout(() => (form.dataset.mode === 'reset' ? form.elements.password : form.elements.email).focus(), 50);
  }

  api.signOut = async function () {
    await req('POST', '/auth/signout').catch(() => null);
    location.reload();
  };

  async function start(user) {
    clearDemo();
    applyUser(user);
    await api.reloadAll();
    await Promise.all([api.reloadButlerActions(), api.reloadAiKey()]);
    api.live = true;
    if (typeof SM().refreshShelfViews === 'function') SM().refreshShelfViews();
    // leaving the Lecture page closes an open Quiz game session, so its answers are kept (WP15)
    const navigate = SM().navigate.bind(SM());
    // Each page is a step in the browser history, so Back returns to the previous page instead
    // of leaving the app; the address shows the page (#/schedule, #/whiteboard/12).
    let popping = false;
    const here = () => {
      const st = SM().state;
      return { route: st.activeRoute, bookId: st.activeRoute === 'whiteboard' ? st.activeBookId || null : null };
    };
    const hashOf = (h) => '#/' + h.route + (h.bookId ? '/' + api.num(h.bookId) : '');
    SM().navigate = function (route) {
      const from = here();
      const out = navigate.apply(null, arguments);
      if (from.route === 'lecture' && SM().state.activeRoute !== 'lecture' && api._quiz && api._quiz.sessionId) {
        api.quizLeave().catch(() => null);
      }
      const to = here();
      if (!popping && (to.route !== from.route || to.bookId !== from.bookId)) history.pushState(to, '', hashOf(to));
      return out;
    };
    window.addEventListener('popstate', (e) => {
      const h = (e.state && e.state.route) ? e.state : { route: 'dashboard', bookId: null };
      if (!(window.SM_MODULES || {})[h.route]) return;
      popping = true;
      try {
        SM().navigate(h.route, h.bookId ? { bookId: h.bookId } : {});
      } finally {
        popping = false;
      }
    });
    (function openFromAddress() {
      const m = /^#\/([a-z_]+)(?:\/(\d+))?$/.exec(location.hash || '');
      const books = SM().state.books || [];
      if (m && (window.SM_MODULES || {})[m[1]] && (m[1] !== 'whiteboard' || books.some((b) => b.id === sid(m[2])))) {
        popping = true;
        try {
          SM().navigate(m[1], m[2] ? { bookId: sid(m[2]) } : {});
        } finally {
          popping = false;
        }
      }
      history.replaceState(here(), '', hashOf(here()));
    })();
    window.addEventListener('pagehide', () => {
      if (api._quiz && api._quiz.sessionId) {
        fetch(BASE + '/quiz/sessions/' + api._quiz.sessionId + '/leave', { method: 'POST', credentials: CREDENTIALS, keepalive: true });
      }
    });
    ['input', 'change', 'click', 'mouseup', 'touchend', 'keyup'].forEach((ev) =>
      document.addEventListener(ev, api.syncSoon, true)
    );
    setTimeout(api.welcome, 700);
    const render = SM().rerender.bind(SM());
    SM().rerender = function () {
      const out = render.apply(null, arguments);
      api.syncSoon();
      return out;
    };
    // Keep the Book the address opened; the first Book only when there is none.
    if (!SM().state.books.some((b) => b.id === SM().state.activeBookId)) SM().state.activeBookId = (SM().state.books[0] || {}).id || null;
    SM().state.activeCourseId = (SM().state.courses.find((c) => c.id !== 'c_unsorted') || {}).id || null;
    rerender();
    if (SM().triggerShelfEntrance) SM().triggerShelfEntrance();
    // The lazy jobs and the bell run from GET /notifications (D8): ask about once a minute.
    setInterval(() => api.reloadNotifications().then(rerenderIfIdle), 60000);
  }

  function rerenderIfIdle() {
    const a = document.activeElement;
    if (!a || !/INPUT|TEXTAREA|SELECT/.test(a.tagName)) {
      if (SM()._updateHeaderBadges) SM()._updateHeaderBadges();
    }
  }

  /** Called by the v9 bootstrap instead of its first render. */
  api.boot = async function () {
    const resetToken = readResetToken();
    if (resetToken) {
      clearDemo();
      rerender();
      showSignIn('reset', resetToken);
      return;
    }
    try {
      const user = await req('GET', '/auth/me', undefined, { quiet401: true });
      await start(user);
    } catch (e) {
      clearDemo();
      rerender();
      showSignIn();
    }
  };
})();
