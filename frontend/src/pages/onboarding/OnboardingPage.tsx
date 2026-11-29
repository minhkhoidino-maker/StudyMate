import { Check, Upload } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useMe, useUpdateMe } from '../../api/hooks/auth'
import { useUploadFile } from '../../api/hooks/library'
import { useCourses } from '../../api/hooks/settings'
import { SceneBand } from '../../components/aquarium/TankWindow'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { DUR, EASE_OUT, panelOut } from '../../lib/motion'
import { FreeTimeEditor } from '../schedule/FreeTimeEditor'
import { CoursesSection } from '../settings/CoursesSection'
import { errorText } from '../../lib/apiError'

const STEPS = ['courses', 'time', 'goal', 'upload'] as const

/** Four skippable steps: courses → paint free time → goal → optional upload (ACC-06). */
export default function OnboardingPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data: user } = useMe()
  const { data: courses = [] } = useCourses()
  const update = useUpdateMe()
  const upload = useUploadFile()
  const [step, setStep] = useState(0)
  const [goal, setGoal] = useState({
    study_goal: user?.study_goal ?? '',
    weekly_target_hours: user?.weekly_target_hours ?? 10,
    school_year: user?.school_year ?? 1,
  })
  const [uploaded, setUploaded] = useState<string[]>([])
  const name = STEPS[step]

  async function finish() {
    await update.mutateAsync({
      onboarding_done: true,
      study_goal: goal.study_goal || null,
      weekly_target_hours: Number(goal.weekly_target_hours) || null,
      school_year: Number(goal.school_year) || null,
    })
    navigate('/dashboard', { replace: true })
  }

  return (
    <main className="min-h-full bg-frame px-4 py-10">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 overflow-hidden rounded-sheet bg-surface p-6 md:p-10">
        {/* The first swim: each step walks the penguin closer to the pool; at the last it swims */}
        <SceneBand
          scene="onboarding"
          className="-mx-6 -mt-6 h-[clamp(72px,10vw,140px)] shrink-0 md:-mx-10 md:-mt-10"
          shift={
            step < STEPS.length - 1
              ? `translate(${-(STEPS.length - 1 - step) * 14}%, -21%)`
              : undefined
          }
          rest={step < STEPS.length - 1 ? 'stand' : 'swim'}
        />
        <header className="flex flex-col gap-3">
          <p className="text-sm text-muted tabular-nums">
            {t('onboarding.step', { n: step + 1, total: STEPS.length })}
          </p>
          <div className="flex gap-1.5" aria-hidden>
            {STEPS.map((s, i) => (
              <span
                key={s}
                className={`h-1 flex-1 rounded-full ${i <= step ? 'bg-accent' : 'bg-surface-2'}`}
              />
            ))}
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">{t(`onboarding.${name}.title`)}</h1>
          <p className="text-muted">{t(`onboarding.${name}.body`)}</p>
        </header>

        <AnimatePresence mode="wait">
          <motion.div
            key={name}
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0, transition: { duration: DUR.page, ease: EASE_OUT } }}
            exit={{ opacity: 0, x: -24, transition: panelOut }}
          >
            {name === 'courses' && <CoursesSection compact />}
            {name === 'time' && <FreeTimeEditor />}
            {name === 'goal' && (
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  label={t('settings.goal')}
                  maxLength={200}
                  value={goal.study_goal}
                  onChange={(e) => setGoal({ ...goal, study_goal: e.target.value })}
                  className="sm:col-span-2"
                />
                <Field
                  label={t('settings.weeklyTarget')}
                  hint={t('settings.weeklyTargetHint')}
                  type="number"
                  min={1}
                  max={80}
                  value={goal.weekly_target_hours}
                  onChange={(e) =>
                    setGoal({ ...goal, weekly_target_hours: Number(e.target.value) })
                  }
                />
                <Field
                  label={t('settings.schoolYear')}
                  type="number"
                  min={1}
                  max={8}
                  value={goal.school_year}
                  onChange={(e) => setGoal({ ...goal, school_year: Number(e.target.value) })}
                />
              </div>
            )}
            {name === 'upload' && (
              <div className="flex flex-col gap-3">
                <label className="pressable inline-flex h-10 w-fit cursor-pointer items-center gap-2 rounded-md bg-surface-2 px-4 text-sm font-medium hover:bg-surface-3">
                  <Upload size={16} strokeWidth={1.5} aria-hidden />
                  {t('library.upload')}
                  <input
                    type="file"
                    multiple
                    // Accept code files alongside docs and images.
                    accept=".pdf,.docx,.pptx,.odp,.txt,.md,.png,.jpg,.jpeg,.webp,.py,.js,.ts,.jsx,.tsx,.java,.c,.h,.cpp,.hpp,.cs,.go,.rs,.kt,.php,.rb,.sql,.sh"
                    className="sr-only"
                    onChange={async (e) => {
                      for (const file of Array.from(e.target.files ?? [])) {
                        await upload.mutateAsync({ file })
                        setUploaded((prev) => [...prev, file.name])
                      }
                    }}
                  />
                </label>
                {upload.isError && (
                  <p role="alert" className="text-sm text-danger">
                    {errorText(t, upload.error)}
                  </p>
                )}
                {uploaded.length > 0 && (
                  <ul className="text-sm text-muted">
                    {uploaded.map((n) => (
                      <li key={n} className="flex items-center gap-1.5">
                        <Check size={14} strokeWidth={1.5} aria-hidden />
                        {n}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </motion.div>
        </AnimatePresence>

        {name === 'courses' && courses.length === 0 && (
          <p className="text-sm text-muted">{t('onboarding.courseNeeded')}</p>
        )}
        <footer className="flex flex-wrap items-center justify-between gap-2">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep((s) => s - 1)}>
            {t('onboarding.back')}
          </Button>
          <div className="flex gap-2">
            {step < STEPS.length - 1 && (
              <Button variant="ghost" onClick={() => setStep((s) => s + 1)}>
                {t('onboarding.skip')}
              </Button>
            )}
            {step < STEPS.length - 1 ? (
              <Button onClick={() => setStep((s) => s + 1)}>{t('onboarding.next')}</Button>
            ) : (
              <Button onClick={() => void finish()} disabled={update.isPending}>
                {t('onboarding.finish')}
              </Button>
            )}
          </div>
        </footer>
      </div>
    </main>
  )
}
