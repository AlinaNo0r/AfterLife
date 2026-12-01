import { useState } from 'react'
import { KeyRound, Timer } from 'lucide-react'

export default function AccountSettings({
  settings,
  settingsError,
  onLoad,
  onSaveTimeout,
  onChangePassword,
}) {
  const [timeoutDays, setTimeoutDays] = useState(null)
  const [testTimerSelection, setTestTimerSelection] = useState(null)
  const [passwords, setPasswords] = useState({
    old_password: '',
    new_password: '',
    confirm_password: '',
  })
  const [savingTimeout, setSavingTimeout] = useState(false)
  const [changingPassword, setChangingPassword] = useState(false)

  const timeoutValue = timeoutDays ?? String(settings?.timeout_days ?? '')
  const useTestTimer = testTimerSelection ?? settings?.timeout_seconds === 10

  const saveTimeout = async (event) => {
    event.preventDefault()
    setSavingTimeout(true)
    try {
      await onSaveTimeout(useTestTimer
        ? { timeout_seconds: 10 }
        : { timeout_days: Number(timeoutValue) })
    } finally {
      setSavingTimeout(false)
    }
  }

  const changePassword = async (event) => {
    event.preventDefault()
    setChangingPassword(true)
    try {
      await onChangePassword(passwords)
    } finally {
      setChangingPassword(false)
    }
  }

  const updatePassword = (event) => {
    const { name, value } = event.target
    setPasswords((current) => ({ ...current, [name]: value }))
  }

  return (
    <div className="account-settings-grid">
      <section className="feature-content-card account-settings-card">
        <div className="feature-content-heading">
          <div>
            <p className="feature-eyebrow">INACTIVITY SAFEGUARD</p>
            <h2>When should we check in?</h2>
          </div>
          <Timer size={22} aria-hidden="true" />
        </div>
        <p className="account-settings-description">
          Choose how long without a check-in before we start warning you. This
          begins a warning and witness-verification process; inactivity alone
          never releases your items.
        </p>
        {settingsError ? (
          <div className="account-settings-error" role="alert">
            <p>{settingsError}</p>
            <button type="button" className="feature-back-button" onClick={onLoad}>
              Try again
            </button>
          </div>
        ) : settings ? (
          <>
            <form className="account-settings-form" onSubmit={saveTimeout}>
              {settings.test_release_timer_enabled && (
                <label className="account-settings-test-toggle">
                  <input
                    type="checkbox"
                    className="account-settings-test-checkbox"
                    checked={useTestTimer}
                    onChange={(event) => setTestTimerSelection(event.target.checked)}
                    disabled={settings.status !== 'active'}
                  />
                  <span className="account-settings-test-copy">
                    <strong>Use 10-second test timer</strong>
                    <small>Local testing only. A warning starts after 10 seconds without a check-in.</small>
                  </span>
                </label>
              )}
              {useTestTimer ? (
                <div className="account-settings-notice" role="note">
                  <strong>Test mode is enabled.</strong> The app checks every second and
                  requests witness confirmation 10 seconds after warning begins. A
                  release still requires the configured number of accepted witnesses
                  to confirm; one witness can be selected in Trusted Circle for local testing.
                </div>
              ) : (
                <label>
                  <span>Days without a check-in</span>
                  <input
                    type="number"
                    name="timeout_days"
                    min="1"
                    max="365"
                    value={timeoutValue}
                    onChange={(event) => setTimeoutDays(event.target.value)}
                    disabled={settings.status !== 'active'}
                    required
                  />
                  <small>Choose between 1 and 365 days.</small>
                </label>
              )}
              {settings.status !== 'active' && (
                <p className="account-settings-notice">
                  This setting is locked while a release check is underway or has
                  completed, so the current process cannot be changed midway.
                </p>
              )}
              <button
                className="feature-primary-action"
                type="submit"
                disabled={savingTimeout || settings.status !== 'active'}
              >
                {savingTimeout ? 'Saving…' : 'Save inactivity setting'}
              </button>
            </form>
          </>
        ) : (
          <p className="account-settings-description" role="status">Loading your settings…</p>
        )}
      </section>

      <section className="feature-content-card account-settings-card">
        <div className="feature-content-heading">
          <div>
            <p className="feature-eyebrow">SIGN-IN SECURITY</p>
            <h2>Change your password</h2>
          </div>
          <KeyRound size={22} aria-hidden="true" />
        </div>
        <p className="account-settings-description">
          Enter your current password and choose a new one. You’ll be asked to
          sign in again after it’s changed.
        </p>
        <form className="account-settings-form" onSubmit={changePassword}>
          <label>
            <span>Current password</span>
            <input
              type="password"
              name="old_password"
              autoComplete="current-password"
              value={passwords.old_password}
              onChange={updatePassword}
              required
            />
          </label>
          <label>
            <span>New password</span>
            <input
              type="password"
              name="new_password"
              autoComplete="new-password"
              value={passwords.new_password}
              onChange={updatePassword}
              required
            />
          </label>
          <label>
            <span>Confirm new password</span>
            <input
              type="password"
              name="confirm_password"
              autoComplete="new-password"
              value={passwords.confirm_password}
              onChange={updatePassword}
              required
            />
          </label>
          <button className="feature-primary-action" type="submit" disabled={changingPassword}>
            {changingPassword ? 'Updating…' : 'Change password'}
          </button>
        </form>
      </section>
    </div>
  )
}
