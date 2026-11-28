import { KeyRound, RefreshCw, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import {
  useAiKey,
  useDeleteAiKey,
  useSaveAiKey,
  useSetAiModel,
  useTestAiKey,
  type AiKeyProvider,
} from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Select } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { dateTime } from '../../lib/dates'
import { errorText } from '../../lib/apiError'

const PROVIDERS: AiKeyProvider[] = [
  'openrouter',
  'openai',
  'anthropic',
  'gemini',
  'groq',
  'mistral',
  'deepseek',
]

/** The student's own AI key: paste, test, pick a model, forget (IDEA-005). */
export function AiKeySection() {
  const { t, i18n } = useTranslation()
  const key = useAiKey()
  const save = useSaveAiKey()
  const setModel = useSetAiModel()
  const test = useTestAiKey()
  const remove = useDeleteAiKey()
  const [provider, setProvider] = useState<AiKeyProvider>('openrouter')
  const [apiKey, setApiKey] = useState('')
  const [confirming, setConfirming] = useState(false) // removing the key takes a second click

  if (key.isLoading) return <Loading />
  if (key.isError) return <ErrorState onRetry={() => key.refetch()} />

  async function submit(e: FormEvent) {
    e.preventDefault()
    try {
      await save.mutateAsync({ provider, api_key: apiKey.trim() })
      setApiKey('') // the key is never kept in the page after saving
    } catch {
      // shown under the field from save.error
    }
  }

  const saved = key.data
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('aiKey.title')}</p>
        <p className="text-sm text-muted">{t('aiKey.intro')}</p>
      </div>

      {saved && (
        <div className="flex flex-col gap-4 rounded-md bg-surface-2 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <KeyRound size={16} strokeWidth={1.5} aria-hidden />
            <span className="font-medium">{t(`aiKey.providers.${saved.provider}`)}</span>
            <span className="text-muted" translate="no">
              {saved.key_hint}
            </span>
            <span
              role="status"
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                saved.status === 'ok' ? 'bg-ok-soft text-ok' : 'bg-danger-soft text-danger'
              }`}
            >
              {t(`aiKey.status.${saved.status}`)}
            </span>
          </div>
          {saved.message && <p className="text-sm text-danger">{saved.message}</p>}
          {saved.checked_at && (
            <p className="text-sm text-muted">
              {t('aiKey.checked', { when: dateTime(saved.checked_at, i18n.language) })}
            </p>
          )}
          <Select
            label={t('aiKey.model')}
            hint={t('aiKey.modelHint')}
            value={saved.model}
            disabled={setModel.isPending}
            onChange={(e) => setModel.mutate(e.target.value)}
          >
            {saved.models.map((m) => (
              <option key={m.id} value={m.id} translate="no">
                {t('aiKey.modelOption', { id: m.id, score: m.score })}
              </option>
            ))}
          </Select>
          {setModel.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, setModel.error)}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={test.isPending}
              onClick={() => test.mutate()}
            >
              <RefreshCw size={16} strokeWidth={1.5} aria-hidden />
              {test.isPending ? t('aiKey.testing') : t('aiKey.test')}
            </Button>
            <Button
              type="button"
              variant="ghost"
              disabled={remove.isPending}
              onClick={() => (confirming ? remove.mutate() : setConfirming(true))}
              onBlur={() => setConfirming(false)}
              className={confirming ? 'text-danger' : ''}
            >
              <Trash2 size={16} strokeWidth={1.5} aria-hidden />
              {confirming ? t('aiKey.deleteConfirm') : t('aiKey.delete')}
            </Button>
          </div>
        </div>
      )}

      <form onSubmit={submit} className="flex flex-col gap-3">
        <p className="font-medium">{saved ? t('aiKey.replace') : t('aiKey.add')}</p>
        <Select
          label={t('aiKey.provider')}
          value={provider}
          onChange={(e) => setProvider(e.target.value as AiKeyProvider)}
        >
          {PROVIDERS.map((p) => (
            <option key={p} value={p}>
              {t(`aiKey.providers.${p}`)}
            </option>
          ))}
        </Select>
        <Field
          label={t('aiKey.key')}
          hint={t('aiKey.keyHint')}
          type="password"
          autoComplete="off"
          spellCheck={false}
          required
          minLength={8}
          maxLength={300}
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
          error={save.isError ? errorText(t, save.error) : undefined}
        />
        <Button type="submit" className="self-start" disabled={save.isPending || !apiKey.trim()}>
          {save.isPending ? t('aiKey.checking') : t('aiKey.save')}
        </Button>
      </form>

      <p className="text-sm text-muted">{t('aiKey.privacy')}</p>
    </div>
  )
}
