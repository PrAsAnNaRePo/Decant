import { useState, type FormEvent } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { useNavigate } from '@tanstack/react-router'
import { ApiError, slugPattern, type Project } from '../lib/api'
import { useArchiveProject, useUpdateProject } from '../lib/queries'

type ProjectSettingsDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  project: Project
}

function updateError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return 'That slug is already in use. Pick another.'
    }
    if (error.status === 422) {
      return error.message
    }
  }
  return 'Could not save the project. Try again.'
}

export function ProjectSettingsDialog({
  open,
  onOpenChange,
  project,
}: ProjectSettingsDialogProps) {
  const update = useUpdateProject(project.id)
  const archive = useArchiveProject(project.id)
  const navigate = useNavigate()
  const [name, setName] = useState(project.name)
  const [slug, setSlug] = useState(project.slug)
  const [error, setError] = useState<string | null>(null)
  const [archiveError, setArchiveError] = useState<string | null>(null)
  const [confirmingArchive, setConfirmingArchive] = useState(false)

  const busy = update.isPending || archive.isPending

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)

    const nextName = name.trim()
    const nextSlug = slug.trim().toLowerCase()

    if (!nextName) {
      setError('Give the project a name.')
      return
    }
    if (!nextSlug || !slugPattern.test(nextSlug)) {
      setError('Use lowercase letters, numbers and hyphens for the slug.')
      return
    }

    update.mutate(
      { name: nextName, slug: nextSlug },
      {
        onSuccess: () => {
          onOpenChange(false)
        },
        onError: (mutationError) => {
          setError(updateError(mutationError))
        },
      },
    )
  }

  const archiveProject = () => {
    setArchiveError(null)
    archive.mutate(undefined, {
      onSuccess: () => {
        onOpenChange(false)
        void navigate({ to: '/projects' })
      },
      onError: () => {
        setArchiveError('Could not archive the project. Try again.')
      },
    })
  }

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (busy) {
          return
        }
        onOpenChange(next)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog-content">
          <div className="dialog-head">
            <div>
              <Dialog.Title className="dialog-title">Project settings</Dialog.Title>
              <Dialog.Description className="dialog-desc">
                Rename the project or close it out when the work is done.
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <button type="button" className="text-button" disabled={busy}>
                Close
              </button>
            </Dialog.Close>
          </div>

          <form className="dialog-form" onSubmit={submit}>
            <div className="field">
              <label className="field-label" htmlFor="settings-name">
                Name
              </label>
              <input
                id="settings-name"
                className="input"
                value={name}
                onChange={(event) => {
                  setName(event.target.value)
                  setError(null)
                }}
                maxLength={255}
                required
                disabled={busy}
              />
            </div>

            <div className="field">
              <label className="field-label" htmlFor="settings-slug">
                Slug
              </label>
              <input
                id="settings-slug"
                className="input input-mono"
                value={slug}
                onChange={(event) => {
                  setSlug(event.target.value)
                  setError(null)
                }}
                maxLength={255}
                spellCheck={false}
                autoComplete="off"
                required
                disabled={busy}
                aria-describedby="settings-slug-help"
              />
              <p className="field-help" id="settings-slug-help">
                Lowercase letters, numbers and hyphens. Changing it changes the
                project identifier.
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
                disabled={busy}
              >
                {update.isPending ? 'Saving...' : 'Save changes'}
              </button>
              <Dialog.Close asChild>
                <button type="button" className="text-button" disabled={busy}>
                  Cancel
                </button>
              </Dialog.Close>
            </div>
          </form>

          <hr className="settings-divider" />

          <section className="danger-zone" aria-labelledby="archive-title">
            <h3 className="danger-title" id="archive-title">
              Archive project
            </h3>
            <p className="danger-body">
              Archiving removes the project from the list and revokes every
              active gateway key. This cannot be undone from the dashboard.
            </p>
            {confirmingArchive ? (
              <div className="confirm-actions">
                <button
                  type="button"
                  className="button-danger"
                  onClick={archiveProject}
                  disabled={busy}
                >
                  {archive.isPending
                    ? 'Archiving...'
                    : 'Archive and revoke keys'}
                </button>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setConfirmingArchive(false)}
                  disabled={busy}
                >
                  Keep project
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="button-danger"
                onClick={() => setConfirmingArchive(true)}
                disabled={busy}
              >
                Archive project
              </button>
            )}
            {archiveError ? (
              <p className="form-error" role="alert">
                {archiveError}
              </p>
            ) : null}
          </section>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
