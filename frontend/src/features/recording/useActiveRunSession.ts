import { useEffect, useState } from 'react'
import type { RouteFeatureCollection } from '../map/mapTypes'
import type { GpsSample, RecordedRoute } from './gpsTypes'
import { routesToFeatureCollection } from './routeGeoJson'
import { createRouteSummary } from './routeMetrics'
import { useRouteRecorder } from './useRouteRecorder'

const EMPTY_ROUTE_LINES: RouteFeatureCollection = {
  type: 'FeatureCollection',
  features: [],
}

export type ActiveRunSession = {
  elapsedSeconds: number
  distanceMeters: number
  recorderStatus: ReturnType<typeof useRouteRecorder>['status']
  gpsError: string | null
  gpsWarning: string | null
  activePosition: GpsSample | null
  routeLines: RouteFeatureCollection
  startRecording: () => void
  pauseRecording: () => void
  resumeRecording: () => void
  finishRecording: () => RecordedRoute | null
  discardRecording: () => void
}

/**
 * Owns the GPS session state used by the ActiveRun presentation component.
 * UI components should render these values instead of keeping a second timer
 * or deriving distance independently.
 */
export function useActiveRunSession(): ActiveRunSession {
  const recorder = useRouteRecorder()
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    const timerId = window.setInterval(() => {
      setNowMs(Date.now())
    }, 1_000)

    return () => window.clearInterval(timerId)
  }, [])

  const route = recorder.route
  const summary = route
    ? createRouteSummary({
        ...route,
        endedAtMs:
          route.endedAtMs ?? route.pausedAtMs ?? nowMs,
      })
    : null

  const routeLines = route
    ? routesToFeatureCollection(
        [route],
        recorder.status === 'recording' ||
          recorder.status === 'requesting-permission'
          ? 'recording'
          : 'preview',
      )
    : EMPTY_ROUTE_LINES

  return {
    elapsedSeconds: Math.floor((summary?.elapsedMs ?? 0) / 1_000),
    distanceMeters: summary?.distanceMeters ?? 0,
    recorderStatus: recorder.status,
    gpsError: recorder.error?.message ?? null,
    gpsWarning: recorder.warning,
    activePosition: recorder.latestSample,
    routeLines,
    startRecording: recorder.start,
    pauseRecording: recorder.pause,
    resumeRecording: recorder.resume,
    finishRecording: recorder.stop,
    discardRecording: recorder.discard,
  }
}
