import { useState, type FormEvent } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { ApiError, type CreateApiKeyResponse } from '../lib/api'
import { useCreateApiKey } from '../lib/queries'

type CreateApiKeyDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  projectId: string
}

function createError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 404) {
      return 'That project no longer exists.'
    }
    if (error.status === 422) {
      return error.message
    }
  }
  return 'Could not create the key. Try again.'
}

export function CreateApiKeyDialog({
  open,
  onOpenChange,
  projectId,
}: CreateApiKeyDialogProps) {
  const create = useCreateApiKey(projectId)
  const [name, setName] = useState('')
  const [created, setCreated] = useState<CreateApiKeyResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState<string | null>(null)

  const reset = () => {
    create.reset()
    setName('')
    setCreated(null)
    setError(null)
    setCopied(false)
    setCopyError(null)
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)

    const nextName = name.trim()
    if (!nextName) {
      setError('Give the key a name.')
      return
    }

    create.mutate(
      { name: nextName },
      {
        onSuccess: (data) => {
          setName('')
          setCreated(data)
          setCopied(false)
          setCopyError(null)
        },
        onError: (mutationError) => {
          setError(createError(mutationError))
        },
      },
    )
  }

  const copyKey = async () => {
    if (!created) {
      return
    }
    try {
      await navigator.clipboard.writeText(created.key)
      setCopied(true)
      setCopyError(null)
    } catch {
      setCopyError('Copy failed. Select the key and copy it manually.')
    }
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
          {created ? (
            <>
              <div className="dialog-head">
                <div>
                  <Dialog.Title className="dialog-title">Key created</Dialog.Title>
                  <Dialog.Description className="dialog-desc">
                    Copy it now. The full key is not shown again.
                  </Dialog.Description>
                </div>
                <Dialog.Close asChild>
                  <button type="button" className="text-button">
                    Done
                  </button>
                </Dialog.Close>
              </div>

              <div className="key-reveal">
                <code className="key-secret">{created.key}</code>
                <p className="reveal-warning">
                  Store it where the gateway can read it. Anyone with this key
                  can send traffic as this project.
                </p>
                <div className="reveal-actions">
                  <button
                    type="button"
                    className="button-primary"
                    onClick={() => void copyKey()}
                  >
                    {copied ? 'Copied' : 'Copy key'}
                  </button>
                  <Dialog.Close asChild>
                    <button type="button" className="text-button">
                      Done
                    </button>
                  </Dialog.Close>
                </div>
                {copyError ? (
                  <p className="form-error" role="alert">
                    {copyError}
                  </p>
                ) : null}
              </div>
            </>
          ) : (
            <>
              <div className="dialog-head">
                <div>
                  <Dialog.Title className="dialog-title">New gateway key</Dialog.Title>
                  <Dialog.Description className="dialog-desc">
                    Name it for the place it runs, then copy the key once it is
                    created.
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
                  <label className="field-label" htmlFor="key-name">
                    Key name
                  </label>
                  <input
                    id="key-name"
                    className="input"
                    value={name}
                    onChange={(event) => {
                      setName(event.target.value)
                      setError(null)
                    }}
                    placeholder="Production gateway"
                    maxLength={255}
                    autoFocus
                    required
                    disabled={create.isPending}
                  />
                  <p className="field-help">
                    A label for your own reference. It does not affect auth.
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
                    {create.isPending ? 'Creating...' : 'Create key'}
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
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
