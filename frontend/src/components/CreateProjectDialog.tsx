import { useState, type FormEvent } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { ApiError, slugPattern, toSlug } from '../lib/api'
import { useCreateProject } from '../lib/queries'

type CreateProjectDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: () => void
}

function createError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return 'That slug is already in use. Pick another.'
    }
    if (error.status === 422) {
      return error.message
    }
  }
  return 'Could not create the project. Try again.'
}

export function CreateProjectDialog({
  open,
  onOpenChange,
  onCreated,
}: CreateProjectDialogProps) {
  const create = useCreateProject()
  const [name, setName] = useState('')
  const [slug, setSlug] = useState('')
  const [slugTouched, setSlugTouched] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const reset = () => {
    setName('')
    setSlug('')
    setSlugTouched(false)
    setError(null)
  }

  const close = () => {
    reset()
    onOpenChange(false)
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)

    const nextName = name.trim()
    const nextSlug = slug.trim()

    if (!nextName) {
      setError('Give the project a name.')
      return
    }
    if (nextSlug && !slugPattern.test(nextSlug)) {
      setError('Use lowercase letters, numbers and hyphens for the slug.')
      return
    }

    create.mutate(
      { name: nextName, slug: nextSlug || undefined },
      {
        onSuccess: () => {
          onCreated()
          close()
        },
        onError: (mutationError) => {
          setError(createError(mutationError))
        },
      },
    )
  }

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (create.isPending) {
          return
        }
        if (!next) {
          reset()
        }
        onOpenChange(next)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog-content">
          <div className="dialog-head">
            <div>
              <Dialog.Title className="dialog-title">New project</Dialog.Title>
              <Dialog.Description className="dialog-desc">
                Name the task, then give it a slug for the gateway.
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                className="text-button"
                disabled={create.isPending}
              >
                Close
              </button>
            </Dialog.Close>
          </div>

          <form className="dialog-form" onSubmit={submit}>
            <div className="field">
              <label className="field-label" htmlFor="project-name">
                Name
              </label>
              <input
                id="project-name"
                className="input"
                value={name}
                onChange={(event) => {
                  const value = event.target.value
                  setName(value)
                  setError(null)
                  if (!slugTouched) {
                    setSlug(toSlug(value))
                  }
                }}
                placeholder="Support triage"
                maxLength={255}
                autoFocus
                required
                disabled={create.isPending}
              />
            </div>

            <div className="field">
              <label className="field-label" htmlFor="project-slug">
                Slug
              </label>
              <input
                id="project-slug"
                className="input input-mono"
                value={slug}
                onChange={(event) => {
                  setSlug(event.target.value)
                  setSlugTouched(true)
                  setError(null)
                }}
                placeholder="support-triage"
                maxLength={255}
                spellCheck={false}
                autoComplete="off"
                disabled={create.isPending}
                aria-describedby="slug-help"
              />
              <p className="field-help" id="slug-help">
                Lowercase letters, numbers and hyphens. Leave it blank to make
                one from the name.
              </p>
            </div>

            {error ? (
              <p className="form-error" role="alert">
                {error}
              </p>
            ) : null}

            <div className="dialog-actions">
              <button
                type="submit"
                className="button-primary"
                disabled={create.isPending}
              >
                {create.isPending ? 'Creating...' : 'Create project'}
              </button>
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="text-button"
                  disabled={create.isPending}
                >
                  Cancel
                </button>
              </Dialog.Close>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
