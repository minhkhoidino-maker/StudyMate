import { useQuery } from '@tanstack/react-query'
import {
  Archive,
  BookOpen,
  CalendarDays,
  Check,
  Clock,
  Lock,
  Plus,
  Sparkles,
  Star,
} from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'

import { api, type Model } from '../../api/client'
import {
  useBookCards,
  useCourses,
  useUpdateCourse,
  type BookCard,
  type Course,
} from '../../api/hooks/books'
import { useReadiness, useToday } from '../../api/hooks/dashboard'
import { useCreateTask, useTasks, useUpdateTask, type Task } from '../../api/hooks/planner'
import { usePageSettings, useShell } from '../../app/shellContext'
import { BookSpread } from '../../components/BookSpread'
import { IngestModal } from '../../components/IngestModal'
import { Empty, ErrorState, Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { duration, hhmm } from '../../lib/time'
import '../../styles/modules/courses.css'
import '../../styles/modules/dashboard.css'
import { TimetableModal } from './TimetableModal'

type Tab = 'books' | 'tasks' | 'exams' | 'schedule'
const SWATCHES = [
  '#E86F24',
  '#2E7D4F',
  '#B45309',
  '#4A6FA5',
  '#8C4A6E',
  '#2B7A78',
  '#A64B2A',
  '#6B4226',
]

/** The Course page (Q4): a switcher of Courses and four tabs — Books, Tasks, Exams, Schedule. */
export default function CoursesPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { courseId } = useParams()
  const [showArchived, setShowArchived] = useState(false)
  const courses = useCourses(showArchived)
  const allCards = useBookCards(
    undefined,
    localStorage.getItem('studymate.dashboard.sort') ?? 'deadline',
  )
  const tasks = useTasks()
  const readiness = useReadiness()
  const [tab, setTab] = useState<Tab>('books')
  const [spreadId, setSpreadId] = useState<number | null>(null)
  const [ingest, setIngest] = useState(false)
  const [timetable, setTimetable] = useState(false)

  const list = courses.data ?? []
  const active: Course | undefined = list.find((c) => String(c.id) === courseId) ?? list[0]

  useEffect(() => {
    if (!courseId && active) navigate(`/courses/${active.id}`, { replace: true })
  }, [courseId, active, navigate])

  usePageSettings(
    t('nav.courses'),
    active ? <CourseSettings course={active} /> : <Empty title={t('courses.none')} />,
    [active],
  )

  if (courses.isPending) return <Loading />
  if (courses.isError) return <ErrorState error={courses.error} onRetry={() => courses.refetch()} />

  const cards = (allCards.data ?? []).filter((c) => c.book.course_id === active?.id)
  const courseTasks = (tasks.data ?? []).filter((x) => x.course_id === active?.id)
  const open = courseTasks.filter((x) => x.status !== 'done')
  const ready = readiness.data?.find((r) => r.course_id === active?.id)?.percent ?? null
  const spread = (allCards.data ?? []).find((c) => c.book.id === spreadId)

  return (
    <div className="sm-crs-root">
      <div className="sm-crs-inner">
        <div className="sm-crs-header mb-4 items-center">
          <div className="sm-crs-switcher mb-0" role="tablist" aria-label={t('courses.switcher')}>
            {list.map((c) => (
              <button
                key={c.id}
                type="button"
                role="tab"
                aria-selected={c.id === active?.id}
                className={`sm-crs-pill ${c.id === active?.id ? 'is-active' : ''}`}
                onClick={() => navigate(`/courses/${c.id}`)}
              >
                <span
                  className="sm-spread-dot"
                  style={{ background: c.color || 'var(--sm-accent)' }}
                />
                <span>{c.unsorted ? t('ingest.unsorted') : c.name}</span>
                {c.archived && (
                  <span className="sm-dash-pill amber px-1.5 text-[10px]">
                    {t('courses.archived')}
                  </span>
                )}
                <span className="sm-crs-pill-count">
                  {(allCards.data ?? []).filter((b) => b.book.course_id === c.id).length}
                </span>
              </button>
            ))}
          </div>
          <div className="sm-crs-header-actions">
            <button
              type="button"
              className={`sm-crs-pill ${showArchived ? 'is-active' : ''}`}
              aria-pressed={showArchived}
              onClick={() => setShowArchived((s) => !s)}
            >
              <Archive size={12} aria-hidden /> {t('courses.showArchived')}
            </button>
            <button
              type="button"
              className="sm-btn-primary px-3.5 py-2 text-xs"
              onClick={() => setTimetable(true)}
            >
              <CalendarDays size={12} aria-hidden /> {t('courses.importTimetable')}
            </button>
          </div>
        </div>

        {!active ? (
          <Empty
            title={t('courses.none')}
            hint={t('courses.noneHint')}
            action={
              <button type="button" className="sm-btn-primary" onClick={() => setTimetable(true)}>
                <Plus size={12} aria-hidden /> {t('courses.addCourse')}
              </button>
            }
          />
        ) : (
          <>
            <div className="sm-crs-hero">
              <div className="sm-crs-hero-left">
                <div
                  className="sm-crs-swatch"
                  style={{ background: active.color || 'var(--sm-accent)' }}
                />
                <div>
                  <h2 className="sm-crs-hero-title">
                    {active.unsorted ? t('ingest.unsorted') : active.name}
                  </h2>
                  <div className="sm-crs-hero-meta">
                    <span>
                      <strong>{active.code || '—'}</strong>
                    </span>
                    <span>·</span>
                    <span>{t('courses.credits', { count: active.credits })}</span>
                    <span>·</span>
                    <span>
                      {t('courses.readiness')}:{' '}
                      <strong>{ready === null ? '—' : `${ready}%`}</strong>
                    </span>
                    {active.archived && (
                      <span className="sm-dash-pill amber">{t('courses.archivedHint')}</span>
                    )}
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <span className="sm-dash-pill">
                  <BookOpen size={11} aria-hidden /> {t('courses.books', { count: cards.length })}
                </span>
                <span className="sm-dash-pill amber">
                  {t('courses.openTasks', { count: open.length })}
                </span>
              </div>
            </div>

            <div className="sm-crs-tabs" role="tablist">
              {(['books', 'tasks', 'exams', 'schedule'] as Tab[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  role="tab"
                  aria-selected={tab === k}
                  className={`sm-crs-tab ${tab === k ? 'is-active' : ''}`}
                  onClick={() => setTab(k)}
                >
                  {k === 'books' ? (
                    <BookOpen size={12} aria-hidden />
                  ) : k === 'tasks' ? (
                    <Check size={12} aria-hidden />
                  ) : k === 'exams' ? (
                    <Sparkles size={12} aria-hidden />
                  ) : (
                    <CalendarDays size={12} aria-hidden />
                  )}{' '}
                  {t(`courses.tab.${k}`)}
                </button>
              ))}
            </div>

            <div role="tabpanel">
              {tab === 'books' && (
                <BooksTab
                  cards={cards}
                  loading={allCards.isPending}
                  color={active.color}
                  onAdd={() => setIngest(true)}
                  onOpen={(id) => navigate(`/books/${id}`)}
                  onDetails={setSpreadId}
                  lang={i18n.language}
                />
              )}
              {tab === 'tasks' && (
                <TasksTab course={active} tasks={courseTasks} cards={allCards.data ?? []} />
              )}
              {tab === 'exams' && <ExamsTab course={active} ready={ready} />}
              {tab === 'schedule' && <ScheduleTab course={active} tasks={courseTasks} />}
            </div>
          </>
        )}
      </div>
      {spread && <BookSpread card={spread} onClose={() => setSpreadId(null)} />}
      {ingest && <IngestModal courseId={active?.id} onClose={() => setIngest(false)} />}
      {timetable && <TimetableModal onClose={() => setTimetable(false)} />}
    </div>
  )
}

function BooksTab({
  cards,
  loading,
  color,
  onAdd,
  onOpen,
  onDetails,
  lang,
}: {
  cards: BookCard[]
  loading: boolean
  color: string
  onAdd: () => void
  onOpen: (id: number) => void
  onDetails: (id: number) => void
  lang: string
}) {
  const { t } = useTranslation()
  const fmt = (d: string | null | undefined) =>
    d ? new Intl.DateTimeFormat(lang, { dateStyle: 'medium' }).format(new Date(d)) : '—'
  if (loading) return <Loading />
  return (
    <>
      <div className="sm-crs-toolbar justify-end">
        <button type="button" className="sm-btn-primary px-3.5 py-2 text-xs" onClick={onAdd}>
          <Plus size={12} aria-hidden /> {t('courses.addBook')}
        </button>
      </div>
      {cards.length === 0 ? (
        <div className="sm-crs-panel p-8 text-center">
          <div className="mb-1.5 text-[17px] font-bold">{t('courses.noBooks')}</div>
          <div className="sm-set-sub mb-3.5">{t('courses.noBooksHint')}</div>
          <button type="button" className="sm-btn-primary" onClick={onAdd}>
            <Plus size={12} aria-hidden /> {t('courses.addBook')}
          </button>
        </div>
      ) : (
        <div className="sm-crs-book-grid">
          {cards.map((c) => {
            const b = c.book
            const status = b.status === 'done' ? 'sage' : b.status === 'late' ? 'rust' : 'amber'
            return (
              <div
                key={b.id}
                className="sm-book-card"
                style={{ borderLeftColor: color || 'var(--sm-accent)' }}
              >
                <div className="sm-book-card-top">
                  <div>
                    <h3 className="sm-book-card-title">
                      <button
                        type="button"
                        className="text-left hover:underline"
                        onClick={() => onOpen(b.id)}
                      >
                        {b.name}
                      </button>
                    </h3>
                    <p className="sm-book-card-desc">{b.description || t('courses.openHint')}</p>
                  </div>
                  <span className={`sm-dash-pill ${status}`}>{t(`book.status.${b.status}`)}</span>
                </div>
                <div className="sm-book-card-grid">
                  <div>
                    <span className="text-muted">{t('courses.created')}:</span>{' '}
                    <strong>{fmt(b.created_at)}</strong>
                  </div>
                  <div>
                    <span className="text-muted">{t('courses.due')}:</span>{' '}
                    <strong>{fmt(b.deadline)}</strong>
                  </div>
                  <div>
                    <span className="text-muted">{t('courses.assets')}:</span>{' '}
                    <strong>{c.assets_count}</strong>
                  </div>
                  <div>
                    <span className="text-muted">{t('courses.est')}:</span>{' '}
                    <strong>{duration(c.minutes_left)}</strong>
                  </div>
                </div>
                <div className="sm-book-card-foot">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="sm-dash-pill">
                      <Star size={11} aria-hidden /> {Math.round(c.stars)}
                    </span>
                    {b.schedule && (
                      <span className="sm-dash-pill sage">
                        <CalendarDays size={11} aria-hidden /> {t('book.scheduled')}
                      </span>
                    )}
                  </div>
                  <button type="button" className="sm-dash-btn-sm" onClick={() => onDetails(b.id)}>
                    {t('book.details')}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </>
  )
}

function TasksTab({ course, tasks, cards }: { course: Course; tasks: Task[]; cards: BookCard[] }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateTask()
  const create = useCreateTask()
  const [form, setForm] = useState(false)
  const [draft, setDraft] = useState({
    title: '',
    book: '',
    hours: '2',
    deadline: '',
    type: 'assignment',
  })
  const books = [...cards].sort(
    (a, b) => Number(b.book.course_id === course.id) - Number(a.book.course_id === course.id),
  )

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!draft.title.trim() || !draft.deadline) return
    create.mutate(
      {
        course_id: course.id,
        title: draft.title.trim(),
        type: draft.type as Model<'TaskType'>,
        deadline: new Date(`${draft.deadline}T23:59:00`).toISOString(),
        est_hours: Number(draft.hours) || null,
        priority: 'normal',
        optional: false,
        description: '',
        book_id: draft.book ? Number(draft.book) : null,
      },
      {
        onSuccess: () => {
          setForm(false)
          setDraft({ title: '', book: '', hours: '2', deadline: '', type: 'assignment' })
          toast(t('courses.taskAdded', { name: course.name }))
        },
        onError: (err) => toast(errorText(t, err)),
      },
    )
  }

  return (
    <>
      <div className="sm-crs-toolbar">
        <div className="text-[12.5px] text-ink-2">
          {t('courses.tasksSummary', {
            open: tasks.filter((x) => x.status !== 'done').length,
            total: tasks.length,
          })}
        </div>
        <button
          type="button"
          className="sm-btn-primary px-3.5 py-2 text-xs"
          aria-expanded={form}
          onClick={() => setForm((f) => !f)}
        >
          <Plus size={12} aria-hidden /> {t('courses.newTask')}
        </button>
      </div>
      {form && (
        <form className="sm-task-form" onSubmit={submit}>
          <div className="sm-row-2 sm-field">
            <div>
              <label className="sm-label" htmlFor="nt-title">
                {t('courses.taskTitle')}
              </label>
              <input
                id="nt-title"
                className="sm-input"
                required
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </div>
            <div>
              <label className="sm-label" htmlFor="nt-book">
                {t('courses.linkBook')}
              </label>
              <select
                id="nt-book"
                className="sm-select sm-input"
                value={draft.book}
                onChange={(e) => setDraft({ ...draft, book: e.target.value })}
              >
                <option value="">{t('courses.autoLink')}</option>
                {books.map((c) => (
                  <option key={c.book.id} value={c.book.id}>
                    {c.book.name}
                    {c.book.course_id === course.id ? '' : ` [${c.course_code}]`}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="sm-row-2 sm-field">
            <div>
              <label className="sm-label" htmlFor="nt-type">
                {t('courses.taskType')}
              </label>
              <select
                id="nt-type"
                className="sm-select sm-input"
                value={draft.type}
                onChange={(e) => setDraft({ ...draft, type: e.target.value })}
              >
                {['assignment', 'lab', 'quiz', 'exam', 'self_study'].map((x) => (
                  <option key={x} value={x}>
                    {t(`taskType.${x}`)}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="sm-label" htmlFor="nt-hours">
                  {t('courses.effort')}
                </label>
                <input
                  id="nt-hours"
                  className="sm-input"
                  type="number"
                  step="0.5"
                  min="0.5"
                  value={draft.hours}
                  onChange={(e) => setDraft({ ...draft, hours: e.target.value })}
                />
              </div>
              <div>
                <label className="sm-label" htmlFor="nt-deadline">
                  {t('book.deadline')}
                </label>
                <input
                  id="nt-deadline"
                  className="sm-input"
                  type="date"
                  required
                  value={draft.deadline}
                  onChange={(e) => setDraft({ ...draft, deadline: e.target.value })}
                />
              </div>
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              className="sm-btn-secondary px-3 py-1.5"
              onClick={() => setForm(false)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="submit"
              className="sm-btn-primary px-3.5 py-1.5 text-xs"
              disabled={create.isPending}
            >
              {t('courses.createTask')}
            </button>
          </div>
        </form>
      )}
      <div className="sm-task-list">
        {tasks.length === 0 ? (
          <div className="sm-crs-panel p-6 text-center">{t('courses.noTasks')}</div>
        ) : (
          tasks.map((task) => {
            const done = task.status === 'done'
            const linked = cards.find((c) => c.book.id === task.book_id)
            return (
              <div key={task.id} className={`sm-task-row ${done ? 'is-done' : ''}`}>
                <div className="sm-task-main">
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={done}
                    aria-label={t('courses.toggleTask', { title: task.title })}
                    className={`sm-task-check ${done ? 'is-checked' : ''}`}
                    onClick={() => update.mutate({ id: task.id, status: done ? 'todo' : 'done' })}
                  >
                    {done && <Check size={12} aria-hidden />}
                  </button>
                  <div>
                    <div className={`text-[13.5px] font-bold ${done ? 'line-through' : ''}`}>
                      {task.title}
                    </div>
                    {task.description && (
                      <div className="sm-set-sub mb-1.5">{task.description}</div>
                    )}
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <span className="sm-dash-pill">
                        <Clock size={11} aria-hidden />{' '}
                        {t('courses.hoursEffort', { h: task.est_hours })}
                      </span>
                      <span className="sm-dash-pill">
                        <CalendarDays size={11} aria-hidden />{' '}
                        {new Date(task.deadline).toLocaleDateString()}
                      </span>
                      <span className={`sm-dash-pill ${task.priority === 'high' ? 'rust' : ''}`}>
                        {t(`priority.${task.priority}`)}
                      </span>
                      {!linked ? (
                        <span className="sm-dash-pill amber">{t('courses.unlinked')}</span>
                      ) : (
                        <span className="sm-dash-pill sage">
                          {task.link_status === 'user' && <Lock size={10} aria-hidden />}{' '}
                          {task.link_status === 'user'
                            ? t('courses.pinned')
                            : t('courses.autoLinked')}
                          : {linked.book.name}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="sm-task-relink">
                  <label
                    className="text-[10.5px] font-semibold text-muted"
                    htmlFor={`relink-${task.id}`}
                  >
                    {task.link_status === 'user' ? t('courses.pinned') : t('courses.relink')}
                  </label>
                  <select
                    id={`relink-${task.id}`}
                    value={task.book_id ?? ''}
                    onChange={(e) =>
                      update.mutate(
                        e.target.value
                          ? { id: task.id, book_id: Number(e.target.value) }
                          : { id: task.id, unlink: true },
                        {
                          onSuccess: () =>
                            toast(
                              e.target.value ? t('courses.relinked') : t('courses.unlinkedToast'),
                            ),
                        },
                      )
                    }
                  >
                    <option value="">{t('courses.noBook')}</option>
                    {books.map((c) => (
                      <option key={c.book.id} value={c.book.id}>
                        {c.book.name}
                        {c.book.course_id === course.id ? '' : ` [${c.course_code}]`}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            )
          })
        )}
      </div>
    </>
  )
}

function ExamsTab({ course, ready }: { course: Course; ready: number | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const records = useQuery({
    queryKey: ['quiz', 'records', course.id],
    queryFn: () => api<Model<'QuizRecord'>[]>(`/quiz/records?course_id=${course.id}`),
  })
  const tasks = useTasks(course.id)
  const nextExam = (tasks.data ?? [])
    .filter((x) => x.type === 'exam' && x.status !== 'done' && new Date(x.deadline) > new Date())
    .sort((a, b) => a.deadline.localeCompare(b.deadline))[0]
  const p = ready ?? 0
  return (
    <>
      <div className="sm-crs-panel">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="sm-dash-card-title">{t('courses.upcomingExam')}</div>
            <div className="mt-0.5 text-[19px] font-bold">
              {nextExam
                ? `${nextExam.title} · ${new Date(nextExam.deadline).toLocaleDateString()}`
                : t('courses.noExam')}
            </div>
          </div>
          <button
            type="button"
            className="sm-btn-primary px-3.5 py-2 text-xs"
            onClick={() => navigate(`/exams?course=${course.id}`)}
          >
            <Sparkles size={12} aria-hidden /> {t('courses.buildExam')}
          </button>
        </div>
        <div className="sm-dash-readiness-label mb-1">
          <span>{t('dashboard.readiness')}</span>
          <strong>{ready === null ? '—' : `${p}%`}</strong>
        </div>
        <div className="sm-dash-bar-track h-2">
          <div
            className="sm-dash-bar-fill"
            style={{ width: `${p}%`, background: p >= 75 ? 'var(--sm-ok)' : 'var(--sm-accent)' }}
          />
        </div>
      </div>
      <div className="sm-crs-panel">
        <div className="sm-dash-card-title">{t('courses.quizRecords')}</div>
        {(records.data ?? []).length === 0 ? (
          <div className="sm-set-sub mt-2">{t('courses.noQuizRecords')}</div>
        ) : (
          records.data!.map((r) => (
            <div key={r.session_id} className="sm-crs-list-row">
              <div>
                <div className="text-[13px] font-bold">{t(`quiz.mode.${r.mode}`)}</div>
                <div className="sm-set-sub">
                  {r.finished_at
                    ? new Date(r.finished_at).toLocaleString()
                    : t('courses.unfinished')}
                </div>
              </div>
              <span className="sm-dash-pill sage">
                {Math.round(r.correct)}/{r.answered}
              </span>
            </div>
          ))
        )}
      </div>
    </>
  )
}

function ScheduleTab({ course, tasks }: { course: Course; tasks: Task[] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const today = useToday()
  const cards = useBookCards(course.id)
  const taskIds = new Set(tasks.map((x) => x.id))
  const bookIds = new Set((cards.data ?? []).map((c) => c.book.id))
  const sessions = (today.data?.sessions ?? []).filter(
    (s) => (s.task_id && taskIds.has(s.task_id)) || (s.book_id && bookIds.has(s.book_id)),
  )
  return (
    <div className="sm-crs-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="sm-dash-card-title">{t('courses.missionsToday')}</div>
        <button
          type="button"
          className="sm-btn-secondary px-3 py-1.5 text-xs"
          onClick={() => navigate('/schedule')}
        >
          <CalendarDays size={12} aria-hidden /> {t('courses.fullSchedule')} →
        </button>
      </div>
      {sessions.length === 0 ? (
        <div className="sm-set-sub mt-3">{t('courses.noMissions')}</div>
      ) : (
        sessions.map((s) => (
          <div key={s.id} className="sm-crs-list-row">
            <div>
              <div
                className={`text-[13px] font-bold ${s.status === 'done' ? 'line-through opacity-70' : ''}`}
              >
                {s.reason || t(`sessionKind.${s.kind}`)}
              </div>
              <div className="sm-set-sub">
                {hhmm(s.start)}–{hhmm(s.end)}
              </div>
            </div>
            <span className={`sm-dash-pill ${s.status === 'done' ? 'sage' : ''}`}>
              {t(`sessionStatus.${s.status}`)}
            </span>
          </div>
        ))
      )}
    </div>
  )
}

/** Settings of the selected Course: archive, colour, credits (SET-01). */
function CourseSettings({ course }: { course: Course }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateCourse()
  const save = (body: Model<'CourseUpdate'>) =>
    update.mutate({ id: course.id, ...body }, { onError: (e) => toast(errorText(t, e)) })
  return (
    <div className="sm-set-group">
      <div className="sm-set-card">
        <div className="mb-1 flex items-center gap-2">
          <span className="sm-spread-dot size-2.5" style={{ background: course.color }} />
          <div className="sm-set-title">
            {course.code} · {course.unsorted ? t('ingest.unsorted') : course.name}
          </div>
        </div>
        <div className="sm-set-sub">{t('courses.settingsHint')}</div>
      </div>
      <div className="sm-set-card">
        <div className="sm-set-row">
          <div>
            <div className="sm-set-title" id="crs-archive">
              {course.archived ? t('courses.unarchive') : t('courses.archive')}
            </div>
            <div className="sm-set-sub">
              {course.unsorted ? t('courses.unsortedNoArchive') : t('courses.archiveHint')}
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={course.archived}
            aria-labelledby="crs-archive"
            className={`sm-switch ${course.archived ? 'is-on' : ''}`}
            disabled={course.unsorted}
            onClick={() => save({ archived: !course.archived })}
          />
        </div>
      </div>
      <div className="sm-set-card">
        <div className="sm-set-title">{t('courses.color')}</div>
        <div className="sm-swatch-grid">
          {SWATCHES.map((hex) => (
            <button
              key={hex}
              type="button"
              className={`sm-color-dot ${course.color.toLowerCase() === hex.toLowerCase() ? 'is-active' : ''}`}
              style={{ background: hex }}
              aria-label={hex}
              aria-pressed={course.color.toLowerCase() === hex.toLowerCase()}
              onClick={() => save({ color: hex })}
            />
          ))}
        </div>
      </div>
      <div className="sm-set-card">
        <div className="sm-set-row">
          <div>
            <div className="sm-set-title">{t('courses.creditsTitle')}</div>
            <div className="sm-set-sub">{t('courses.creditsHint')}</div>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className="sm-dash-icon-btn"
              aria-label={t('courses.fewerCredits')}
              onClick={() => save({ credits: Math.max(0, course.credits - 1) })}
            >
              −
            </button>
            <strong className="min-w-[22px] text-center text-[13px]">{course.credits}</strong>
            <button
              type="button"
              className="sm-dash-icon-btn"
              aria-label={t('courses.moreCredits')}
              onClick={() => save({ credits: course.credits + 1 })}
            >
              +
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
