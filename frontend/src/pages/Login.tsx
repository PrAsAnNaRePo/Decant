import { useState, type FormEvent } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { FlightArt } from '../components/FlightArt'
import { DecantMark } from '../components/Marks'
import { ApiError } from '../lib/api'
import { useLogin } from '../lib/queries'

function loginError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return 'That email and password do not match.'
    }
    if (error.status === 403) {
      return 'This account is disabled.'
    }
  }
  return 'Could not reach the control plane. Try again.'
}

export function LoginPage() {
  const login = useLogin()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null)
    login.mutate(
      { email, password },
      {
        onSuccess: () => {
          void navigate({ to: '/projects' })
        },
        onError: (mutationError) => {
          setError(loginError(mutationError))
        },
      },
    )
  }

  return (
    <div className="login">
      <header className="login-top">
        <div className="brand brand-ink">
          <DecantMark className="brand-mark" />
          <span className="brand-word">Decant</span>
        </div>
        <p className="login-access">Invite-only access</p>
      </header>

      <div className="login-body">
        <section className="login-copy">
          <h1 className="login-title">Pick up the trail.</h1>
          <p className="login-sub">Sign in to the Decant control plane.</p>

          <form className="login-form" onSubmit={submit}>
            <div className="field">
              <label className="field-label" htmlFor="email">
                Email
              </label>
              <input
                id="email"
                className="input"
                type="email"
                name="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value)
                  setError(null)
                }}
                autoComplete="email"
                inputMode="email"
                spellCheck={false}
                autoFocus
                required
                disabled={login.isPending}
                aria-invalid={error ? true : undefined}
              />
            </div>

            <div className="field">
              <label className="field-label" htmlFor="password">
                Password
              </label>
              <input
                id="password"
                className="input"
                type="password"
                name="password"
                value={password}
                onChange={(event) => {
                  setPassword(event.target.value)
                  setError(null)
                }}
                autoComplete="current-password"
                required
                disabled={login.isPending}
                aria-invalid={error ? true : undefined}
              />
            </div>

            {error ? (
              <p className="form-error" role="alert">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              className="button-primary"
              disabled={login.isPending}
            >
              {login.isPending ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

        </section>

        <FlightArt />
      </div>

      <footer className="login-foot">
        <span>Decant / Control plane</span>
        <span>Trace. Evaluate. Distill.</span>
      </footer>
    </div>
  )
}
