import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useCourseProgress } from '../../api/hooks/progress'
import { useCourses, useUpdateCourse, type Course } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Segmented } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { CourseCard } from './CourseCard'
import { CourseDialog } from './CourseDialog'

type FilterTab = 'active' | 'archived'

/** Standalone courses page with responsive card grid and add/edit popup (SET-01). */
export default function CoursesPage() {
  const { t } = useTranslation()
  const { data: allCourses = [], isLoading, isError, refetch } = useCourses(true)
  const { data: progressList = [] } = useCourseProgress()
  const updateCourse = useUpdateCourse()
  const [nowMs] = useState(() => Date.now())

  const progressByCourse = new Map(progressList.map((p) => [p.course_id, p]))

  const [tab, setTab] = useState<FilterTab>('active')
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editing, setEditing] = useState<Course | null>(null)

  const activeCourses = allCourses.filter((c) => !c.archived)
  const archivedCourses = allCourses.filter((c) => c.archived)
  const visibleCourses = tab === 'active' ? activeCourses : archivedCourses
  const totalCredits = activeCourses.reduce((sum, c) => sum + c.credits, 0)

  function openCreate() {
    setEditing(null)
    setDialogOpen(true)
  }

  function openEdit(course: Course) {
    setEditing(course)
    setDialogOpen(true)
  }

  function closeDialog() {
    setDialogOpen(false)
    setEditing(null)
  }

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">{t('pages.courses')}</h1>
          {!isLoading && !isError && (
            <p className="text-sm text-muted">
              {t('courses.summary', { count: activeCourses.length, credits: totalCredits })}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented<FilterTab>
            label={t('courses.filter')}
            value={tab}
            onChange={setTab}
            options={[
              { value: 'active', label: `${t('courses.tabs.active')} (${activeCourses.length})` },
              {
                value: 'archived',
                label: `${t('courses.tabs.archived')} (${archivedCourses.length})`,
              },
            ]}
          />
          <Button type="button" onClick={openCreate}>
            <Plus size={16} strokeWidth={1.75} aria-hidden />
            <span>{t('courses.add')}</span>
          </Button>
        </div>
      </header>

      {isLoading ? (
        <Loading />
      ) : isError ? (
        <ErrorState onRetry={() => void refetch()} />
      ) : visibleCourses.length === 0 ? (
        tab === 'active' ? (
          <EmptyState
            title={t('courses.emptyTitle')}
            body={t('courses.emptyBody')}
            action={
              <Button type="button" onClick={openCreate}>
                <Plus size={16} strokeWidth={1.75} aria-hidden />
                <span>{t('courses.add')}</span>
              </Button>
            }
          />
        ) : (
          <EmptyState title={t('courses.emptyArchivedTitle')} body={t('courses.emptyArchivedBody')} />
        )
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {visibleCourses.map((course) => (
            <CourseCard
              key={course.id}
              course={course}
              progress={progressByCourse.get(course.id)}
              nowMs={nowMs}
              onEdit={openEdit}
              archiving={updateCourse.isPending && updateCourse.variables?.id === course.id}
              onToggleArchive={(c) =>
                updateCourse.mutate({ id: c.id, body: { archived: !c.archived } })
              }
            />
          ))}
        </div>
      )}

      <CourseDialog
        open={dialogOpen}
        course={editing}
        existingCourses={allCourses}
        onClose={closeDialog}
      />
    </section>
  )
}
