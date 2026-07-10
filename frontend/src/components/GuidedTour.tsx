import { useState, useEffect, useCallback, useRef } from 'react'
import { createPortal } from 'react-dom'
import { clsx } from 'clsx'

// ─── Tour Step Definition ────────────────────────────────────────────────────

export interface TourStep {
  /** CSS selector for the element to highlight. Use 'center' for no spotlight. */
  target: string
  /** Step title */
  title: string
  /** Step description text */
  description: string
  /** Optional emoji icon */
  icon?: string
}

interface GuidedTourProps {
  steps: TourStep[]
  onComplete: () => void
  onSkip: () => void
  /** Called when the active step changes (0-indexed). Useful for page navigation. */
  onStepChange?: (stepIndex: number) => void
}

// ─── Position helpers ────────────────────────────────────────────────────────

interface SpotlightRect {
  top: number
  left: number
  width: number
  height: number
}

type TooltipPlacement = 'bottom' | 'top' | 'right' | 'left'

function getTooltipPlacement(
  rect: SpotlightRect,
): TooltipPlacement {
  const viewportH = window.innerHeight
  const viewportW = window.innerWidth
  const centerY = rect.top + rect.height / 2
  const centerX = rect.left + rect.width / 2

  // Prefer bottom, then top, then right, then left
  if (rect.bottom + 260 < viewportH) return 'bottom'
  if (rect.top - 260 > 0) return 'top'
  if (centerX < viewportW / 2) return 'right'
  return 'left'
}

// ─── Component ───────────────────────────────────────────────────────────────

export default function GuidedTour({ steps, onComplete, onSkip, onStepChange }: GuidedTourProps) {
  const [currentStep, setCurrentStep] = useState(0)
  const [spotlight, setSpotlight] = useState<SpotlightRect | null>(null)
  const [placement, setPlacement] = useState<TooltipPlacement>('bottom')
  const [ready, setReady] = useState(false)
  const tooltipRef = useRef<HTMLDivElement>(null)
  const animFrameRef = useRef<number>(0)
  const isMountedRef = useRef(true)

  const step = steps[currentStep]
  const isLast = currentStep === steps.length - 1
  const isFirst = currentStep === 0

  // ── Recalculate spotlight position ──
  const calcSpotlight = useCallback(
    (target: string) => {
      if (target === 'center') {
        setSpotlight(null)
        setPlacement('bottom')
        return
      }

      const el = document.querySelector(target) as HTMLElement | null
      if (!el) {
        // Element not found — use center of viewport as fallback
        setSpotlight({
          top: window.innerHeight / 2 - 75,
          left: window.innerWidth / 2 - 150,
          width: 300,
          height: 150,
        })
        setPlacement('bottom')
        return
      }

      // Scroll element into view if needed
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })

      // Wait a frame for scroll to settle
      cancelAnimationFrame(animFrameRef.current)
      animFrameRef.current = requestAnimationFrame(() => {
        if (!isMountedRef.current) return
        const rect = el.getBoundingClientRect()
        setSpotlight({
          top: rect.top,
          left: rect.left,
          width: rect.width,
          height: rect.height,
        })
        setPlacement(getTooltipPlacement(rect))
      })
    },
    [],
  )

  // ── Recalc on step change ──
  useEffect(() => {
    isMountedRef.current = true
    setReady(false)

    // Give the DOM time to render
    const timer = setTimeout(() => {
      if (!isMountedRef.current) return
      calcSpotlight(step.target)
      setReady(true)
    }, 300)

    return () => {
      clearTimeout(timer)
      cancelAnimationFrame(animFrameRef.current)
    }
  }, [currentStep, step.target, calcSpotlight])

  // ── Recalc on resize / scroll ──
  useEffect(() => {
    const handleRefresh = () => {
      if (ready && step.target !== 'center') {
        calcSpotlight(step.target)
      }
    }

    window.addEventListener('resize', handleRefresh)
    window.addEventListener('scroll', handleRefresh, true)
    return () => {
      window.removeEventListener('resize', handleRefresh)
      window.removeEventListener('scroll', handleRefresh, true)
    }
  }, [ready, step.target, calcSpotlight])

  // ── Notify parent when step changes ──
  useEffect(() => {
    onStepChange?.(currentStep)
  }, [currentStep, onStepChange])

  // ── Cleanup on unmount ──
  useEffect(() => {
    return () => {
      isMountedRef.current = false
    }
  }, [])

  // ── Navigation ──
  const handleNext = useCallback(() => {
    if (isLast) {
      onComplete()
    } else {
      setCurrentStep((s) => s + 1)
    }
  }, [isLast, onComplete])

  const handleBack = useCallback(() => {
    setCurrentStep((s) => Math.max(0, s - 1))
  }, [])

  const handleSkip = useCallback(() => {
    // Stop all scroll behaviors
    document.body.style.overflow = ''
    onSkip()
  }, [onSkip])

  // ── Tooltip style ──
  const tooltipStyle: React.CSSProperties = {}
  const arrowStyle: React.CSSProperties = {}
  const gap = 12

  if (spotlight) {
    // Position tooltip relative to spotlight
    switch (placement) {
      case 'bottom':
        tooltipStyle.top = spotlight.top + spotlight.height + gap
        tooltipStyle.left = spotlight.left
        tooltipStyle.maxWidth = Math.max(320, spotlight.width)
        arrowStyle.bottom = '100%'
        arrowStyle.left = `${Math.min(24, spotlight.width / 2 - 6)}px`
        break
      case 'top':
        tooltipStyle.bottom = window.innerHeight - spotlight.top + gap
        tooltipStyle.left = spotlight.left
        tooltipStyle.maxWidth = Math.max(320, spotlight.width)
        arrowStyle.top = '100%'
        arrowStyle.left = `${Math.min(24, spotlight.width / 2 - 6)}px`
        break
      case 'right':
        tooltipStyle.top = spotlight.top
        tooltipStyle.left = spotlight.left + spotlight.width + gap
        arrowStyle.right = '100%'
        arrowStyle.top = '20px'
        break
      case 'left':
        tooltipStyle.top = spotlight.top
        tooltipStyle.right = window.innerWidth - spotlight.left + gap
        arrowStyle.left = '100%'
        arrowStyle.top = '20px'
        break
    }
  } else {
    // Center tooltip
    tooltipStyle.top = '50%'
    tooltipStyle.left = '50%'
    tooltipStyle.transform = 'translate(-50%, -50%)'
  }

  const overlay = (
    <div
      className="fixed inset-0 z-[9999]"
      style={{ pointerEvents: 'none' }}
    >
      {/* Dark overlay with spotlight cut-out */}
      {spotlight && (
        <div
          className="absolute"
          style={{
            top: spotlight.top,
            left: spotlight.left,
            width: spotlight.width,
            height: spotlight.height,
            borderRadius: 8,
            boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.55)',
            zIndex: 1,
            pointerEvents: 'none',
            ...(step.target !== 'center'
              ? {
                  border: '2px solid rgba(167, 139, 250, 0.6)',
                  animation: 'pulse-ring 1.5s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                }
              : {}),
          }}
        />
      )}

      {/* Dark full backdrop when no spotlight */}
      {!spotlight && (
        <div
          className="absolute inset-0"
          style={{
            backgroundColor: 'rgba(0,0,0,0.55)',
            zIndex: 1,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Tooltip Card */}
      <div
        ref={tooltipRef}
        className="absolute z-10 w-[340px] animate-scale-in rounded-xl border border-default bg-secondary p-5 shadow-2xl dark:border-gray-700 dark:bg-gray-800"
        style={{ ...tooltipStyle, pointerEvents: 'auto' }}
      >
        {/* Arrow */}
        {spotlight && (
          <div
            className="absolute h-3 w-3 rotate-45 border-default bg-secondary dark:border-gray-700 dark:bg-gray-800"
            style={{
              ...arrowStyle,
              borderStyle: 'solid',
              borderWidth: placement === 'bottom' || placement === 'top' ? '1px 0 0 1px' : '0 1px 1px 0',
            }}
          />
        )}

        {/* Step indicator */}
        <div className="mb-3 flex items-center justify-between">
          <span className="rounded-full bg-accent px-2.5 py-0.5 text-xs font-medium text-accent">
            步骤 {currentStep + 1}/{steps.length}
          </span>
          <button
            onClick={handleSkip}
            className="text-xs text-muted transition-colors hover:text-secondary"
          >
            跳过
          </button>
        </div>

        {/* Icon */}
        {step.icon && (
          <div className="mb-3 flex items-center justify-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-accent text-xl">
              {step.icon}
            </span>
          </div>
        )}

        {/* Title */}
        <h3 className="mb-2 text-base font-bold text-primary">
          {step.title}
        </h3>

        {/* Description */}
        <p className="text-sm leading-relaxed text-secondary">
          {step.description}
        </p>

        {/* Navigation */}
        <div className="mt-5 flex items-center justify-between">
          <button
            onClick={handleBack}
            disabled={isFirst}
            className={clsx(
              'rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
              isFirst
                ? 'cursor-not-allowed text-muted'
                : 'text-secondary hover:bg-tertiary hover:text-primary',
            )}
          >
            ← 上一步
          </button>

          <div className="flex items-center gap-2">
            {!isFirst && (
              <div className="flex items-center gap-1">
                {steps.map((_, i) => (
                  <div
                    key={i}
                    className={clsx(
                      'h-1.5 rounded-full transition-all',
                      i === currentStep
                        ? 'w-4 bg-blue-500'
                        : 'w-1.5 bg-inset',
                    )}
                  />
                ))}
              </div>
            )}

            <button
              onClick={handleNext}
              className={clsx(
                'rounded-md px-4 py-1.5 text-xs font-medium text-white transition-colors',
                isLast
                  ? 'bg-green-600 hover:bg-green-700'
                  : 'bg-blue-600 hover:bg-blue-700',
              )}
            >
              {isLast ? '✓ 完成' : '下一步 →'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )

  // Prevent body scroll while tour is active
  useEffect(() => {
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = ''
    }
  }, [])

  if (!ready) {
    // Still waiting for DOM — show a simple centered loader
    return createPortal(
      <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/40">
        <div className="rounded-xl bg-secondary p-6 shadow-2xl">
          <div className="mx-auto h-6 w-6 animate-spin rounded-full border-2 border-blue-200 border-t-blue-600" />
        </div>
      </div>,
      document.body,
    )
  }

  return createPortal(overlay, document.body)
}
