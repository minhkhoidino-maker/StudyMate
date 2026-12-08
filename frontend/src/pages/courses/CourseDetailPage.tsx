import { Archive, ArchiveRestore, ArrowLeft, Pencil } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { useAttempts, useExams } from '../../api/hooks/exams'
import { useFiles, type StoredFile } from '../../api/hooks/library'
import { useTasks, type Task } from '../../api/hooks/planner'
import { useCourseProgress } from '../../api/hooks/progress'
import { useCourses, useUpdateCourse } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip, Segmented } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { DEFAULT_EXAM, ExamForm } from '../exams/ExamForm'
import { FileViewer } from '../library/FileViewer'
import { daysUntil, formatCompactDate } from './courseDates'
import { CourseDialog } from './CourseDialog'
import { CourseExamsCard } from './CourseExamsCard'
import { CourseExamsTab } from './CourseExamsTab'
import { CourseFilesCard } from './CourseFilesCard'
import { CourseFilesTab } from './CourseFilesTab'
import { CourseScheduleCard } from './CourseScheduleCard'
import { CourseTaskDialog } from './CourseTaskDialog'
import { CourseTasksCard } from './CourseTasksCard'
import { CourseTasksTab } from './CourseTasksTab'

type DetailTab = 'overview' | 'tasks' | 'files' | 'exams'

function fmtHour(h: number): string {
  return Number.isInteger(h) ? String(h) : h.toFixed(1)
}

/** Course detail page: flat header, summary stat tiles, and section tabs (SET-01, PRG-03). */
export default function CourseDetailPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { courseId } = useParams<{ courseId: string }>()
  const { data: courses = [], isLoading, isError, refetch } = useCourses(true)
  const { data: progressList = [] } = useCourseProgress()
  const { data: allTasks = [] } = useTasks()
  const { data: allFiles = [] } = useFiles({})
  const { data: allExams = [] } = useExams()
  const { data: allAttempts = [] } = useAttempts()
  const updateCourse = useUpdateCourse()

  const [tab, setTab] = useState<DetailTab>('overview')
  const [editOpen, setEditOpen] = useState(false)
  const [taskDialogOpen, setTaskDialogOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<Task | null>(null)
  const [viewingFile, setViewingFile] = useState<StoredFile | null>(null)
  const [examDialogOpen, setExamDialogOpen] = useState(false)
  const [nowMs] = useState(() => Date.now())

  function openAddTask() {
    setEditingTask(null)
    setTaskDialogOpen(true)
  }

  function openEditTask(task: Task) {
    setEditingTask(task)
    setTaskDialogOpen(true)
  }

  const id = Number(courseId)
  const course = Number.isFinite(id) ? courses.find((c) => c.id === id) : undefined
  const progress = Number.isFinite(id)
    ? progressList.find((p) => p.course_id === id)
    : undefined

  const courseTasks = useMemo(
    () => (Number.isFinite(id) ? allTasks.filter((x) => x.course_id === id) : []),
    [allTasks, id],
  )
  const courseFiles = useMemo(
    () => (Number.isFinite(id) ? allFiles.filter((f) => f.course_id === id) : []),
    [allFiles, id],
  )
  const courseExams = useMemo(
    () => (Number.isFinite(id) ? allExams.filter((e) => e.course_id === id) : []),
    [allExams, id],
  )
  const initialExam = useMemo(
    () => ({
      ...DEFAULT_EXAM,
      course_id: Number.isFinite(id) ? id : null,
      source_file_ids: courseFiles.filter((f) => f.status === 'ready').map((f) => f.id),
    }),
    [id, courseFiles],
  )

  const examStats = useMemo(() => {
    const examIds = new Set(courseExams.map((e) => e.id))
    let sum = 0
    let count = 0
    for (const a of allAttempts) {
      if (examIds.has(a.exam_id) && typeof a.score === 'number') {
        sum += a.score
        count += 1
      }
    }
    return { avg: count > 0 ? Math.round(sum / count) : null, count }
  }, [courseExams, allAttempts])

  const nextTask = useMemo(() => {
    const pending = courseTasks
      .filter((x) => x.status !== 'done' && x.deadline)
      .sort((a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime())
    return pending[0] ?? null
  }, [courseTasks])

  const tasksDone = progress?.tasks_done ?? courseTasks.filter((x) => x.status === 'done').length
  const tasksTotal = progress?.tasks_total ?? courseTasks.length
  const tasksPct = tasksTotal > 0 ? Math.round((tasksDone / tasksTotal) * 100) : 0

  const hoursDone = progress?.hours_done ?? 0
  const hoursPlanned = progress?.hours_planned ?? 0
  const hoursPct =
    hoursPlanned > 0 ? Math.min(100, Math.round((hoursDone / hoursPlanned) * 100)) : 0

  const nextDeadline = progress?.next_deadline ?? nextTask?.deadline ?? null
  const deadlineDiff = nextDeadline !== null ? daysUntil(nextDeadline, nowMs) : null
  const deadlineTone =
    deadlineDiff === null
      ? 'text-ink'
      : deadlineDiff < 0
        ? 'text-danger'
        : deadlineDiff <= 3
          ? 'text-warn'
          : 'text-ink'
  const deadlineCountdown =
    deadlineDiff === null
      ? null
      : deadlineDiff < 0
        ? t('courses.detail.stats.overdue', { count: Math.abs(deadlineDiff) })
        : deadlineDiff === 0
          ? t('courses.detail.stats.dueToday')
          : deadlineDiff === 1
            ? t('courses.detail.stats.dueTomorrow')
            : t('courses.detail.stats.daysLeft', { count: deadlineDiff })
  const deadlineSub =
    nextDeadline !== null
      ? [deadlineCountdown, nextTask?.title].filter(Boolean).join(' · ')
      : t('courses.noDeadline')

  return (
    <section className="flex flex-col gap-6">
      <Link
        to="/courses"
        className="pressable inline-flex w-fit items-center gap-1.5 rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2 hover:text-ink"
      >
        <ArrowLeft size={16} strokeWidth={1.75} aria-hidden />
        <span>{t('courses.backToCourses')}</span>
      </Link>

      {isLoading ? (
        <Loading />
      ) : isError ? (
        <ErrorState onRetry={() => void refetch()} />
      ) : !course ? (
        <EmptyState title={t('courses.notFoundTitle')} body={t('courses.notFoundBody')} />
      ) : (
        <>
          {/* Flat course header */}
          <header className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 flex-col gap-1.5">
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
                <span
                  aria-hidden
                  className="size-2.5 shrink-0 rounded-full"
                  style={{ background: course.color }}
                />
                <span className="font-semibold text-ink">{course.code}</span>
                <span>·</span>
                <span>{t('settings.creditsCount', { count: course.credits })}</span>
                {course.archived && <Chip>{t('settings.archived')}</Chip>}
              </div>
              <h1 className="text-2xl font-semibold tracking-tight text-ink">{course.name}</h1>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                className="h-9 gap-1.5 px-3 text-sm"
                onClick={() => setEditOpen(true)}
              >
                <Pencil size={14} strokeWidth={1.75} aria-hidden />
                <span>{t('courses.edit')}</span>
              </Button>
              <Button
                type="button"
                variant="ghost"
                className="h-9 gap-1.5 px-3 text-sm"
                title={course.archived ? t('settings.unarchive') : t('settings.archive')}
                disabled={updateCourse.isPending}
                onClick={() =>
                  updateCourse.mutate({ id: course.id, body: { archived: !course.archived } })
                }
              >
                {course.archived ? (
                  <ArchiveRestore size={15} strokeWidth={1.75} aria-hidden />
                ) : (
                  <Archive size={15} strokeWidth={1.75} aria-hidden />
                )}
                <span>
                  {course.archived ? t('courses.unarchiveShort') : t('courses.archiveShort')}
                </span>
              </Button>
            </div>
          </header>

          {/* 4 summary stat tiles */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="flex flex-col justify-between gap-2 rounded-md bg-surface-2 p-3.5">
              <span className="text-xs text-muted">{t('courses.detail.stats.tasks')}</span>
              <div className="flex flex-col gap-1.5">
                <div className="flex items-baseline justify-between gap-2 tabular-nums">
                  <span className="text-sm font-semibold text-ink">
                    {tasksTotal > 0
                      ? t('courses.detail.stats.tasksDone', { done: tasksDone, total: tasksTotal })
                      : t('courses.noTasks')}
                  </span>
                  {tasksTotal > 0 && <span className="text-xs text-muted">{tasksPct}%</span>}
                </div>
                <div aria-hidden className="h-1 w-full overflow-hidden rounded-full bg-surface-3">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${tasksPct}%`, background: course.color }}
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-col justify-between gap-2 rounded-md bg-surface-2 p-3.5">
              <span className="text-xs text-muted">{t('courses.detail.stats.hours')}</span>
              <div className="flex flex-col gap-1.5">
                <div className="flex items-baseline justify-between gap-2 tabular-nums">
                  <span className="text-sm font-semibold text-ink">
                    {hoursPlanned > 0
                      ? t('courses.detail.stats.hoursRatio', {
                          done: fmtHour(hoursDone),
                          planned: fmtHour(hoursPlanned),
                        })
                      : t('progress.coursePace.unscheduled')}
                  </span>
                  {hoursPlanned > 0 && <span className="text-xs text-muted">{hoursPct}%</span>}
                </div>
                <div aria-hidden className="h-1 w-full overflow-hidden rounded-full bg-surface-3">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${hoursPct}%`, background: course.color }}
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-col justify-between gap-2 rounded-md bg-surface-2 p-3.5">
              <span className="text-xs text-muted">{t('courses.detail.stats.examScore')}</span>
              <div className="flex flex-col gap-0.5">
                <span className="text-sm font-semibold text-ink tabular-nums">
                  {examStats.avg !== null ? `${examStats.avg}%` : '—'}
                </span>
                <span className="truncate text-xs text-muted">
                  {examStats.count > 0
                    ? t('courses.detail.stats.examAvgSub', { count: examStats.count })
                    : t('progress.noExamAttempts')}
                </span>
              </div>
            </div>

            <div className="flex flex-col justify-between gap-2 rounded-md bg-surface-2 p-3.5">
              <span className="text-xs text-muted">{t('courses.detail.stats.nextDeadline')}</span>
              <div className="flex flex-col gap-0.5">
                <span className={`text-sm font-semibold tabular-nums ${deadlineTone}`}>
                  {nextDeadline ? formatCompactDate(nextDeadline, i18n.language) : '—'}
                </span>
                <span className="truncate text-xs text-muted">{deadlineSub}</span>
              </div>
            </div>
          </div>

          {/* Section tabs */}
          <div className="overflow-x-auto">
            <Segmented<DetailTab>
              label={t('courses.detail.tabsLabel')}
              value={tab}
              onChange={setTab}
              options={[
                { value: 'overview', label: t('courses.detail.tabs.overview') },
                {
                  value: 'tasks',
                  label: t('courses.detail.tabs.tasks', { count: courseTasks.length }),
                },
                {
                  value: 'files',
                  label: t('courses.detail.tabs.files', { count: courseFiles.length }),
                },
                {
                  value: 'exams',
                  label: t('courses.detail.tabs.exams', { count: courseExams.length }),
                },
              ]}
            />
          </div>

          {/* Tab panels (placeholders ready for Rounds 2–5) */}
          {tab === 'overview' && (
            <div className="flex flex-col gap-4">
              <CourseScheduleCard course={course} tasks={courseTasks} />
              <CourseTasksCard
                tasks={courseTasks}
                nowMs={nowMs}
                onViewAll={() => setTab('tasks')}
                onAdd={openAddTask}
              />
              <CourseFilesCard
                files={courseFiles}
                onViewAll={() => setTab('files')}
                onOpenFile={setViewingFile}
                onUploadClick={() => setTab('files')}
              />
              <CourseExamsCard
                exams={courseExams}
                attempts={allAttempts}
                onViewAll={() => setTab('exams')}
                onCreate={() => setExamDialogOpen(true)}
              />
            </div>
          )}

          {tab === 'tasks' && (
            <CourseTasksTab
              tasks={courseTasks}
              nowMs={nowMs}
              onAdd={openAddTask}
              onEdit={openEditTask}
            />
          )}

          {tab === 'files' && (
            <CourseFilesTab
              courseId={course.id}
              files={courseFiles}
              onOpenFile={setViewingFile}
            />
          )}

          {tab === 'exams' && (
            <CourseExamsTab
              exams={courseExams}
              attempts={allAttempts}
              onCreate={() => setExamDialogOpen(true)}
            />
          )}

          <CourseDialog
            open={editOpen}
            course={course}
            existingCourses={courses}
            onClose={() => setEditOpen(false)}
          />

          <CourseTaskDialog
            open={taskDialogOpen}
            courseId={course.id}
            task={editingTask}
            onClose={() => {
              setTaskDialogOpen(false)
              setEditingTask(null)
            }}
          />

          <Dialog
            open={viewingFile !== null}
            wide
            initialFocus="dialog"
            onClose={() => setViewingFile(null)}
            title={viewingFile?.name ?? ''}
          >
            {viewingFile && (
              <div className="flex flex-col gap-3">
                <div className="flex justify-end">
                  <Link
                    to={`/library?file=${viewingFile.id}`}
                    className="pressable rounded-md px-2 py-1 text-xs font-medium text-accent hover:bg-surface-2"
                  >
                    {t('courses.detail.files.openInLibrary')}
                  </Link>
                </div>
                <FileViewer fileId={viewingFile.id} initialPage={1} passage={null} />
              </div>
            )}
          </Dialog>
          <Dialog
            open={examDialogOpen}
            wide
            onClose={() => setExamDialogOpen(false)}
            title={t('exams.new')}
          >
            {examDialogOpen && (
              <ExamForm
                key={course.id}
                initial={initialExam}
                onCreated={(exam) => {
                  setExamDialogOpen(false)
                  navigate(`/exams/${exam.id}`)
                }}
              />
            )}
          </Dialog>
        </>
      )}
    </section>
  )
}
