import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ApiError,
  triggerLimits,
  type JudgeInput,
  type TriggerSet,
} from '../lib/api'
import { triggersQuery, useSaveTriggers } from '../lib/queries'

const savedFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

const judgeInputs: { value: JudgeInput; label: string; help: string }[] = [
  {
    value: 'input_output',
    label: 'Conversation and reply',
    help: 'Needed for rules about the question, like a wrong language or an off-topic answer.',
  },
  {
    value: 'output',
    label: 'Reply only',
    help: 'Faster, but the judge cannot tell whether the reply fits the question.',
  },
]

const defaultJudgeInput: JudgeInput = 'input_output'

function saveErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 409) {
    return 'The rules changed in another tab at the same moment. Reload the page and save again.'
  }
  if (error instanceof ApiError && error.status === 422) {
    return `The server rejected these rules. Each one needs ${triggerLimits.minLength} to ${triggerLimits.maxLength} characters.`
  }
  return 'The rules could not be saved. Try again.'
}

function RulesEditor({
  projectId,
  saved,
}: {
  projectId: string
  saved: TriggerSet | null
}) {
  const save = useSaveTriggers(projectId)
  const [rules, setRules] = useState<string[]>(
    saved?.triggers.length ? saved.triggers : [''],
  )
  const [judgeInput, setJudgeInput] = useState<JudgeInput>(
    saved?.judge_input ?? defaultJudgeInput,
  )
  // Only a row added by the user grabs focus, never one present on first render.
  const [focusIndex, setFocusIndex] = useState<number | null>(null)
  const [justSaved, setJustSaved] = useState(false)

  const cleaned = rules.map((rule) => rule.trim()).filter(Boolean)
  const tooShort = cleaned.some((rule) => rule.length < triggerLimits.minLength)
  const changed = saved
    ? judgeInput !== saved.judge_input ||
      JSON.stringify(cleaned) !== JSON.stringify(saved.triggers)
    : cleaned.length > 0
  // One blank row at a time, so empty rows can't eat the 15-rule limit.
  const canAdd =
    rules.length < triggerLimits.maxCount && rules.every((rule) => rule.trim())
  const canSave = changed && cleaned.length > 0 && !tooShort && !save.isPending

  const edit = (next: string[]) => {
    setRules(next)
    setJustSaved(false)
    save.reset()
  }

  const addRule = () => {
    if (!canAdd) {
      return
    }
    setFocusIndex(rules.length)
    edit([...rules, ''])
  }

  const removeRule = (index: number) => {
    const next = rules.filter((_, position) => position !== index)
    setFocusIndex(null)
    edit(next.length ? next : [''])
  }

  const discard = () => {
    setFocusIndex(null)
    edit(saved?.triggers.length ? saved.triggers : [''])
    setJudgeInput(saved?.judge_input ?? defaultJudgeInput)
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!canSave) {
      return
    }
    save.mutate(
      { judge_input: judgeInput, triggers: cleaned },
      {
        onSuccess: (triggerSet) => {
          setRules(triggerSet.triggers)
          setJudgeInput(triggerSet.judge_input)
          setFocusIndex(null)
          setJustSaved(true)
        },
      },
    )
  }

  let problem: string | null = null
  if (tooShort) {
    problem = `Each rule needs at least ${triggerLimits.minLength} characters.`
  } else if (saved && cleaned.length === 0) {
    problem = 'Keep at least one rule. Rules cannot be switched off yet.'
  }

  return (
    <form className="rules-form" onSubmit={submit} noValidate>
      <div className="rules-grid">
        <div className="rules-list-field">
          <p className="field-label" id="rules-list-label">
            A trace is bad when the reply
          </p>
          <ol className="rules-list" aria-labelledby="rules-list-label">
            {rules.map((rule, index) => (
              <li className="rule-row" key={index}>
                <input
                  className="input rule-input"
                  value={rule}
                  maxLength={triggerLimits.maxLength}
                  aria-label={`Rule ${index + 1}`}
                  placeholder={
                    index === 0
                      ? 'promises a refund without checking the order'
                      : 'describe another problem'
                  }
                  autoFocus={focusIndex === index}
                  disabled={save.isPending}
                  onChange={(event) => {
                    const next = [...rules]
                    next[index] = event.target.value
                    edit(next)
                  }}
                  onKeyDown={(event) => {
                    // Enter on the last filled row starts a new one instead of submitting.
                    if (event.key === 'Enter' && index === rules.length - 1 && rule.trim()) {
                      event.preventDefault()
                      addRule()
                    }
                  }}
                />
                <button
                  type="button"
                  className="text-button rule-remove"
                  aria-label={`Remove rule ${index + 1}`}
                  disabled={save.isPending || (rules.length === 1 && !rule)}
                  onClick={() => removeRule(index)}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
          <div className="rules-list-foot">
            {rules.length < triggerLimits.maxCount ? (
              <button
                type="button"
                className="text-button"
                onClick={addRule}
                disabled={!canAdd || save.isPending}
              >
                Add rule
              </button>
            ) : (
              <span className="rules-limit">Limit reached</span>
            )}
            <span className="rules-count">
              {cleaned.length} of {triggerLimits.maxCount}
            </span>
          </div>
        </div>

        <fieldset className="rules-judge" disabled={save.isPending}>
          <legend className="field-label">The judge reads</legend>
          {judgeInputs.map((option) => (
            <label className="rules-choice" key={option.value}>
              <input
                type="radio"
                name="judge-input"
                value={option.value}
                checked={judgeInput === option.value}
                onChange={() => {
                  setJudgeInput(option.value)
                  setJustSaved(false)
                  save.reset()
                }}
              />
              <span className="rules-choice-text">
                <span className="rules-choice-label">{option.label}</span>
                <span className="rules-choice-help">{option.help}</span>
              </span>
            </label>
          ))}
        </fieldset>
      </div>

      {problem ? (
        <p className="form-error rules-message" role="alert">
          {problem}
        </p>
      ) : null}
      {save.isError ? (
        <p className="form-error rules-message" role="alert">
          {saveErrorMessage(save.error)}
        </p>
      ) : null}

      <div className="rules-actions">
        <button type="submit" className="button-primary" disabled={!canSave}>
          {save.isPending ? 'Saving...' : 'Save rules'}
        </button>
        {saved && changed && !save.isPending ? (
          <button type="button" className="text-button" onClick={discard}>
            Discard changes
          </button>
        ) : null}
        <p className="rules-meta" role="status">
          {justSaved && saved
            ? `Saved as version ${saved.version}. Traces from now on use it.`
            : saved
              ? `Version ${saved.version}, saved ${savedFormatter.format(new Date(saved.created_at))}. Edits apply to new traces only.`
              : 'No rules yet. Traces stay ungraded until you save one.'}
        </p>
      </div>
    </form>
  )
}

export function EvalRulesSection({ projectId }: { projectId: string }) {
  const triggers = useQuery(triggersQuery(projectId))

  return (
    <section className="rules-section" aria-labelledby="rules-title">
      <div className="section-head">
        <div>
          <h2 id="rules-title" className="section-title">
            Bad-trace rules
          </h2>
          <p className="section-sub">
            Describe what a bad reply looks like. A judge model checks new traces
            against every rule, and one match marks the trace bad.
          </p>
        </div>
      </div>

      <div className="rules-body" aria-busy={triggers.isFetching}>
        {triggers.isError ? (
          <div className="inline-status" role="alert">
            <span>Rules could not be read.</span>
            <button
              type="button"
              className="text-button"
              onClick={() => void triggers.refetch()}
            >
              Try again
            </button>
          </div>
        ) : null}

        {triggers.isPending ? (
          <p className="table-status" role="status">
            Reading rules...
          </p>
        ) : null}

        {triggers.isSuccess ? (
          <RulesEditor projectId={projectId} saved={triggers.data} />
        ) : null}
      </div>
    </section>
  )
}
