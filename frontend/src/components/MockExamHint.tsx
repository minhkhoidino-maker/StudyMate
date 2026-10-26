import { GraduationCap } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useFiles } from '../api/hooks/library'
import { useTasks, type Task } from '../api/hooks/planner'
import { ExamForm } from '../pages/exams/ExamForm'
import { Button } from './ui/Button'
import { Dialog } from './ui/Dialog'

const DAY = 86_400_000

/** Proposes a mock exam 2–3 days before an exam deadline; never created automatically (EXM-13). */
export function MockExamHint() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data: tasks = [] } = useTasks()
  const { data: files = [] } = useFiles({})
  const [exam, setExam] = useState<Task | null>(null)
  const now = Date.now()
  const soon = tasks.filter((x) => {
    const left = new Date(x.deadline).getTime() - now
    return x.type === 'exam' && x.status !== 'done' && left > 1.5 * DAY && left <= 3.5 * DAY
  })
  if (soon.length === 0) return null
  const sources = (task: Task) =>
    files.filter((f) => f.status === 'ready' && f.course_id === task.course_id).map((f) => f.id)

  return (
    <>
      {soon.map((task) => (
        <div
          key={task.id}
          className="flex flex-wrap items-center gap-3 rounded-md bg-surface-2 p-4"
        >
          <GraduationCap size={18} strokeWidth={1.5} className="text-accent" aria-hidden />
          <p className="min-w-0 flex-1">{t('dashboard.mockHint', { title: task.title })}</p>
          <Button variant="secondary" className="h-8" onClick={() => setExam(task)}>
            {t('dashboard.mockButton')}
          </Button>
        </div>
      ))}
      <Dialog
        open={exam !== null}
        onClose={() => setExam(null)}
        title={t('dashboard.mockButton')}
        wide
      >
        {exam && (
          <ExamForm
            initial={{
              title: t('dashboard.mockTitle', { title: exam.title }),
              course_id: exam.course_id,
              source_file_ids: sources(exam),
              topic: null,
              settings: {
                num_questions: 20,
                types: ['multiple_choice', 'true_false'],
                difficulty: 'mixed',
                time_limit_min: 45,
              },
            }}
            onCreated={(created) => navigate(`/exams/${created.id}`)}
          />
        )}
      </Dialog>
    </>
  )
}
