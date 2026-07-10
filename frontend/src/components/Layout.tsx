import { useState, useEffect, useCallback, ReactNode } from 'react'
import { Outlet, Link, useLocation } from 'react-router-dom'
import { clsx } from 'clsx'

const NAV_ITEMS = [
  { path: '/studies', label: '检查列表', icon: '📋' },
]

function ThemeToggle() {
  const [dark, setDark] = useState(() =>
    document.documentElement.classList.contains('dark'),
  )

  useEffect(() => {
    const root = document.documentElement
    root.classList.add('theme-transitioning')
    if (dark) {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
    localStorage.setItem('mammocopilot-theme', dark ? 'dark' : 'light')
    // Remove transition-blocking class after animation completes
    const timer = setTimeout(() => {
      root.classList.remove('theme-transitioning')
    }, 350)
    return () => clearTimeout(timer)
  }, [dark])

  const toggle = useCallback(() => setDark((d) => !d), [])

  return (
    <button
      onClick={toggle}
      className="rounded-lg p-2 text-muted transition-colors hover:bg-tertiary hover:text-primary"
      aria-label={dark ? '切换到浅色模式' : '切换到深色模式'}
      title={dark ? '切换到浅色模式' : '切换到深色模式'}
    >
      {dark ? (
        /* Sun icon */
        <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v1m0 16v1m8.66-13.66l-.71.71M4.05 19.95l-.71.71M21 12h-1M4 12H3m16.66 7.66l-.71-.71M4.05 4.05l-.71-.71M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
        </svg>
      ) : (
        /* Moon icon */
        <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
        </svg>
      )}
    </button>
  )
}

interface LayoutProps {
  demoBanner?: ReactNode | null
}

export default function Layout({ demoBanner }: LayoutProps) {
  const location = useLocation()

  const isActive = (path: string) => {
    if (path === '/studies') {
      return location.pathname === '/studies' || location.pathname.startsWith('/studies/')
    }
    return location.pathname.startsWith(path)
  }

  return (
    <div className="flex h-full flex-col">
      {/* Top navigation bar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-default bg-secondary px-6 shadow-sm">
        <div className="flex items-center gap-6">
          <Link to="/studies" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">
              MC
            </span>
            <span className="text-lg font-semibold text-primary">
              MammoCoPilot
            </span>
          </Link>
          <nav className="flex items-center gap-1">
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.path}
                to={item.path}
                className={clsx(
                  'rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
                  isActive(item.path)
                    ? 'bg-accent text-accent'
                    : 'text-secondary hover:bg-tertiary hover:text-primary',
                )}
              >
                <span className="mr-1">{item.icon}</span>
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          <span className="text-sm text-muted">乳腺AI辅助诊断工作站 v0.1</span>
        </div>
      </header>

      {/* Demo banner */}
      {demoBanner}

      {/* Page content */}
      <main className="flex-1 overflow-auto bg-primary">
        <Outlet />
      </main>
    </div>
  )
}
