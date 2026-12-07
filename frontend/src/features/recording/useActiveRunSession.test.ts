import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { useActiveRunSession } from './useActiveRunSession'

type SuccessCallback = PositionCallback

afterEach(() => {
  vi.useRealTimers()
})

it('recording session exposes route, distance, GPS state and pause-aware time', () => {
  vi.useFakeTimers()
  vi.setSystemTime(1_700_000_000_000)

  let successCallback: SuccessCallback = () => undefined
  const clearWatch = vi.fn()
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: {
      watchPosition: vi.fn((success: SuccessCallback) => {
        successCallback = success
        return 7
      }),
      clearWatch,
    },
  })

  const { result, unmount } = renderHook(() =>
    useActiveRunSession(),
  )

  act(() => {
    result.current.startRecording()
    successCallback(createPosition(34.6901, 135.1955, 1_700_000_000_000))
    successCallback(createPosition(34.691, 135.1955, 1_700_000_001_000))
  })

  expect(result.current.recorderStatus).toBe('recording')
  expect(result.current.activePosition?.latitude).toBe(34.691)
  expect(result.current.routeLines.features).toHaveLength(1)
  expect(result.current.routeLines.features[0].geometry.coordinates).toEqual([
    [135.1955, 34.6901],
    [135.1955, 34.691],
  ])
  expect(result.current.distanceMeters).toBeGreaterThan(90)

  act(() => {
    vi.advanceTimersByTime(3_000)
  })
  const secondsBeforePause = result.current.elapsedSeconds

  act(() => {
    result.current.pauseRecording()
  })
  expect(result.current.recorderStatus).toBe('paused')

  act(() => {
    vi.advanceTimersByTime(10_000)
  })
  expect(result.current.elapsedSeconds).toBe(secondsBeforePause)

  act(() => {
    result.current.resumeRecording()
  })
  act(() => {
    vi.advanceTimersByTime(5_000)
  })
  expect(result.current.elapsedSeconds).toBe(secondsBeforePause + 5)

  act(() => {
    const finished = result.current.finishRecording()
    expect(finished?.endedAtMs).toBe(1_700_000_018_000)
    expect(finished?.pausedDurationMs).toBe(10_000)
  })

  unmount()
  expect(clearWatch).toHaveBeenCalledWith(7)
})

function createPosition(
  latitude: number,
  longitude: number,
  timestamp: number,
): GeolocationPosition {
  return {
    coords: {
      latitude,
      longitude,
      accuracy: 10,
      altitude: null,
      altitudeAccuracy: null,
      heading: null,
      speed: null,
      toJSON: () => ({}),
    },
    timestamp,
    toJSON: () => ({}),
  }
}
