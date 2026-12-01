import { useCallback, useEffect, useState } from 'react'
import { Download, Eye, EyeOff, LogOut, ShieldCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { downloadReleasedVaultItem, getMyReleasedAssets } from '../../services/authService.js'
import { showAppToast } from '../../services/toastService.js'

function BeneficiaryAssetsPage() {
  const navigate = useNavigate()
  const [assets, setAssets] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [visiblePasswords, setVisiblePasswords] = useState({})
  const [downloadingId, setDownloadingId] = useState(null)

  const requestAssets = useCallback(async () => {
    const result = await getMyReleasedAssets()
    return {
      credentials: result.credentials || [],
      vaultItems: result.vault_items || [],
    }
  }, [])

  const loadAssets = async () => {
    setLoading(true)
    setError('')
    try {
      setAssets(await requestAssets())
    } catch (requestError) {
      setError(requestError.message || 'Could not load your released items.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let isMounted = true
    requestAssets()
      .then((result) => {
        if (isMounted) setAssets(result)
      })
      .catch((requestError) => {
        if (isMounted) setError(requestError.message || 'Could not load your released items.')
      })
      .finally(() => {
        if (isMounted) setLoading(false)
      })
    return () => {
      isMounted = false
    }
  }, [requestAssets])

  const handleLogout = () => {
    localStorage.removeItem('accessToken')
    localStorage.removeItem('refreshToken')
    navigate('/login', { replace: true })
  }

  const handleDownload = async (item) => {
    setDownloadingId(item.id)
    try {
      const { blob, filename } = await downloadReleasedVaultItem(item.id)
      const downloadUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = downloadUrl
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
    } catch (downloadError) {
      showAppToast(downloadError.message || 'Could not download this file.', 'error', 'Download failed')
    } finally {
      setDownloadingId(null)
    }
  }

  const handleDownloadCredentials = () => {
    try {
      const contents = assets.credentials.map((credential, index) => [
        `Credential ${index + 1}`,
        `Service: ${JSON.stringify(credential.platform ?? '')}`,
        `Website: ${JSON.stringify(credential.platform_url ?? '')}`,
        `Username: ${JSON.stringify(credential.username_on_platform ?? '')}`,
        `Account email: ${JSON.stringify(credential.email_on_platform ?? '')}`,
        `Password: ${JSON.stringify(credential.password ?? '')}`,
      ].join('\n')).join('\n\n')
      const blob = new Blob([contents], { type: 'text/plain;charset=utf-8' })
      const downloadUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = downloadUrl
      link.download = 'afterlife-released-credentials.txt'
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
      showAppToast('A copy of your released credentials was downloaded. Keep it private.', 'success', 'Download ready')
    } catch (downloadError) {
      showAppToast(downloadError.message || 'Could not download your credentials.', 'error', 'Download failed')
    }
  }

  const togglePassword = (credentialId) => {
    setVisiblePasswords((current) => ({
      ...current,
      [credentialId]: !current[credentialId],
    }))
  }

  const hasAssets = assets && (assets.credentials.length > 0 || assets.vaultItems.length > 0)

  return (
    <main className="beneficiary-assets-page">
      <header className="beneficiary-assets-header">
        <div>
          <p className="beneficiary-assets-eyebrow">AFTERLIFE / BENEFICIARY ACCESS</p>
          <h1>Your released items</h1>
          <p>Items appear here only after their owner’s release instructions allow access.</p>
        </div>
        <div className="beneficiary-header-actions">
          <Link className="beneficiary-ai-link" to="/beneficiary/legacy-chat">
            Open Legacy AI
          </Link>
          <button className="beneficiary-logout" type="button" onClick={handleLogout}>
            <LogOut size={16} aria-hidden="true" />
            Sign out
          </button>
        </div>
      </header>

      <div className="beneficiary-privacy-note">
        <ShieldCheck size={19} aria-hidden="true" />
        <p>Your access is private to this signed-in account. Keep passwords and downloaded files secure.</p>
      </div>

      {loading ? (
        <p className="beneficiary-state" role="status">Loading released items…</p>
      ) : error ? (
        <section className="beneficiary-state beneficiary-state-error" role="alert">
          <p>{error}</p>
          <button type="button" onClick={loadAssets}>Try again</button>
        </section>
      ) : !hasAssets ? (
        <section className="beneficiary-state">
          <h2>Nothing has been released yet</h2>
          <p>When an owner releases an item assigned to you, it will appear here.</p>
        </section>
      ) : (
        <div className="beneficiary-asset-sections">
          {assets.credentials.length > 0 && (
            <section className="beneficiary-asset-section">
              <div className="beneficiary-section-heading">
                <div>
                  <p className="beneficiary-assets-eyebrow">HIDDEN KEYS</p>
                  <h2>Released credentials</h2>
                </div>
                <div className="beneficiary-credential-actions">
                  <span>{assets.credentials.length}</span>
                  <button
                    className="beneficiary-primary-action"
                    type="button"
                    onClick={handleDownloadCredentials}
                  >
                    <Download size={16} aria-hidden="true" />
                    Download credentials
                  </button>
                </div>
              </div>
              <div className="beneficiary-asset-list">
                {assets.credentials.map((credential) => (
                  <article className="beneficiary-asset-card" key={credential.id}>
                    <div className="beneficiary-asset-copy">
                      <h3>{credential.platform}</h3>
                      <a href={credential.platform_url} target="_blank" rel="noreferrer">
                        Open service
                      </a>
                      <dl>
                        <div><dt>Username</dt><dd>{credential.username_on_platform}</dd></div>
                        <div><dt>Account email</dt><dd>{credential.email_on_platform}</dd></div>
                        <div>
                          <dt>Password</dt>
                          <dd>{visiblePasswords[credential.id] ? credential.password : '••••••••'}</dd>
                        </div>
                      </dl>
                    </div>
                    <button
                      className="beneficiary-secondary-action"
                      type="button"
                      onClick={() => togglePassword(credential.id)}
                      aria-label={`${visiblePasswords[credential.id] ? 'Hide' : 'Show'} password for ${credential.platform}`}
                    >
                      {visiblePasswords[credential.id]
                        ? <EyeOff size={16} aria-hidden="true" />
                        : <Eye size={16} aria-hidden="true" />}
                      {visiblePasswords[credential.id] ? 'Hide password' : 'Show password'}
                    </button>
                  </article>
                ))}
              </div>
            </section>
          )}

          {assets.vaultItems.length > 0 && (
            <section className="beneficiary-asset-section">
              <div className="beneficiary-section-heading">
                <div>
                  <p className="beneficiary-assets-eyebrow">VAULT ITEMS</p>
                  <h2>Files shared with you</h2>
                </div>
                <span>{assets.vaultItems.length}</span>
              </div>
              <div className="beneficiary-asset-list">
                {assets.vaultItems.map((item) => (
                  <article className="beneficiary-asset-card beneficiary-file-card" key={item.id}>
                    <div className="beneficiary-asset-copy">
                      <h3>{item.title}</h3>
                      <p>Released to you by the owner’s instructions.</p>
                    </div>
                    <button
                      className="beneficiary-primary-action"
                      type="button"
                      onClick={() => handleDownload(item)}
                      disabled={downloadingId === item.id}
                    >
                      <Download size={16} aria-hidden="true" />
                      {downloadingId === item.id ? 'Preparing…' : 'Download file'}
                    </button>
                  </article>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </main>
  )
}

export default BeneficiaryAssetsPage
