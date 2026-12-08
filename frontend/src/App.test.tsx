import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import App from './App'

vi.mock('./features/map/MapView', () => ({
  default: () => <section aria-label="ConquestRunnerの地図" />,
}))

vi.mock('./features/recording/useRouteRecorder', () => ({
  useRouteRecorder: () => ({
    status: 'idle',
    route: null,
    latestSample: null,
    error: null,
    warning: null,
    start: vi.fn(),
    stop: vi.fn(),
    discard: vi.fn(),
  }),
}))

describe('App', () => {
  it('renders the ConquestRunner map and recording controls', () => {
    render(<App />)
    expect(screen.getByRole('img', { name: 'ConquestRunner' })).toBeInTheDocument()
    expect(screen.getByLabelText('ConquestRunnerの地図')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'START RUN' })).toBeInTheDocument()
  })
})
